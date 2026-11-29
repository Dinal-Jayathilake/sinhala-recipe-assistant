"""Sinhala audio with Gemini TTS (ADR-0005): one clip for the intro + ingredients, one per step. Each step clip
reads the written step itself (spoken()), so the voice and the screen say the same thing.

Every clip is heard back before it is kept (ADR-0013): a text model transcribes it and the clip is recorded again
when the transcript is too far from the script. In a 20-clip listen test, gemini-3.8-flash-tts put an invented
sentence in front of the text in 2 clips and read 460 as 140 in a third.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from google.genai import types

from . import obs
from .gemini import Usage, generate
from .numbers_si import spell_out


VOICE = os.environ.get("TTS_VOICE", "Kore")
# Clips generated at once. See bench/REPORT.md (TTS workers) before raising it: more workers hit 429 rate limits.
WORKERS = int(os.environ.get("TTS_WORKERS", "3"))
# The TTS models take no system instruction ("Developer instruction is not enabled"), so a tone direction can only
# go in front of the text, and gemini-3.8-flash-tts sometimes reads it out loud ("Read this Sinhala cooking
# instruction aloud...") before the answer. The text is therefore sent on its own. TTS_STYLE is for experiments only:
# anything set there is spoken whenever the model takes it as text.
STYLE = os.environ.get("TTS_STYLE", "").strip()
# Hear-back check: off with TTS_VERIFY=0. MAX_CER is the share of Sinhala letters the transcript may get wrong; good
# clips came back at 0 to 0.06, the wrong number at 0.12, invented sentences at 0.5 and above.
VERIFY = os.environ.get("TTS_VERIFY", "1") != "0"
MAX_CER = float(os.environ.get("TTS_MAX_CER", "0.1"))
LISTEN_PROMPT = ("Transcribe this Sinhala speech exactly as spoken, in Sinhala script, numbers written as words the "
                 "way they are said. Output only the transcript.")


def _write_once(data: bytes, out: Path) -> None:
    """One sequential write to a temp name, then rename. On Cloud Run DATA_DIR is a Cloud Storage FUSE mount, which
    rejects the seek-back ffmpeg does to finish an mp3 header (OutOfOrderError), and a reader must never see a
    half-written clip."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, out)


def _pcm_to_mp3(pcm: bytes, rate: int = 24000) -> bytes:
    r = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0",
         "-codec:a", "libmp3lame", "-b:a", "48k", "-f", "mp3", "pipe:1"],
        input=pcm, capture_output=True, check=True,
    )
    return r.stdout


def norm(s: str) -> str:
    """Sinhala letters and signs only (drops spaces, punctuation, digits, ZWJ): compares what is said, not layout."""
    return "".join(ch for ch in s if 0x0D80 <= ord(ch) <= 0x0DFF)


def cer(ref: str, hyp: str) -> float:
    """Character error rate of hyp against ref, on Sinhala letters only."""
    a, b = norm(ref), norm(hyp)
    if not a:
        return 0.0 if not b else 1.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return round(prev[-1] / len(a), 3)


def hear(mp3: bytes, usage: Usage | None = None, stage: str = "listen") -> str:
    """What a listener would hear: a text model's transcript of the clip."""
    contents = types.Content(role="user", parts=[
        types.Part(inline_data=types.Blob(mime_type="audio/mp3", data=mp3)), types.Part(text=LISTEN_PROMPT)])
    resp, _ = generate(stage, contents, usage=usage)
    return re.sub(r"\s+", " ", (resp.text or "").strip())


def _record(prompt: str, usage: Usage | None, stage: str) -> bytes:
    cfg = {
        "response_modalities": ["AUDIO"],
        "speech_config": types.SpeechConfig(
            voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE))
        ),
    }
    # models=None: the stage name ("tts-3", "tts-intro", "tts-qa") selects the TTS chain (TTS_MODELS)
    resp, model = generate(stage, prompt, usage=usage, config_extra=cfg, attempts_per_model=3)
    part = resp.candidates[0].content.parts[0]
    rate = 24000
    mt = part.inline_data.mime_type or ""
    if "rate=" in mt:
        rate = int(mt.split("rate=")[1].split(";")[0])
    return _pcm_to_mp3(part.inline_data.data, rate)


def speak(text: str, out: Path, usage: Usage | None = None, stage: str = "tts", retries: int = 2) -> Path:
    """Record text to out. Unless VERIFY is off, each take is heard back and up to `retries` more are recorded
    while the transcript is too far from the script; the closest take is kept. If the check itself fails (no
    transcript), the take is kept as it is: a clip that may be fine beats no clip."""
    text = spell_out(text)
    prompt = f"{STYLE}\n\n{text}" if STYLE else text
    best: tuple[float, bytes] | None = None
    for take in range(1 + (retries if VERIFY else 0)):
        mp3 = _record(prompt, usage, stage)
        if not VERIFY:
            best = (0.0, mp3)
            break
        try:
            score = cer(text, hear(mp3, usage, stage=f"listen-{stage}"))
        except Exception as e:  # noqa: BLE001
            obs.event("clip_check_failed", level=logging.WARNING, stage=stage, take=take + 1, error=str(e)[:200])
            best = best or (0.0, mp3)
            break
        if best is None or score < best[0]:
            best = (score, mp3)
        # base data for the hear-back check: how far each take was from its script
        rec = obs.event("clip_take", level=logging.INFO if score <= MAX_CER else logging.WARNING, stage=stage,
                        take=take + 1, off_script=score, limit=MAX_CER, bytes=len(mp3), script_chars=len(text))
        if usage is not None:
            usage.takes.append({k: rec[k] for k in ("at", "stage", "take", "off_script", "limit", "bytes",
                                                    "script_chars")})
        if score <= MAX_CER:
            break
    if best[0] > MAX_CER:
        obs.event("clip_kept_off_script", level=logging.WARNING, stage=stage, off_script=best[0], limit=MAX_CER)
    _write_once(best[1], out)
    return out


def concat(files: list[Path], out: Path) -> Path:
    with tempfile.TemporaryDirectory() as d:
        lst = Path(d) / "list.txt"
        lst.write_text("".join(f"file '{f.resolve()}'\n" for f in files))
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                            "-f", "mp3", "pipe:1"], capture_output=True, check=True)
    _write_once(r.stdout, out)
    return out


def spoken(written: str) -> str:
    """The written step as the voice should say it: the same words in the same order. Brackets become pauses
    (their words are still read), and a dash between words or numbers is read as a space or "සිට". Digits, °C and
    unit letters are spelled out later by speak(). The chef reads along while listening, so the voice must not
    paraphrase what is on the screen."""
    t = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " සිට ", written)
    t = re.sub(r"\s*[-–]\s*", " ", t)
    t = re.sub(r"([.!?,;:])\s*\(\s*", r"\g<1> ", t)      # "…කරගන්න. (රත් වුණු…" -> "…කරගන්න. රත් වුණු…"
    t = re.sub(r"\s*\(\s*", ", ", t)
    t = re.sub(r"([.!?,;:])\s*\)", r"\g<1>", t)
    t = re.sub(r"\s*\)\s*(?=[.!?,;:])", "", t)
    t = re.sub(r"\s*\)\s*", ", ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return re.sub(r"^[,\s]+|[,\s]+$", "", t)


def voice_recipe(recipe_si: dict, audio_dir: Path, usage: Usage, workers: int | None = None) -> dict:
    """Returns {'intro': 'intro.mp3', 'steps': {n: 'step-n.mp3'}, 'all': 'all.mp3'} relative to audio_dir."""
    jobs = [("intro", recipe_si["intro_speech_si"], audio_dir / "intro.mp3")]
    for s in recipe_si["steps"]:
        # text_si, not the model's speech_si: that one rephrased the step, and what he hears must be what he reads
        jobs.append((s["n"], spoken(s["text_si"]), audio_dir / f"step-{s['n']}.mp3"))
    with ThreadPoolExecutor(workers or WORKERS) as ex:
        # in_context: pool threads don't inherit which recipe this is, and every record should say
        list(ex.map(obs.in_context(lambda j: speak(j[1], j[2], usage, stage=f"tts-{j[0]}")), jobs))
    concat([j[2] for j in jobs], audio_dir / "all.mp3")
    return {
        "intro": "intro.mp3",
        "steps": {str(s["n"]): f"step-{s['n']}.mp3" for s in recipe_si["steps"]},
        "all": "all.mp3",
    }
