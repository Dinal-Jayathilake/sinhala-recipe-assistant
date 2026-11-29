"""Sinhala audio with Gemini TTS (ADR-0005): one clip for the intro + ingredients, one per step."""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from google.genai import types

from .gemini import Usage, generate
from .numbers_si import spell_out

log = logging.getLogger("voice")

VOICE = os.environ.get("TTS_VOICE", "Kore")
# Clips generated at once. See bench/REPORT.md (TTS workers) before raising it: more workers hit 429 rate limits.
WORKERS = int(os.environ.get("TTS_WORKERS", "3"))
# The TTS models take no system instruction ("Developer instruction is not enabled"), so a tone direction can only
# go in front of the text, and gemini-3.8-flash-tts sometimes reads it out loud ("Read this Sinhala cooking
# instruction aloud...") before the answer. The text is therefore sent on its own. TTS_STYLE is for experiments only:
# anything set there is spoken whenever the model takes it as text.
STYLE = os.environ.get("TTS_STYLE", "").strip()


def _write_once(data: bytes, out: Path) -> None:
    """One sequential write to a temp name, then rename. On Cloud Run DATA_DIR is a Cloud Storage FUSE mount, which
    rejects the seek-back ffmpeg does to finish an mp3 header (OutOfOrderError), and a reader must never see a
    half-written clip."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, out)


def _pcm_to_mp3(pcm: bytes, out: Path, rate: int = 24000) -> None:
    r = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0",
         "-codec:a", "libmp3lame", "-b:a", "48k", "-f", "mp3", "pipe:1"],
        input=pcm, capture_output=True, check=True,
    )
    _write_once(r.stdout, out)


def speak(text: str, out: Path, usage: Usage | None = None, stage: str = "tts") -> Path:
    cfg = {
        "response_modalities": ["AUDIO"],
        "speech_config": types.SpeechConfig(
            voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE))
        ),
    }
    text = spell_out(text)
    # models=None: the stage name ("tts-3", "tts-intro", "tts-qa") selects the TTS chain (TTS_MODELS)
    prompt = f"{STYLE}\n\n{text}" if STYLE else text
    resp, model = generate(stage, prompt, usage=usage, config_extra=cfg, attempts_per_model=3)
    part = resp.candidates[0].content.parts[0]
    rate = 24000
    mt = part.inline_data.mime_type or ""
    if "rate=" in mt:
        rate = int(mt.split("rate=")[1].split(";")[0])
    _pcm_to_mp3(part.inline_data.data, out, rate)
    return out


def concat(files: list[Path], out: Path) -> Path:
    with tempfile.TemporaryDirectory() as d:
        lst = Path(d) / "list.txt"
        lst.write_text("".join(f"file '{f.resolve()}'\n" for f in files))
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                            "-f", "mp3", "pipe:1"], capture_output=True, check=True)
    _write_once(r.stdout, out)
    return out


def voice_recipe(recipe_si: dict, audio_dir: Path, usage: Usage, workers: int | None = None) -> dict:
    """Returns {'intro': 'intro.mp3', 'steps': {n: 'step-n.mp3'}, 'all': 'all.mp3'} relative to audio_dir."""
    jobs = [("intro", recipe_si["intro_speech_si"], audio_dir / "intro.mp3")]
    for s in recipe_si["steps"]:
        jobs.append((s["n"], s["speech_si"], audio_dir / f"step-{s['n']}.mp3"))
    with ThreadPoolExecutor(workers or WORKERS) as ex:
        list(ex.map(lambda j: speak(j[1], j[2], usage, stage=f"tts-{j[0]}"), jobs))
    concat([j[2] for j in jobs], audio_dir / "all.mp3")
    return {
        "intro": "intro.mp3",
        "steps": {str(s["n"]): f"step-{s['n']}.mp3" for s in recipe_si["steps"]},
        "all": "all.mp3",
    }
