---
status: proposed
date: 2026-11-28
---
# Voice: Gemini TTS, one clip per step

## Context and Problem Statement
The chef will mostly listen. Sinhala voices are scarce, so we pick the best one we can find and record why.

## Considered Options
* Gemini TTS (e.g. gemini-3.8-flash-tts, voices Kore or Puck)
* Azure Speech si-LK-ThiliniNeural or SameeraNeural
* Piper or other open-source TTS
* Browser speechSynthesis

## Decision Outcome
Proposed option: "Gemini TTS", because it speaks Sinhala today, runs on the same key and bill, and accepts style instructions (slow, calm, kitchen tone). Piper has no Sinhala voice, Google Cloud TTS (non-Gemini) has none, and phones rarely ship a Sinhala system voice. Azure Thilini is the main alternative once its key arrives.

We generate a **spoken script** separate from the written text: numbers as Sinhala words, short sentences, one clip per step plus the ingredient list, so the chef can replay just the step they're on.

### Consequences
* Good, because it needs one vendor and one key, and per-step replay suits cooking.
* Bad, because preview TTS models can change. We store the MP3s so existing recipes never change.

### Confirmation
Pending: **a native speaker's ear test** of the Gemini TTS feasibility samples against Azure si-LK samples. The winner is recorded here with the reason.
