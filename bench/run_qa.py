"""Q&A benchmark: real Sinhala follow-up questions through app.qa.answer, per QA model config, then a blind judge.

    BENCH_ENV_FILE=../build/.env python3 -m bench.run_qa run [config ...]
    BENCH_ENV_FILE=../build/.env python3 -m bench.run_qa judge
"""
from __future__ import annotations

import json
import os
import random
import string
import sys
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field

from bench.common import can_spend, load, load_key, record, reference, run_worker, save, spent
from bench.render import sinhala

QUESTIONS = [
    {"id": "hummus-substitute", "vid": "Gynu6NydVJQ", "needs_tool": False,
     "text": "තහිනි මෙහෙ හොයාගන්න අමාරුයි. ඒ වෙනුවට මොනවද දාන්න පුළුවන්?",
     "en": "Tahini is hard to find here. What can I use instead?"},
    {"id": "hummus-10-people", "vid": "Gynu6NydVJQ", "needs_tool": True, "expect": ["630"],
     "text": "මට මේක 10 දෙනෙක්ට හදන්න ඕනේ. කඩල කොච්චර ගන්න ඕනද?",
     "en": "I need to make this for 10 people. How many chickpeas do I need? (tool: 630 g)"},
    {"id": "hummus-pressure-cooker", "vid": "Gynu6NydVJQ", "needs_tool": False,
     "text": "ප්‍රෙෂර් කුකර් එකේ කඩල තම්බනවා නම් කොච්චර වෙලා යනවද?",
     "en": "If I boil the chickpeas in a pressure cooker, how long does it take?"},
    {"id": "garlic-bread-no-oven", "vid": "wBFrmiDDIek", "needs_tool": False,
     "text": "මගේ ගෙදර ඕවන් එකක් නෑ. මේක පෑන් එකක හදන්න පුළුවන්ද? කොච්චර වෙලා තියන්න ඕනද?",
     "en": "I have no oven. Can I make this in a pan? For how long?"},
    {"id": "garlic-bread-2-people", "vid": "wBFrmiDDIek", "needs_tool": True, "expect": ["35"],
     "text": "දෙන්නෙක්ට විතරක් හදනවා නම් බටර් කොච්චර දාන්න ඕනද?",
     "en": "If I make it for just two people, how much butter? (tool: 35 g)"},
    {"id": "chicken-doneness", "vid": "EhrK8zwg-88", "needs_tool": False,
     "text": "කුකුළා හරියටම පිසිලාද කියලා දැනගන්නේ කොහොමද?",
     "en": "How do I know the chicken is fully cooked?"},
]

CONFIGS = {
    "3.8-flash": {"QA_MODELS": "gemini-3.8-flash"},
    "3.8-flash-low": {"QA_MODELS": "gemini-3.8-flash", "QA_THINKING": "low"},
    "3.5-flash": {"QA_MODELS": "gemini-3.5-flash"},
    "3.5-flash-lite": {"QA_MODELS": "gemini-3.5-flash-lite"},
    "4-hydrogen-low": {"QA_MODELS": "gemini-4-hydrogen", "QA_THINKING": "low"},
}
JUDGE = "gemini-3.1-pro-preview"


def run(tags: list[str]):
    rows = load("qa_runs.json", [])
    have = {r["tag"] for r in rows}
    tags = [t for t in tags if t not in have]
    est = 0.02 * len(QUESTIONS) * len(tags)
    print(f"{tags}: estimate ${est:.2f}, spent ${spent():.3f}")
    if not can_spend(est):
        raise SystemExit("over budget")

    def go(tag):
        r = run_worker("qa_worker", {"tag": tag, "questions": QUESTIONS}, {**CONFIGS[tag], "GEMINI_TIMEOUT_MS": "120000"})
        for q in r.get("rows", []):
            meta = next(x for x in QUESTIONS if x["id"] == q["id"])
            ans = (q.get("answer") or {}).get("answer_si", "")
            q["tool_ok"] = bool(q["tool_calls"]) == meta["needs_tool"]
            q["numbers_ok"] = all(n in ans for n in meta.get("expect", []))
            print(f"  {tag:16} {q['id']:24} {q['seconds']:5}s tool={q['tool_calls']} tool_ok={q['tool_ok']} "
                  f"numbers_ok={q['numbers_ok']} {ans[:80]}", flush=True)
        return r

    with ThreadPoolExecutor(5) as ex:
        new = list(ex.map(go, tags))
    save("qa_runs.json", rows + new)
    print(f"spent ${spent():.3f}")


QA_SYSTEM = """You are a native Sinhala speaker from Sri Lanka and an experienced home cook. A Sri Lankan cook who speaks only Sinhala is cooking the recipe below and asked a follow-up question. Several answers, written independently, are labelled with letters. Score each from 1 to 5 on:
- correct: factually right and safe for this recipe; numbers right (for a different number of people the amounts must be scaled from the recipe correctly).
- helpful: answers the actual question first, practical and specific (amounts, times, heat), short enough to listen to.
- sinhala: natural everyday spoken Sinhala, correct transliteration of loanwords, Sinhala script only.
Then overall 1 to 10, and up to 2 issues in English. Every label exactly once."""


class QScore(BaseModel):
    label: str
    correct: int = Field(ge=1, le=5)
    helpful: int = Field(ge=1, le=5)
    sinhala: int = Field(ge=1, le=5)
    overall: int = Field(ge=1, le=10)
    issues: list[str] = Field(default_factory=list)


class QVerdict(BaseModel):
    scores: list[QScore]


def judge():
    load_key()
    os.environ.setdefault("GEMINI_TIMEOUT_MS", "300000")
    from app.gemini import Usage, generate, parse

    rows = load("qa_runs.json", [])
    by_q: dict[str, dict[str, dict]] = {}
    for r in rows:
        for q in r.get("rows", []):
            if q.get("ok"):
                by_q.setdefault(q["id"], {})[r["tag"]] = q["answer"]
    est = 0.05 * len(by_q)
    if not can_spend(est):
        raise SystemExit("over budget")

    def one(qid):
        meta = next(x for x in QUESTIONS if x["id"] == qid)
        answers = by_q[qid]
        order = list(answers)
        random.Random(qid).shuffle(order)
        labels = dict(zip(string.ascii_uppercase, order))
        text = ["RECIPE (Sinhala, as the cook has it):", sinhala(reference(meta["vid"])["sinhala"]), "",
                f"QUESTION: {meta['text']}  (English gist: {meta['en']})", ""]
        for lab, tag in labels.items():
            text += [f"===== ANSWER {lab} =====", answers[tag].get("answer_si", ""), ""]
        u = Usage()
        try:
            resp, _ = generate("judge-qa", "\n".join(text), schema=QVerdict, system=QA_SYSTEM, models=[JUDGE], usage=u)
            scores = [s.model_dump() for s in parse(resp, QVerdict).scores]
        except Exception as e:
            scores = [{"error": str(e)[:300]}]
        finally:
            record(u.calls, "judge-qa")
        for s in scores:
            s["tag"] = labels.get(s.get("label"))
        return {"id": qid, "labels": labels, "scores": scores, "calls": u.calls}

    with ThreadPoolExecutor(6) as ex:
        out = list(ex.map(one, list(by_q)))
    for o in out:
        print(o["id"], [(s.get("tag"), s.get("overall")) for s in o["scores"]])
    save("judge_qa.json", out)
    print(f"spent ${spent():.3f}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["judge"]:
        judge()
    else:
        run(sys.argv[2:] or list(CONFIGS))
