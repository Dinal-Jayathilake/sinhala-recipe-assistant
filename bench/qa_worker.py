"""Follow-up questions through the real app.qa.answer (not modified). QA_MODELS / QA_THINKING are set by the runner.
Job JSON on stdin (questions), summary JSON on stdout. scale_recipe calls are logged by wrapping make_scaler.
"""
from __future__ import annotations

import json
import sys
import time

from bench.common import load_key, record, reference

load_key()

from app import qa  # noqa: E402
from app.gemini import Usage  # noqa: E402

TOOL_CALLS: list[int] = []
_orig = qa.make_scaler


def _logged_scaler(recipe):
    f = _orig(recipe)

    def scale_recipe(servings: int) -> dict:
        TOOL_CALLS.append(servings)
        return f(servings)

    scale_recipe.__doc__ = f.__doc__
    return scale_recipe


qa.make_scaler = _logged_scaler


def main():
    job = json.loads(sys.stdin.read())
    out = []
    for q in job["questions"]:
        recipe = reference(q["vid"])
        usage = Usage()
        TOOL_CALLS.clear()
        t = time.time()
        try:
            a = qa.answer(recipe, text=q["text"], usage=usage)
            row = {"ok": True, "answer": a}
        except Exception as e:
            row = {"ok": False, "error": str(e)[:300]}
        row["seconds"] = round(time.time() - t, 1)
        # Automatic function calling makes a second model call whose tokens the final response doesn't report;
        # book the same input again so the ledger doesn't undercount.
        calls = list(usage.calls)
        if TOOL_CALLS and calls:
            calls.append({**calls[-1], "stage": "qa-tool-turn-estimate", "output_tokens": 50})
        row.update(id=q["id"], tool_calls=list(TOOL_CALLS), calls=usage.calls,
                   usd=round(record(calls, f"qa/{job['tag']}"), 5))
        out.append(row)
    print(json.dumps({"tag": job["tag"], "ok": True, "rows": out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
