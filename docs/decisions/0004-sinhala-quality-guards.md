---
status: accepted
date: 2026-11-28
---
# Automatic Sinhala quality guards and a model fallback chain

## Context and Problem Statement
In feasibility tests the flash-lite model slipped Arabic and Telugu letters into Sinhala words, and a speech-to-text round trip read "140 g" back as "104 g". Results are never edited by hand, so the tool itself has to catch these.

## Considered Options
* Trust the model output
* Automatic checks with a regenerate loop, plus a stronger model with a fallback chain
* Human review of every recipe before sharing

## Decision Outcome
Chosen option: "Automatic checks + regenerate + fallback chain".
* **Script check**: Sinhala text may contain only the Sinhala block (U+0D80–U+0DFF), ZWJ, digits, punctuation and an allow-list of units. Anything else fails.
* **Number check**: every quantity in the English extraction appears in the Sinhala recipe (after conversion).
* **Schema check**: required fields are present, and every ingredient is used in at least one step.
* On failure: one retry with the specific error fed back, then the next model in the chain (strongest available first; lite only as a last resort).

### Consequences
* Good, because the known failure modes are caught before the chef sees them.
* Bad, because a retry adds latency and cost. We log retry rates per model to choose the default.

## Update, 29 Nov 2026: words that mean another ingredient
Testing an unseen butter chicken video, "white onion" came out as "සුදු ලූනු ගෙඩි". Word for word that is "white onion", but සුදු ලූනු is what Sri Lankans call garlic, so the cook would reach for the wrong thing. The adapt prompt now lists the words that are easy to get wrong (onions, shallots, spring onions, capsicum, coriander leaves), and a new check (`check_terms`) sends any English "onion" written as සුදු ලූනු back for a fix round. The list is short on purpose: each entry is a mistake we saw or one a Sri Lankan cook would trip on.
