## Extract

| config | videos | p50 s | max s | USD/recipe | check pass 1st | ingr. recall | ingr. precision | stated-qty agreement | judge /10 (3.1-pro, text) |
|---|---|---|---|---|---|---|---|---|---|
| production 3.8-flash (reference) | 5 | 31.9 | 35.7 | 0.041 | 5/5 | - | - | - | 8.6 |
| 3.5-flash-lite | 5 | 10.0 | 10.9 | 0.017 | 5/5 | 0.93 | 0.91 | 0.9 | 4.6 |
| 3.5-flash | 5 | 17.6 | 18.4 | 0.028 | 5/5 | 1.0 | 1.0 | 0.93 | 7.4 |
| 3.8-flash-low | 5 | 29.8 | 33.2 | 0.038 | 5/5 | 0.97 | 0.92 | 0.95 | 8.0 |
| 4-argon | 3 | 34.0 | 36.8 | 0.192 | 3/3 | 0.92 | 1.0 | 0.92 | 7.3 |
| 3.8-flash | 5 | 34.4 | 47.7 | 0.041 | 5/5 | 0.97 | 0.91 | 0.93 | 8.8 |

## Adapt (all configs)

| config | videos | 1st call p50 s | adapt total p50 s | max s | checks pass 1st | fix rounds (mean) | passes in the end | USD/recipe | judge 3.1-pro /10 | judge 4-hydrogen /10 | naturalness /5 | fidelity /5 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| production 3.8-flash (reference) | 5 | 46.3 | 83.0 | 101.9 | 2/5 | 0.6 | 5/5 | 0.042 | 8.4 | 8.0 | 4.2 | 4.2 |
| 3.5-flash | 5 | 21.4 | 36.5 | 41.7 | 1/5 | 0.8 | 5/5 | 0.038 | 5.6 | 5.0 | 3.0 | 3.1 |
| 3.5-flash-lite | 5 | 10.5 | 25.9 | 26.3 | 0/5 | 1.8 | 2/5 | 0.034 |  |  |  |  |
| 3.8-flash | 5 | 47.1 | 54.2 | 99.5 | 3/5 | 0.4 | 5/5 | 0.035 | 8.6 | 7.0 | 4.1 | 4.2 |
| 3.8-flash-low | 5 | 37.7 | 63.5 | 81.9 | 1/5 | 0.8 | 5/5 | 0.037 | 7.4 | 6.7 | 4.0 | 3.8 |
| 4-argon | 3 | 49.1 | 49.1 | 127.7 | 2/3 | 0.33 | 3/3 | 0.201 | 9.0 | 9.0 | 5.0 | 4.7 |
| 4-hydrogen | 3 | 45.4 | 45.4 | 61.5 | 3/3 | 0.0 | 3/3 | 0.099 | 9.3 |  | 5.0 | 4.7 |

## Adapt, like for like

| config (hummus, garlic bread, shakshuka) | adapt mean s | max s | checks pass 1st | USD/recipe | judge 3.1-pro /10 | judge 4-hydrogen /10 |
|---|---|---|---|---|---|---|
| 3.5-flash | 32.4 | 41.7 | 1/3 | 0.035 | 4.7 | 5.0 |
| 3.8-flash | 62.7 | 99.5 | 2/3 | 0.034 | 8.3 | 7.0 |
| 3.8-flash-low | 55.0 | 75.6 | 1/3 | 0.033 | 7.7 | 6.7 |
| 4-argon | 74.5 | 127.7 | 2/3 | 0.201 | 9.0 | 9.0 |
| 4-hydrogen | 49.5 | 61.5 | 3/3 | 0.099 | 9.3 | (own model) |

## TTS

| TTS model | clips | step clip p50 s | intro clip s | audio s per s | failures | STT round-trip CER (median) | USD per 1M in/out | Tier 1 requests/day |
|---|---|---|---|---|---|---|---|---|
| gemini-3.8-flash-tts (production clips) | 67 | 6.1 | 13.1 | - | 0 (5 recipes) | 0.044 | 0.50/9.00 | 100/day (429 payload) |
| gemini-3.8-flash-lite-tts | 3 | 3.0 | 6.4 | 5.2 | 0 errors; 1 clip read the wrong text | 0.007 | unknown | 100/day (forum reports) |
| gemini-3.1-flash-tts-preview | 2 | 6.8 |  | 1.8 | 0 errors | 0.02 | 1.00/20.00 | unknown |
| gemini-2.5-flash-preview-tts | 3 | 6.1 | 18.5 | 2.1 | 0 errors | 0.012 | unknown | unknown |
| gemini-2.5-pro-preview-tts | 2 | 12.2 |  | 1.0 | 0 errors | 0.016 | unknown | unknown |

## Q&A

| QA config | questions | p50 s | max s | tool used when needed (and only then) | scaled amount right | USD/answer | correct /5 | judge 3.1-pro /10 |
|---|---|---|---|---|---|---|---|---|
| 3.8-flash | 6 | 9.8 | 14.8 | 6/6 | 2/2 | 0.0081 | 5.0 | 9.2 |
| 3.8-flash-low | 6 | 5.2 | 8.2 | 6/6 | 2/2 | 0.0057 | 4.8 | 9.0 |

## End to end

| recipe | baseline total s | baseline text s | new text s (extract+adapt) | new fix rounds | new TTS phase s (stand-in model) | projected total s (new text + production TTS phase) | baseline USD | new USD (text + production TTS) | new USD as run (stand-in TTS, assumed price) | new total s as run |
|---|---|---|---|---|---|---|---|---|---|---|
| garlic bread (wBFrmiDDIek) | 89.1 | 62.4 | 69.2 | 0 | 52.1 | 95.9 | 0.0986 | 0.1723 | 0.2093 | 121.3 |
| hummus (Gynu6NydVJQ) | 159.0 | 114.9 | 102.1 | 1 | 79.1 | 146.2 | 0.1476 | 0.2478 | 0.3229 | 181.2 |
| aglio e olio (j1iq2hElcSc) | 186.2 | 112.0 | 62.4 | 0 | 59.2 | 136.6 | 0.1581 | 0.1719 | 0.2164 | 121.6 |

## Baseline per recipe

| vid | total s | USD | extract s | adapt s | fix s | fix rounds | TTS phase s | TTS requests | TTS USD | text USD |
|---|---|---|---|---|---|---|---|---|---|---|
| wBFrmiDDIek | 89.1 | 0.0986 | 26.9 | 35.5 | 0 | 0 | 26.7 | 12 | 0.047 | 0.0516 |
| j1iq2hElcSc | 186.2 | 0.1581 | 28.9 | 37.3 | 45.8 | 1 | 74.2 | 14 | 0.0683 | 0.0898 |
| EhrK8zwg-88 | 128.2 | 0.158 | 33.6 | 46.3 | 0 | 0 | 48.3 | 14 | 0.077 | 0.081 |
| Gynu6NydVJQ | 159.0 | 0.1476 | 31.9 | 46.4 | 36.6 | 1 | 44.1 | 14 | 0.0631 | 0.0845 |
| SjCkW-oAFQ8 | 182.1 | 0.1793 | 35.7 | 52.5 | 49.4 | 1 | 44.5 | 13 | 0.0692 | 0.1101 |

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
