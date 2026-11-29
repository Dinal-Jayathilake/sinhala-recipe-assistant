"""Tables for bench/REPORT.md from bench/results/*.json, and the blind Sinhala side-by-side for a native speaker.

    python3 -m bench.summarize            -> bench/results/tables.md, bench/side_by_side.md
"""
from __future__ import annotations

import json
import random
import statistics as st
import string
from collections import defaultdict

from bench.common import LEDGER, RESULTS, ROOT, VIDEOS, call_usd, load, price, reference
from bench.extract_quality import main as extract_quality

ADAPT_MODEL_OF = {"3.8-flash": "gemini-3.8-flash", "3.8-flash-low": "gemini-3.8-flash", "3.5-flash": "gemini-3.5-flash",
                  "3.5-flash-lite": "gemini-3.5-flash-lite", "4-argon": "gemini-4-argon",
                  "4-hydrogen": "gemini-4-hydrogen", "production-3.8-flash": "gemini-3.8-flash"}


def p50(xs):
    return round(st.median(xs), 1) if xs else None


def mx(xs):
    return round(max(xs), 1) if xs else None


def mean(xs, nd=2):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), nd) if xs else None


def usd(calls):
    return sum(call_usd(c) for c in calls)


def known(calls):
    return all(price(c["model"])[2] for c in calls)


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join("" if v is None else str(v) for v in r) + " |" for r in rows]
    return "\n".join(out)


def baseline_rows():
    rows = []
    for vid in VIDEOS:
        r = reference(vid)
        calls = r["usage"]
        ex = sum(c["seconds"] for c in calls if c["stage"].startswith("extract"))
        ad = sum(c["seconds"] for c in calls if c["stage"] == "adapt")
        fx = sum(c["seconds"] for c in calls if c["stage"].startswith("adapt-fix"))
        tts_calls = [c for c in calls if c["stage"].startswith("tts")]
        tts_wall = r["seconds"] - ex - ad - fx
        rows.append({"vid": vid, "seconds": r["seconds"], "cost": r["cost_usd"], "extract": ex, "adapt": ad, "fix": fx,
                     "fix_rounds": r["checks"]["fix_rounds"], "tts_wall": round(tts_wall, 1),
                     "tts_requests": len(tts_calls), "tts_usd": round(usd(tts_calls), 4),
                     "text_usd": round(usd([c for c in calls if not c["stage"].startswith("tts")]), 4)})
    return rows


def extract_table():
    runs = [r for r in load("extract_runs.json", []) if r.get("ok")]
    qual = {(q["tag"], q["vid"]): q for q in load("extract_quality.json", [])}
    judge = defaultdict(list)
    for j in load("judge_extract.json", []):
        for s in j.get("scores", []):
            judge[s["tag"]].append(s["overall"])
    by = defaultdict(list)
    for r in runs:
        by[r["tag"]].append(r)
    rows = []
    b = baseline_rows()
    prod_usd = mean([usd([c for c in reference(v)["usage"] if c["stage"].startswith("extract")]) for v in VIDEOS], 3)
    rows.append(["production 3.8-flash (reference)", 5, p50([x["extract"] for x in b]), mx([x["extract"] for x in b]),
                 prod_usd, "5/5", "-", "-", "-", mean(judge["production-3.8-flash"], 1)])
    for tag, rs in sorted(by.items(), key=lambda kv: p50([r["wall_s"] for r in kv[1]])):
        lat = [c["seconds"] for r in rs for c in r["calls"] if c["stage"] == "extract"]
        cost = mean([usd(r["calls"]) for r in rs], 3)
        q = [qual[(tag, r["vid"])] for r in rs if (tag, r["vid"]) in qual]
        rows.append([tag, len(rs), p50(lat), mx(lat), f"{cost}" + ("" if known(rs[0]["calls"]) else " (price unknown, assumed)"),
                     f"{sum(r['first_pass'] for r in rs)}/{len(rs)}", mean([x["recall"] for x in q]),
                     mean([x["precision"] for x in q]), mean([x["qty_agreement"] for x in q]), mean(judge[tag], 1)])
    return table(["config", "videos", "p50 s", "max s", "USD/recipe", "check pass 1st", "ingr. recall", "ingr. precision",
                  "stated-qty agreement", "judge /10 (3.1-pro, text)"], rows)


def adapt_table():
    runs = [r for r in load("adapt_runs.json", []) if r.get("ok")]
    judges = load("judge_adapt.json", [])
    sc = defaultdict(lambda: defaultdict(list))
    crit = defaultdict(lambda: defaultdict(list))
    for j in judges:
        for s in j.get("scores", []):
            tag = s.get("tag")
            if not tag or ADAPT_MODEL_OF.get(tag) == j["judge"]:
                continue  # a judge never scores its own model
            sc[tag][j["judge"]].append(s["overall"])
            for c in ("naturalness", "fidelity", "loanwords", "local_fit", "amounts"):
                crit[tag][c].append(s[c])
    by = defaultdict(list)
    for r in runs:
        by[r["tag"]].append(r)
    b = baseline_rows()
    rows = [["production 3.8-flash (reference)", 5, p50([x["adapt"] for x in b]), p50([x["adapt"] + x["fix"] for x in b]),
             mx([x["adapt"] + x["fix"] for x in b]), "2/5", mean([x["fix_rounds"] for x in b]), "5/5",
             mean([usd([c for c in reference(v)["usage"] if c["stage"].startswith("adapt")]) for v in VIDEOS], 3),
             mean(sc["production-3.8-flash"]["gemini-3.1-pro-preview"], 1), mean(sc["production-3.8-flash"]["gemini-4-hydrogen"], 1),
             mean(crit["production-3.8-flash"]["naturalness"], 1), mean(crit["production-3.8-flash"]["fidelity"], 1)]]
    for tag, rs in sorted(by.items()):
        first = [next(c["seconds"] for c in r["calls"] if c["stage"] == "adapt") for r in rs]
        tot = [sum(c["seconds"] for c in r["calls"]) for r in rs]
        cost = mean([usd(r["calls"]) for r in rs], 3)
        rows.append([tag, len(rs), p50(first), p50(tot), mx(tot), f"{sum(r['first_pass'] for r in rs)}/{len(rs)}",
                     mean([r["fix_rounds"] for r in rs]), f"{sum(r['passed'] for r in rs)}/{len(rs)}", cost,
                     mean(sc[tag]["gemini-3.1-pro-preview"], 1), mean(sc[tag]["gemini-4-hydrogen"], 1),
                     mean(crit[tag]["naturalness"], 1), mean(crit[tag]["fidelity"], 1)])
    return table(["config", "videos", "1st call p50 s", "adapt total p50 s", "max s", "checks pass 1st", "fix rounds (mean)",
                  "passes in the end", "USD/recipe", "judge 3.1-pro /10", "judge 4-hydrogen /10", "naturalness /5",
                  "fidelity /5"], rows)


def mix3_table():
    """Same three videos for every config, so the big models are compared like for like."""
    mix = ["Gynu6NydVJQ", "wBFrmiDDIek", "SjCkW-oAFQ8"]
    runs = [r for r in load("adapt_runs.json", []) if r.get("ok") and r["vid"] in mix]
    judges = [j for j in load("judge_adapt.json", []) if j["vid"] in mix]
    by = defaultdict(list)
    for r in runs:
        by[r["tag"]].append(r)
    rows = []
    for tag, rs in sorted(by.items()):
        if len(rs) < 3 or tag == "3.5-flash-lite":
            continue
        tot = [sum(c["seconds"] for c in r["calls"]) for r in rs]
        p = [s["overall"] for j in judges for s in j["scores"] if s.get("tag") == tag and j["judge"] == "gemini-3.1-pro-preview"]
        h = [s["overall"] for j in judges for s in j["scores"] if s.get("tag") == tag and j["judge"] == "gemini-4-hydrogen"
             and ADAPT_MODEL_OF.get(tag) != "gemini-4-hydrogen"]
        rows.append([tag, mean(tot, 1), mx(tot), f"{sum(r['first_pass'] for r in rs)}/3", mean([usd(r['calls']) for r in rs], 3),
                     mean(p, 1), mean(h, 1) if h else "(own model)"])
    return table(["config (hummus, garlic bread, shakshuka)", "adapt mean s", "max s", "checks pass 1st", "USD/recipe",
                  "judge 3.1-pro /10", "judge 4-hydrogen /10"], rows)


def tts_table():
    clips = load("tts_clips.json", [])
    intel = load("tts_intelligibility.json", [])
    recheck = load("tts_intelligibility_recheck.json", []) if (RESULTS / "tts_intelligibility_recheck.json").exists() else []
    rows = []
    b = [reference(v) for v in VIDEOS]
    prod = [c for r in b for c in r["usage"] if c["stage"].startswith("tts") and c["stage"] != "tts-intro"]
    intro = [c for r in b for c in r["usage"] if c["stage"] == "tts-intro"]
    cers = [x["cer"] for x in intel if x["model"] == "gemini-3.8-flash-tts" and x["transcript"]]
    rows.append(["gemini-3.8-flash-tts (production clips)", len(prod) + len(intro), p50([c["seconds"] for c in prod]),
                 p50([c["seconds"] for c in intro]), "-", "0 (5 recipes)", round(st.median(cers), 3) if cers else None,
                 "0.50/9.00", "100/day (429 payload)"])
    for r in clips:
        cs = [c for c in r.get("clips", []) if c["ok"]]
        steps = [c for c in cs if c["name"] != "garlic-intro"]
        intro = [c for c in cs if c["name"] == "garlic-intro"]
        rtf = mean([c["audio_s"] / c["seconds"] for c in cs], 1)
        m = r["tag"]
        ce = [x["cer"] for x in intel if x["model"] == m and x["transcript"]]
        wrong = [x for x in recheck if x["model"] == m and x["cer"] > 0.5]
        pin, pout, k = price(m)
        rows.append([m, len(cs), p50([c["seconds"] for c in steps]), p50([c["seconds"] for c in intro]), rtf,
                     f"{len(r.get('clips', [])) - len(cs)} errors" + (f"; {len(wrong) // 2} clip read the wrong text" if len(wrong) >= 2 else ""),
                     round(st.median(ce), 3) if ce else None, f"{pin:.2f}/{pout:.2f}" if k else "unknown",
                     "100/day (forum reports)" if "3.8" in m else "unknown"])
    return table(["TTS model", "clips", "step clip p50 s", "intro clip s", "audio s per s", "failures",
                  "STT round-trip CER (median)", "USD per 1M in/out", "Tier 1 requests/day"], rows)


def qa_table():
    runs = load("qa_runs.json", [])
    judge = load("judge_qa.json", [])
    rows = []
    for r in runs:
        qs = [q for q in r["rows"] if q["ok"]]
        lat = [q["seconds"] for q in qs]
        sc = [s["overall"] for j in judge for s in j["scores"] if s.get("tag") == r["tag"]]
        cor = [s["correct"] for j in judge for s in j["scores"] if s.get("tag") == r["tag"]]
        rows.append([r["tag"], len(qs), p50(lat), mx(lat), f"{sum(q['tool_ok'] for q in qs)}/{len(qs)}",
                     f"{sum(q['numbers_ok'] for q in qs if q['tool_calls'])}/{sum(1 for q in qs if q['tool_calls'])}",
                     mean([usd(q["calls"]) for q in qs], 4), mean(cor, 1), mean(sc, 1)])
    return table(["QA config", "questions", "p50 s", "max s", "tool used when needed (and only then)",
                  "scaled amount right", "USD/answer", "correct /5", "judge 3.1-pro /10"], rows)


def e2e_table():
    runs = [r for r in load("e2e_runs.json", []) if r.get("ok")]
    base = {x["vid"]: x for x in baseline_rows()}
    rows = []
    for r in runs:
        calls = r["usage"]
        ex = sum(c["seconds"] for c in calls if c["stage"].startswith("extract"))
        ad = sum(c["seconds"] for c in calls if c["stage"].startswith("adapt"))
        tts = [c for c in calls if c["stage"].startswith("tts")]
        text_calls = [c for c in calls if not c["stage"].startswith("tts")]
        b = base[r["vid"]]
        tts_wall = round(r["seconds"] - ex - ad, 1)
        proj_tts = b["tts_wall"]  # production TTS phase for the same recipe, on 3.8-flash-tts
        rows.append([f"{VIDEOS[r['vid']]} ({r['vid']})", b["seconds"], round(b["extract"] + b["adapt"] + b["fix"], 1),
                     round(ex + ad, 1), r["checks"]["fix_rounds"], tts_wall, round(ex + ad + proj_tts, 1),
                     b["cost"], round(usd(text_calls) + b["tts_usd"], 4), round(usd(calls), 4), r["seconds"]])
    return table(["recipe", "baseline total s", "baseline text s", "new text s (extract+adapt)", "new fix rounds",
                  "new TTS phase s (stand-in model)", "projected total s (new text + production TTS phase)",
                  "baseline USD", "new USD (text + production TTS)", "new USD as run (stand-in TTS, assumed price)",
                  "new total s as run"], rows)


def spend_table():
    tags = defaultdict(float)
    app = 0.0
    from app.gemini import PRICES
    unknown_models = set()
    for line in LEDGER.read_text().splitlines():
        d = json.loads(line)
        tags[d["tag"].split("/")[0]] += d["usd"]
        pin, pout = PRICES.get(d["model"], PRICES["default"])
        app += d["input_tokens"] / 1e6 * pin + d["output_tokens"] / 1e6 * pout
        if not d["price_known"]:
            unknown_models.add(d["model"])
    rows = [[k, round(v, 3)] for k, v in sorted(tags.items(), key=lambda kv: -kv[1])]
    rows.append(["**total (conservative: unknown prices at the assumed rate)**", round(sum(tags.values()), 3)])
    rows.append(["total in the app's own PRICES accounting (unknown models at its default 1/5)", round(app, 3)])
    return table(["part", "USD"], rows) + f"\n\nModels without a known price: {', '.join(sorted(unknown_models))}."


def side_by_side(vids=("Gynu6NydVJQ", "SjCkW-oAFQ8", "wBFrmiDDIek"),
                 tags=("production-3.8-flash", "3.8-flash", "4-hydrogen", "4-argon", "3.5-flash")):
    out = ["# Sinhala side-by-side (blind)", "",
           "Same English recipe, adapted by different models. Read a few steps of each version and note which reads "
           "most like a Sri Lankan home cook talking, which is clearest to cook from, and any wrong words. "
           "The key (which letter is which model) is at the very end; please decide before you look.", ""]
    keys = []
    for vid in vids:
        en = reference(vid)["english"]
        vs = {}
        for t in tags:
            if t == "production-3.8-flash":
                vs[t] = reference(vid)["sinhala"]
            else:
                p = RESULTS / "adapt" / t / f"{vid}.json"
                if p.exists():
                    vs[t] = json.loads(p.read_text())
        order = list(vs)
        random.Random(f"sbs/{vid}").shuffle(order)
        lab = dict(zip(string.ascii_uppercase, order))
        keys.append((en["title"], lab))
        out += [f"## {en['title']} ({vid})", "", "### Ingredients", ""]
        head = ["English"] + [f"Version {k}" for k in lab]
        rows = []
        for ing in en["ingredients"]:
            row = [f"{ing['name']}: {ing['quantity_text']}"]
            for k, t in lab.items():
                si = next((i for i in vs[t]["ingredients"] if i["id"] == ing["id"]), None)
                row.append(f"{si['name_si']} — {si['amount_si']}" + (f" (ආදේශක: {si['substitute_si']})" if si and si.get("substitute_si") else "") if si else "—")
            rows.append(row)
        out += [table(head, rows), "", "### Steps", ""]
        for s in en["steps"]:
            out.append(f"**{s['n']}.** {s['text']}")
            out.append("")
            for k, t in lab.items():
                si = next((x for x in vs[t]["steps"] if x["n"] == s["n"]), None)
                out.append(f"- **{k}:** {si['text_si'] if si else '—'}")
            out.append("")
        out += ["### Kitchen note (no oven etc.)", ""]
        for k, t in lab.items():
            out.append(f"- **{k}:** {vs[t].get('kitchen_note_si') or '—'}")
        out.append("")
    out += ["---", "", "## Key", ""]
    for title, lab in keys:
        out.append(f"- {title}: " + ", ".join(f"{k} = {t.replace('production-3.8-flash', '3.8-flash (production run)')}"
                                               for k, t in lab.items()))
    (ROOT / "bench" / "side_by_side.md").write_text("\n".join(out) + "\n")


def main():
    extract_quality()
    parts = ["## Extract", extract_table(), "## Adapt (all configs)", adapt_table(), "## Adapt, like for like",
             mix3_table(), "## TTS", tts_table(), "## Q&A", qa_table(), "## End to end", e2e_table(),
             "## Baseline per recipe", table(["vid", "total s", "USD", "extract s", "adapt s", "fix s", "fix rounds",
                                               "TTS phase s", "TTS requests", "TTS USD", "text USD"],
                                              [list(x.values()) for x in baseline_rows()]),
             "## Benchmark spend", spend_table()]
    (RESULTS / "tables.md").write_text("\n\n".join(parts) + "\n")
    side_by_side()
    print((RESULTS / "tables.md").read_text())


if __name__ == "__main__":
    main()
