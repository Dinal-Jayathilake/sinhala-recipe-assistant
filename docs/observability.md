# Logs and usage data

Why it is built this way: [ADR-0014](decisions/0014-structured-logs-and-base-data.md). Code: `app/obs.py`.

## Where to see the logs

**In the browser:** Google Cloud console → Cloud Run → `sinhala-recipes` → **Logs** tab. For filters and longer
searches use **Logs Explorer** (console → Logging → Logs Explorer). Crashes are also grouped under **Error Reporting**.

**In a terminal:**

```bash
# follow the live log
gcloud beta run services logs tail sinhala-recipes --region asia-south1

# the last 50 warnings and errors
gcloud logging read 'resource.labels.service_name="sinhala-recipes" AND severity>=WARNING' --limit 50 --freshness 1d
```

Every line is JSON. The useful fields are under `jsonPayload`:

| Field | Meaning |
|---|---|
| `event` | what happened (list below); absent on ordinary log lines |
| `op` | `recipe`, `question` or `answer_audio` |
| `recipe` | the recipe's link token (the part after `/r/`) |
| `video_id` | the YouTube video id |
| `question` | the question's number within the recipe |
| `stage` | pipeline stage: `extract`, `adapt`, `adapt-fix1`, `tts-3`, `listen-tts-3`, `qa`, `qa-hear`, `tts-qa` |

Filters to paste into Logs Explorer:

```
# everything about one recipe, in order
resource.labels.service_name="sinhala-recipes" AND jsonPayload.recipe="<token>"

# every failed model attempt
jsonPayload.event="model_call" AND jsonPayload.ok=false

# clips that had to be recorded again
jsonPayload.event="clip_take" AND jsonPayload.take>1

# crashes, with stack traces
resource.labels.service_name="sinhala-recipes" AND severity>=ERROR
```

"Show entries for this trace" on any line lists everything written while that request was served.

## Conventions

Every record the app writes is a named event with fields. There is no free-text logging in `app/` (a test fails if
a bare `log.info(...)` or `print()` is added).

* **Names** are snake_case, subject first, then what happened: `recipe_done`, `model_call`, `question_failed`.
* **Levels** mean the same thing everywhere:
  * `INFO`: what is meant to happen.
  * `WARNING`: something went wrong and the app handled it (a retry, a re-take, a fallback model).
  * `ERROR`: someone was let down (a recipe or a question failed, a request crashed). These carry `error`,
    `error_type` and the stack trace, and Error Reporting groups them.
* **Field names** are the same in every event: `seconds` for a duration, `at` for when it started (UTC), `stage`
  and `model` for a model call, `recipe` / `question` / `video_id` for what it belongs to.
* **Context is automatic.** Code does not pass the recipe or request around; `obs.bind()` sets it once and every
  event under it carries it.
* **Never logged:** passwords, keys, cookies, and what the cook typed or said (only its size).

## Events

| Event | Level | When | Main fields |
|---|---|---|---|
| `recipe_started` | INFO | a recipe job starts | |
| `recipe_stage` | INFO | extract, adapt or voice finished | `stage`, `seconds` |
| `recipe_done` | INFO | the recipe is ready | `seconds`, `fix_rounds`, `checks_passed`, `steps` |
| `recipe_rejected` | WARNING | the video is not a recipe | `reason` |
| `recipe_failed` | ERROR | the job crashed | `stage`, `seconds`, `error` |
| `model_call` | INFO / WARNING | one attempt at one model call; WARNING when it failed | see base data below |
| `model_thinking_rejected` | WARNING | a model refused the thinking setting; retried without it | `model`, `thinking` |
| `model_quota_exhausted` | WARNING | a model hit its daily limit and is skipped for a while | `model`, `quota_id`, `skip_seconds` |
| `model_chain_failed` | ERROR | every model in a stage's chain failed | `stage`, `models`, `error` |
| `checks_failed` | INFO | automatic checks sent the text back for a fix round | `stage`, `round`, `problems` |
| `checks_still_failing` | WARNING | fix rounds ran out with problems left | `round`, `problems` |
| `english_mirror_differs` | WARNING | the English beside a Sinhala step has different numbers or is missing; logged only, never a fix round | `problems`, `count` |
| `clip_take` | INFO / WARNING | one recording was heard back; WARNING when it was off the script | `take`, `off_script`, `limit` |
| `clip_check_failed` | WARNING | a clip could not be heard back, so it was kept unchecked | `take`, `error` |
| `clip_kept_off_script` | WARNING | no take passed, the closest was kept | `off_script` |
| `question_asked` | INFO | a follow-up question arrived | `by_voice`, `audio_bytes`, `text_chars` |
| `question_answered` | INFO | the written answer is ready | `seconds`, `model`, `scaled` |
| `question_not_heard` | INFO | the recording was too short or unclear | `reason`, `seconds` |
| `question_failed` | ERROR | answering crashed | `seconds`, `error` |
| `answer_not_clean` | WARNING | an answer had English or JSON in it and was asked again | `problems` |
| `answer_en_dropped` | WARNING | the answer's English translation held JSON, so it was left out (no retry) | `attempt` |
| `question_en_dropped` | WARNING | the question's English translation held JSON, so it was left out (no retry) | `attempt` |
| `answer_speech_numbers_differ` | WARNING | the spoken answer's numbers differed, so the written one is read | |
| `answer_audio_failed` | ERROR | the answer's voice could not be made | `error` |
| `answer_audio_usage_not_saved` | ERROR | the voice was made but its base data could not be stored | `error` |
| `recipe_removed` | INFO | the sender removed a recipe (its folder and index entry are gone) | `recipe` |
| `login_failed` | WARNING | a wrong password was entered | |
| `request_failed` | ERROR | a request ended in a 5xx | `method`, `status`, `seconds` |
| `request_crashed` | ERROR | a request raised an error nothing handled | `method`, `seconds`, `error` |

## Base data

One record per model call attempt:

| Field | Meaning |
|---|---|
| `at` | when the attempt started (UTC) |
| `stage`, `model` | which step, which model |
| `attempt` | 1 for the first try on that model, 2 for a retry |
| `ok` | false for a failed attempt, with `http_code`, `error`, `quota_id` |
| `seconds` | how long the attempt took |
| `input_tokens`, `output_tokens` | as billed; `output_tokens` includes `thinking_tokens` |
| `thinking_tokens`, `cached_tokens` | parts of the above |
| `input_by_type` | input tokens split into video, audio and text |
| `usd_per_m_in`, `usd_per_m_out` | the prices of the day, per million tokens |
| `thinking`, `finish` | thinking level asked for; why the model stopped |

Cost, retries and totals are worked out from these, not stored. The records are kept in two places: in Cloud
Logging (30 days), and with the recipe in the bucket (`usage`, `takes` and `stages` in `recipe.json`, `usage` in each
`qa.json` entry, and `usage` in `status.json` for a run that failed).

To get a spreadsheet of every call, and totals per stage and model:

```bash
gcloud storage cp -r "gs://<bucket>/*" ./data-copy/
python tools/usage_report.py ./data-copy calls.csv
```

## Settings

| Variable | Effect |
|---|---|
| `LOG_FORMAT` | `json` or `text`. Default: JSON on Cloud Run, text elsewhere |
| `LOG_LEVEL` | default `INFO` |
| `GOOGLE_CLOUD_PROJECT` | set it on the service so lines group under their request's trace |
