"""Offline tests for the English view of a recipe (ADR-0015): amounts as the cook sees them, steps with their flags."""
import json
import os
from pathlib import Path

import pytest

from app.english import amount_en, english_view

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "bench" / "results"

RECIPE = {
    "english": {
        "title": "Garlic bread", "dish_summary": "Buttery garlic bread.", "servings": 8, "total_minutes": 25,
        "ingredients": [
            {"id": "butter", "name": "unsalted butter", "prep": "softened", "quantity_text": "10 tbsp", "source": "spoken"},
            {"id": "salt", "name": "salt", "quantity_text": "1/4 tsp", "source": "spoken"},
            {"id": "garlic", "name": "garlic cloves", "prep": "minced", "quantity_text": "4 cloves", "source": "on_screen"},
            {"id": "chicken", "name": "whole chicken", "quantity_text": "2.5 kg", "source": "spoken"},
            {"id": "pepper", "name": "black pepper", "quantity_text": "to taste", "source": "estimated"},
            {"id": "parsley", "name": "parsley", "quantity_text": "2 tbsp", "source": "spoken"},
        ],
        "equipment": ["oven", "baking sheet"], "tips": ["Use soft butter."], "gaps": ["Oven temperature not stated."],
        "steps": [
            {"n": 1, "text": "Preheat the oven to 350F.", "temperature_f": 350, "temperature_c": 176,
             "temperature_estimated": True},
            {"n": 2, "text": "Mix butter and garlic.", "duration_minutes": 2, "visual_cue": "smooth paste"},
            {"n": 3, "text": "Bake.", "temperature_c": 180, "duration_minutes": 10, "duration_estimated": True},
        ],
    },
    "sinhala": {
        "kitchen_note_si": "ඕවන් නැත්නම් තාච්චියේ හදන්න.",
        "ingredients": [  # a different order from the English on purpose
            {"id": "garlic", "name_si": "සුදු ලූනු", "quantity_metric": 4, "unit_metric": "count", "amount_si": "බික් 4", "estimated": False},
            {"id": "butter", "name_si": "බටර්", "quantity_metric": 140, "unit_metric": "g", "amount_si": "ග්‍රෑම් 140", "estimated": False,
             "note_si": "මෘදු කරගන්න"},
            {"id": "salt", "name_si": "ලුණු", "quantity_metric": 0.25, "unit_metric": "tsp", "amount_si": "තේ හැඳි 1/4", "estimated": False},
            {"id": "chicken", "name_si": "කුකුළා", "quantity_metric": 1.25, "unit_metric": "kg", "amount_si": "කිලෝ 1 1/4", "estimated": False},
            {"id": "pepper", "name_si": "ගම්මිරිස්", "quantity_metric": None, "unit_metric": None, "amount_si": "රසට", "estimated": True},
            {"id": "parsley", "name_si": "පාස්ලි", "quantity_metric": 2, "unit_metric": "tbsp", "amount_si": "මේස හැඳි 2",
             "estimated": False, "substitute_si": "කොත්තමල්ලි කොළ"},
        ],
    },
}


def test_amounts_follow_the_sinhala_side_in_its_order():
    v = english_view(RECIPE)
    assert [i["id"] for i in v["ingredients"]] == ["garlic", "butter", "salt", "chicken", "pepper", "parsley"]
    rows = {i["id"]: i for i in v["ingredients"]}
    assert rows["butter"]["amount"] == "140 g" and rows["butter"]["original"] == "10 tbsp"
    assert rows["butter"]["name"] == "unsalted butter, softened" and rows["butter"]["note_si"] == "මෘදු කරගන්න"
    assert rows["chicken"]["amount"] == "1 1/4 kg"
    assert rows["salt"]["amount"] == "1/4 tsp" and rows["parsley"]["amount"] == "2 tbsp"
    assert rows["garlic"]["amount"] == "4 cloves"  # a counted item reads as the video says it, not a bare "4"
    assert rows["pepper"]["amount"] == "to taste" and rows["pepper"]["estimated"] is True  # no metric: the video's words
    assert rows["parsley"]["substitute_si"] == "කොත්තමල්ලි කොළ" and rows["salt"]["substitute_si"] is None


def test_steps_carry_temperature_time_and_whether_they_were_guessed():
    v = english_view(RECIPE)
    s1, s2, s3 = v["steps"]
    assert s1 == {"n": 1, "text": "Preheat the oven to 350F.", "temp_c": 175, "temp_estimated": True,
                  "duration_minutes": None, "duration_estimated": False, "heat_level": None, "cue": None}
    assert s2["duration_minutes"] == 2.0 and not s2["duration_estimated"] and s2["cue"] == "smooth paste"
    assert s3["temp_c"] == 180 and not s3["temp_estimated"] and s3["duration_estimated"]


def test_page_level_fields():
    v = english_view(RECIPE)
    assert (v["title"], v["summary"], v["servings"], v["total_minutes"]) == ("Garlic bread", "Buttery garlic bread.", 8, 25)
    assert v["equipment"] == ["oven", "baking sheet"] and v["tips"] == ["Use soft butter."]
    assert v["gaps"] == ["Oven temperature not stated."] and v["kitchen_note_si"].startswith("ඕවන්")


def test_amount_formatting():
    assert amount_en(1500, "ml") == "1 1/2 l"
    assert amount_en(0.5, "count") == "1/2"
    assert amount_en(None, None, "a pinch") == "a pinch"


def test_empty_or_partial_recipe_does_not_crash():
    v = english_view({})
    assert v["ingredients"] == [] and v["steps"] == [] and v["title"] == ""
    v = english_view({"english": {"ingredients": [{"id": "x", "name": "x", "quantity_text": "1"}]}, "sinhala": {}})
    assert v["ingredients"][0]["amount"] == "1"


def _stored_recipes():
    """Every bench extract/adapt pair in the repo, plus any recipe.json under $RECIPES_DIR (a copy of live data)."""
    out = []
    for ex in sorted((BENCH / "extract").glob("*/*.json")):
        for ad in sorted((BENCH / "adapt").glob(f"*/{ex.name}")):
            out.append((f"{ex.parent.name}+{ad.parent.name}/{ex.stem}", lambda ex=ex, ad=ad: {
                "english": json.loads(ex.read_text(encoding="utf-8")), "sinhala": json.loads(ad.read_text(encoding="utf-8"))}))
    if os.environ.get("RECIPES_DIR"):
        for p in sorted(Path(os.environ["RECIPES_DIR"]).glob("*/recipe.json")):
            out.append((p.parent.name, lambda p=p: json.loads(p.read_text(encoding="utf-8"))))
    return out


def test_every_stored_recipe_renders():
    recipes = _stored_recipes()
    assert recipes, "no stored recipes found to try"
    for name, load in recipes:
        r = load()
        if not isinstance(r.get("english"), dict) or not isinstance(r.get("sinhala"), dict):
            continue
        v = english_view(r)
        assert len(v["steps"]) == len(r["english"].get("steps") or []), name
        assert len(v["ingredients"]) >= len(r["sinhala"].get("ingredients") or []), name
        for i in v["ingredients"]:
            assert isinstance(i["amount"], str) and isinstance(i["estimated"], bool), name
        for s in v["steps"]:
            assert s["temp_estimated"] in (True, False) and s["duration_estimated"] in (True, False), name


# ---------- the English mirror written by the adapt call ----------

def _mirrored():
    import copy
    r = copy.deepcopy(RECIPE)
    si = r["sinhala"]
    si.update(title_en="Garlic bread", summary_en="Soft bread with garlic butter.", time_en="About 25 minutes",
              equipment_en=["Oven", "Baking tray"], kitchen_note_en="No oven? Cook it in a pan with a lid.",
              tips_en=["Use soft butter."])
    rows = {i["id"]: i for i in si["ingredients"]}
    rows["butter"].update(name_en="Butter", amount_en="140 g (about 10 tbsp)", note_en="Soften it")
    rows["parsley"].update(name_en="Parsley", amount_en="2 tbsp", substitute_en="Coriander leaves")
    si["steps"] = [{"n": 1, "text_si": "x", "text_en": "Heat the oven to about 175°C."},
                   {"n": 2, "text_si": "x", "text_en": "Mix 140 g butter with the garlic.", "cue_en": "A smooth paste"},
                   {"n": 3, "text_si": "x", "text_en": "Bake for about 10 minutes at 180°C."}]
    return r


def test_mirror_is_preferred_when_present():
    v = english_view(_mirrored())
    assert v["mirrored"] is True
    assert (v["title"], v["summary"], v["time"]) == ("Garlic bread", "Soft bread with garlic butter.", "About 25 minutes")
    assert v["equipment"] == ["Oven", "Baking tray"] and v["kitchen_note"].startswith("No oven")
    assert v["kitchen_note_si"].startswith("ඕවන්")
    rows = {i["id"]: i for i in v["ingredients"]}
    assert rows["butter"]["name"] == "Butter" and rows["butter"]["amount"] == "140 g (about 10 tbsp)"
    assert rows["butter"]["note"] == "Soften it" and rows["butter"]["note_si"] == "මෘදු කරගන්න"
    assert rows["parsley"]["substitute"] == "Coriander leaves" and rows["parsley"]["substitute_si"] == "කොත්තමල්ලි කොළ"
    assert rows["garlic"]["name"] == "garlic cloves, minced" and rows["garlic"]["amount"] == "4 cloves"  # no mirror: fallback
    s1, s2, _ = v["steps"]
    assert s1["text"] == "Heat the oven to about 175°C." and s1["temp_c"] == 175 and s1["temp_estimated"] is True
    assert s2["cue"] == "A smooth paste"


def test_without_the_mirror_the_view_is_unchanged():
    v = english_view(RECIPE)
    assert v["mirrored"] is False and v["time"] is None and v["kitchen_note"] is None
    assert v["title"] == "Garlic bread" and v["steps"][0]["text"] == "Preheat the oven to 350F."
    assert all(i["substitute"] is None and i["note"] is None for i in v["ingredients"])
    assert v["equipment"] == ["oven", "baking sheet"] and v["tips"] == ["Use soft butter."]
