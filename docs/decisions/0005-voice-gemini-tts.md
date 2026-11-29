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
* Bad, because the style instruction can't be given separately. The TTS models refuse a system instruction, and a direction put in front of the text was sometimes read out loud ("Read this Sinhala cooking instruction aloud..." before an answer, found on 29 Nov 2026). Since then the model gets the Sinhala text alone and the voice's own default tone. `tests/test_voice.py` guards this.

### Confirmation
Pending: **a native speaker's ear test** of the Gemini TTS feasibility samples against Azure si-LK samples. The winner is recorded here with the reason.

## Update, 29 Nov 2026: the voice reads the written step
The step clips used the model's separate spoken script (`speech_si`). It carried the same numbers as the written step but was phrased differently: a note in brackets became a new sentence, and small words changed. Someone reading along while listening heard one thing and saw another. Each step clip is now recorded from the written step itself (`voice.spoken`): the same words in the same order, with brackets read as pauses and digits spelled out by code as before. The intro clip still uses its own script, because it has no written counterpart on the page.

* Good, because what is heard and what is read can no longer differ.
* Bad, because written phrasing is a little stiffer when spoken (an amount without its spoken case ending).
* `speech_si` is still produced and checked for steps but no longer voiced. Dropping it from the adapt prompt and schema needs a fresh run of the test videos first.
* Recipes voiced before this change keep their old clips until they are made again.
