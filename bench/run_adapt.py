"""Adaptation benchmark: every config adapts the same reference English extraction (data/review/<vid>.json).

    BENCH_ENV_FILE=../build/.env python3 -m bench.run_adapt [config ...]

Rows are merged into bench/results/adapt_runs.json; finished (config, video) pairs are skipped.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from bench.common import VIDEOS, can_spend, load, run_worker, save, spent

ALL5 = list(VIDEOS)
MIX3 = ["Gynu6NydVJQ", "wBFrmiDDIek", "SjCkW-oAFQ8"]  # two that needed a fix round in production, one that didn't

# tag: (model, thinking, fix_thinking, videos, conservative USD per run incl. fix rounds, extra env)
CONFIGS = {
    "3.8-flash": ("gemini-3.8-flash", None, None, ALL5, 0.07, {}),
    "3.8-flash-low": ("gemini-3.8-flash", "low", None, ALL5, 0.05, {}),
    "3.5-flash": ("gemini-3.5-flash", None, None, ALL5, 0.06, {}),
    "3.5-flash-lite": ("gemini-3.5-flash-lite", None, None, ALL5, 0.03, {}),
    "4-hydrogen": ("gemini-4-hydrogen", None, None, MIX3, 0.13, {}),
    "4-argon": ("gemini-4-argon", None, None, MIX3, 0.35, {}),
    "3.1-pro": ("gemini-3.1-pro-preview", None, None, MIX3, 0.25, {}),
    "3.7-flash-low": ("gemini-3.7-flash", "low", None, MIX3, 0.05, {}),
    "4-hydrogen-low": ("gemini-4-hydrogen", "low", None, MIX3, 0.10, {}),
    "3.6-flash-minimal": ("gemini-3.6-flash", "minimal", None, MIX3, 0.08, {}),
}


def main(tags: list[str], workers: int = 8):
    rows = load("adapt_runs.json", [])
    done = {(r["tag"], r["vid"]) for r in rows if r.get("ok")}
    jobs = []
    for tag in tags:
        model, thinking, fix_thinking, vids, est, extra = CONFIGS[tag]
        jobs += [(tag, vid, model, thinking, fix_thinking, est, extra) for vid in vids if (tag, vid) not in done]
    need = sum(j[5] for j in jobs)
    print(f"{len(jobs)} runs, budget estimate ${need:.2f}, spent so far ${spent():.3f}")
    if not can_spend(need):
        raise SystemExit("would exceed the budget cap; drop configs")

    def go(j):
        tag, vid, model, thinking, fix_thinking, _, extra = j
        env = {"ADAPT_MODELS": model, "GEMINI_TIMEOUT_MS": "300000", **extra}
        if thinking:
            env["ADAPT_THINKING"] = thinking
        if fix_thinking:
            env["ADAPT_FIX_THINKING"] = fix_thinking
        r = run_worker("adapt_worker", {"vid": vid, "tag": tag}, env)
        r.update(config={"model": model, "thinking": thinking, "fix_thinking": fix_thinking, **extra})
        print(f"  {tag:22} {vid} ok={r.get('ok')} {r.get('wall_s')}s first_pass={r.get('first_pass')} "
              f"fixes={r.get('fix_rounds')} passed={r.get('passed')} {r.get('first_kinds')} ${r.get('usd')} "
              f"{r.get('error', '')[:200]}", flush=True)
        return r

    with ThreadPoolExecutor(workers) as ex:
        rows += list(ex.map(go, jobs))
    save("adapt_runs.json", rows)
    print(f"spent so far ${spent():.3f}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["3.8-flash", "3.8-flash-low", "3.5-flash", "3.5-flash-lite"])
