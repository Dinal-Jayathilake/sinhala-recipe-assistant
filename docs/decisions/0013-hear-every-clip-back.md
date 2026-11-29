---
status: accepted
date: 2026-11-29
---
# Hear every voice clip back before keeping it

## Context and Problem Statement
The chef mostly listens, so a clip that says something other than the step is worse than no clip. The written checks ([ADR-0004](0004-sinhala-quality-guards.md)) only see the text we send to the voice model, not what it says.

On 29 Nov 2026 we transcribed 20 stored clips of the five test recipes back to text with a separate model (`gemini-3.8-flash`) and compared each transcript with the script it was recorded from. Three of the 20 clips, all from `gemini-3.8-flash-tts`, were wrong:
* Roast chicken, step 2: an invented sentence about the price of cashews before the real step.
* Shakshuka, step 3: about eleven seconds of unrelated Sinhala before the real step.
* Garlic bread, step 2: "ග්‍රෑම් 460" read as "ග්‍රෑම් 140".

Two different transcription models heard the same mistakes, and in the first two cases a cut of only the opening seconds held the extra sentence, so the errors are in the audio, not in the transcription.

## Considered Options
* Keep the clips as recorded and rely on a person listening before sending.
* Hear every clip back with a text model and record it again when it is too far from the script.
* Switch to another voice model.

## Decision Outcome
Chosen option: **hear every clip back**. `voice.speak` transcribes each take (`voice.hear`, stage `listen`, low thinking) and measures the character error rate on Sinhala letters against the spelled-out script. Above `TTS_MAX_CER` (default 0.1) it records again, up to two more times for a recipe clip and once for a spoken answer, and keeps the closest take.

The threshold comes from the same 20 clips: good clips scored 0 to 0.06, the misread number 0.12, and the invented sentences 0.5 and 1.0.

### Consequences
* Good, because the mistakes the chef would hear most clearly are caught before he hears them.
* Good, because it costs little: one short text-model call per clip (about $0.003), and a re-take only when a clip fails.
* Bad, because a recipe takes longer to voice, by roughly the time of one transcription per clip, spread over three workers. A spoken answer starts about three seconds later.
* Bad, because a re-take uses the voice model's daily quota (100 requests per model on our tier).
* Neutral: the check is only as good as the transcription. In one of two passes the transcription model skipped the invented opening of the shakshuka clip, so a bad clip can still get through. If the check itself fails, the clip is kept, because a clip that may be fine is better than none.
* `TTS_VERIFY=0` turns the check off.

### Confirmation
`tests/test_voice.py` covers a re-take after an invented sentence, a good first take kept as it is, the closest take kept when none is clean, and a clip kept when it can't be heard back.
