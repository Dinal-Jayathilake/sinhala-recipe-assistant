---
status: accepted
date: 2026-11-28
---
# Record decisions with Superpowers + MADR

## Context and Problem Statement
Anyone reading this code later will ask "why was it done this way?". We want the reasoning written down as we go, without turning a short build into paperwork.

## Considered Options
* Superpowers (working method) + MADR (decision records)
* GitHub Spec Kit
* OpenSpec
* BMAD-METHOD
* No harness; reconstruct the reasons later from memory

## Decision Outcome
Chosen option: "Superpowers + MADR", because it is the most widely adopted option (obra/superpowers, about 329k GitHub stars; adr/madr is the standard ADR template, maintained since 2017) and the lightest one that still records the alternatives and the reason for each choice.

### Consequences
* Good, because each ADR is one short page that a newcomer can read in a minute.
* Good, because brainstorming 2 or 3 options before building is the default, not an extra step.
* Bad, because ADRs can go stale. Mitigation: update the ADR in the same commit as the change.

## More Information
Spec Kit was rejected because it writes many files per feature (Thoughtworks Radar: "Assess", and it separately cautions about AI-driven documentation sprawl). OpenSpec's strength is adding specs to existing codebases. BMAD is a heavyweight multi-persona pipeline.
