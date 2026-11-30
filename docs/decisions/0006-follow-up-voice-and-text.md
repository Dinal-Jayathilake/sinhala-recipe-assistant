---
status: accepted
date: 2026-11-28
---
# Follow-up questions by voice or text, answered aloud

## Context and Problem Statement
The most useful part for the chef: asking about this recipe in Sinhala ("I can't find tahini", "how much for six people?") and getting a useful answer.

## Considered Options
* Text only
* Voice in, voice and text out
* A separate speech-to-text service (Azure si-LK) followed by an LLM
* Gemini audio understanding: the voice note goes straight into the answering model

## Decision Outcome
Chosen option: "Voice in (Gemini audio understanding) plus text input, answers as text and audio", because the chef listens more than they read, and one model call that hears the question directly avoids a lossy transcription step. Answers are grounded in the stored recipe (English + Sinhala JSON). Scaling uses the structured quantities, so the numbers are calculated rather than guessed.

### Consequences
* Good, because it handles natural spoken questions, code-mixed Sinhala-English included.
* Good, because the model repeats back the numbers it heard ("ඔයා ඇහුවේ හය දෙනෙක්ට නේද?", "you asked for six people, right?"), which guards against the 140/104 mishearing seen in testing.
* Bad, because there is no verified human-voice STT test yet. **Needs**: a 5–10 s Sinhala question recorded on a real phone.

## Update, 29 Nov 2026: what broke on the live site, and what changed
Live logs and a local reproduction showed the text answer was fine, but the voice side failed in four ways:
1. **The spoken answer was made lazily** on the first request for its MP3. A browser retry started a second TTS run that overwrote the file while it was being sent. Now the voice is started once, as soon as the text answer exists, and any number of requests wait for that one job.
2. **MP3s written straight onto the Cloud Storage mount failed** (ffmpeg seeks back to finish the header: `OutOfOrderError`). This affected recipe audio too. Clips are now encoded in memory and written in one go, then renamed into place.
3. **Every question froze the server for 10–15 s**: the async handler made the Gemini call inline, so status polling and audio stalled. The work now runs in the thread pool (a test checks /health answers while a question is in flight).
4. **Phones blocked the late autoplay**: the answer played about 10 s after the tap, outside the gesture. The client now unlocks one audio element with a silent clip during the tap and plays the answer on it later. If a phone still refuses, the button says so instead of showing "playing".

Two more found while testing:
* **iPhone recordings reached Gemini as silence.** Safari records mp4, and an mp4 with its index at the end can't be decoded from a pipe: ffmpeg "succeeded" with an empty file. Recordings are now decoded from a temp file (tested with a 14 s non-faststart mp4).
* **The model invented questions.** Given a clip with no question in it, the answering model, primed with the recipe, "heard" a plausible cooking question and answered it. Changing the prompt didn't help. Now a deterministic speech gate rejects silence and steady noise (fan, hum, hiss) before any model call, and voice questions are transcribed in a separate call (`qa-hear`, low thinking, 2–3 s) with no recipe in context, then answered as text. `heard_si` is the transcript, so the chef sees exactly what was heard.

This supersedes "one model call that hears the question directly": the extra call costs about 2–3 s and well under a cent, and buys answers to the question that was actually asked.

## Update, 29 Nov 2026: raw JSON in an answer
A live answer showed the model's JSON after the Sinhala text ("... Format strictly as json: {"heard_si": ...}"). The answer was asked for as free text holding JSON, because the SDK's automatic tool calling was used for `scale_recipe`, and a reply that didn't parse was shown as it came. Now:
* Every answer is requested with a response schema (`answer_si`, `speech_si`). `scale_recipe` is run by our code: the model gets one tool round, then must answer. Letting the SDK loop with a schema made it call the tool 9 times for a question about butter.
* A reply that still isn't clean JSON is salvaged (the object inside the prose, or the fields of a cut-off object), and never shown with its JSON or the words around it.
* An answer with English words, JSON or letters of another script is asked again once, and the cleaner of the two is kept.
* `heard_si` is what the cook typed or what the transcription heard. The model's paraphrase ("you are asking ...") is no longer shown.
* The spoken answer must carry the written answer's numbers. In one test the text said 1 3/4 litres and the speech said "one and a quarter"; when they differ, the written answer is read instead.

## Update, 30 Nov 2026: an English translation of every answer
Testers who don't read Sinhala could not tell whether an answer was right. The answer schema now has a third field, `answer_en`: a plain, faithful English translation of `answer_si`, with the same numbers. It is returned by `/r/{token}/ask` and stored with the question in `qa.json`, so a page can show it next to the Sinhala.
* Only `answer_si` and `speech_si` are checked for English, JSON and other scripts. English in `answer_en` is expected and never causes the second attempt.
* `answer_en` is optional: a missing or empty translation is fine and is stored as `""`. A translation that holds JSON is dropped rather than retried (`answer_en_dropped`), since it isn't worth another call.
* Answers stored before this have no `answer_en`; readers use `.get("answer_en", "")`.
* The translation comes from the same call, so it costs a few output tokens and no extra time. It is the model's own reading of its answer, not an independent check.
