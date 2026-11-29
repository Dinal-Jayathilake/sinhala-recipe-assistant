"""STT round trip on the benchmark clips (and on production's 3.8-flash-tts clips of the same texts, reused from
data/review so no new calls go to that model's daily quota): character error rate per clip.

    BENCH_ENV_FILE=../build/.env python3 -m bench.tts_intelligibility
"""
from __future__ import annotations

import shutil
from concurrent.futures import ThreadPoolExecutor

from bench.common import REVIEW, SCRATCH, load, save
from bench.run_tts import CLIPS, clip_texts
from bench.stt import cer, transcribe
from app.numbers_si import spell_out

PROD = "gemini-3.8-flash-tts"


def main():
    texts = {c["name"]: spell_out(c["text"]) for c in clip_texts()}
    pd = SCRATCH / "tts" / PROD
    pd.mkdir(parents=True, exist_ok=True)
    for name, vid, n in CLIPS:  # production clips of exactly these texts
        src = REVIEW / vid / "audio" / ("intro.mp3" if n == "intro" else f"step-{n}.mp3")
        shutil.copy(src, pd / f"{name}.mp3")
    jobs = [(m.name, f.stem, f) for m in sorted((SCRATCH / "tts").iterdir()) for f in sorted(m.glob("*.mp3"))
            if f.stem in texts]

    def one(j):
        model, name, f = j
        hyp = transcribe(f, f"stt/tts/{model}")
        return {"model": model, "clip": name, "cer": cer(texts[name], hyp), "transcript": hyp}

    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(one, jobs))
    for r in rows:
        print(f"{r['model']:30} {r['clip']:20} CER={r['cer']:.3f} {r['transcript'][:90]}")
    save("tts_intelligibility.json", rows)


if __name__ == "__main__":
    main()
