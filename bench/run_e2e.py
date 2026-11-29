"""End-to-end: the full pipeline with the recommended defaults (app/gemini.py), voice on, into a scratch dir.

    BENCH_ENV_FILE=../build/.env python3 -m bench.run_e2e [vid ...]

Runs one recipe at a time, like the app. On 29 Nov 2026 gemini-3.8-flash-tts had used its 100 requests/day
(shared with the live app), so TTS ran on the next model in the recommended chain that the live app wasn't
using (E2E_TTS_MODELS, default gemini-2.5-flash-preview-tts); see REPORT.md for the TTS-phase projection.
"""
from __future__ import annotations

import os
import sys

from bench.common import BUDGET_USD, SCRATCH, load, run_worker, save, spent

DEFAULT_VIDS = ["wBFrmiDDIek", "j1iq2hElcSc", "Gynu6NydVJQ"]


def main(vids: list[str]):
    rows = load("e2e_runs.json", [])
    tts = os.environ.get("E2E_TTS_MODELS", "gemini-2.5-flash-preview-tts")
    for vid in vids:
        if spent() + 0.30 > BUDGET_USD - 0.25:  # last paid step of the benchmark: allow down to $0.25 below the cap
            print("budget cap reached; stopping")
            break
        r = run_worker("e2e_worker", {"vid": vid, "tag": "recommended", "out_dir": str(SCRATCH / "e2e")},
                       {"TTS_MODELS": tts}, timeout=1200)
        r["tts_models"] = tts
        print(f"{vid} ok={r.get('ok')} {r.get('seconds')}s app ${r.get('cost_usd_app')} checks={r.get('checks')} "
              f"429s={r.get('n429')} {r.get('error', '')[:300]}", flush=True)
        rows.append(r)
        save("e2e_runs.json", rows)
    print(f"spent ${spent():.3f}")


if __name__ == "__main__":
    main(sys.argv[1:] or DEFAULT_VIDS)
