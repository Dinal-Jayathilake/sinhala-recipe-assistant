---
status: accepted
date: 2026-11-28
---
# Gemini watches the YouTube video directly

## Context and Problem Statement
YouTube blocks many requests that come from hosted servers. We need recipe content (speech, on-screen text, what the cook is doing) from any English cooking video, reliably, from a hosted server.

## Considered Options
* Pass the YouTube URL to Gemini as video input (Google fetches it)
* Scrape captions (youtube-transcript-api, yt-dlp) and send the text to an LLM
* Download audio with yt-dlp and transcribe it
* Run the fetch from a laptop only

## Decision Outcome
Chosen option: "Pass the URL to Gemini", because in feasibility tests (27 Nov) it extracted all 5 test videos from a cloud server that cannot reach youtube.com at all, and it read quantities from **on-screen text** that captions don't carry (garlic bread's quantities appear only on screen).

### Consequences
* Good, because there is no YouTube traffic from our server, so the hosted-IP block doesn't apply.
* Good, because it sees the video as well as hearing it: visual cues ("until golden") and on-screen amounts.
* Bad, because each video costs 22k–56k input tokens and takes 25–70 s. Mitigation: background job plus a progress UI, and the result is cached per video.
* Bad, because it only works for public videos. Private or age-restricted links show a clear error.

### Confirmation
Caption scraping returned empty bodies even from a home connection (PO-token protection), so the fallback would be fragile anyway.
