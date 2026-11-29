"""One full app.pipeline.run(voice=True) into a scratch directory with the default (recommended) per-stage config.
Job JSON on stdin, summary on stdout. Every model call is booked in the ledger as it happens.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

from bench.common import load_key, record

load_key()

from app import gemini, pipeline  # noqa: E402
from bench.tts_worker import Count429  # noqa: E402


class LedgerUsage(gemini.Usage):
    def add(self, *a, **kw):
        super().add(*a, **kw)
        record([self.calls[-1]], f"e2e/{TAG}")


TAG = "e2e"


def main():
    global TAG
    job = json.loads(sys.stdin.read())
    TAG = job["tag"]
    pipeline.Usage = LedgerUsage
    h = Count429()
    logging.getLogger("gemini").addHandler(h)
    logging.getLogger("gemini").setLevel(logging.INFO)
    t = time.time()
    try:
        r = pipeline.run(f"https://www.youtube.com/watch?v={job['vid']}", Path(job["out_dir"]), voice=True)
        out = {"ok": True, "vid": job["vid"], "seconds": r["seconds"], "cost_usd_app": r["cost_usd"],
               "models": r["models"], "checks": r["checks"], "usage": r["usage"],
               "n_steps": len(r["sinhala"]["steps"])}
    except Exception as e:
        out = {"ok": False, "vid": job["vid"], "error": f"{type(e).__name__}: {str(e)[:400]}"}
    out.update(wall_s=round(time.time() - t, 1), n429=h.n429, failures=h.failures, tag=TAG)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
