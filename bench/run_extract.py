"""Extraction benchmark: each config on the test videos, run concurrently, each run in its own process.

    BENCH_ENV_FILE=../build/.env python3 -m bench.run_extract [config ...]

Results are merged into bench/results/extract_runs.json (one row per config x video); finished rows are skipped,
so the script can be re-run to add configs without paying twice.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from bench.common import VIDEOS, can_spend, load, run_worker, save, spent

ALL5 = list(VIDEOS)
SHORT3 = ["Gynu6NydVJQ", "wBFrmiDDIek", "j1iq2hElcSc"]  # the three shortest videos, for the dearest models
SHORT2 = ["Gynu6NydVJQ", "wBFrmiDDIek"]

# tag: (model, thinking, media, videos, conservative USD per call for the budget check)
CONFIGS = {
    "3.8-flash": ("gemini-3.8-flash", None, "low", ALL5, 0.05),
    "3.8-flash-low": ("gemini-3.8-flash", "low", "low", ALL5, 0.04),
    "3.5-flash": ("gemini-3.5-flash", None, "low", ALL5, 0.035),
    "3.5-flash-lite": ("gemini-3.5-flash-lite", None, "low", ALL5, 0.025),
    "4-argon": ("gemini-4-argon", None, "low", SHORT3, 0.25),
    "4-hydrogen": ("gemini-4-hydrogen", None, "low", SHORT3, 0.10),
    "3.1-pro": ("gemini-3.1-pro-preview", None, "low", SHORT3, 0.15),
    "3.8-flash-media-default": ("gemini-3.8-flash", None, "default", SHORT2, 0.15),
    "3.5-flash-lite-low": ("gemini-3.5-flash-lite", "low", "low", ALL5, 0.03),
    "3.6-flash-minimal": ("gemini-3.6-flash", "minimal", "low", SHORT3, 0.08),
}


def main(tags: list[str]):
    rows = load("extract_runs.json", [])
    done = {(r["tag"], r["vid"]) for r in rows if r.get("ok")}  # failed rows are kept as data and retried
    jobs = []
    for tag in tags:
        model, thinking, media, vids, est = CONFIGS[tag]
        for vid in vids:
            if (tag, vid) not in done:
                jobs.append((tag, vid, model, thinking, media, est))
    need = sum(j[-1] for j in jobs)
    print(f"{len(jobs)} runs, budget estimate ${need:.2f}, spent so far ${spent():.3f}")
    if not can_spend(need):
        raise SystemExit("would exceed the budget cap; drop configs")

    def go(j):
        tag, vid, model, thinking, media, _ = j
        env = {"EXTRACT_MODELS": model, "GEMINI_TIMEOUT_MS": "300000"}
        if thinking:
            env["EXTRACT_THINKING"] = thinking
        if media == "default":
            env["BENCH_MEDIA"] = "default"
        r = run_worker("extract_worker", {"vid": vid, "tag": tag}, env)
        r.update(config={"model": model, "thinking": thinking, "media": media})
        print(f"  {tag:26} {vid} ok={r.get('ok')} {r.get('wall_s')}s first_pass={r.get('first_pass')} "
              f"${r.get('usd')} {r.get('error', '')[:200]}", flush=True)
        return r

    with ThreadPoolExecutor(8) as ex:
        new = list(ex.map(go, jobs))
    rows += new
    save("extract_runs.json", rows)
    print(f"spent so far ${spent():.3f}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["3.8-flash", "3.8-flash-low", "3.5-flash", "3.5-flash-lite", "4-argon"])
