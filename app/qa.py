"""Follow-up questions about one recipe, by voice or text (ADR-0006)."""
from __future__ import annotations

import array
import json
import logging
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from google.genai import types
from pydantic import BaseModel, Field

from . import obs
from .checks import _numbers_in, describe, script_problems
from .gemini import Usage, generate, parse
from .units import frac, nice


SYSTEM = """You are a friendly, experienced Sri Lankan home cook helping another cook who speaks only Sinhala. He is cooking the recipe below right now and has a question about it, in everyday spoken Sinhala, sometimes mixed with English words. He typed it, or said it and it was transcribed, so it may have small transcription slips.

Answer like a helpful person standing next to him in the kitchen:
- Answer the actual question first, in 1 to 4 short sentences of everyday spoken Sinhala. Practical, specific, with amounts and times.
- Base the answer on this recipe and on solid cooking knowledge. For substitutes, suggest things easily found in Sri Lanka.
- If he asks for a different number of people, ALWAYS call scale_recipe to get exact amounts. Never do that arithmetic yourself. Then list the key amounts.
- If the question involves numbers (people, grams, minutes), repeat the number you understood so he can catch a mishearing.
- If the question isn't about cooking or this meal, say so kindly in one sentence.
- If the question is garbled or you can't tell what he means, kindly ask him to say it again instead of guessing.
- Write ONLY in Sinhala script (loanwords transliterated, e.g. ඕවන්, බටර්). Write units as Sinhala words like the recipe does (ග්‍රෑම් 380, මිලි ලීටර් 150, කිලෝ 1), not g, ml or kg. Only °C may stay as a symbol.

answer_si is the answer for reading (digits allowed). speech_si is the same answer as natural speech for a voice to read: no brackets or symbols, and exactly the same numbers as answer_si, written as digits (fractions too: 3/4, 1 1/2, never as words) with the unit word before them, e.g. ග්‍රෑම් 140ක්, තේ හැඳි 3/4ක්.

answer_en is a plain, faithful English translation of answer_si, for a helper who doesn't read Sinhala to check the answer. Translate, don't add or drop anything: the same numbers, with units as English words or g, ml, kg, °C. Plain text only. The Sinhala-only rules above apply to answer_si and speech_si, not to answer_en.

question_en is a plain English translation of his question as you understood it (empty if you couldn't understand it), so the helper can see what was answered. Plain text only.
"""

UNIT_SI = {"g": "ග්‍රෑම්", "kg": "කිලෝ", "ml": "මිලි ලීටර්", "l": "ලීටර්", "cm": "සෙන්ටිමීටර්",
           "tbsp": "මේස හැඳි", "tsp": "තේ හැඳි"}


PINCH = "චුට්ටක්"  # "a pinch": scaled down this far, a measured amount means nothing


def _amount(q: float, unit: str) -> str:
    """Scaled amounts never round down to zero (scaling bread for 2 people used to give "0")."""
    if unit == "count":
        if q < 1:
            return frac(max(0.25, round(q * 4) / 4))
        return frac(round(q * 2) / 2) if q < 3 else str(int(q + 0.5))
    if unit == "tbsp" and q < 0.5:
        q, unit = q * 3, "tsp"
    if unit in ("tbsp", "tsp"):
        r = round(q * 4) / 4
        return f"{UNIT_SI[unit]} {frac(r)}" if r > 0 else PINCH
    v, u = nice(q, unit)
    if not v:
        return PINCH
    return f"{UNIT_SI.get(u, u)} {frac(v) if u in ('kg', 'l') else v}"


def make_scaler(recipe: dict):
    base = recipe["english"].get("servings") or 4

    def scale_recipe(servings: int) -> dict:
        """Exact ingredient amounts for a different number of servings (people).

        Args:
            servings: number of people to cook for.
        """
        f = servings / base
        rows = []
        for i in recipe["sinhala"]["ingredients"]:
            q, u = i.get("quantity_metric"), i.get("unit_metric")
            if q is None or not u:
                rows.append({"ingredient": i["name_si"], "amount": i["amount_si"] + " (රසට අනුව වැඩි කරන්න)"})
                continue
            if u in ("kg", "l"):
                q, u = q * 1000, ("g" if u == "kg" else "ml")
            rows.append({"ingredient": i["name_si"], "amount": _amount(q * f, u)})
        return {"original_servings": base, "new_servings": servings, "factor": round(f, 2), "ingredients": rows,
                "note": "cooking times mostly stay the same; use a bigger pan, and allow a little longer if the pan is crowded"}

    return scale_recipe


# ---------- hearing the question ----------

class TooShort(ValueError):
    """The recording is (almost) empty: too short, or silent."""


class Unclear(ValueError):
    """There is sound, but no clear question in it."""


def _decode(audio: bytes) -> bytes:
    """Any browser recording -> 16 kHz mono 16-bit PCM.

    The input goes through a temp file, not a pipe: an mp4 whose index (moov) sits at the end of the file (iPhone
    Safari) can't be read from a pipe, and ffmpeg then "succeeds" with an empty file, so the question reached
    Gemini as silence.
    """
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "q.in"
        src.write_bytes(audio)
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "16000", "-f", "s16le",
                            "pipe:1"], capture_output=True)
    if r.returncode != 0:
        raise ValueError(f"could not read the recording: {r.stderr.decode(errors='replace')[:200]}")
    return r.stdout


def _samples(pcm: bytes) -> array.array:
    a = array.array("h")
    a.frombytes(pcm[: len(pcm) // 2 * 2])
    return a


def speech_seconds(pcm: bytes, rate: int = 16000) -> float:
    """Seconds of 30 ms frames at least 10 dB above the recording's own noise floor (its quietest 10 %).

    Speech rises and falls with every syllable; silence, a fan, hiss or hum stay flat. Measured on test clips:
    steady noise and hum 0.0 s, a 9 s question over loud kitchen-like noise 2.9 s, clean questions 5-12 s.
    """
    a = _samples(pcm)
    n = rate * 30 // 1000
    dbs = []
    for i in range(0, len(a) - n + 1, n):
        frame = a[i:i + n]
        dbs.append(10 * math.log10(sum(x * x for x in frame) / n / 32768 ** 2 + 1e-12))
    if not dbs:
        return 0.0
    floor = sorted(dbs)[len(dbs) // 10]
    return sum(1 for d in dbs if d > max(floor + 10, -55)) * 0.03


def to_ogg(audio: bytes) -> bytes:
    """Check there is speech in the recording, then encode it as mono 16 kHz ogg/opus for Gemini."""
    pcm = _decode(audio)
    if len(pcm) < 16000 * 2 // 2:
        raise TooShort("recording is shorter than half a second")
    voiced = speech_seconds(pcm)
    if voiced < 0.4:
        silent = max((abs(x) for x in _samples(pcm)), default=0) < 60
        raise (TooShort if silent else Unclear)(f"no speech found ({voiced:.1f} s voiced)")
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", "16000", "-ac", "1", "-i", "pipe:0",
                        "-c:a", "libopus", "-b:a", "24k", "-f", "ogg", "pipe:1"], input=pcm, capture_output=True, check=True)
    return r.stdout


HEAR = """Transcribe exactly what the speaker says in this audio. Sinhala goes in Sinhala script; English words he uses may stay in English.
Do not translate, correct, complete, summarise or guess. Never invent words you did not hear.
clear is false, with an empty transcript, when no human voice is speaking (silence, hiss, a fan, sizzling, clatter or music is not speech), or when the words can't be made out."""


class Heard(BaseModel):
    transcript: str
    clear: bool


def hear(audio: bytes, usage: Optional[Usage] = None) -> str:
    """Speech to text as its own step. Answering straight from the audio with the recipe in context made the model
    "hear" a plausible cooking question even in a clip that had none."""
    parts = [types.Part(inline_data=types.Blob(mime_type="audio/ogg", data=to_ogg(audio))),
             types.Part(text="Transcribe this recording.")]
    # Low thinking: 2-3 s instead of ~6 s, with the same transcripts on 12 test runs (clean, noisy, loud noise).
    resp, _ = generate("qa-hear", [types.Content(role="user", parts=parts)], schema=Heard, system=HEAR, usage=usage,
                       config_extra={"thinking_config": types.ThinkingConfig(thinking_level="low")})
    h = parse(resp, Heard)
    text = (h.transcript or "").strip()
    if not h.clear or len(text) < 3:
        raise Unclear(text)
    return text


# ---------- answering ----------

def _recipe_context(recipe: dict) -> str:
    slim = {"english": {k: recipe["english"][k] for k in ("title", "servings", "ingredients", "steps", "tips", "gaps")},
            "sinhala": {k: recipe["sinhala"][k] for k in ("title_si", "ingredients", "steps", "kitchen_note_si", "tips_si")}}
    return "RECIPE:\n" + json.dumps(slim, ensure_ascii=False)


class Answer(BaseModel):
    answer_si: str = Field(description="the answer for reading, in Sinhala script; digits allowed")
    speech_si: str = Field(description="the same answer as natural Sinhala speech for a voice to read")
    answer_en: str = Field("", description="a plain, faithful English translation of answer_si, same numbers; "
                                           "for a helper who can't read Sinhala")
    question_en: str = Field("", description="a plain English translation of the cook's question as understood; "
                                             "empty if it can't be understood")


def _run_tool(scaler, call) -> dict:
    if call.name != "scale_recipe":
        return {"error": f"unknown tool {call.name}"}
    try:
        n = int(round(float((call.args or {}).get("servings"))))
    except (TypeError, ValueError):
        return {"error": "servings must be a number of people"}
    if not 1 <= n <= 200:
        return {"error": "ask him how many people, from 1 to 200"}
    return scaler(n)


def _ask(recipe: dict, contents: list, usage: Optional[Usage]) -> tuple[dict, str, list]:
    """One answer, always as the Answer schema. scale_recipe is run by this code rather than by the SDK's automatic
    function calling: free text plus a tool let the model reply with its JSON wrapped in prose ("... Format strictly
    as json: {...}"), which reached the chef, and with a schema the automatic loop kept calling the tool (9 calls for
    a question about butter). Here the model gets one tool round, then must answer."""
    scaler = make_scaler(recipe)
    extra = {"tools": [scaler], "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True)}
    resp, model = generate("qa", contents, system=SYSTEM, schema=Answer, usage=usage, config_extra=extra)
    calls = list(resp.function_calls or [])
    if calls:
        results = [types.Part(function_response=types.FunctionResponse(
            id=c.id, name=c.name, response={"result": _run_tool(scaler, c)})) for c in calls]
        contents = contents + [resp.candidates[0].content, types.Content(role="user", parts=results)]
        no_more = types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="NONE"))
        resp, model = generate("qa", contents, system=SYSTEM, schema=Answer, usage=usage, models=[model],
                               config_extra={**extra, "tool_config": no_more})
    return read_answer(resp), model, [dict(c.args or {}) for c in calls]


def read_answer(resp) -> dict:
    parsed = getattr(resp, "parsed", None)
    if isinstance(parsed, Answer):
        return parsed.model_dump()
    return salvage(resp.text or "")


_FIELD = r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)"'


def salvage(raw: str) -> dict:
    """The answer from a reply that isn't clean JSON: a JSON object inside prose, a cut-off object, or plain text.
    Never returns the JSON itself or the words around it as the answer."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", raw):
        try:
            obj, _ = dec.raw_decode(raw, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("answer_si"), str) and obj["answer_si"].strip():
            return {"answer_si": obj["answer_si"], "speech_si": str(obj.get("speech_si") or obj["answer_si"]),
                    "answer_en": str(obj.get("answer_en") or ""), "question_en": str(obj.get("question_en") or "")}
    out = {}
    for k in ("answer_si", "speech_si", "answer_en", "question_en"):
        m = re.search(_FIELD % k, raw, re.S)
        if m:
            try:
                out[k] = json.loads(f'"{m.group(1)}"')
            except json.JSONDecodeError:
                out[k] = m.group(1)
    if out.get("answer_si", "").strip():
        out.setdefault("speech_si", out["answer_si"])
        out.setdefault("answer_en", "")
        out.setdefault("question_en", "")
        return out
    text = re.split(r"\{|```|\bjson\b", raw, maxsplit=1, flags=re.I)[0]
    text = re.sub(r"(?:[\s:,-]*[A-Za-z]+)+[\s:,.-]*$", "", text).strip()  # "... Format strictly as" before the JSON
    return {"answer_si": text, "speech_si": text} if text else {}


def clean_en(text) -> str:
    """An English translation (answer_en, question_en), or "" when there is none or it holds JSON (a missing translation is fine; JSON
    shown to a tester is not)."""
    text = str(text or "").strip()
    if re.search(r'[{}]|```|"(?:answer|speech|question)_(?:si|en)"', text):
        return ""
    return text


def _tidy(text: str) -> str:
    # the model sometimes adds English glosses, "(Hummus)", despite the prompt
    return re.sub(r"\s*\(\s*[A-Za-z][A-Za-z\s'-]{2,}\)", "", text).strip()


def speech_for(out: dict) -> str:
    """The model's spoken version, unless its numbers differ from the written answer's (it once wrote 1 3/4 litres
    and said "one and a quarter"). Then the written answer is read instead, without its asides in brackets: the voice
    step spells out its digits."""
    text, speech = out["answer_si"], (out.get("speech_si") or "").strip()
    written = set(_numbers_in(text))
    if speech and set(_numbers_in(speech)) <= written and set(_numbers_in(re.sub(r"\([^)]*\)", "", text))) <= set(
            _numbers_in(speech)):
        return speech
    return re.sub(r"\s*\([^)]*\)", "", text).strip()  # asides in brackets repeat an amount another way


def problems(out: dict) -> set[str]:
    """Anything in the answer that isn't plain Sinhala: JSON, English words, other scripts. Only answer_si and
    speech_si are policed: answer_en and question_en are English on purpose, and are cleaned by clean_en instead."""
    if not out.get("answer_si", "").strip():
        return {"empty answer"}
    return script_problems(out["answer_si"]) | script_problems(out.get("speech_si", ""))


def answer(recipe: dict, *, text: Optional[str] = None, audio: Optional[bytes] = None,
           history: Optional[list[dict]] = None, usage: Optional[Usage] = None) -> dict:
    heard = hear(audio, usage) if audio else None
    question = heard or (text or "").strip()
    contents = [types.Content(role="user", parts=[types.Part(text=_recipe_context(recipe))]),
                types.Content(role="model", parts=[types.Part(text="හරි, මම මේ කෑම ගැන දන්නවා. ප්‍රශ්නය අහන්න.")])]
    for h in (history or [])[-4:]:
        q = (h.get("heard_si") or h.get("asked_text") or "").strip()
        a = (h.get("answer_si") or "").strip()
        if q and a:  # skip half-empty turns
            contents.append(types.Content(role="user", parts=[types.Part(text=q)]))
            contents.append(types.Content(role="model", parts=[types.Part(text=a)]))
    contents.append(types.Content(role="user", parts=[types.Part(text=question)]))
    best = None
    for attempt in range(2):  # one more try if the answer has English, JSON or other scripts in it
        try:
            out, model, scaled = _ask(recipe, contents, usage)
        except Exception:
            if attempt or best:
                break
            raise
        en = out.pop("answer_en", "")
        q_en = out.pop("question_en", "")
        out = {k: _tidy(v) for k, v in out.items()}
        out["answer_en"] = clean_en(en)
        out["question_en"] = clean_en(q_en)
        if en and not out["answer_en"]:
            obs.event("answer_en_dropped", level=logging.WARNING, attempt=attempt + 1)
        if q_en and not out["question_en"]:
            obs.event("question_en_dropped", level=logging.WARNING, attempt=attempt + 1)
        bad = problems(out)
        if best is None or len(bad) < len(best[1]):
            best = (out, bad, model, scaled)
        if not bad:
            break
        obs.event("answer_not_clean", level=logging.WARNING, attempt=attempt + 1, problems=sorted(bad))
    out, bad, model, scaled = best
    if "empty answer" in bad:
        raise RuntimeError("empty answer from the model")
    spoken = speech_for(out)
    if spoken != out.get("speech_si"):
        obs.event("answer_speech_numbers_differ", level=logging.WARNING)
    out["speech_si"] = spoken
    out["heard_si"] = question  # what was said or typed, never the model's paraphrase of it
    out["model"] = model
    if scaled:
        out["scaled"] = scaled
    return out
