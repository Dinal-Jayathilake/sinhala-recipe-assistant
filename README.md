# Sinhala recipe assistant

Paste an English YouTube cooking video. Get back a recipe a Sri Lankan cook can actually cook from, in Sinhala: written ingredients and steps, audio for every step, the original video link, and a voice or text "ask a question" button. Share it on WhatsApp with one tap.

- **Design:** [docs/design.md](docs/design.md)
- **Decisions (ADRs):** [docs/decisions/](docs/decisions/)
- **Deploy:** [docs/deploy.md](docs/deploy.md) (Google Cloud Run)
- **Logs and usage data:** [docs/observability.md](docs/observability.md)

## How it works

1. **Extract**: Gemini watches the YouTube video directly (no scraping, so YouTube's block on hosted servers doesn't apply) and returns structured English: ingredients with where each amount came from, steps, times, temperatures and visual cues.
2. **Adapt**: a second call writes everyday spoken Sinhala for a Sri Lankan kitchen. Metric amounts come from code, not the model. It adds local substitutes and a no-oven method.
3. **Check**: Sinhala-script-only, no corrupted vowel signs, amounts and temperatures match the conversion, spoken and written numbers agree. On failure it regenerates with the errors fed back.
4. **Voice**: Gemini TTS, one clip per step. Each clip reads the written step itself, word for word, so the cook hears what is on the screen. Numbers are spelled out in Sinhala by code (`app/numbers_si.py`), so the spoken number can't drift from the written one.
5. **Ask**: the cook asks by voice or text. The answer uses the recipe as context. Scaling ("for 6 people") is calculated by a tool function, not guessed.

## Run locally

```bash
pip install -r requirements.txt     # needs ffmpeg on PATH
cp .env.example .env                # add GEMINI_API_KEY and APP_PASSWORD
python cli.py                       # run the 5 test videos -> data/recipes/*.json
uvicorn app.web:app --reload        # web app on http://localhost:8000
python -m pytest -q                 # offline tests: conversions, Sinhala numbers, checks, scaling
```

## Configuration

Each stage has its own model fallback chain and thinking level (defaults in `app/gemini.py`, reasons in [ADR-0010](docs/decisions/0010-per-stage-models.md) and [bench/REPORT.md](bench/REPORT.md)). Override them with environment variables; see `.env.example`.

| Stage | Default chain (first that answers wins) | Thinking | Env vars |
|---|---|---|---|
| Extract (watches the video) | gemini-3.8-flash, 3.5-flash, 3.7-flash | model default | `EXTRACT_MODELS`, `EXTRACT_THINKING` |
| Adapt (Sinhala) | gemini-4-hydrogen, 3.8-flash, 3.7-flash | default; fix rounds `low` | `ADAPT_MODELS`, `ADAPT_THINKING`, `ADAPT_FIX_THINKING` |
| Q&A | gemini-3.8-flash, 3.7-flash, 3.5-flash | `low` | `QA_MODELS`, `QA_THINKING` |
| Voice (TTS) | gemini-3.8-flash-tts, 3.1-flash-tts-preview, 2.5-flash-preview-tts, 2.5-pro-preview-tts | none | `TTS_MODELS`, `TTS_QA_MODELS`, `TTS_WORKERS` |
| Hearing each clip back | gemini-3.8-flash, 3.7-flash, 3.5-flash | `low` | `LISTEN_MODELS`, `TTS_VERIFY`, `TTS_MAX_CER` |

The stage comes from the name the code passes to `generate()` (`extract`, `adapt-fix1`, `qa`, `tts-3`, ...), and the most specific variable wins (`TTS_QA_MODELS` before `TTS_MODELS`). `TEXT_MODELS` still works as a fallback for all text stages. TTS models have small daily request quotas (100/day for gemini-3.8-flash-tts on Tier 1, about 7 recipes): when a model returns a per-day 429 the app moves to the next model at once and skips it until the quota resets, so keep every working TTS model in `TTS_MODELS`. Every clip is transcribed back and recorded again if it is more than 10% off the script ([ADR-0013](docs/decisions/0013-hear-every-clip-back.md)); `TTS_VERIFY=0` turns that off.

Rerun the model benchmark with `BENCH_ENV_FILE=.env python3 -m bench.run_extract` (and `run_adapt`, `run_qa`, `run_tts`, `run_e2e`); see `bench/REPORT.md`.

## Layout

```
app/pipeline.py   extract -> adapt -> check
app/checks.py     automatic Sinhala quality guards
app/units.py      deterministic unit conversion
app/numbers_si.py digits -> Sinhala number words for speech
app/voice.py      Gemini TTS, per-step MP3s
app/qa.py         follow-up questions (voice/text), scale_recipe tool
app/english.py    English view of a stored recipe, for checking it (ADR-0015)
app/web.py        FastAPI app: sender's side (password) + chef's page (share link)
```
