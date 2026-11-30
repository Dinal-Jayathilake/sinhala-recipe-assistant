"""Fast, offline tests for the deterministic parts: conversion, Sinhala numbers, quality checks, scaling."""
from types import SimpleNamespace as NS

from app import checks
from app.numbers_si import spell_out
from app.qa import make_scaler
from app.schemas import Extraction, Ingredient, IngredientSi, RecipeSi, Step, StepSi
from app.units import best_metric, conversion_table, f_to_c, frac, nice


# ---------- units ----------

def ing(**kw):
    base = dict(quantity=None, unit=None, grams=None, is_liquid=False)
    base.update(kw)
    return NS(**base)


def test_f_to_c_rounds_like_an_oven_dial():
    assert f_to_c(350) == 175
    assert f_to_c(425) == 220


def test_spoons_stay_spoons_but_lots_of_butter_is_weighed():
    assert best_metric(ing(quantity=0.25, unit="tsp")) == (0.25, "tsp")
    assert best_metric(ing(quantity=10, unit="Tbsp", grams=141)) == (141, "g")


def test_cups_of_solids_go_to_grams_and_liquids_to_ml():
    assert best_metric(ing(quantity=0.25, unit="cup", grams=22.5)) == (22, "g")
    assert best_metric(ing(quantity=1, unit="cup", is_liquid=True)) == (240, "ml")


def test_nice_rounding_and_fractions():
    assert nice(141, "g") == (140, "g")
    assert nice(1500, "ml") == (1.5, "l")
    assert frac(0.5) == "1/2" and frac(1.5) == "1 1/2" and frac(2.0) == "2"


# ---------- Sinhala numbers for speech ----------

def test_spell_out_keeps_case_endings():
    assert spell_out("විනාඩි 5ක්") == "විනාඩි පහක්"
    assert spell_out("ග්‍රෑම් 140ක්") == "ග්‍රෑම් එකසිය හතළිහක්"
    assert spell_out("තේ හැඳි 1/4ක්") == "තේ හැඳි කාලක්"
    assert spell_out("මේස හැඳි 1 1/2ක්") == "මේස හැඳි එකහමාරක්"


def test_spell_out_temperature_matches_written_number():
    # The bug this prevents: text said 176°C, speech said "160".
    assert "එකසිය හැත්තෑ හය" in spell_out("176°C ට")


# ---------- quality checks ----------

def recipe_si(title="ගාලික් බ්‍රෙඩ්", step_text="ඕවන් එක 175°C ට රත් කරන්න.", step_speech="ඕවන් එක අංශක 175ට රත් කරන්න.",
              amount="ග්‍රෑම් 140 (මේස හැඳි 10ක් පමණ)", q=140):
    return RecipeSi(
        title_si=title, summary_si="රසවත් පාන්", intro_speech_si="අද අපි හදන්නේ ගාලික් බ්‍රෙඩ්",
        ingredients=[IngredientSi(id="butter", name_si="බටර්", quantity_metric=q, unit_metric="g", amount_si=amount, estimated=False)],
        equipment_si=["ඕවන් එක"], steps=[StepSi(n=1, text_si=step_text, speech_si=step_speech)])


def extraction():
    return Extraction(
        is_recipe=True, title="Garlic bread", dish_summary="x", servings=6,
        ingredients=[Ingredient(id="butter", name="butter", quantity=10, quantity_text="10 tbsp", unit="tbsp",
                                source="on_screen", grams=141)],
        equipment=["oven"], steps=[Step(n=1, text="Preheat to 350F", ingredient_ids=["butter"], temperature_f=350)])


def test_fahrenheit_wins_when_the_extractor_fills_both():
    # Seen on the roast chicken video: 425 F came back with an unrounded 218 C next to it.
    e = extraction()
    e.steps[0].temperature_f, e.steps[0].temperature_c = 425, 218
    assert conversion_table(e)["step_temperatures_c"] == {1: 220}


def test_clean_recipe_passes_all_checks():
    e = extraction()
    assert checks.run_all(e, recipe_si(), conversion_table(e)) == []


def test_an_onion_written_as_garlic_is_caught():
    e, r = extraction(), recipe_si()
    e.ingredients[0].name, r.ingredients[0].name_si = "white onion", "සුදු ලූනු ගෙඩි"
    assert any("garlic" in p for p in checks.check_terms(e, r))
    r.ingredients[0].name_si = "ලොකු ලූනු"
    assert checks.check_terms(e, r) == []
    e.ingredients[0].name, r.ingredients[0].name_si = "garlic", "සුදු ලූනු"
    assert checks.check_terms(e, r) == []


def test_foreign_script_and_latin_words_are_caught():
    probs = checks.check_script(recipe_si(title="హమ్మస් hummus"))
    assert any("Telugu" in p for p in probs) and any("hummus" in p for p in probs)


def test_doubled_vowel_sign_is_caught():
    assert checks.check_script(recipe_si(title="ලුුණු"))


def test_wrong_amount_and_mismatched_speech_are_caught():
    e = extraction()
    table = conversion_table(e)
    assert checks.check_numbers(recipe_si(amount="ග්‍රෑම් 104", q=104), table)
    assert checks.check_speech_numbers(recipe_si(step_speech="ඕවන් එක අංශක 160ට රත් කරන්න."))


# ---------- scaling ----------

def test_scale_recipe_is_arithmetic_not_guesswork():
    r = {"english": {"servings": 6}, "sinhala": {"ingredients": [
        {"name_si": "කඩල", "quantity_metric": 250, "unit_metric": "g", "amount_si": "ග්‍රෑම් 250"},
        {"name_si": "වතුර", "quantity_metric": 1, "unit_metric": "l", "amount_si": "ලීටර් 1"},
        {"name_si": "සෝඩා", "quantity_metric": 0.5, "unit_metric": "tsp", "amount_si": "තේ හැඳි 1/2"}]}}
    out = make_scaler(r)(12)
    amounts = [row["amount"] for row in out["ingredients"]]
    assert amounts == ["ග්‍රෑම් 500", "ලීටර් 2", "තේ හැඳි 1"]


# ---------- step temperatures and times the video never gave ----------

def test_step_flags_mark_guessed_temperatures_and_times():
    from app.units import step_flags
    e = extraction()
    e.steps[0].temperature_c, e.steps[0].temperature_estimated = 176, True  # both filled: °F wins, rounded to 5
    e.steps.append(Step(n=2, text="Bake", temperature_c=180, duration_minutes=10, duration_estimated=True))
    flags = step_flags({"english": e.model_dump(mode="json")})
    assert flags[1] == {"temp_c": 175, "temp_estimated": True, "duration_minutes": None, "duration_estimated": False}
    assert flags[2] == {"temp_c": 180, "temp_estimated": False, "duration_minutes": 10.0, "duration_estimated": True}
    assert conversion_table(e)["step_temperatures_c"] == {1: 175, 2: 180}  # same numbers the checks use


def test_old_recipes_without_the_flags_read_as_not_estimated():
    from app.units import step_flags
    old = {"english": {"steps": [{"n": 1, "text": "Preheat", "temperature_f": 425, "temperature_c": 218},
                                 {"n": 2, "text": "Stir", "duration_minutes": 2}]}}
    assert step_flags(old) == {
        1: {"temp_c": 220, "temp_estimated": False, "duration_minutes": None, "duration_estimated": False},
        2: {"temp_c": None, "temp_estimated": False, "duration_minutes": 2.0, "duration_estimated": False}}
    assert step_flags({}) == {}
    s = Step.model_validate(old["english"]["steps"][0])
    assert s.temperature_estimated is False and s.duration_estimated is False


def test_an_approximate_temperature_still_passes_the_number_check():
    e = extraction()
    e.steps[0].temperature_estimated = True
    r = recipe_si(step_text="ඕවන් එක 175°C පමණ ට රත් කරන්න.", step_speech="ඕවන් එක අංශක 175ක් පමණට රත් කරන්න.")
    assert checks.run_all(e, r, conversion_table(e)) == []


# ---------- English mirror fields ----------

def test_recipe_without_any_english_mirror_still_validates_and_passes():
    e = extraction()
    old = recipe_si().model_dump()
    for k in [k for k in old if k.endswith("_en")]:
        del old[k]
    for part in old["ingredients"] + old["steps"]:
        for k in [k for k in part if k.endswith("_en")]:
            del part[k]
    r = RecipeSi.model_validate(old)
    assert r.title_en == "" and r.steps[0].text_en == "" and r.ingredients[0].amount_en == ""
    assert checks.run_all(e, r, conversion_table(e)) == []


def test_script_check_ignores_english_mirror_fields():
    r = recipe_si()
    r.title_en, r.summary_en, r.tips_en, r.equipment_en = "Garlic bread", "Bread", ["Use soft butter"], ["Oven"]
    r.kitchen_note_en, r.time_en = "No oven? Use a pan.", "25 minutes"
    r.ingredients[0].name_en, r.ingredients[0].amount_en = "Butter", "140 g (about 10 tbsp)"
    r.ingredients[0].substitute_en, r.ingredients[0].note_en = "Margarine", "Softened"
    r.steps[0].text_en, r.steps[0].cue_en = "Heat the oven to 175°C.", "Hot"
    assert checks.check_script(r) == []
    e = extraction()
    assert checks.run_all(e, r, conversion_table(e)) == []


def test_english_mirror_numbers_must_match_the_sinhala_step():
    r = recipe_si()
    assert checks.check_english_mirror(r) == []  # no mirror at all: nothing to say
    r.steps[0].text_en = "Heat the oven to 175 degrees C."  # unit letters differ: fine
    assert checks.check_english_mirror(r) == []
    r.steps[0].text_en = "Heat the oven to 350°F."
    assert any("step 1" in p and "350" in p for p in checks.check_english_mirror(r))
    r.steps[0].text_en = "Heat the oven to 175°C (about 350°F)."  # brackets are asides
    assert checks.check_english_mirror(r) == []


def test_missing_english_step_is_reported_only_once_the_mirror_has_started():
    r = recipe_si()
    r.steps.append(StepSi(n=2, text_si="ග්‍රෑම් 140 බටර් දාන්න.", speech_si="ග්‍රෑම් 140ක් බටර් දාන්න."))
    assert checks.check_english_mirror(r) == []
    r.steps[0].text_en = "Heat the oven to 175°C."
    probs = checks.check_english_mirror(r)
    assert len(probs) == 1 and "step 2" in probs[0] and "missing" in probs[0]
