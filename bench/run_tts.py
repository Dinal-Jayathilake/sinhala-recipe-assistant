"""TTS benchmark.

    BENCH_ENV_FILE=../build/.env python3 -m bench.run_tts clips [model ...]   # 6 clips per model, MP3s kept
    BENCH_ENV_FILE=../build/.env python3 -m bench.run_tts workers 3 4 6       # whole 14-clip recipes, N workers

MP3s go to $BENCH_SCRATCH/tts/<model>/ (copy them to the shared folder for the ear test).
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from bench.common import SCRATCH, can_spend, load, reference, run_worker, save, spent

# (name, video, step n or "intro"): long intro, loanword, fractions, temperature + long, short, seconds
CLIPS = [("garlic-intro", "wBFrmiDDIek", "intro"), ("garlic-8-parmesan", "wBFrmiDDIek", 8),
         ("aglio-2-fractions", "j1iq2hElcSc", 2), ("chicken-12-temp", "EhrK8zwg-88", 12),
         ("hummus-9-short", "Gynu6NydVJQ", 9), ("aglio-7-seconds", "j1iq2hElcSc", 7)]
MODELS = ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts",
          "gemini-2.5-pro-preview-tts"]
# Daily request quotas (100/day on Tier 1 for 3.8-flash-tts) are shared with the live app, and the budget is
# tight, so: no new calls to gemini-3.8-flash-tts (its production clips of the same texts are reused from
# data/review), three clips on the other 3.8 model and on 2.5-flash, two on the live fallback and on 2.5-pro.
THREE = ["garlic-intro", "garlic-8-parmesan", "chicken-12-temp"]
TWO = ["garlic-8-parmesan", "chicken-12-temp"]
CLIPS_PER_MODEL = {"gemini-3.8-flash-lite-tts": THREE, "gemini-2.5-flash-preview-tts": THREE,
                   "gemini-3.1-flash-tts-preview": TWO, "gemini-2.5-pro-preview-tts": TWO}
LONG_RECIPES = ["Gynu6NydVJQ", "EhrK8zwg-88"]  # 13 steps + intro = 14 clips each


def clip_texts():
    out = []
    for name, vid, n in CLIPS:
        si = reference(vid)["sinhala"]
        text = si["intro_speech_si"] if n == "intro" else next(s["speech_si"] for s in si["steps"] if s["n"] == n)
        out.append({"name": name, "text": text})
    return out


def clips(models: list[str]):
    rows = load("tts_clips.json", [])
    have = {r["tag"] for r in rows if r.get("ok")}
    models = [m for m in models if m not in have]
    est = 0.08 * len(models)
    print(f"{models}: estimate ${est:.2f}, spent ${spent():.3f}")
    if not can_spend(est):
        raise SystemExit("over budget")
    texts = clip_texts()

    def go(m):
        mine = [t for t in texts if t["name"] in CLIPS_PER_MODEL.get(m, [t["name"] for t in texts])]
        r = run_worker("tts_worker", {"tag": m, "mode": "clips", "clips": mine, "out_dir": str(SCRATCH / "tts" / m)},
                       {"TTS_MODELS": m})
        for c in r.get("clips", []):
            print(f"  {m:30} {c['name']:20} ok={c['ok']} {c['seconds']}s audio={c.get('audio_s')}s "
                  f"{c.get('error', '')[:120]}", flush=True)
        print(f"  {m} 429s={r.get('n429')} ${r.get('usd')} {r.get('error', '')[:200]}")
        return r

    with ThreadPoolExecutor(len(models) or 1) as ex:
        new = list(ex.map(go, models))
    save("tts_clips.json", rows + new)
    print(f"spent ${spent():.3f}")


def workers(ns: list[int], model: str = "gemini-3.8-flash-tts"):
    rows = load("tts_workers.json", [])
    est = 0.08 * len(ns) * len(LONG_RECIPES)
    print(f"workers {ns}: estimate ${est:.2f}, spent ${spent():.3f}")
    if not can_spend(est):
        raise SystemExit("over budget")
    for n in ns:  # one at a time, so runs don't share the rate limit
        for vid in LONG_RECIPES:
            r = run_worker("tts_worker", {"tag": f"workers-{n}", "mode": "recipe", "vid": vid, "workers": n,
                                          "out_dir": str(SCRATCH / "tts-workers" / f"{n}" / vid)}, {"TTS_MODELS": model})
            r["model"] = model
            print(f"  workers={n} {vid} ok={r.get('ok')} wall={r.get('wall_s')}s 429s={r.get('n429')} "
                  f"clips={r.get('n_clips')} audio={r.get('audio_s')}s ${r.get('usd')} {r.get('error', '')[:200]}",
                  flush=True)
            rows.append(r)
            save("tts_workers.json", rows)
    print(f"spent ${spent():.3f}")


if __name__ == "__main__":
    if sys.argv[1] == "clips":
        clips(sys.argv[2:] or MODELS)
    else:
        workers([int(x) for x in sys.argv[2:]] or [3, 4, 6])
