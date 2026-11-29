"""Shared bench helpers: key loading, a spend ledger with a hard cap, conservative prices, worker subprocesses.

The key is read from the environment, or from the file named by BENCH_ENV_FILE (KEY=VALUE lines). It is never
printed or written anywhere.
"""
from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "bench" / "results"
LEDGER = RESULTS / "spend.jsonl"
REVIEW = Path(os.environ.get("BENCH_REVIEW_DIR", str(ROOT.parent / "build" / "data" / "review")))
SCRATCH = Path(os.environ.get("BENCH_SCRATCH", "/tmp/bench-scratch"))

# Hard cap for the whole benchmark (USD, counted conservatively). The prepaid account funds the live app.
BUDGET_USD = float(os.environ.get("BENCH_BUDGET_USD", "6.0"))
SAFETY_USD = 0.40  # stop starting new runs this far below the cap

sys.path.insert(0, str(ROOT))

VIDEOS = {
    "wBFrmiDDIek": "garlic bread",
    "j1iq2hElcSc": "aglio e olio",
    "EhrK8zwg-88": "roast chicken",
    "Gynu6NydVJQ": "hummus",
    "SjCkW-oAFQ8": "shakshuka",
}

# Models not in app.gemini.PRICES are budgeted at an ASSUMED, deliberately high price so the cap can't be overrun,
# and reported as "price unknown": Gemini 4 / pro tier at the dearest known price (4-argon after 30 Nov), flash
# and flash-lite tier at twice the dearest known flash price, TTS at the dearest known TTS price.
ASSUMED_UNKNOWN_TOP = (4.00, 20.00)
ASSUMED_UNKNOWN_FLASH = (1.50, 7.50)
ASSUMED_UNKNOWN_TTS = (1.00, 20.00)


def load_key() -> None:
    if os.environ.get("GEMINI_API_KEY"):
        return
    f = os.environ.get("BENCH_ENV_FILE")
    if not f or not Path(f).exists():
        raise SystemExit("Set GEMINI_API_KEY or BENCH_ENV_FILE=<path to a .env with GEMINI_API_KEY>")
    for line in Path(f).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def price(model: str) -> tuple[float, float, bool]:
    """(USD per 1M in, per 1M out, known?)."""
    from app.gemini import PRICES
    if model in PRICES:
        return (*PRICES[model], True)
    if "tts" in model:
        return (*ASSUMED_UNKNOWN_TTS, False)
    return (*(ASSUMED_UNKNOWN_FLASH if "flash" in model else ASSUMED_UNKNOWN_TOP), False)


def call_usd(call: dict) -> float:
    pin, pout, _ = price(call["model"])
    return call["input_tokens"] / 1e6 * pin + call["output_tokens"] / 1e6 * pout


def record(calls: list[dict], tag: str) -> float:
    """Append calls to the ledger (process-safe). Returns their conservative cost."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    usd = 0.0
    with open(LEDGER, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        for c in calls:
            u = call_usd(c)
            usd += u
            f.write(json.dumps({"t": round(time.time(), 1), "tag": tag, **c, "usd": round(u, 5),
                                "price_known": price(c["model"])[2]}) + "\n")
        fcntl.flock(f, fcntl.LOCK_UN)
    return usd


def spent() -> float:
    if not LEDGER.exists():
        return 0.0
    tot = 0.0
    for line in LEDGER.read_text().splitlines():
        if line.strip():
            tot += json.loads(line)["usd"]
    return tot


def can_spend(estimate: float) -> bool:
    return spent() + estimate <= BUDGET_USD - SAFETY_USD


def reference(vid: str) -> dict:
    return json.loads((REVIEW / f"{vid}.json").read_text())


def run_worker(module: str, job: dict, env: dict | None = None, timeout: int = 900) -> dict:
    """Run `python -m bench.<module>` with the job as JSON on stdin, in its own process so env-based model
    settings (EXTRACT_MODELS, ADAPT_THINKING, ...) apply to exactly one run. Returns the JSON it prints."""
    e = dict(os.environ)
    for k in list(e):
        if k.endswith(("_MODELS", "_THINKING")):
            e.pop(k)
    e.update(env or {})
    t = time.time()
    p = subprocess.run([sys.executable, "-m", f"bench.{module}"], input=json.dumps(job), capture_output=True,
                       text=True, cwd=str(ROOT), env=e, timeout=timeout)
    if p.returncode != 0:
        return {"ok": False, "error": (p.stderr or p.stdout)[-1500:], "wall_s": round(time.time() - t, 1), **job}
    out = json.loads(p.stdout.strip().splitlines()[-1])
    out.setdefault("wall_s", round(time.time() - t, 1))
    return out


def save(name: str, data) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    p = RESULTS / name
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    return p


def load(name: str, default=None):
    p = RESULTS / name
    return json.loads(p.read_text()) if p.exists() else default
