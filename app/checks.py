"""Automatic quality guards (ADR-0004). Each returns a list of human-readable problems; empty = pass."""
from __future__ import annotations

import re
import unicodedata

from .schemas import Extraction, RecipeSi

SINHALA = (0x0D80, 0x0DFF)
ZW = {0x200C, 0x200D}  # ZWNJ / ZWJ are needed for Sinhala conjuncts (e.g. ශ්‍රී)
ALLOWED_LATIN_TOKENS = {"g", "kg", "ml", "l", "c", "cm", "mm"}
# Sinhala dependent vowel signs and virama; the same sign twice in a row is a corruption (e.g. ලුුණු)
SIGNS = set(chr(c) for c in range(0x0DCA, 0x0DF4))
ALLOWED_SYMBOLS = set(" \n\t.,;:!?()[]-–—/'\"%°+×x*~&‘’“”…½¼¾⅓⅔⅛")


def _sinhala_strings(r: RecipeSi):
    """The cook-facing Sinhala fields only. The *_en mirror fields are English by design and never listed here."""
    yield "title_si", r.title_si
    yield "summary_si", r.summary_si
    yield "intro_speech_si", r.intro_speech_si
    if r.time_si:
        yield "time_si", r.time_si
    if r.kitchen_note_si:
        yield "kitchen_note_si", r.kitchen_note_si
    for i in r.ingredients:
        yield f"ingredient {i.id}.name_si", i.name_si
        yield f"ingredient {i.id}.amount_si", i.amount_si
        if i.substitute_si:
            yield f"ingredient {i.id}.substitute_si", i.substitute_si
        if i.note_si:
            yield f"ingredient {i.id}.note_si", i.note_si
    for e in r.equipment_si:
        yield "equipment_si", e
    for s in r.steps:
        yield f"step {s.n}.text_si", s.text_si
        yield f"step {s.n}.speech_si", s.speech_si
        if s.cue_si:
            yield f"step {s.n}.cue_si", s.cue_si
    for t in r.tips_si:
        yield "tips_si", t


def script_problems(text: str) -> set[str]:
    """What in this text isn't Sinhala: letters of other scripts, Latin words other than units, stray symbols such as
    braces, and doubled vowel signs. Empty = clean."""
    bad = set()
    for ch in text:
        cp = ord(ch)
        if SINHALA[0] <= cp <= SINHALA[1] or cp in ZW or ch.isdigit() and ch.isascii() or ch in ALLOWED_SYMBOLS:
            continue
        if ch.isascii() and ch.isalpha():
            continue  # Latin handled per token below
        bad.add(ch)
    for tok in re.findall(r"[A-Za-z]+", text):
        if tok.lower() not in ALLOWED_LATIN_TOKENS:
            bad.add(tok)
    for a, b in zip(text, text[1:]):
        if a == b and a in SIGNS:
            bad.add(f"doubled vowel sign {a}{b}")
    return bad


def describe(bad: set[str]) -> str:
    return ", ".join(sorted(f"'{b}' ({_script_name(b)})" for b in bad))


def check_script(r: RecipeSi) -> list[str]:
    """Only Sinhala letters, digits, punctuation and a few unit abbreviations are allowed."""
    problems = []
    for field, text in _sinhala_strings(r):
        bad = script_problems(text)
        if bad:
            problems.append(f"{field}: non-Sinhala text {describe(bad)} in: {text[:80]}")
    return problems


def _script_name(s: str) -> str:
    if s.startswith("doubled"):
        return "typo"
    if len(s) > 1:
        return "Latin word"
    try:
        return unicodedata.name(s).split(" ")[0].title()
    except ValueError:
        return f"U+{ord(s):04X}"


def check_speech_numbers(r: RecipeSi) -> list[str]:
    """Each step's spoken script must contain the same numbers as its written text (they're spelled out later)."""
    out = []
    for s in r.steps:
        text_all = set(_numbers_in(s.text_si))
        text_main = set(_numbers_in(re.sub(r"\([^)]*\)", "", s.text_si)))
        speech = set(_numbers_in(s.speech_si))
        wrong, missing = speech - text_all, text_main - speech
        if wrong or missing:
            out.append(f"step {s.n}: speech_si must say the same numbers as text_si, as digits "
                       f"(in speech but not text: {sorted(wrong)}; in text but not speech: {sorted(missing)})")
    return out


def _no_brackets(text: str) -> str:
    return re.sub(r"\([^)]*\)", "", text)


def check_english_mirror(r: RecipeSi) -> list[str]:
    """Each step's English mirror (text_en) must carry the same numbers as text_si; units don't matter. A missing
    text_en is reported only once the model has started filling them (some other step has one)."""
    if not any((s.text_en or "").strip() for s in r.steps):
        return []
    out = []
    for s in r.steps:
        if not (s.text_en or "").strip():
            out.append(f"step {s.n}: text_en is missing; write a faithful English translation of text_si")
            continue
        # asides in brackets ("(about 10 tbsp)") may be kept or dropped on either side, as in check_speech_numbers
        si_all, si_main = set(_numbers_in(s.text_si)), set(_numbers_in(_no_brackets(s.text_si)))
        en_all, en_main = set(_numbers_in(s.text_en)), set(_numbers_in(_no_brackets(s.text_en)))
        extra, missing = en_main - si_all, si_main - en_all
        if extra or missing:
            out.append(f"step {s.n}: text_en must say the same numbers as text_si "
                       f"(in text_en only: {sorted(extra)}; in text_si only: {sorted(missing)})")
    return out


def check_structure(e: Extraction, r: RecipeSi) -> list[str]:
    out = []
    e_ids = [i.id for i in e.ingredients]
    r_ids = [i.id for i in r.ingredients]
    missing = set(e_ids) - set(r_ids)
    extra = set(r_ids) - set(e_ids)
    if missing:
        out.append(f"Sinhala recipe is missing ingredients: {sorted(missing)}")
    if extra:
        out.append(f"Sinhala recipe has unknown ingredient ids: {sorted(extra)}")
    if [s.n for s in r.steps] != [s.n for s in e.steps]:
        out.append(f"step numbers differ: English {[s.n for s in e.steps]} vs Sinhala {[s.n for s in r.steps]}")
    return out


def check_extraction(e: Extraction) -> list[str]:
    """Every ingredient is used somewhere; every step id refers to a real ingredient."""
    out = []
    ids = {i.id for i in e.ingredients}
    used = {iid for s in e.steps for iid in s.ingredient_ids}
    for i in e.ingredients:
        if i.id not in used:
            out.append(f"ingredient '{i.id}' is never used in a step")
    for s in e.steps:
        for iid in s.ingredient_ids:
            if iid not in ids:
                out.append(f"step {s.n} refers to unknown ingredient '{iid}'")
    if not e.steps:
        out.append("no steps")
    return out


def _numbers_in(text: str) -> list[float]:
    """Numbers in text, reading '1 1/2' as 1.5 and '1/4' as 0.25."""
    out = []
    for m in re.finditer(r"(\d+)\s+(\d+)/(\d+)|(\d+)/(\d+)|(\d+(?:\.\d+)?)", text):
        if m.group(1):
            out.append(int(m.group(1)) + int(m.group(2)) / int(m.group(3)))
        elif m.group(4):
            out.append(int(m.group(4)) / int(m.group(5)))
        else:
            out.append(float(m.group(6)))
    return [round(x, 3) for x in out]


def check_numbers(r: RecipeSi, table: dict) -> list[str]:
    """Amounts must use the deterministic conversion and show it in digits; oven temperatures must be in °C."""
    out = []
    conv = table["ingredients"]
    for i in r.ingredients:
        c = conv.get(i.id)
        if not c or c["metric_value"] is None:
            continue
        exp = c["metric_value"]
        if i.quantity_metric is None or abs(i.quantity_metric - exp) > max(0.12 * exp, 0.01):
            out.append(f"ingredient {i.id}: quantity_metric must be {exp:g} ({c['use']}), got {i.quantity_metric}")
        nums = _numbers_in(i.amount_si)
        if not any(abs(n - exp) <= max(0.12 * exp, 0.01) for n in nums):
            out.append(f"ingredient {i.id}: amount_si '{i.amount_si}' must show {c['use']} in digits")
    for n, temp_c in table["step_temperatures_c"].items():
        step = next((s for s in r.steps if s.n == n), None)
        if step and not any(abs(x - temp_c) <= 10 for x in _numbers_in(step.text_si)):
            out.append(f"step {n}: text_si should state {temp_c}°C")
    return out


# English word in the ingredient -> Sinhala that means something else, and what to write instead.
MISLEADING = [("onion", "garlic", "සුදු ලූනු", "an onion is ලොකු ලූනු (or රතු ලූනු for shallots); සුදු ලූනු means garlic")]


def check_terms(e: Extraction, r: RecipeSi) -> list[str]:
    """Names that would make him use the wrong ingredient (a "white onion" written as garlic)."""
    out = []
    names = {i.id: i.name.lower() for i in e.ingredients}
    for i in r.ingredients:
        en = names.get(i.id, "")
        for word, unless, wrong, fix in MISLEADING:
            if word in en and unless not in en and wrong in i.name_si:
                out.append(f"ingredient {i.id} ({en}): name_si '{i.name_si}' is wrong: {fix}")
    return out


def run_all(e: Extraction, r: RecipeSi, table: dict) -> list[str]:
    # check_english_mirror is not here on purpose: the English is for readers who can't read Sinhala, not for the
    # cook, so a slip in it is logged (pipeline.adapt) and never costs a fix round or fails a recipe.
    return (check_structure(e, r) + check_terms(e, r) + check_script(r) + check_speech_numbers(r) +
            check_numbers(r, table))
