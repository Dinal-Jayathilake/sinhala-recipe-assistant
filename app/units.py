"""Deterministic unit conversion. The model is given these numbers; it does not do the arithmetic."""
from __future__ import annotations

import re
from typing import Optional

VOLUME_ML = {
    "cup": 240, "cups": 240, "c": 240,
    "tbsp": 15, "tablespoon": 15, "tablespoons": 15, "tbs": 15, "tbl": 15,
    "tsp": 5, "teaspoon": 5, "teaspoons": 5,
    "fl oz": 30, "fluid ounce": 30, "fluid ounces": 30,
    "pint": 473, "pints": 473, "quart": 946, "quarts": 946,
    "ml": 1, "milliliter": 1, "millilitre": 1, "l": 1000, "liter": 1000, "litre": 1000,
}
WEIGHT_G = {
    "oz": 28.35, "ounce": 28.35, "ounces": 28.35,
    "lb": 453.6, "lbs": 453.6, "pound": 453.6, "pounds": 453.6,
    "g": 1, "gram": 1, "grams": 1, "kg": 1000, "kilogram": 1000,
}
LENGTH_CM = {"inch": 2.54, "inches": 2.54, "in": 2.54, '"': 2.54}
SPOON_UNITS = {"tbsp", "tablespoon", "tablespoons", "tbs", "tbl", "tsp", "teaspoon", "teaspoons"}


def norm_unit(unit: Optional[str]) -> str:
    return re.sub(r"[.\s]+$", "", (unit or "").strip().lower())


def to_metric(quantity: Optional[float], unit: Optional[str]) -> Optional[tuple[float, str]]:
    """Return (value, metric_unit) or None when there's nothing to convert (counts, pinches, etc.)."""
    if quantity is None:
        return None
    u = norm_unit(unit)
    if u in SPOON_UNITS:
        # Spoon measures are understood in Sri Lanka; keep them, but note ml.
        return (round(quantity * VOLUME_ML[u]), "ml")
    if u in VOLUME_ML:
        return (round(quantity * VOLUME_ML[u]), "ml")
    if u in WEIGHT_G:
        return (round(quantity * WEIGHT_G[u]), "g")
    if u in LENGTH_CM:
        return (round(quantity * LENGTH_CM[u], 1), "cm")
    return None


def f_to_c(f: float) -> int:
    """Fahrenheit to Celsius, rounded to the nearest 5 like oven dials."""
    return int(5 * round(((f - 32) * 5 / 9) / 5))


def nice(x: float, unit: str) -> tuple[float, str]:
    """Round to what a cook can measure: 141 g -> 140 g, 22.5 g -> 25 g, 1500 ml -> 1.5 l."""
    if unit in ("g", "ml") and x >= 1000:
        return (round(x / 1000 * 4) / 4, "kg" if unit == "g" else "l")
    if unit not in ("g", "ml"):
        return (x, unit)
    return (_round(x), unit)


def frac(x: float) -> str:
    """0.5 -> '1/2', 1.5 -> '1 1/2', 2 -> '2' (how spoons and cups are written)."""
    whole, f = int(x), round(x - int(x), 3)
    part = {0.25: "1/4", 0.333: "1/3", 0.5: "1/2", 0.667: "2/3", 0.75: "3/4"}.get(f)
    if f == 0:
        return str(whole)
    if part:
        return f"{whole} {part}" if whole else part
    return f"{x:g}"


def _round(x: float) -> float:
    if x >= 100:
        return int(int(x / 10 + 0.5) * 10)
    if x >= 20:
        return int(int(x / 5 + 0.5) * 5)
    return int(round(x)) or x


def best_metric(i) -> Optional[tuple[float, str]]:
    """What the cook should measure: spoons stay spoons; solids by volume go to grams; liquids to ml; weights to g."""
    u = norm_unit(i.unit)
    if i.quantity is None:
        return (round(i.grams), "g") if i.grams else None
    if u in SPOON_UNITS:
        ml = i.quantity * VOLUME_ML[u]
        if i.grams and not i.is_liquid and ml >= 45:  # 3+ tbsp of butter/cheese: weigh it
            return (round(i.grams), "g")
        return (i.quantity, "tbsp" if VOLUME_ML[u] == 15 else "tsp")
    if u in VOLUME_ML and u not in ("ml", "l", "milliliter", "millilitre", "liter", "litre"):
        if i.grams and not i.is_liquid:
            return (round(i.grams), "g")
        return to_metric(i.quantity, i.unit)
    return to_metric(i.quantity, i.unit)


def conversion_table(extraction) -> dict:
    """Pre-computed metric values handed to the adaptation prompt and used by the checks."""
    ing = {}
    for i in extraction.ingredients:
        m = best_metric(i)
        if m:
            m = nice(m[0], m[1])
        ing[i.id] = {
            "original": i.quantity_text,
            "use": f"{frac(m[0])} {m[1]}" if m else "as in the original (count or to taste)",
            "metric_value": m[0] if m else None,
            "metric_unit": m[1] if m else None,
        }
    temps = {}
    for s in extraction.steps:
        c = step_temp_c(s.temperature_f, s.temperature_c)
        if c is not None:
            temps[s.n] = c
    return {"ingredients": ing, "step_temperatures_c": temps}


def step_temp_c(temperature_f: Optional[float], temperature_c: Optional[float]) -> Optional[int]:
    """The °C the cook is told for a step. Fahrenheit first: the extractor sometimes fills both, and its own Celsius
    is unrounded (425 F -> 218 C), which no oven dial shows."""
    if temperature_f is not None:
        return f_to_c(temperature_f)
    if temperature_c is not None:
        return int(temperature_c)
    return None


def step_flags(recipe: dict) -> dict:
    """Per step of a stored recipe: the °C the cook is told, the time, and whether the video never gave them.

    {n: {"temp_c": int|None, "temp_estimated": bool, "duration_minutes": float|None, "duration_estimated": bool}}.
    Recipes stored before the flags existed have no *_estimated keys: they read as False (not known to be a guess).
    A flag is only True when there is a value it applies to.
    """
    out = {}
    for s in (recipe.get("english") or {}).get("steps") or []:
        try:
            n = int(s["n"])
        except (KeyError, TypeError, ValueError):
            continue
        temp = step_temp_c(s.get("temperature_f"), s.get("temperature_c"))
        dur = s.get("duration_minutes")
        out[n] = {"temp_c": temp, "temp_estimated": bool(s.get("temperature_estimated")) and temp is not None,
                  "duration_minutes": float(dur) if dur is not None else None,
                  "duration_estimated": bool(s.get("duration_estimated")) and dur is not None}
    return out
