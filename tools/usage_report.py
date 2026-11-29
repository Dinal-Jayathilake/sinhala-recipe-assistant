"""Export the stored base data as CSV, one row per model call attempt, and print a short summary.

    python tools/usage_report.py <DATA_DIR> [calls.csv]

DATA_DIR is the folder (or a downloaded copy of the bucket) that holds recipes/<token>/{recipe,qa,status}.json.
To copy the live bucket to a laptop first:

    gcloud storage cp -r "gs://<bucket>/*" ./data-copy/

Stored per call: when, stage, model, attempt, ok, seconds, tokens in and out (thinking and cached counted apart),
input tokens by type, the prices it was costed at, and the error for a failed attempt. This script works the rest
out (cost per call, retries, totals), so none of that is stored.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

COLUMNS = ["at", "op", "recipe", "video_id", "title", "question", "stage", "model", "attempt", "ok", "seconds",
           "input_tokens", "output_tokens", "thinking_tokens", "cached_tokens", "input_by_type", "thinking", "finish",
           "usd_per_m_in", "usd_per_m_out", "usd", "http_code", "quota_id", "error"]


def _load(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def cost(call: dict) -> float:
    """Tokens times the prices recorded with the call. Calls stored before prices were recorded cost 0 here."""
    return round(call.get("input_tokens", 0) / 1e6 * call.get("usd_per_m_in", 0)
                 + call.get("output_tokens", 0) / 1e6 * call.get("usd_per_m_out", 0), 6)


def rows(data: Path):
    for d in sorted((data / "recipes").glob("*")):
        recipe = _load(d / "recipe.json", {})
        status = _load(d / "status.json", {})
        base = {"recipe": d.name, "video_id": recipe.get("video_id", ""),
                "title": (recipe.get("english") or {}).get("title", "")}
        calls = [("recipe", None, c) for c in recipe.get("usage", [])]
        if status.get("state") == "error":  # a failed run's calls are kept with its status
            calls += [("recipe_failed", None, c) for c in status.get("usage", [])]
        for q in _load(d / "qa.json", []):
            calls += [("question", q.get("id"), c) for c in q.get("usage", [])]
        for op, qid, c in calls:
            yield {**base, **c, "op": op, "question": qid if qid is not None else "", "usd": cost(c),
                   "input_by_type": json.dumps(c.get("input_by_type") or {}), "ok": c.get("ok", True),
                   "attempt": c.get("attempt", 1)}


def main(data: Path, out: Path | None) -> None:
    all_rows = sorted(rows(data), key=lambda r: r.get("at") or "")
    if out:
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            w.writeheader()
            w.writerows(all_rows)
        print(f"{len(all_rows)} calls -> {out}")
    by = defaultdict(lambda: {"calls": 0, "failed": 0, "seconds": 0.0, "in": 0, "out": 0, "usd": 0.0})
    for r in all_rows:
        kind = r["stage"].split("-")[0] if not r["stage"].startswith("listen") else "listen"
        b = by[(kind, r["model"])]
        b["calls"] += 1
        b["failed"] += 0 if r["ok"] else 1
        b["seconds"] += r.get("seconds", 0)
        b["in"] += r.get("input_tokens", 0)
        b["out"] += r.get("output_tokens", 0)
        b["usd"] += r["usd"]
    print(f"{'stage':<8} {'model':<30} {'calls':>5} {'failed':>6} {'seconds':>8} {'tokens in':>10} {'tokens out':>10} {'usd':>8}")
    for (kind, model), b in sorted(by.items()):
        print(f"{kind:<8} {model:<30} {b['calls']:>5} {b['failed']:>6} {b['seconds']:>8.1f} {b['in']:>10} {b['out']:>10} {b['usd']:>8.4f}")
    print(f"total: {len(all_rows)} calls, ${sum(r['usd'] for r in all_rows):.4f}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
