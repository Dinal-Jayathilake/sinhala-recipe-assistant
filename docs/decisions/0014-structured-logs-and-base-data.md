---
status: accepted
date: 2026-11-29
---
# Structured logs, and base data for every model call

## Context and Problem Statement
The app wrote plain text lines such as "tts-3 ok on gemini-3.8-flash-tts in 4.2s". They could not be filtered by recipe, a failed model attempt left no record once the run ended, and the cost of a failed run or of an answer's audio was never stored. We want to answer questions like "how many calls, tokens and seconds did this recipe take, and how many were retries" without adding a database.

## Considered Options
* Keep text logs and add counters to each recipe
* Structured JSON logs to stdout, and the same records kept with the recipe
* A metrics service or a database table

## Decision Outcome
Chosen option: "Structured JSON logs to stdout, and the same records kept with the recipe", because Cloud Run already sends stdout to Cloud Logging, where JSON fields can be filtered and exported, and the recipe files already live in the bucket. There is nothing new to run or pay for.

**Base data only.** One record is written per model call *attempt* (failed attempts too), one per recorded clip take, and one per pipeline stage. Each holds what was measured: when, stage, model, attempt number, whether it worked, seconds, tokens in and out (thinking and cached counted apart), input tokens by type (video, audio, text), the prices the call was costed at, and the error or quota for a failure. Cost per call, retry counts, totals and averages are worked out from these when asked for (`tools/usage_report.py`), so they are not stored per call. The price is stored because prices change, and a cost can only be recomputed later if the price of the day is known.

**Where the records go.**
* Cloud Logging: every record, as an event (`model_call`, `clip_take`, `recipe_stage`, `recipe_done`, `question_answered`, ...), with the recipe, question and request it belongs to.
* The bucket: a recipe's calls, takes and stages in its `recipe.json`; a question's in its entry in `qa.json` (the answer's audio included); a failed run's in `status.json`.

**Context.** `app/obs.py` keeps "which recipe, which question, which request" in a context variable. It is set once where the work starts and added to every line under it, including lines from worker threads, and it carries Cloud Run's trace id so our lines group under the request that caused them.

**What is never logged.** Passwords, keys, cookies, and what the cook typed or said (only its size). Questions and answers stay in `qa.json`.

### Consequences
* Good, because a problem can be followed by recipe in one filter, and errors carry a stack trace that Error Reporting groups.
* Good, because cost and retries can be recomputed any way later without having stored a wrong sum.
* Bad, because Cloud Logging keeps logs for 30 days by default. The copy in the bucket has no such limit.
* Bad, because the recipe link token appears in the logs. Only project members can read them, and it is what makes a line traceable to a recipe.

See [docs/observability.md](../observability.md) for where to look and the filters to use.
