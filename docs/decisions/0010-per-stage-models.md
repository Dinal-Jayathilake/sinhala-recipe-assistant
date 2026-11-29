---
status: accepted
date: 2026-11-29
---
# A model per stage, chosen by benchmark

## Context and Problem Statement
Every stage ran on gemini-3.8-flash, and one video took 89–186 s end to end. The question was whether the largest, most capable model is worth it, and whether a different model per stage gives a better mix of speed, quality and cost. On 29 Nov we also found that gemini-3.8-flash-tts allows only 100 requests a day on our Tier 1 key, shared with the live app. That is about 7 recipes a day at 14 clips each.

## Considered Options
* Keep gemini-3.8-flash everywhere
* The largest model (gemini-4-argon) everywhere
* The fastest models (3.5-flash / 3.5-flash-lite) everywhere
* A model and thinking level per stage, chosen by a benchmark on the 5 test videos (`bench/`, `bench/REPORT.md`)

## Decision Outcome
Chosen option: "A model per stage", because the stages need different things and the benchmark measured each one separately.

* **Extract: gemini-3.8-flash (default thinking).** It got the best judged score of the flash models (8.8/10 against 7.4 for 3.5-flash and 8.0 at low thinking). 3.5-flash is twice as fast (18 s against 34 s) but got servings and amounts wrong more often, and errors here carry into every later stage. 4-argon was no better (7.3) and costs about 5 times as much. 3.5-flash-lite scored 4.6.
* **Adapt: gemini-4-hydrogen, then 3.8-flash.** The independent judge (gemini-3.1-pro-preview, blind) rated it 9.3/10 against 8.3 for 3.8-flash on the same 3 videos. The second judge (4-hydrogen, whose score of its own output is dropped) also ranked the Gemini 4 outputs above 3.8-flash. It also passed the automatic checks on the first try in 5 of 6 runs, while 3.8-flash needed a 37–64 s fix round in 10 of 18 runs. The adapt stage costs about USD 0.06 more per recipe. 4-argon scored about the same (9.0), was slower (up to 128 s) and costs twice as much again, so the largest model isn't justified here either. 3.5-flash made serious word errors ("ball" for bowl, "flowerpot" for pot); 3.5-flash-lite failed the checks in 3 of 5 recipes even after 2 fix rounds.
* **Fix rounds: low thinking.** A fix round only corrects the listed problems. At low thinking, 5 of 5 fix rounds (4 on 3.8-flash, 1 on 4-hydrogen) fixed everything in one round, in 26–33 s instead of 37–52 s.
* **Q&A: gemini-3.8-flash, low thinking.** Answers took 5.2 s at the median instead of 9.8 s, with the same judged quality (9.0 against 9.2). `scale_recipe` was still called for every "for N people" question, with the right amounts.
* **TTS: gemini-3.8-flash-tts, then 3.1-flash-tts-preview, 2.5-flash-preview-tts, 2.5-pro-preview-tts.** Each model has its own daily quota, so a longer chain means more recipes a day. A per-day 429 now moves to the next model at once and skips the exhausted model until its quota resets; before, it retried with 10 s × attempt backoffs, which added about 70 s live. gemini-3.8-flash-lite-tts is about 2 times faster, but in 1 of 3 test clips it read a different text, so it is left out.
* Every stage can still be changed without a code change (`EXTRACT_MODELS`, `ADAPT_MODELS`, `QA_MODELS`, `TTS_MODELS`, `*_THINKING`, more specific names like `TTS_QA_MODELS` first). `TEXT_MODELS` still works.

### Consequences
* Good, because the text stages get faster: 78 s against 96 s on average for the same three recipes (62–102 s against 62–115 s), and the whole recipe is projected at 126 s against 145 s (see REPORT.md, End to end).
* Good, because the recipe the chef reads is judged better, and Q&A answers arrive in about half the time.
* Good, because a TTS quota running out no longer stalls a recipe, and the chain gives up to about 4 times the daily TTS capacity, if the fallback models' unpublished quotas are similar to the primary's.
* Bad, because a recipe costs about USD 0.06 more (adapt on 4-hydrogen): USD 0.17–0.25 instead of 0.10–0.16 for the same three recipes. The cheaper alternative is `ADAPT_MODELS=gemini-3.8-flash,gemini-3.7-flash`, which keeps the other changes.
* Bad, because the LLM judges are only a proxy for Sinhala quality, and 4-hydrogen was judged on only 3 recipes (6 runs in all). Mitigation: a native Sinhala speaker read `bench/side_by_side.md` (blind); see the confirmation below. To go back to Flash, set `ADAPT_MODELS=gemini-3.8-flash,gemini-3.7-flash`.
* Bad, because a fallback TTS model may sound different from the primary within one recipe once the primary's quota runs out.

### Confirmation
`python3 -m pytest -q tests` covers the stage-to-setting mapping and the 429 handling offline. Rerun `bench/` after any model or prompt change; REPORT.md lists the commands.

## More Information
Combining several steps into one TTS request (to save quota), with the audio split at the pauses, was tested and rejected. The model doesn't pause longer between steps than between sentences, so the cuts fell mid-step in 2 of 2 groups. More TTS workers weren't tested on gemini-3.8-flash-tts because of its daily quota, so `TTS_WORKERS` stays at 3.

## Confirmation, 29 Nov 2026
A native Sinhala speaker read the blind side-by-side and found every version usable. Comparing speed and cost, the measured choices for the Sinhala step were:

| Adapt model | Mean time (3 recipes) | USD per whole recipe | Judged /10 | Notes |
|---|---|---|---|---|
| gemini-3.5-flash | 32 s | ~0.13 | 4.7 | word slips: "ලොකු බෝලයකට" (ball) for bowl, "පෝච්චියට" (flowerpot) for pot; passes checks first time less often |
| gemini-3.8-flash (previous default) | 63 s | ~0.13 | 8.3 | often needs a 37–64 s fix round |
| **gemini-4-hydrogen** | 50 s | ~0.20 | 9.3 | passed checks first time in 5 of 6 runs |
| gemini-3.5-flash-lite | 26 s | ~0.13 | not judged | failed the checks on 3 of 5 recipes even after 2 fix rounds |

We chose **gemini-4-hydrogen**: the chef cooks from these words, and it is also faster than the previous default. Raw runs, judge outputs and spend are in `bench/results/`; `bench/REPORT.md` has the method and every table.

