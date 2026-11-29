---
status: accepted
date: 2026-11-28
---
# Two stages: extract in English, then adapt for a Sri Lankan cook

## Context and Problem Statement
A word-for-word translation isn't cookable: cups, ounces and °F, ingredients not sold here, ovens many Sri Lankan kitchens don't have, missing quantities, and chatter that isn't part of the recipe.

## Considered Options
* One prompt: video in, Sinhala recipe out
* Two stages: structured English extraction, then a separate "adapt and translate" step
* Translate the transcript, then summarise

## Decision Outcome
Chosen option: "Two stages", because the English JSON becomes a checkable source of truth (for numbers, completeness and scaling), and each prompt does one job well.

### Consequences
* Good, because we can verify that Sinhala amounts match the extracted amounts (ADR-0004), and the sender can read the English side by side.
* Good, because the follow-up Q&A and scaling work from structured quantities, not prose.
* Good, because each ingredient records where its amount came from (spoken, on screen, description, or estimated), so estimates can be flagged honestly to the chef.
* Bad, because it is two model calls instead of one. The second call is text-only and cheap.
