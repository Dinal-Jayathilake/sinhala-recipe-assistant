"""Blind judging of the English extractions, in two steps to keep video tokens down:

1. text: per video, the production reference and every candidate extraction get random letters; a judge that is
   not an extraction candidate scores them from the JSON alone and lists the facts on which they disagree.
2. verify (optional, --verify): for videos with disputes, the judge watches the video (LOW resolution) and says
   which value is right, which turns disagreements into a small accuracy score per config.

    BENCH_ENV_FILE=../build/.env python3 -m bench.judge_extract [--verify vid ...]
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
from bench.render import english

load_key()
os.environ.setdefault("GEMINI_TIMEOUT_MS", "300000")

from google.genai import types  # noqa: E402

from app.gemini import Usage, generate, parse  # noqa: E402

JUDGE = "gemini-3.1-pro-preview"

SYSTEM = """You review structured recipe extractions. Each was made independently, by a different system, from the same English YouTube cooking video; a cook who cannot watch the video will cook from it. You cannot see the video. Do not assume any version is correct and do not reward length.

Score each version from 1 to 5 on:
- completeness: every ingredient with an amount, every step a cook needs, with times, heat levels, temperatures and visual cues.
- consistency: amounts in the steps match the ingredient list; every ingredient is used; servings and totals add up.
- plausibility: amounts, times and temperatures are believable for this dish.
- clarity: one clear action per step, in a sensible order, restating the amounts used.
Then overall from 1 to 10: how faithfully and easily a cook could reproduce the dish from it. In issues give up to 3 concrete problems.

Then list disputes: facts that matter for the dish (an ingredient, an amount, a temperature, a time, a key technique) on which versions disagree, with each version's value. Skip differences of wording, of step splitting, or of 'to taste' estimates. At most 8 disputes, most important first."""


class XScore(BaseModel):
    label: str
    completeness: int = Field(ge=1, le=5)
    consistency: int = Field(ge=1, le=5)
    plausibility: int = Field(ge=1, le=5)
    clarity: int = Field(ge=1, le=5)
    overall: int = Field(ge=1, le=10)
    issues: list[str] = Field(default_factory=list)


class Value(BaseModel):
    label: str
    value: str


class Dispute(BaseModel):
    item: str
    values: list[Value]


class XVerdict(BaseModel):
    scores: list[XScore]
    disputes: list[Dispute]


class Ruling(BaseModel):
    item: str
    video_says: str
    correct_labels: list[str]
    unclear: bool = False


class Rulings(BaseModel):
    rulings: list[Ruling]


def versions(vid: str) -> dict[str, dict]:
    out = {"production-3.8-flash": reference(vid)["english"]}
    for d in sorted((RESULTS / "extract").iterdir()):
        p = d / f"{vid}.json"
        if p.exists():
            out[d.name] = json.loads(p.read_text())
    return out


def text_judge(vid: str) -> dict:
    vs = versions(vid)
    order = list(vs)
    random.Random(f"x/{vid}").shuffle(order)
    labels = dict(zip(string.ascii_uppercase, order))
    parts = []
    for lab, tag in labels.items():
        parts += [f"===== VERSION {lab} =====", english(vs[tag], with_conversions=False), ""]
    u = Usage()
    try:
        resp, _ = generate("judge-extract", "\n".join(parts), schema=XVerdict, system=SYSTEM, models=[JUDGE], usage=u)
        v = parse(resp, XVerdict).model_dump()
        ok = True
    except Exception as e:
        v, ok = {"error": str(e)[:300]}, False
    finally:
        usd = record(u.calls, "judge-extract")
    for s in v.get("scores", []):
        s["tag"] = labels.get(s["label"])
    return {"vid": vid, "ok": ok, "labels": labels, **v, "usd": round(usd, 4), "calls": u.calls}


VERIFY = """Watch this cooking video. Several written versions of its recipe disagree on the facts below. For each item, say what the video actually says or shows (quote it when spoken or on screen), and list the labels whose value matches the video. Set unclear=true if the video doesn't settle it.

DISPUTES:
{disputes}"""


def verify(row: dict) -> dict:
    lines = []
    for d in row["disputes"]:
        lines.append(f"- {d['item']}: " + "; ".join(f"{v['label']}={v['value']}" for v in d["values"]))
    contents = types.Content(role="user", parts=[
        types.Part(file_data=types.FileData(file_uri=f"https://www.youtube.com/watch?v={row['vid']}", mime_type="video/*")),
        types.Part(text=VERIFY.format(disputes="\n".join(lines))),
    ])
    u = Usage()
    try:
        resp, _ = generate("judge-verify", contents, schema=Rulings, models=[JUDGE], usage=u,
                           config_extra={"media_resolution": types.MediaResolution.MEDIA_RESOLUTION_LOW})
        r = parse(resp, Rulings).model_dump()["rulings"]
    except Exception as e:
        r = [{"error": str(e)[:300]}]
    finally:
        usd = record(u.calls, "judge-verify")
    return {"vid": row["vid"], "labels": row["labels"], "rulings": r, "usd": round(usd, 4), "calls": u.calls}


def main(argv: list[str]):
    if argv and argv[0] == "--verify":
        rows = {r["vid"]: r for r in load("judge_extract.json", []) if r["ok"]}
        vids = argv[1:] or [v for v, r in rows.items() if r.get("disputes")]
        est = 0.12 * len(vids)
        print(f"verify {vids}, estimate ${est:.2f}, spent ${spent():.3f}")
        if not can_spend(est):
            raise SystemExit("over budget")
        with ThreadPoolExecutor(5) as ex:
            out = list(ex.map(lambda v: verify(rows[v]), vids))
        prev = [r for r in load("judge_extract_verify.json", []) if r["vid"] not in vids]
        save("judge_extract_verify.json", prev + out)
    else:
        vids = argv or list(VIDEOS)
        est = 0.12 * len(vids)
        print(f"text judge {vids}, estimate ${est:.2f}, spent ${spent():.3f}")
        if not can_spend(est):
            raise SystemExit("over budget")
        with ThreadPoolExecutor(5) as ex:
            out = list(ex.map(text_judge, vids))
        for r in out:
            print(r["vid"], r["ok"], r["usd"], [(s["tag"], s["overall"]) for s in r.get("scores", [])],
                  len(r.get("disputes", [])))
        prev = [r for r in load("judge_extract.json", []) if r["vid"] not in vids]
        save("judge_extract.json", prev + out)
    print(f"spent ${spent():.3f}")


if __name__ == "__main__":
    main(sys.argv[1:])
