"""Blind LLM judging of the Sinhala adaptations: per video, every version (each adapt config plus the production
reference) gets a random letter; each judge scores all of them against the same English source. At aggregation a
judge's score of its own model's output is dropped.

    BENCH_ENV_FILE=../build/.env python3 -m bench.judge_adapt [judge-model ...]

LLM judging of Sinhala is only a proxy; bench/side_by_side.md is for a native speaker to confirm.
"""
from __future__ import annotations

import json
import os
import random
import string
import sys
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field

from bench.common import RESULTS, VIDEOS, can_spend, load, load_key, record, reference, save, spent
from bench.render import english, sinhala

load_key()
os.environ.setdefault("GEMINI_TIMEOUT_MS", "300000")

from app.gemini import Usage, generate, parse  # noqa: E402

JUDGES = ["gemini-3.1-pro-preview", "gemini-4-hydrogen"]
CRITERIA = ["naturalness", "fidelity", "loanwords", "script", "local_fit", "amounts"]

SYSTEM = """You are a native Sinhala speaker from Sri Lanka and an experienced home cook. You review Sinhala recipes written for a Sri Lankan cook who reads and speaks only Sinhala and will mostly LISTEN to them on a phone while cooking.

You get the English source recipe (with the metric amounts the writers were told to use), then several Sinhala versions labelled with letters. They were written independently by different writers. Judge each on its own merits. Do not reward length, and do not assume any version is correct.

Score each version from 1 to 5 (5 excellent, 4 good, 3 usable with noticeable problems, 2 poor, 1 unusable) on:
- naturalness: everyday spoken Sinhala as used in a Sri Lankan home kitchen; not formal or literary, not word-for-word translationese; correct grammar and spelling.
- fidelity: same meaning as the English; nothing important missing, wrong or invented; every step keeps its actions, amounts, times, heat levels and cautions.
- loanwords: English cooking words that Sri Lankans actually use are transliterated correctly and recognisably into Sinhala script (e.g. බටර්, ඕවන්, පාර්මසාන් චීස්); native Sinhala words are used where they are the everyday choice.
- script: only Sinhala script plus digits and g, kg, ml, °C; no stray Latin, Tamil or other letters; no broken or doubled vowel signs.
- local_fit: sensible substitutes a Sri Lankan cook can buy for hard-to-find items, practical notes (e.g. how to manage without an oven), no needless substitutes.
- amounts: amounts and temperatures match the given metric values and agree between the ingredient list, the steps and the spoken intro.
Then overall from 1 to 10: how well a Sri Lankan cook could cook this dish from this version alone.
In issues give up to 3 of the most serious concrete problems, in English, quoting the Sinhala words involved. Leave it empty if there are none.
Return one entry per label, every label exactly once."""


class Score(BaseModel):
    label: str
    naturalness: int = Field(ge=1, le=5)
    fidelity: int = Field(ge=1, le=5)
    loanwords: int = Field(ge=1, le=5)
    script: int = Field(ge=1, le=5)
    local_fit: int = Field(ge=1, le=5)
    amounts: int = Field(ge=1, le=5)
    overall: int = Field(ge=1, le=10)
    issues: list[str] = Field(default_factory=list)


class Verdict(BaseModel):
    scores: list[Score]


def versions(vid: str, tags: list[str] | None) -> dict[str, dict]:
    out = {"production-3.8-flash": reference(vid)["sinhala"]}
    for d in sorted((RESULTS / "adapt").iterdir()):
        p = d / f"{vid}.json"
        if p.exists() and (tags is None or d.name in tags):
            out[d.name] = json.loads(p.read_text())
    return out


def judge_one(vid: str, judge: str, tags: list[str] | None) -> dict:
    vs = versions(vid, tags)
    rng = random.Random(f"{vid}/{judge}")
    order = list(vs)
    rng.shuffle(order)
    labels = dict(zip(string.ascii_uppercase, order))
    text = ["ENGLISH SOURCE RECIPE:", english(reference(vid)["english"]), ""]
    for lab, tag in labels.items():
        text += [f"===== VERSION {lab} =====", sinhala(vs[tag]), ""]
    u = Usage()
    try:
        resp, _ = generate("judge-adapt", "\n".join(text), schema=Verdict, system=SYSTEM, models=[judge], usage=u)
        v = parse(resp, Verdict)
        scores = [s.model_dump() for s in v.scores]
        ok = True
    except Exception as e:
        scores, ok = [{"error": str(e)[:300]}], False
    finally:
        usd = record(u.calls, f"judge-adapt/{judge}")
    for s in scores:
        s["tag"] = labels.get(s.get("label"))
    return {"vid": vid, "judge": judge, "ok": ok, "labels": labels, "scores": scores, "usd": round(usd, 4),
            "calls": u.calls}


def main(judges: list[str], vids: list[str] | None = None, tags: list[str] | None = None):
    rows = load("judge_adapt.json", [])
    done = {(r["vid"], r["judge"]) for r in rows if r["ok"]}
    jobs = [(v, j) for j in judges for v in (vids or list(VIDEOS)) if (v, j) not in done]
    est = 0.25 * len(jobs)
    print(f"{len(jobs)} judge calls, estimate ${est:.2f}, spent ${spent():.3f}")
    if not can_spend(est):
        raise SystemExit("over budget")
    with ThreadPoolExecutor(6) as ex:
        new = list(ex.map(lambda j: judge_one(j[0], j[1], tags), jobs))
    for r in new:
        print(r["vid"], r["judge"], r["ok"], r["usd"], [(s.get("tag"), s.get("overall")) for s in r["scores"]])
    save("judge_adapt.json", rows + new)
    print(f"spent ${spent():.3f}")


if __name__ == "__main__":
    main(sys.argv[1:] or JUDGES)
