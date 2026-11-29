"""Code-only comparison of each extraction against the production 3.8-flash reference (itself a model output,
not ground truth): ingredient recall / precision by fuzzy name match, quantity agreement after metric conversion,
step count, oven temperatures and servings.

    python3 -m bench.extract_quality      -> bench/results/extract_quality.json
"""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from types import SimpleNamespace as NS

from bench.common import RESULTS, load, reference, save
from app.units import best_metric, f_to_c, norm_unit

STOP = {"fresh", "freshly", "large", "small", "medium", "extra", "virgin", "kosher", "ground", "chopped", "for",
        "the", "of", "and", "or", "to", "taste", "optional", "a", "unsalted", "salted", "dried", "whole", "fine",
        "finely", "minced", "sliced", "garnish", "serving", "cloves", "clove", "sea", "flaky", "good", "quality"}


def tokens(s: str) -> set[str]:
    s = re.sub(r"\([^)]*\)", " ", s.lower().replace("_", " "))
    out = set()
    for w in re.findall(r"[a-z]+", s):
        if w in STOP:
            continue
        out.add(w[:-1] if w.endswith("s") and len(w) > 3 else w)
    return out


def sim(a: dict, b: dict) -> float:
    ta, tb = tokens(a["name"]) | tokens(a["id"]), tokens(b["name"]) | tokens(b["id"])
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0
    seq = SequenceMatcher(None, a["name"].lower(), b["name"].lower()).ratio()
    return max(jac, seq * 0.9)


def match(ref: list[dict], cand: list[dict], threshold: float = 0.5) -> list[tuple[dict, dict, float]]:
    pairs = sorted(((sim(r, c), i, j) for i, r in enumerate(ref) for j, c in enumerate(cand)), reverse=True)
    used_r, used_c, out = set(), set(), []
    for s, i, j in pairs:
        if s < threshold:
            break
        if i in used_r or j in used_c:
            continue
        used_r.add(i)
        used_c.add(j)
        out.append((ref[i], cand[j], s))
    return out


def metric(i: dict):
    m = best_metric(NS(quantity=i.get("quantity"), unit=i.get("unit"), grams=i.get("grams"),
                       is_liquid=i.get("is_liquid", False)))
    if m:
        v, u = m
        if u == "tbsp":
            v, u = v * 15, "ml"
        elif u == "tsp":
            v, u = v * 5, "ml"
        return v, u
    return (i.get("quantity"), norm_unit(i.get("unit")) or "count")


def stated(i: dict) -> bool:
    """The video gave this amount (not estimated, not 'to taste')."""
    return i.get("source") != "estimated" and i.get("quantity") is not None


def _norm_text(t: str) -> str:
    return re.sub(r"[^a-z0-9/.]+", " ", (t or "").lower()).strip()


def qty_agree(a: dict, b: dict, tol: float = 0.2) -> bool:
    if _norm_text(a.get("quantity_text")) == _norm_text(b.get("quantity_text")):
        return True
    if a.get("grams") and b.get("grams"):
        return abs(a["grams"] - b["grams"]) <= tol * max(a["grams"], b["grams"])
    va, ua = metric(a)
    vb, ub = metric(b)
    if va is None or vb is None:
        return va is None and vb is None
    if ua != ub:
        convertible = {"g", "ml", "cm"}
        if {ua, ub} <= {"g", "ml"}:
            pass  # oil, tahini: compare loosely at density 1
        elif ua in convertible or ub in convertible:
            return False
        # both are counts in different words ("medium", "piece", "count", None): compare the numbers
    return abs(va - vb) <= tol * max(abs(va), abs(vb), 1e-9)


def temps(e: dict) -> set[int]:
    out = set()
    for s in e["steps"]:
        if s.get("temperature_c") is not None:
            out.add(int(5 * round(s["temperature_c"] / 5)))
        elif s.get("temperature_f") is not None:
            out.add(f_to_c(s["temperature_f"]))
    return out


def compare(ref: dict, cand: dict) -> dict:
    req_ref = [i for i in ref["ingredients"] if not i.get("optional")]
    m = match(ref["ingredients"], cand["ingredients"])
    m_req = [p for p in m if not p[0].get("optional")]
    m_stated = [p for p in m if stated(p[0])]
    agree = [p for p in m_stated if qty_agree(p[0], p[1])]
    return {
        "n_ref": len(ref["ingredients"]), "n_cand": len(cand["ingredients"]),
        "recall": round(len(m) / len(ref["ingredients"]), 3),
        "recall_required": round(len(m_req) / len(req_ref), 3) if req_ref else 1.0,
        "precision": round(len(m) / len(cand["ingredients"]), 3) if cand["ingredients"] else 0,
        "qty_agreement": round(len(agree) / len(m_stated), 3) if m_stated else 1.0,  # amounts the video stated
        "missing": [r["name"] for r in ref["ingredients"] if all(r is not p[0] for p in m)],
        "extra": [c["name"] for c in cand["ingredients"] if all(c is not p[1] for p in m)],
        "qty_disagree": [f"{p[0]['name']}: ref {p[0]['quantity_text']} / cand {p[1]['quantity_text']}"
                         for p in m_stated if not qty_agree(p[0], p[1])],
        "steps_ref": len(ref["steps"]), "steps_cand": len(cand["steps"]),
        "temps_match": temps(ref) == temps(cand), "temps_ref": sorted(temps(ref)), "temps_cand": sorted(temps(cand)),
        "servings_match": ref.get("servings") == cand.get("servings"),
    }


def main():
    rows = load("extract_runs.json", [])
    out = []
    for r in rows:
        if not r.get("ok"):
            continue
        p = RESULTS / "extract" / r["tag"] / f"{r['vid']}.json"
        cand = json.loads(p.read_text())
        out.append({"tag": r["tag"], "vid": r["vid"], **compare(reference(r["vid"])["english"], cand)})
    save("extract_quality.json", out)
    for o in out:
        print(f"{o['tag']:24} {o['vid']} R={o['recall']:.2f} P={o['precision']:.2f} Q={o['qty_agreement']:.2f} "
              f"steps {o['steps_ref']}->{o['steps_cand']} temps={o['temps_match']} miss={o['missing']} "
              f"extra={o['extra']} qd={o['qty_disagree'][:3]}")


if __name__ == "__main__":
    main()
