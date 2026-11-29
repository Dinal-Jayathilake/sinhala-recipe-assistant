"""One extraction run through the real pipeline.extract (job JSON on stdin, summary JSON on stdout).

Model and thinking come from EXTRACT_MODELS / EXTRACT_THINKING (set by the runner), so this exercises the same
per-stage resolution as production. BENCH_MEDIA=default drops the LOW media resolution the app uses.
"""
from __future__ import annotations

import json
import os
import sys
import time

from bench.common import RESULTS, load_key, record

load_key()

from app import checks, pipeline  # noqa: E402
from app.gemini import Usage  # noqa: E402


def main():
    job = json.loads(sys.stdin.read())
    vid, tag = job["vid"], job["tag"]
    seen: list[list[str]] = []
    orig_check = checks.check_extraction

    def check_and_log(e):
        p = orig_check(e)
        seen.append(p)
        return p

    checks.check_extraction = check_and_log
    if os.environ.get("BENCH_MEDIA") == "default":
        orig_gen = pipeline.generate

        def gen(*a, **kw):
            kw["config_extra"] = {k: v for k, v in (kw.get("config_extra") or {}).items() if k != "media_resolution"}
            return orig_gen(*a, **kw)

        pipeline.generate = gen

    usage = Usage()
    t = time.time()
    out = {"vid": vid, "tag": tag}
    try:
        ex, model = pipeline.extract(f"https://www.youtube.com/watch?v={vid}", usage)
        out.update(ok=True, model=model, final_problems=orig_check(ex), n_ingredients=len(ex.ingredients),
                   n_steps=len(ex.steps), is_recipe=ex.is_recipe)
        d = RESULTS / "extract" / tag
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{vid}.json").write_text(json.dumps(ex.model_dump(mode="json"), ensure_ascii=False, indent=1))
    except Exception as e:  # schema/parse failures count as failures of this model
        out.update(ok=False, error=f"{type(e).__name__}: {str(e)[:400]}")
    finally:
        out["usd"] = round(record(usage.calls, f"extract/{tag}"), 5)
    out.update(wall_s=round(time.time() - t, 1), calls=usage.calls, app_usd=usage.total_usd(),
               first_pass=bool(seen) and not seen[0], first_problems=seen[0] if seen else None)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
