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

## Events

| Event | When | Main fields |
|---|---|---|
| `recipe_started` / `recipe_done` | a recipe job starts / finishes | `seconds`, `fix_rounds`, `checks_passed` |
| `recipe_stage` | extract, adapt or voice finished | `stage`, `seconds` |
| `recipe_rejected` | the video is not a recipe | `reason` |
| `model_call` | one attempt at one model call (WARNING when it failed) | see base data below |
| `model_quota_exhausted` | a model hit its daily limit and is skipped for a while | `model`, `quota_id`, `skip_seconds` |
| `model_chain_failed` | every model in a stage's chain failed | `stage`, `models`, `error` |
| `checks_failed` / `checks_still_failing` | automatic checks sent the text back / gave up | `round`, `problems` |
| `clip_take` | one recording was heard back | `take`, `off_script`, `limit` |
| `clip_kept_off_script` | no take passed, the closest was kept | `off_script` |
| `question_asked` / `question_answered` / `question_not_heard` | a follow-up question | `by_voice`, `seconds`, `reason` |
| `answer_not_clean` | an answer had English or JSON in it and was asked again | `problems` |
| `login_failed` | a wrong password was entered | |
| `request_failed` | a request ended in a 5xx | `status`, `seconds` |

Passwords, keys and what the cook typed or said are never logged.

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
