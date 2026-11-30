---
status: accepted
date: 2026-11-30
---
# An English view of the recipe, and marking guessed step temperatures and times

## Context and Problem Statement
Two gaps showed up in testing.

1. People who check recipes before sharing them often can't read Sinhala, so they couldn't verify what the cook would see: which amounts, which order, which substitutes.
2. For one video the extractor filled a step with 350 °F / 180 °C although nobody in the video says a temperature. Ingredients already record where an amount came from (`source`, `estimated`); steps had nothing, so a guessed temperature or time looked as certain as a stated one, in English and in Sinhala.

## Considered Options
* Translate the Sinhala recipe back into English with another model call
* Build the English view from data already stored: the English extraction for words, the Sinhala side's metric values for amounts
* For guessed values: drop any temperature or time the video doesn't give
* For guessed values: keep them, flagged per step, and say "about" wherever they are shown

## Decision Outcome
Chosen option: "Build the English view from stored data" and "keep guessed values, flagged".

**English view.** `app/english.py: english_view(recipe)` is a pure function, registered as a Jinja global. Ingredients follow the Sinhala recipe's order and are matched by id. Each amount is built from the Sinhala side's `quantity_metric` and `unit_metric` (formatted with `units.frac` and `units.nice`), so it shows the numbers the cook sees ("140 g", "1 1/4 kg", "1/4 tsp", "4"), with the video's own wording kept beside it. Where there is no metric value, the video's wording is the amount. Substitutes, ingredient notes and the no-oven note stay in Sinhala, since they exist only there. No model call, so there is nothing to pay for and nothing new that can drift.

**Guessed temperatures and times.** `Step` gains `temperature_estimated` and `duration_estimated` (default false). The extraction prompt asks for them to be set honestly and never to present a guess as stated; the adaptation prompt words a flagged value as approximate in Sinhala ("180°C පමණ") while keeping the number exactly, so the existing number checks still hold. `units.step_flags(recipe)` gives the page each step's °C (Fahrenheit first, rounded to 5, as the checks use), time and both flags.

### Consequences
* Good, because a tester can check every amount and step in English against what the cook sees, at no cost.
* Good, because a guessed oven temperature or time is now visibly "about", in both languages.
* Bad, because the flags depend on the extractor being honest; a confident guess with the flag left false still looks stated. The prompt asks for it, nothing checks it.
* Bad, because the English step text is the extractor's own and may still show its unrounded Celsius (176 °C) where `temp_c` says 175.
* Neutral: recipes stored before this have no flags; they read as false (not known to be a guess), and the English view still renders them.

## Update, 30 Nov 2026: English mirror from the same adapt call
The English view showed the extracted English (cups, °F, the video's wording) and had no English for what only the Sinhala step adds (substitutes, notes, the no-oven kitchen note). `RecipeSi` now carries optional `*_en` fields beside the Sinhala ones (`title_en`, `summary_en`, `time_en`, `equipment_en`, `kitchen_note_en`, `tips_en`; per ingredient `name_en`, `amount_en`, `substitute_en`, `note_en`; per step `text_en`, `cue_en`), written by the same adapt call as a faithful translation of what the cook reads: same metric numbers and °C, same substitutes and warnings. The Q&A answer gains `question_en` the same way. There is no extra model invocation; the cost is more output tokens on each adapt call (roughly the English length of the recipe again) and a few on each answer.

* The script check never looks at `*_en` fields. `checks.check_english_mirror` requires each step's `text_en` to carry the same numbers as `text_si` (brackets ignored as in the speech check), and flags a missing `text_en` only once some other step has one.
* `english_view` prefers the mirror and sets `mirrored`; recipes made before it have no `*_en` fields, still load, and fall back to the extracted English until they are made again. Counted items now fall back to the video's wording ("4 cloves"), not a bare "4".
