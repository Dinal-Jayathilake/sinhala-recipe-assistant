---
status: accepted
date: 2026-11-29
---
# One small Python service on Google Cloud Run

## Context and Problem Statement
We need a phone-friendly link that stays up, a password, background jobs of about 2 minutes, and storage for recipes and MP3s, on a budget of about USD 30 in total, including API calls.

## Considered Options
* FastAPI + server-rendered HTML on **Google Cloud Run**, with Cloud Storage for JSON/MP3
* Render (always-on server with a disk, about USD 7.25 a month)
* Railway (about USD 5 a month, usage-based)
* Run from a laptop with a tunnel

## Decision Outcome
Chosen option: "FastAPI on Cloud Run + Cloud Storage", because it lives in the same Google project as the Gemini key (one bill, one set of receipts), costs close to nothing at two users, and needs no frontend build step. Server-rendered pages load fast on a phone over mobile data.

Configuration (see `docs/deploy.md`): region asia-south1 (Mumbai, the closest to Sri Lanka); **min 0 / max 1 instances**, so it scales to zero when idle and there's a single instance holding job state; **CPU always allocated** while the instance is up, so the background job keeps running after the "Make recipe" request returns; and a Cloud Storage bucket mounted at `/data`, so recipes survive redeploys.

### Consequences
* Good, because it keeps one language and one container. The CLI and the web app share the pipeline code.
* Good, because scale-to-zero means about USD 0.07 per active hour, mostly inside Cloud Run's free tier.
* Bad, because of a cold start of a few seconds on the first visit after an idle period.
* Bad, because max 1 instance is a deliberate ceiling. That's fine for one household, but it would need a job queue (Cloud Tasks) before sharing widely.
* Note: Cloud Run reserves `/healthz`, so the app's health check is `/health`.
