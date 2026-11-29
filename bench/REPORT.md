# Model benchmark: which Gemini model for which stage

29 Nov 2026 · 5 test videos · spend USD 5.49 (conservative) out of a USD 6 cap · raw data in `bench/results/`

## The answer

| Stage | Recommended | Thinking | Instead of | Why |
|---|---|---|---|---|
| Extract (watch the video) | **gemini-3.8-flash** → 3.5-flash → 3.7-flash | model default | same | Best judged extraction of all models (8.8/10). 3.5-flash is 2× faster but got servings and amounts wrong more often, and extraction errors carry into every later stage. |
| Adapt (Sinhala) | **gemini-4-hydrogen** → 3.8-flash → 3.7-flash | default; fix rounds `low` | 3.8-flash | The independent judge (3.1-pro) rated it 9.3/10 against 8.3 for 3.8-flash on the same 3 videos. The second judge (4-hydrogen, own score dropped) also put the Gemini 4 outputs above 3.8-flash. It passed the checks first time in 5 of 6 runs; 3.8-flash needed a 37–64 s fix round in 10 of 18 runs (production, unseen and bench). About USD 0.06 more per recipe. |
| Q&A | **gemini-3.8-flash** | **`low`** | default thinking | Same judged quality (9.0 against 9.2), `scale_recipe` still called 2/2, median answer **5.2 s instead of 9.8 s**. |
| TTS | **gemini-3.8-flash-tts** → 3.1-flash-tts-preview → 2.5-flash-preview-tts → 2.5-pro-preview-tts | n/a | 3.8-flash-tts → 3.1-flash-tts-preview | Each model has its own daily quota (100/day for 3.8-flash-tts). A daily-quota 429 now skips to the next model at once instead of waiting up to 60 s per clip. 3.8-flash-lite-tts is 2× faster but read the wrong text in 1 of 3 clips, so it is left out. |

**Is the largest model justified? No.** gemini-4-argon (USD 4/20 per 1M tokens from 1 Dec) was no better than 3.8-flash at extraction (7.3 against 8.7 on the same 3 videos) at 4.7× the cost. For adapt it tied 4-hydrogen (9.0 against 9.3), cost twice as much (USD 0.20 against 0.10 per recipe) and was slower in the worst case (128 s with a fix round). The step up that pays off is a mid-size model for the one stage where language quality matters most, adapt. Every other stage stays on a flash model.

**Headline, same 3 recipes (garlic bread, hummus, aglio e olio):**

| Same 3 recipes, one run each | Baseline (production, all 3.8-flash) | Recommended config |
|---|---|---|
| Text stages (extract + adapt + fix rounds), mean (range) | 96 s (62–115) | **78 s (62–102)**, −19 % |
| Whole recipe with voice, mean (range) | 145 s (89–186) | **126 s (96–146)**, −13 % (projected: new text stages + production's own TTS phase for the same recipe) |
| Fix rounds | 2 of 3 recipes, 37–46 s each | 1 of 3, 26 s |
| USD per recipe, mean (range) | 0.135 (0.10–0.16) | **0.197 (0.17–0.25)**, +0.06 (adapt on 4-hydrogen) |
| Q&A answer, median (6 questions) | 9.8 s | **5.2 s** |
| Sinhala, judged /10 (3.1-pro, blind, 3 bench videos) | 8.3 | **9.3** |

A cheaper alternative is to keep adapt on 3.8-flash with only the new fix-round, Q&A and quota settings: `ADAPT_MODELS=gemini-3.8-flash,gemini-3.7-flash`. That costs the same as today and saves about 15 s per fix round (about 9 s per recipe on average), but keeps today's Sinhala and its fix-round rate. Worth trying next, if hydrogen's Sinhala holds up with a native speaker: **4-hydrogen at low thinking**. Today it writes 10–15k output tokens per recipe against 4–6k for 3.8-flash with the same JSON, so most of that is thinking. Low thinking could roughly halve adapt's 30–40 s. It wasn't tested, for budget reasons.

**The real bottleneck is TTS quota, not latency.** A recipe needs 12–14 TTS requests (intro + one per step) plus one per spoken Q&A answer. gemini-3.8-flash-tts allows **100 requests a day** on Tier 1 (the 429 payload's quotaId `GenerateRequestsPerDayPerProjectPerModel`, quotaValue 100). That is **about 7 recipes a day** on the primary voice. The quota is per model, so the longer fallback chain gives roughly 4× the capacity if the other models' quotas are similar (they aren't published; see Quotas).

## Method

* **Decoupled stages.** Each config ran in its own process with the per-stage env vars this change adds (`EXTRACT_MODELS`, `ADAPT_THINKING`, ...), so the bench exercises the same code path as production (`app.pipeline.extract`, `app.pipeline.adapt` with its real fix loop, `app.qa.answer`, `app.voice.speak`). Code was observed, not changed: check results were logged by wrapping `checks.*`, and tool calls by wrapping `qa.make_scaler`.
* **Extract**: every config on the 5 test videos (the 3 dearest on the 3 shortest videos). Measured: latency, tokens, cost, `check_extraction` on the first answer, schema validity. Quality was measured two ways against production's 3.8-flash output, which is itself a model output and not ground truth. (1) Code: ingredient recall and precision by fuzzy name match, and agreement on the amounts the video stated, after metric conversion (`bench/extract_quality.py`). (2) A blind judge (gemini-3.1-pro-preview, not an extraction candidate) scored all versions of a video side by side from the JSON alone and listed the facts they disagree on (`bench/judge_extract.py`).
* **Adapt**: every config adapted the **same** reference English extraction (`data/review/<vid>.json`), so differences come only from the adapt model. Measured: first-round check problems by kind, fix rounds needed under the real loop, final pass, latency, cost. Quality: two blind judges (gemini-3.1-pro-preview on 5 videos, gemini-4-hydrogen on 3) scored every version of a video together, with random letters. The rubric covered naturalness, fidelity, loanwords, script, local fit, amounts, and an overall score out of 10. **A judge's score of its own model is dropped.** 3.5-flash-lite was not judged because it failed the automatic checks.
* **TTS**: no new calls to gemini-3.8-flash-tts, because its daily quota was used up and is shared with the live app. Its production clips of the same texts (from `data/review`) were reused. 2–3 clips per other model, kept to a minimum for the same reason. Intelligibility was checked by an STT round trip: gemini-3.8-flash transcribes the MP3, and the character error rate is computed against the text that was spoken. A grouped-request experiment was run on 3.8-flash-lite-tts.
* **Q&A**: 6 real Sinhala questions on 3 recipes through `app.qa.answer` (substitute, 10 people, pressure cooker, no oven, 2 people, chicken doneness), blind-judged by gemini-3.1-pro-preview.
* **End to end**: `app.pipeline.run(voice=True)` into a scratch directory with the new defaults, one recipe at a time like the app.
* **Cost** uses the app's `PRICES` (4-argon at the post-30-Nov USD 4/20). Models missing from `PRICES` are marked "unknown" and were budgeted at an assumed high price: USD 1.50/7.50 for flash tiers, 4/20 for Gemini 4 tiers, 1/20 for TTS.

## Extract

| config | videos | p50 s | max s | USD/recipe | check pass 1st | ingr. recall | ingr. precision | stated-qty agreement | judge /10 (3.1-pro, text) |
|---|---|---|---|---|---|---|---|---|---|
| production 3.8-flash (reference) | 5 | 31.9 | 35.7 | 0.041 | 5/5 | - | - | - | 8.6 |
| 3.5-flash-lite | 5 | 10.0 | 10.9 | 0.017 | 5/5 | 0.93 | 0.91 | 0.9 | 4.6 |
| 3.5-flash | 5 | 17.6 | 18.4 | 0.028 | 5/5 | 1.0 | 1.0 | 0.93 | 7.4 |
| 3.8-flash-low | 5 | 29.8 | 33.2 | 0.038 | 5/5 | 0.97 | 0.92 | 0.95 | 8.0 |
| 4-argon | 3 | 34.0 | 36.8 | 0.192 | 3/3 | 0.92 | 1.0 | 0.92 | 7.3 |
| 3.8-flash | 5 | 34.4 | 47.7 | 0.041 | 5/5 | 0.97 | 0.91 | 0.93 | 8.8 |

* All configs returned valid JSON and passed `check_extraction` on the first answer (no `extract-fix` call anywhere).
* By code, the flash models agree with production on 91–100 % of ingredients and 90–95 % of stated amounts. Most "misses" are the same ingredient split by use (salt for the chicken and salt for the vegetables).
* The judge found these differences. 3.5-flash said 1 onion where the video uses a quarter of one, gave wrong servings (6 against 8), and left out peeling the potatoes. 3.8-flash at low thinking dropped step times on aglio e olio (5/10 there, 8–9 elsewhere). 3.5-flash-lite left units out of the ingredient list on 3 of 5 videos. 4-argon left out times and amounts the video never states. A text-only judge may count that as incomplete when it is actually faithful, so 4-argon's 7.3 may understate it slightly. Even so, it is not better than 3.8-flash.
* `media_resolution` LOW (production) against default was not run: the budget went to the adapt judges. Production already uses LOW.

## Adapt

| config | videos | 1st call p50 s | adapt total p50 s | max s | checks pass 1st | fix rounds (mean) | passes in the end | USD/recipe | judge 3.1-pro /10 | judge 4-hydrogen /10 | naturalness /5 | fidelity /5 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| production 3.8-flash (reference) | 5 | 46.3 | 83.0 | 101.9 | 2/5 | 0.6 | 5/5 | 0.042 | 8.4 | 8.0 | 4.2 | 4.2 |
| 3.5-flash | 5 | 21.4 | 36.5 | 41.7 | 1/5 | 0.8 | 5/5 | 0.038 | 5.6 | 5.0 | 3.0 | 3.1 |
| 3.5-flash-lite | 5 | 10.5 | 25.9 | 26.3 | 0/5 | 1.8 | 2/5 | 0.034 |  |  |  |  |
| 3.8-flash | 5 | 47.1 | 54.2 | 99.5 | 3/5 | 0.4 | 5/5 | 0.035 | 8.6 | 7.0 | 4.1 | 4.2 |
| 3.8-flash-low | 5 | 37.7 | 63.5 | 81.9 | 1/5 | 0.8 | 5/5 | 0.037 | 7.4 | 6.7 | 4.0 | 3.8 |
| 4-argon | 3 | 49.1 | 49.1 | 127.7 | 2/3 | 0.33 | 3/3 | 0.201 | 9.0 | 9.0 | 5.0 | 4.7 |
| 4-hydrogen | 3 | 45.4 | 45.4 | 61.5 | 3/3 | 0.0 | 3/3 | 0.099 | 9.3 |  | 5.0 | 4.7 |

Like for like on the three videos where every model ran:

| config (hummus, garlic bread, shakshuka) | adapt mean s | max s | checks pass 1st | USD/recipe | judge 3.1-pro /10 | judge 4-hydrogen /10 |
|---|---|---|---|---|---|---|
| 3.5-flash | 32.4 | 41.7 | 1/3 | 0.035 | 4.7 | 5.0 |
| 3.8-flash | 62.7 | 99.5 | 2/3 | 0.034 | 8.3 | 7.0 |
| 3.8-flash-low | 55.0 | 75.6 | 1/3 | 0.033 | 7.7 | 6.7 |
| 4-argon | 74.5 | 127.7 | 2/3 | 0.201 | 9.0 | 9.0 |
| 4-hydrogen | 49.5 | 61.5 | 3/3 | 0.099 | 9.3 | (own model) |

* What triggers fix rounds (first-round problems, all configs): numbers in `speech_si` that differ from `text_si` (e.g. 3 and 4 written, not spoken), English glosses in brackets ("(Broil)", "(Tongs)", "(Preheat කරන්න)"), and stray letters from other scripts inside Sinhala words (Ethiopic "አል", Tamil "உடனே"). The prompt already forbids all three; the models just slip. 4-hydrogen slipped in 1 of 6 runs (hummus, end to end), and one 26 s fix round at low thinking corrected it. 3.8-flash slipped in 2 of 5 here and in 3 of 5 production runs (and 3 of 3 unseen videos).
* The judges agree on the ranking: 4-argon ≈ 4-hydrogen > 3.8-flash ≈ production > 3.8-flash at low thinking > 3.5-flash. Issues they quoted for 3.8-flash: formal written endings mixed into spoken Sinhala ("දියවී තිබිය යුතුය", "ලැබේ"), "තැටිය" (griddle) for a skillet, and dropped times (3 min butter melt). For 3.5-flash: "බෝලයක්" (a ball) for bowl, "පෝච්චියක්" (flowerpot) for pot, "සීනුවට" (to the bell) for "finely", "තකාලි" misspelt, and 4 tsp of sesame to replace 230 g tahini.
* Low thinking on 3.8-flash for the first round is **not** a win: it is not faster in total (more fix rounds) and the judges scored it lower.

## TTS

| TTS model | clips | step clip p50 s | intro clip s | audio s per s | failures | STT round-trip CER (median) | USD per 1M in/out | Tier 1 requests/day |
|---|---|---|---|---|---|---|---|---|
| gemini-3.8-flash-tts (production clips) | 67 | 6.1 | 13.1 | - | 0 (5 recipes) | 0.044 | 0.50/9.00 | 100/day (429 payload) |
| gemini-3.8-flash-lite-tts | 3 | 3.0 | 6.4 | 5.2 | 0 errors; 1 clip read the wrong text | 0.007 | unknown | 100/day (forum reports) |
| gemini-3.1-flash-tts-preview | 2 | 6.8 |  | 1.8 | 0 errors | 0.02 | 1.00/20.00 | unknown |
| gemini-2.5-flash-preview-tts | 3 | 6.1 | 18.5 | 2.1 | 0 errors | 0.012 | unknown | unknown |
| gemini-2.5-pro-preview-tts | 2 | 12.2 |  | 1.0 | 0 errors | 0.016 | unknown | unknown |

* Production's own 3.8-flash-tts clips have a defect the round trip caught: `EhrK8zwg-88/audio/step-12.mp3` repeats its first sentence and garbles a word ("පොඩ්ඩක් පපුවා ගන්න"). Worth an ear check, and a re-voice after the quota resets.
* gemini-3.8-flash-lite-tts makes audio about 5× faster than real time (step clips about 3 s against 6 s), but its "parmesan" clip read a different recipe ("heat oil, add mustard seeds, curry leaves"). Both STT models agree on that. It is too risky for a cook to rely on, so it stays out of the chain.
* The STT round trip is noisy: it sometimes returns an empty or invented transcript, so the CERs are a rough guide. **The ear test is the real check:** `/mnt/project-files/build/bench/audio/<model>/` has the same texts in every voice.
* **More TTS workers**: not measured. It needs about 14 requests per run on gemini-3.8-flash-tts, whose daily quota was gone and which the live app needs. No 429 of any kind appeared in the 53 TTS requests made here (clips, group test and end-to-end runs, the last with 3 workers). The 429s seen live were most likely the daily cap, not a per-minute one, and the new skip handles those. `TTS_WORKERS` stays at 3. Test 4–6 on a fresh quota day after the review.

### Quotas: requests per recipe, recipes per day (Tier 1)

| Model | Requests/day | Requests/min | Source |
|---|---|---|---|
| gemini-3.8-flash-tts | 100 | unknown | 429 payload (quotaId `GenerateRequestsPerDayPerProjectPerModel`, quotaValue 100) |
| gemini-3.8-flash-lite-tts | 100 (reported) | unknown | Google AI forum reports, Tier 1 and Tier 2 |
| gemini-3.1-flash-tts-preview, 2.5-flash-preview-tts, 2.5-pro-preview-tts | unknown | unknown | not published; AI Studio → Rate limits shows them |
| text models (3.8-flash, 4-hydrogen, 3.1-pro, 4-argon, ...) | unknown, not reached | unknown | no 429 in today's 160+ text calls (73 on 3.8-flash, 22 on 3.5-flash, 18 on 3.1-pro, 12 on 4-hydrogen, 9 on 4-argon) |
| whole project | USD 10 per rolling 10 min (spend limit) | | Gemini API rate-limits page |

The published rate-limits page gives no Tier 1 RPM/RPD numbers ("can be viewed in Google AI Studio"). We didn't spend quota to discover them.

| Per recipe | Requests |
|---|---|
| extract | 1 |
| adapt | 1 + fix rounds (about 0.6 on 3.8-flash, 1 in 6 runs on 4-hydrogen) |
| TTS | 1 intro + 1 per step = **12–14** (5 test videos: 12, 14, 14, 14, 13) |
| each Q&A answer | 1 text (+1 transcription for a voice question, +1 when `scale_recipe` runs) + **1 TTS** |

**Recipes per day** = TTS quota ÷ about 13.5. On gemini-3.8-flash-tts alone: 100 ÷ 13.5 ≈ **7 recipes** (fewer with spoken answers). With the new chain, each fallback model adds its own quota. If those are also 100/day, that is about 29 recipes a day across 4 models, though later recipes use a different TTS model.

Options to cut TTS requests per recipe:

| Option | Requests/recipe | Verdict |
|---|---|---|
| Several steps per request, split the audio at the pauses | 4–5 | **Rejected, measured.** Asked for "[long pause]" between steps, the model paused 0.42 s between steps and 0.38 s between sentences. The cuts fell mid-step in 2 of 2 groups (STT shows step 9's second half in clip 10, and so on). |
| Fallback chain over every working TTS model, skip a model on its daily 429 | 12–14, but spread over 4 quotas | **Recommended, implemented** (`app/gemini.py`). |
| Send spoken Q&A answers to a secondary model: `TTS_QA_MODELS=gemini-3.1-flash-tts-preview,gemini-3.8-flash-tts` | saves 1 primary request per answer | **Recommended for the review day** (env only). It keeps the primary voice for recipes and keeps a recipe's own clips in one voice longer. Needs the ear test of 3.1. |
| One clip per two steps | about 7 | Halves requests, but loses per-step replay (ADR-0005). That's a UI decision, not taken here. |
| Don't re-voice unchanged text (cache by model + voice + text) | 0 on re-runs | Worth doing later in `voice.py`. Not done here, to keep `voice.py` changes to config. |
| Tier 2 | unclear | Forum reports say Tier 2 projects still see 100/day on the 3.8 TTS models. |

## Q&A

| QA config | questions | p50 s | max s | tool used when needed (and only then) | scaled amount right | USD/answer | correct /5 | judge 3.1-pro /10 |
|---|---|---|---|---|---|---|---|---|
| 3.8-flash | 6 | 9.8 | 14.8 | 6/6 | 2/2 | 0.0081 | 5.0 | 9.2 |
| 3.8-flash-low | 6 | 5.2 | 8.2 | 6/6 | 2/2 | 0.0057 | 4.8 | 9.0 |

* Low thinking kept every behaviour that matters: `scale_recipe` was called for both "for N people" questions and for nothing else, the scaled amounts were right (630 g chickpeas for 10, 35 g butter for 2), and the answers were judged the same.
* For the Q&A track: on garlic bread for 2 people, `scale_recipe` returns "0" for the bread and "තේ හැඳි 0" for the salt. Small counts round to zero in `_amount` and `frac`. The model's answer was fine, but the tool output is wrong.

## End to end

| recipe | baseline total s | baseline text s | new text s (extract+adapt) | new fix rounds | new TTS phase s (stand-in model) | projected total s (new text + production TTS phase) | baseline USD | new USD (text + production TTS) | new USD as run (stand-in TTS, assumed price) | new total s as run |
|---|---|---|---|---|---|---|---|---|---|---|
| garlic bread (wBFrmiDDIek) | 89.1 | 62.4 | 69.2 | 0 | 52.1 | 95.9 | 0.0986 | 0.1723 | 0.2093 | 121.3 |
| hummus (Gynu6NydVJQ) | 159.0 | 114.9 | 102.1 | 1 | 79.1 | 146.2 | 0.1476 | 0.2478 | 0.3229 | 181.2 |
| aglio e olio (j1iq2hElcSc) | 186.2 | 112.0 | 62.4 | 0 | 59.2 | 136.6 | 0.1581 | 0.1719 | 0.2164 | 121.6 |

* Text stages in all three runs used the new defaults: 3.8-flash extract, 4-hydrogen adapt, low-thinking fix round. Every recipe passed the checks.
* **TTS here ran on gemini-2.5-flash-preview-tts as a stand-in.** On 29 Nov gemini-3.8-flash-tts had used its 100 requests for the day, and the live app needs the next day's quota. The stand-in is slower: 52–79 s for the TTS phase, against 27–74 s for production on 3.8-flash-tts. So the "as run" totals (121–181 s) overstate the real ones. The projected column swaps in production's measured TTS phase for the same recipe.
* "new USD as run" prices the stand-in TTS at an assumed USD 1/20 (its price is unknown); "new USD" uses production's TTS cost for the same recipe.
* Baseline aglio e olio's 74 s TTS phase is about 40 s longer than its clip times explain (sum/3 ≈ 31 s), which looks like 429 backoffs. The projection keeps it as it was, so that recipe's baseline and projected totals are both about 40 s high. The difference between them still holds.

## Latency wins outside model choice (in the files this track owns)

| Change | Saving | Status |
|---|---|---|
| Daily-quota 429 → next model at once, exhausted model skipped until reset | up to 60 s **per clip** once the primary's quota is used up (was 3 attempts with 10 + 20 + 30 s sleeps, then fallback; this matches the ~70 s seen live) | implemented, tested offline |
| No sleep after the last attempt on a model before falling back | 20 s (text) / 30 s (TTS) per fallback | implemented |
| Per-minute 429 waits the server's `retryDelay` (≤ 30 s) instead of 10 s × attempt | small, avoids over-waiting | implemented |
| Fix rounds at low thinking (`ADAPT_FIX_THINKING=low`) | about 15 s per fix round (26–33 s instead of 37–52 s; 5 of 5 low-thinking fix rounds, 4 on 3.8-flash and 1 on 4-hydrogen, fixed everything in one round) | default |
| Q&A at low thinking (`QA_THINKING=low`) | about 4.6 s per answer (median) | default |
| Adapt on 4-hydrogen (no fix rounds) | 40–50 s on the ~60 % of recipes that needed a fix | default |
| More TTS workers | unknown | not tested (quota); stays 3 |
| Check hints to avoid fix rounds | — | not done: the prompt (not owned here) already states the rules the models slip on; the model change removes the fix rounds instead |

## Limitations

* **Small samples**: 5 videos (3 for the dearest models), one run per config and video. Latency varies ±20 % run to run (e.g. 3.8-flash extraction: production 31.9 s against today's 34.4 s at the median).
* **The reference is a model output.** Extraction agreement with production 3.8-flash isn't accuracy. The disputes the judge listed (onion amount, servings, salt for pasta water) were not checked against the video, for budget reasons.
* **LLM judges of Sinhala are a proxy.** They agree with each other on the ranking, but neither is a native speaker. **A native speaker should read `bench/side_by_side.md`** (blind; the key is at the bottom), at least the hummus and shakshuka sections, before the hydrogen switch is trusted. If they prefer 3.8-flash, set `ADAPT_MODELS=gemini-3.8-flash,gemini-3.7-flash`.
* TTS was barely sampled (2–3 clips per model) because of the shared daily quota. The STT round trip is noisy. TTS workers were not tested.
* The end-to-end TTS phase ran on gemini-2.5-flash-preview-tts as a stand-in, so its TTS seconds are not the production voice's. The projection uses production's measured TTS phase for the same recipes.
* Prices for 3.8-flash-lite-tts, 2.5-*-tts, 3.6-flash, 3.1-flash-lite, 4-carbon and 4-neon are unknown. 4-carbon and 4-neon were only probed: 20–21 s for a one-line answer at default thinking, so they weren't worth the budget.

## Reproduce

```bash
export BENCH_ENV_FILE=.env          # a file with GEMINI_API_KEY=...; the key is never printed or saved
python3 -m bench.probe              # which models answer, which thinking levels they accept
python3 -m bench.run_extract 3.8-flash 3.5-flash ...      # configs in bench/run_extract.py
python3 -m bench.run_adapt 3.8-flash 4-hydrogen ...
python3 -m bench.judge_extract && python3 -m bench.judge_adapt
python3 -m bench.run_qa run && python3 -m bench.run_qa judge
python3 -m bench.run_tts clips <model>   # mind the daily TTS quota
python3 -m bench.tts_intelligibility
python3 -m bench.run_e2e
python3 -m bench.summarize          # tables -> bench/results/tables.md, bench/side_by_side.md
```

Every run appends to `bench/results/spend.jsonl` and refuses to start if it would pass `BENCH_BUDGET_USD` (default 6) less a safety margin.

## Benchmark spend

| part | USD |
|---|---|
| adapt | 1.621 |
| extract | 1.202 |
| judge-adapt | 0.807 |
| e2e | 0.749 |
| judge-extract | 0.406 |
| tts | 0.276 |
| probe | 0.151 |
| judge-qa | 0.125 |
| qa | 0.102 |
| tts-group | 0.038 |
| stt | 0.02 |
| **total (conservative: unknown prices at the assumed rate)** | 5.495 |
| total in the app's own PRICES accounting (unknown models at its default 1/5) | 4.996 |

Models without a known price: gemini-2.5-flash-preview-tts, gemini-2.5-pro-preview-tts, gemini-3.1-flash-lite, gemini-3.6-flash, gemini-3.8-flash-lite-tts, gemini-4-carbon, gemini-4-neon.
