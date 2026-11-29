---
status: accepted
date: 2026-11-29
---
# Visual identity: calm screens in one green

Supersedes [ADR-0011](0011-minimalist-cookbook-look.md).

## Context and Problem Statement
The minimalist cookbook look from ADR-0011 was calm, but on a phone it read as plain and a little cold: white pages, light serif titles, and square dark buttons that all looked equally important. On the chef's page it was not always obvious what to press first.

The constraints still hold: plain CSS and vanilla JS with no build step, self-hosted fonts, light and dark mode, WCAG AA, every JavaScript hook kept, and the page works without JavaScript.

## Considered Options
Six rounds of mock-ups of every screen were drawn before any code changed. The last round had two palettes on the same layout:
* **Green.** A sage-grey page, white sheets for lists, black to mark where you are, and one green for the thing to press.
* **Blush.** The same layout on a warm pink page with a plum accent, taken from an illustration we liked.

## Decision Outcome
Chosen option: **"Green"**, with these rules:
* **One focal point per screen.** One filled green button (or tile) per screen. Everything else is outlined or plain.
* **Lists in one white sheet.** Ingredients, steps and recipe lists sit in a single rounded sheet with inset dividers, not in separate cards.
* **Black marks where you are.** The current step number and the mic at rest are black. The mic turns green while recording.
* **A little warmth.** Faint grain on artwork, tiles and thumbnails; a hand-drawn pot on the progress page and the 404s; Instrument Serif italic for the second line of a headline and for timer digits; Caveat for the short handwritten note on artwork.
* **Fonts:** Noto Sans Sinhala for Sinhala text, Yaldevi bold for Sinhala titles, Urbanist for English. All self-hosted subsets.

The green was picked over blush because it reads as food and fresh, and its strong step (`#038342`) carries white text at 4.9:1 without a darker variant. The tokens and components are in [`docs/visual-design.md`](../visual-design.md).

### Consequences
* Good, because the chef's page now has an obvious first action (the green "listen to the ingredients" tile), and in cook mode the step, its play button and the mic are the only strong shapes.
* Good, because the pages are lighter: the chef's page is 157 KB on a cold load against 172 KB before, and the sender's pages are 44 to 114 KB against 67 to 190 KB, because the serif Sinhala and Garamond files are gone.
* Good, because every text pair passes AA in both themes (measured, table in `visual-design.md`).
* Bad, because the decorative faces (Instrument Serif, Caveat) add two small files to the sender's pages. The chef's page loads Instrument Serif only when a timer shows digits.
* Neutral: the class names the JavaScript relies on did not change. One script line changed: the mic label now sits inside a `<b>` so a sub-line can sit under it.

## More Information
* Colour ramps: a sage grey (OKLCH hue 160) and a green (hue 152), twelve steps each, every step with one job (pages, fills, lines, solid, text). Components use only the semantic tokens.
* While testing the new pages we also fixed a login redirect that accepted `//other-site` as a "same site" path.

> Note, 29 Nov 2026: the step timer mentioned above was removed because it was not a requirement.
