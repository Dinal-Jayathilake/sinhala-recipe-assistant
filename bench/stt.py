"""Speech-to-text round trip as an intelligibility proxy for Sinhala TTS: a text model transcribes the MP3 and we
compute the character error rate against the text that was spoken (numbers already spelled out by spell_out).

    BENCH_ENV_FILE=../build/.env python3 -m bench.stt <dir-with-mp3s> ...   (used by run_tts / tts_group_test)
"""
from __future__ import annotations

import re
from pathlib import Path

from bench.common import load_key, record

load_key()

from google.genai import types  # noqa: E402

from app.gemini import Usage, generate  # noqa: E402

STT_MODEL = "gemini-3.8-flash"
PROMPT = ("Transcribe this Sinhala speech exactly as spoken, in Sinhala script, numbers written as words the way "
          "they are said. Output only the transcript.")


def norm(s: str) -> str:
    """Sinhala letters and signs only (drops spaces, punctuation, ZWJ), so CER measures pronunciation, not layout."""
    return "".join(ch for ch in s if 0x0D80 <= ord(ch) <= 0x0DFF)


def cer(ref: str, hyp: str) -> float:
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


def transcribe(mp3: Path, tag: str = "stt") -> str:
    u = Usage()
    contents = types.Content(role="user", parts=[
        types.Part(inline_data=types.Blob(mime_type="audio/mp3", data=mp3.read_bytes())), types.Part(text=PROMPT)])
    try:
        resp, _ = generate("stt", contents, models=[STT_MODEL], usage=u,
                           config_extra={"thinking_config": types.ThinkingConfig(thinking_level="LOW")})
        return re.sub(r"\s+", " ", (resp.text or "").strip())
    finally:
        record(u.calls, tag)
