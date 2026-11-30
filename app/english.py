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


def _text(v) -> Optional[str]:
    v = (v or "").strip() if isinstance(v, str) else ""
    return v or None


def _list(v) -> list[str]:
    return [x.strip() for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


def english_view(recipe: dict) -> dict:
    """What an English rendering of a stored recipe needs. See ADR-0015 for the shape.

    Prefers the English mirror the adapt call writes beside each Sinhala field (*_en), which says exactly what the
    cook reads; falls back to the extracted English for recipes made before the mirror existed."""
    en = recipe.get("english") or {}
    si = recipe.get("sinhala") or {}
    en_ing = {i.get("id"): i for i in en.get("ingredients") or [] if isinstance(i, dict)}

    ingredients, seen = [], set()
    for s in si.get("ingredients") or []:
        iid = s.get("id")
        e = en_ing.get(iid, {})
        seen.add(iid)
        original = e.get("quantity_text") or ""
        unit = (s.get("unit_metric") or "").strip().lower()
        if unit in ("", "count") and original:
            computed = original  # "4 cloves", not a bare "4"
        else:
            computed = amount_en(s.get("quantity_metric"), s.get("unit_metric"), original)
        ingredients.append({
            "id": iid,
            "name": _text(s.get("name_en")) or _name(e) or s.get("name_si") or iid or "",
            "amount": _text(s.get("amount_en")) or computed,
            "original": original,
            "estimated": bool(s.get("estimated") or e.get("source") == "estimated"),
            "substitute": _text(s.get("substitute_en")),
            "note": _text(s.get("note_en")),
            "substitute_si": s.get("substitute_si") or None,
            "note_si": s.get("note_si") or None,
        })
    for iid, e in en_ing.items():  # in the English only (should not happen; the checks flag it)
        if iid not in seen:
            ingredients.append({"id": iid, "name": _name(e) or iid or "", "amount": e.get("quantity_text") or "",
                                "original": e.get("quantity_text") or "", "estimated": e.get("source") == "estimated",
                                "substitute": None, "note": None, "substitute_si": None, "note_si": None})

    flags = step_flags(recipe)
    si_steps = {}
    for s in si.get("steps") or []:
        try:
            si_steps[int(s["n"])] = s
        except (KeyError, TypeError, ValueError):
            continue
    mirrored = any(_text(s.get("text_en")) for s in si_steps.values())
    steps = []
    for s in en.get("steps") or []:
        try:
            n = int(s["n"])
        except (KeyError, TypeError, ValueError):
            continue
        f = flags.get(n, {})
        m = si_steps.get(n, {})
        steps.append({"n": n, "text": _text(m.get("text_en")) or s.get("text") or "",
                      "temp_c": f.get("temp_c"), "temp_estimated": f.get("temp_estimated", False),
                      "duration_minutes": f.get("duration_minutes"), "duration_estimated": f.get("duration_estimated", False),
                      "heat_level": s.get("heat_level") or None, "cue": _text(m.get("cue_en")) or s.get("visual_cue") or None})

    return {
        "mirrored": mirrored,
        "title": _text(si.get("title_en")) or en.get("title") or "",
        "summary": _text(si.get("summary_en")) or en.get("dish_summary") or "",
        "time": _text(si.get("time_en")),
        "servings": en.get("servings") if en.get("servings") is not None else si.get("servings"),
        "servings_estimated": bool(en.get("servings_estimated")),
        "total_minutes": en.get("total_minutes"),
        "ingredients": ingredients,
        "steps": steps,
        "equipment": list(_list(si.get("equipment_en")) or en.get("equipment") or []),
        "tips": list(_list(si.get("tips_en")) or en.get("tips") or []),
        "kitchen_note": _text(si.get("kitchen_note_en")),
        "kitchen_note_si": si.get("kitchen_note_si") or None,
        "gaps": list(en.get("gaps") or []),
    }
