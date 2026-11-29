"""One adaptation run through the real pipeline.adapt loop, from the SAME reference English extraction for every
model, so differences come only from the adapt model. Job JSON on stdin, summary JSON on stdout.

Model and thinking come from ADAPT_MODELS / ADAPT_THINKING / ADAPT_FIX_THINKING (set by the runner).
"""
from __future__ import annotations

import json
import sys
import time

from bench.common import RESULTS, load_key, record, reference

load_key()

from app import checks, pipeline  # noqa: E402
from app.gemini import Usage  # noqa: E402
from app.schemas import Extraction  # noqa: E402


def kind(problem: str) -> str:
    if "non-Sinhala" in problem:
        return "script"
    if "speech_si must say" in problem:
        return "speech_numbers"
    if "quantity_metric" in problem or "amount_si" in problem or "should state" in problem:
        return "amounts"
    return "structure"


def main():
    job = json.loads(sys.stdin.read())
    vid, tag = job["vid"], job["tag"]
    ex = Extraction.model_validate(reference(vid)["english"])
    rounds_seen: list[list[str]] = []
    orig = checks.run_all

    def run_all_logged(e, r, table):
        p = orig(e, r, table)
        rounds_seen.append(p)
        return p

    checks.run_all = run_all_logged
    usage = Usage()
    t = time.time()
    out = {"vid": vid, "tag": tag}
    try:
        si, model, remaining, rounds = pipeline.adapt(ex, usage)
        out.update(ok=True, model=model, fix_rounds=rounds, passed=not remaining, remaining=remaining)
        d = RESULTS / "adapt" / tag
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{vid}.json").write_text(json.dumps(si.model_dump(mode="json"), ensure_ascii=False, indent=1))
    except Exception as e:
        out.update(ok=False, error=f"{type(e).__name__}: {str(e)[:400]}")
    finally:
        out["usd"] = round(record(usage.calls, f"adapt/{tag}"), 5)
    first = rounds_seen[0] if rounds_seen else None
    out.update(wall_s=round(time.time() - t, 1), calls=usage.calls, app_usd=usage.total_usd(),
               first_pass=first == [], first_problems=first,
               first_kinds={k: sum(1 for p in first if kind(p) == k) for k in
                            ("structure", "script", "speech_numbers", "amounts")} if first else {},
               problems_per_round=[len(p) for p in rounds_seen])
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
