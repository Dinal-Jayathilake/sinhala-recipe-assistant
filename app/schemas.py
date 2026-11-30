"""Data shapes for each pipeline stage. These double as Gemini response schemas."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------- Stage 1: English extraction (source of truth) ----------

class Source(str, Enum):
    spoken = "spoken"
    on_screen = "on_screen"
    description = "description"
    estimated = "estimated"


class Ingredient(BaseModel):
    id: str = Field(description="short snake_case id, unique, e.g. 'garlic' or 'butter_2'")
    name: str = Field(description="ingredient name in English as used in the video")
    quantity: Optional[float] = Field(None, description="numeric amount for the servings stated; null only if truly 'to taste'")
    quantity_text: str = Field(description="amount exactly as the video gives it, e.g. '1 1/2 cups', 'a pinch', or 'not stated'")
    unit: Optional[str] = Field(None, description="unit as in the video: cup, tbsp, tsp, oz, lb, g, ml, clove, piece, pinch, etc.")
    source: Source = Field(description="where the amount came from; 'estimated' if the video never gave one and you estimated it")
    grams: Optional[float] = Field(None, description="weight in grams if the video shows it; otherwise, for solids measured by volume or spoons (flour, cheese, butter, sugar), your best estimate; null for liquids and counted items")
    is_liquid: bool = Field(False, description="true for water, milk, oil, stock, vinegar, juice etc.")
    prep: Optional[str] = Field(None, description="preparation, e.g. 'finely chopped'")
    optional: bool = False
    group: Optional[str] = Field(None, description="component it belongs to, e.g. 'sauce', 'topping'; null if single component")


class Step(BaseModel):
    n: int
    text: str = Field(description="one clear action in English, with its amounts restated")
    ingredient_ids: list[str] = Field(default_factory=list, description="ids of ingredients used in this step")
    duration_minutes: Optional[float] = None
    duration_estimated: bool = Field(False, description="true when the video neither says nor shows this step's time "
                                     "and duration_minutes is a typical value you supplied; false when the video gives it")
    temperature_f: Optional[float] = Field(None, description="oven/oil temperature in Fahrenheit if given in F")
    temperature_c: Optional[float] = Field(None, description="temperature in Celsius if given in C")
    temperature_estimated: bool = Field(False, description="true when the video neither says nor shows this step's "
                                        "temperature and you supplied a typical one; false when the video gives it")
    heat_level: Optional[str] = Field(None, description="stovetop heat: low, medium-low, medium, medium-high, high")
    visual_cue: Optional[str] = Field(None, description="how to tell it is done, as shown or said in the video")


class Extraction(BaseModel):
    is_recipe: bool = Field(description="false if the video is not a cooking recipe")
    title: str
    dish_summary: str = Field(description="one sentence: what the dish is and how it's eaten")
    servings: Optional[int] = Field(None, description="servings stated; else your best estimate")
    servings_estimated: bool = False
    total_minutes: Optional[int] = None
    ingredients: list[Ingredient]
    equipment: list[str]
    steps: list[Step]
    tips: list[str] = Field(default_factory=list, description="useful tips said in the video that help the cook")
    left_out: list[str] = Field(default_factory=list, description="things in the video deliberately not included: sponsor talk, optional variations, unrelated chatter")
    gaps: list[str] = Field(default_factory=list, description="things the video does not say that a cook would need (and what you assumed)")


# ---------- Stage 2: Sinhala adaptation ----------

# The *_en fields mirror the Sinhala ones (ADR-0015 update): optional, so recipes stored before them still load.
EN = "Faithful English translation of the Sinhala field beside it, for readers who can't read Sinhala, not for the cook"

class IngredientSi(BaseModel):
    id: str = Field(description="same id as the English ingredient")
    name_si: str = Field(description="ingredient name a Sri Lankan cook would use, in Sinhala script")
    quantity_metric: Optional[float] = Field(None, description="the number from the provided conversion (g, ml, spoons or count)")
    unit_metric: Optional[str] = Field(None, description="the unit from the provided conversion: g, ml, tbsp, tsp, or count")
    amount_si: str = Field(description="amount as written for the cook, number in DIGITS, e.g. 'ග්‍රෑම් 140 (මේස හැඳි 10)', 'තේ හැඳි 1/4', 'බික් 4'")
    substitute_si: Optional[str] = Field(None, description="if not easily found in Sri Lanka: what to use instead, in Sinhala")
    note_si: Optional[str] = Field(None, description="prep or other short note in Sinhala")
    estimated: bool = Field(description="true if the video never gave this amount")
    name_en: str = Field("", description=f"{EN}: name_si as a plain English ingredient name")
    amount_en: str = Field("", description=f"{EN}: amount_si in English, same numbers and metric units, "
                           "e.g. '140 g (about 10 tbsp)', '4 cloves'")
    substitute_en: Optional[str] = Field(None, description=f"{EN}: substitute_si")
    note_en: Optional[str] = Field(None, description=f"{EN}: note_si")


class StepSi(BaseModel):
    n: int
    text_si: str = Field(description="the step written for reading, in Sinhala")
    speech_si: str = Field(description="the same step written to be read aloud: short sentences; numbers as digits with the unit word before them (ග්‍රෑම් 140, විනාඩි 5ක්, අංශක 180ට)")
    duration_minutes: Optional[float] = None
    cue_si: Optional[str] = Field(None, description="how to tell it's done, in Sinhala")
    text_en: str = Field("", description=f"{EN}: text_si, with the same actions, metric numbers, °C and warnings")
    cue_en: Optional[str] = Field(None, description=f"{EN}: cue_si")


class RecipeSi(BaseModel):
    title_si: str
    summary_si: str = Field(description="one or two sentences in Sinhala: what the dish is")
    servings: Optional[int] = None
    time_si: Optional[str] = None
    ingredients: list[IngredientSi]
    equipment_si: list[str]
    kitchen_note_si: Optional[str] = Field(None, description="e.g. how to do it without an oven, in Sinhala")
    steps: list[StepSi]
    tips_si: list[str] = Field(default_factory=list)
    intro_speech_si: str = Field(description="spoken intro + ingredient list to be read aloud; numbers as digits")
    title_en: str = Field("", description=f"{EN}: title_si")
    summary_en: str = Field("", description=f"{EN}: summary_si")
    time_en: Optional[str] = Field(None, description=f"{EN}: time_si")
    equipment_en: list[str] = Field(default_factory=list, description=f"{EN}: equipment_si, item for item")
    kitchen_note_en: Optional[str] = Field(None, description=f"{EN}: kitchen_note_si")
    tips_en: list[str] = Field(default_factory=list, description=f"{EN}: tips_si, item for item")
