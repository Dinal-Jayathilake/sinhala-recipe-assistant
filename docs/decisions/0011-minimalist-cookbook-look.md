---
status: superseded by [ADR-0012](0012-calm-screens-one-green.md)
date: 2026-11-29
---
# Visual identity: a minimalist cookbook

Supersedes [ADR-0009](0009-visual-identity.md).

## Context and Problem Statement
The "kitchen ticket" look from ADR-0009 shipped and worked, but on review it read as busy and heavy: ink bands, 3 px rules, turmeric buttons with thick borders, and condensed signage type. We wanted something calm and minimal that feels like a printed recipe book, while keeping everything the chef relies on: listening first, one step at a time, big targets, timers, ticks and questions.

The constraints from ADR-0009 still hold: plain CSS and vanilla JS with no build step, self-hosted fonts (no CDN), light and dark mode, WCAG AA, and the page works without JavaScript.

## Considered Options
Four directions were drawn as full mock-ups of the home, review and chef screens before any code changed:
* **A. Soft marketplace.** White cards with rounded photos, a coral accent and pill buttons, close to a booking app. Friendly, but it looks like a shop, and the cards fight with long Sinhala lines.
* **B. Calm editorial.** A warm off-white page, a serif title, and coloured section labels. Pleasant, but still card-heavy on the chef's page.
* **C. Big type, high contrast.** Very large Sinhala type, black and white, one accent. Easy to read, but austere and loud.
* **D. Minimalist cookbook.** Modelled on printed minimalist cookbook layouts (reference: the "Minimalist Cookbook Template" on Behance): a white page, light serif titles, a line icon in a soft saffron circle, thin rules under each heading, a short centred dash, a quiet facts row (time, servings, steps), and square dark buttons.

## Decision Outcome
Chosen option: **"D. Minimalist cookbook"**, with self-hosted subsets of **Noto Serif Sinhala** and **EB Garamond** for headings and **Noto Sans Sinhala** and **Jost** for body text.

It keeps the page quiet so the step, the play button and the mic are the only things that stand out. The look translates to Sinhala well: Noto Serif Sinhala gives the titles a book feel, and the body stays in Noto Sans Sinhala, which is the most legible at arm's length. The details are in [`docs/visual-design.md`](../visual-design.md).

We will look at the design again once the whole flow is working end to end.

### Consequences
* Good, because the screens are visibly calmer: one accent (saffron) used only for icon circles, the current step number and a few small marks, with ink for everything you press.
* Good, because every feature of the earlier pages was kept, and the JavaScript hooks did not change. Only one script line changed (a timer bug, see below).
* Good, because dark mode is a straight swap of the same tokens, and every text pair passes AA in both themes.
* Bad, because the chef's page is heavier: about 172 KB on a cold load against about 130 KB before, almost all of it fonts (the serif Sinhala face adds 50 KB). EB Garamond's digits are cut into their own 10 KB file so the chef's page never loads the full Latin face.
* Bad, because saffron on white is only 2.7:1, so it is never used for text or as the only sign of a state.
* Neutral: the font files are binary files in the repo, as before. The recipe for rebuilding them is in `docs/visual-design.md`.

## More Information
* While checking the new screens we found that a running timer flickered red every quarter of a second. `classList.toggle('is-ringing', !!t && t.ringing)` passes `undefined` while a timer is running, and the browser treats that as "no second argument", so the class flipped on every tick. It now passes a real boolean. The bug was there before the redesign; the old styles only hid it better.
* Icons: Lucide (ISC) and Simple Icons (CC0), as before.
* Fonts: `@fontsource-variable/*` 5.3.0, SIL Open Font License. The licences are in `app/static/fonts/`.

> Note, 29 Nov 2026: the step timer mentioned above was removed because it was not a requirement.
