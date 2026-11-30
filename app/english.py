"""Data for an English rendering of the cook's page (ADR-0015), so testers who don't read Sinhala can check it.

Pure functions over a stored recipe dict; no model calls. Amounts come from the Sinhala side's metric values, so the
English view shows the same numbers the cook sees. Works on recipes stored before any of these fields existed.
"""
from __future__ import annotations

from typing import Optional

from .units import frac, nice, step_flags


def amount_en(quantity_metric: Optional[float], unit_metric: Optional[str], fallback: str = "") -> str:
    """140 g -> '140 g', 1.25 kg -> '1 1/4 kg', 0.25 tsp -> '1/4 tsp', 4 count -> '4'; else the fallback."""
    if quantity_metric is None:
        return fallback
    try:
        q = float(quantity_metric)
    except (TypeError, ValueError):
        return fallback
    u = (unit_metric or "").strip().lower()
    if u in ("", "count"):
        return frac(q)
    if u in ("g", "ml"):
        q, u = nice(q, u)  # 1500 ml -> 1.5 l, as the cook would measure it
    return f"{frac(q)} {u}"


def _name(en: dict) -> str:
    name = (en.get("name") or "").strip()
    prep = (en.get("prep") or "").strip()
    return f"{name}, {prep}" if name and prep else name or prep


def english_view(recipe: dict) -> dict:
    """What an English rendering of a stored recipe needs. See ADR-0015 for the shape."""
    en = recipe.get("english") or {}
    si = recipe.get("sinhala") or {}
    en_ing = {i.get("id"): i for i in en.get("ingredients") or [] if isinstance(i, dict)}

    ingredients, seen = [], set()
    for s in si.get("ingredients") or []:
        iid = s.get("id")
        e = en_ing.get(iid, {})
        seen.add(iid)
        original = e.get("quantity_text") or ""
        ingredients.append({
            "id": iid,
            "name": _name(e) or s.get("name_si") or iid or "",
            "amount": amount_en(s.get("quantity_metric"), s.get("unit_metric"), original),
            "original": original,
            "estimated": bool(s.get("estimated") or e.get("source") == "estimated"),
            "substitute_si": s.get("substitute_si") or None,
            "note_si": s.get("note_si") or None,
        })
    for iid, e in en_ing.items():  # in the English only (should not happen; the checks flag it)
        if iid not in seen:
            ingredients.append({"id": iid, "name": _name(e) or iid or "", "amount": e.get("quantity_text") or "",
                                "original": e.get("quantity_text") or "", "estimated": e.get("source") == "estimated",
                                "substitute_si": None, "note_si": None})

    flags = step_flags(recipe)
    steps = []
    for s in en.get("steps") or []:
        try:
            n = int(s["n"])
        except (KeyError, TypeError, ValueError):
            continue
        f = flags.get(n, {})
        steps.append({"n": n, "text": s.get("text") or "",
                      "temp_c": f.get("temp_c"), "temp_estimated": f.get("temp_estimated", False),
                      "duration_minutes": f.get("duration_minutes"), "duration_estimated": f.get("duration_estimated", False),
                      "heat_level": s.get("heat_level") or None, "cue": s.get("visual_cue") or None})

    return {
        "title": en.get("title") or "",
        "summary": en.get("dish_summary") or "",
        "servings": en.get("servings") if en.get("servings") is not None else si.get("servings"),
        "servings_estimated": bool(en.get("servings_estimated")),
        "total_minutes": en.get("total_minutes"),
        "ingredients": ingredients,
        "steps": steps,
        "equipment": list(en.get("equipment") or []),
        "tips": list(en.get("tips") or []),
        "kitchen_note_si": si.get("kitchen_note_si") or None,
        "gaps": list(en.get("gaps") or []),
    }
