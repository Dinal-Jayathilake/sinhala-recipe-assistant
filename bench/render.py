"""Compact text renderings of recipes for judges and side-by-sides (fewer tokens than raw JSON)."""
from __future__ import annotations

from app.schemas import Extraction
from app.units import conversion_table


def english(e: dict, with_conversions: bool = True) -> str:
    lines = [f"TITLE: {e['title']}", f"SERVES: {e.get('servings')}", "INGREDIENTS:"]
    conv = conversion_table(Extraction.model_validate(e))["ingredients"] if with_conversions else {}
    for i in e["ingredients"]:
        bits = [f"- [{i['id']}] {i['name']}: {i['quantity_text']} (source: {i['source']})"]
        if i.get("prep"):
            bits.append(f"prep: {i['prep']}")
        if i.get("optional"):
            bits.append("optional")
        if i["id"] in conv and conv[i["id"]]["metric_value"] is not None:
            bits.append(f"metric to use: {conv[i['id']]['use']}")
        lines.append("; ".join(bits))
    lines.append("EQUIPMENT: " + ", ".join(e.get("equipment", [])))
    lines.append("STEPS:")
    for s in e["steps"]:
        extra = []
        if s.get("temperature_f") is not None:
            extra.append(f"{s['temperature_f']:g}F")
        if s.get("temperature_c") is not None:
            extra.append(f"{s['temperature_c']:g}C")
        if s.get("duration_minutes"):
            extra.append(f"{s['duration_minutes']:g} min")
        if s.get("heat_level"):
            extra.append(f"heat {s['heat_level']}")
        if s.get("visual_cue"):
            extra.append(f"cue: {s['visual_cue']}")
        lines.append(f"{s['n']}. {s['text']}" + (f" [{'; '.join(extra)}]" if extra else ""))
    if e.get("tips"):
        lines.append("TIPS: " + " | ".join(e["tips"]))
    if e.get("gaps"):
        lines.append("GAPS: " + " | ".join(e["gaps"]))
    return "\n".join(lines)


def sinhala(r: dict, speech: bool = False) -> str:
    lines = [f"TITLE: {r['title_si']}", f"SUMMARY: {r['summary_si']}", "INGREDIENTS:"]
    for i in r["ingredients"]:
        bits = [f"- [{i['id']}] {i['name_si']} — {i['amount_si']}"]
        if i.get("substitute_si"):
            bits.append(f"substitute: {i['substitute_si']}")
        if i.get("note_si"):
            bits.append(f"note: {i['note_si']}")
        lines.append(" | ".join(bits))
    lines.append("EQUIPMENT: " + ", ".join(r.get("equipment_si", [])))
    lines.append("STEPS:")
    for s in r["steps"]:
        lines.append(f"{s['n']}. {s['text_si']}" + (f" [cue: {s['cue_si']}]" if s.get("cue_si") else ""))
        if speech:
            lines.append(f"   (spoken) {s['speech_si']}")
    if r.get("kitchen_note_si"):
        lines.append(f"KITCHEN NOTE: {r['kitchen_note_si']}")
    if r.get("tips_si"):
        lines.append("TIPS: " + " | ".join(r["tips_si"]))
    lines.append(f"SPOKEN INTRO: {r['intro_speech_si']}")
    return "\n".join(lines)
