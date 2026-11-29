"""TTS runs through the real app.voice code. Job JSON on stdin, summary JSON on stdout. TTS_MODELS set by the runner.

mode "clips": speak each clip one after another (clean per-clip latency), save the MP3s for an ear test.
mode "recipe": voice a whole reference recipe with N workers (wall time and 429 count).
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
from pathlib import Path

from bench.common import load_key, record, reference

load_key()

from app import voice  # noqa: E402
from app.gemini import Usage  # noqa: E402


class Count429(logging.Handler):
    def __init__(self):
        super().__init__()
        self.n429 = 0
        self.failures = []

    def emit(self, rec):
        msg = rec.getMessage()
        if "failed" in msg:
            self.failures.append(msg[:200])
            if " 429 " in msg:
                self.n429 += 1


def duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 1)
    except ValueError:
        return 0.0


def main():
    job = json.loads(sys.stdin.read())
    h = Count429()
    logging.getLogger("gemini").addHandler(h)
    logging.getLogger("gemini").setLevel(logging.INFO)
    usage = Usage()
    out_dir = Path(job["out_dir"])
    out = {"tag": job["tag"], "mode": job["mode"]}
    t = time.time()
    try:
        if job["mode"] == "clips":
            clips = []
            for c in job["clips"]:
                p = out_dir / f"{c['name']}.mp3"
                t1 = time.time()
                cu = Usage()  # booked per clip, so a killed run still shows in the ledger
                try:
                    try:
                        voice.speak(c["text"], p, cu, stage=f"tts-{c['name']}")
                    finally:
                        record(cu.calls, f"tts/{job['tag']}")
                        usage.calls += cu.calls
                    clips.append({"name": c["name"], "ok": True, "seconds": round(time.time() - t1, 1),
                                  "audio_s": duration(p), "chars": len(c["text"])})
                except Exception as e:
                    clips.append({"name": c["name"], "ok": False, "seconds": round(time.time() - t1, 1),
                                  "error": str(e)[:300]})
            out["clips"] = clips
        else:
            recipe = reference(job["vid"])
            voice.voice_recipe(recipe["sinhala"], out_dir, usage, workers=job["workers"])
            out.update(vid=job["vid"], workers=job["workers"], n_clips=len(recipe["sinhala"]["steps"]) + 1,
                       audio_s=duration(out_dir / "all.mp3"))
        out["ok"] = True
    except Exception as e:
        out.update(ok=False, error=f"{type(e).__name__}: {str(e)[:400]}")
    finally:
        if job["mode"] == "clips":
            from bench.common import call_usd
            out["usd"] = round(sum(call_usd(c) for c in usage.calls), 5)
        else:
            out["usd"] = round(record(usage.calls, f"tts/{job['tag']}"), 5)
    out.update(wall_s=round(time.time() - t, 1), calls=usage.calls, n429=h.n429, failures=h.failures,
               app_usd=usage.total_usd())
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
