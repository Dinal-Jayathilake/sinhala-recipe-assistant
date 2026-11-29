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
from app.voice import LISTEN_PROMPT, cer, norm  # noqa: E402,F401  (cer, norm: used by the other bench scripts)

STT_MODEL = "gemini-3.8-flash"
PROMPT = LISTEN_PROMPT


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
