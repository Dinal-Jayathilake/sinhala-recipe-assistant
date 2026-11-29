"""Which text models answer, and which thinking levels each accepts (tiny calls, < USD 0.05 in total).

    BENCH_ENV_FILE=../build/.env python3 -m bench.probe
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from bench.common import load_key, record, save, spent

load_key()

from google.genai import errors, types  # noqa: E402

from app.gemini import Usage, client  # noqa: E402

TEXT = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite", "gemini-4-hydrogen", "gemini-4-neon", "gemini-4-carbon", "gemini-4-argon",
        "gemini-3.1-pro-preview"]
LEVELS = [None, "minimal", "low"]
PROMPT = "Translate to everyday spoken Sinhala, Sinhala script only, one line: 'Bake at 176 C for 20 minutes.'"


def one(model: str, level):
    cfg = {}
    if level:
        cfg["thinking_config"] = types.ThinkingConfig(thinking_level=level.upper())
    t = time.time()
    try:
        r = client().models.generate_content(model=model, contents=PROMPT, config=types.GenerateContentConfig(**cfg))
        u = Usage()
        u.add("probe", model, r, time.time() - t)
        record(u.calls, "probe")
        um = r.usage_metadata
        return {"model": model, "thinking": level, "ok": True, "seconds": round(time.time() - t, 2),
                "thoughts": getattr(um, "thoughts_token_count", 0) or 0,
                "out": getattr(um, "candidates_token_count", 0) or 0, "text": (r.text or "").strip()[:200]}
    except errors.APIError as e:
        return {"model": model, "thinking": level, "ok": False, "code": e.code, "error": str(e)[:200],
                "seconds": round(time.time() - t, 2)}


def main():
    jobs = [(m, lv) for m in TEXT for lv in LEVELS]
    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(lambda j: one(*j), jobs))
    for r in rows:
        print(f"{r['model']:24} {str(r['thinking']):8} {'ok ' if r['ok'] else 'ERR'} {r['seconds']:6.2f}s "
              f"thoughts={r.get('thoughts', '-')} {r.get('text', r.get('error', ''))[:90]}")
    save("probe.json", rows)
    print(f"ledger total ${spent():.4f}")


if __name__ == "__main__":
    main()
