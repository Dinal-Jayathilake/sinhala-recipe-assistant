---
status: superseded by ADR-0011
date: 2026-11-29
---
# Visual identity: "kitchen ticket", self-hosted type, no build step

Superseded by [ADR-0011](0011-minimalist-cookbook-look.md). Kept as the record of the first redesign; the token tables it refers to were replaced.

## Context and Problem Statement
The first UI worked but looked like every quickly generated app: a soft rounded card on a cream background, system fonts plus Google Fonts, emoji used as icons. We wanted a proper redesign of every screen with its own identity that did not look machine-made.

The two people who use it pull in different directions:
* **The sender** reads English on a laptop or phone, and wants to paste a link, watch progress, check the result and send it.
* **The chef** reads only Sinhala, on a phone, in a hot kitchen, at arm's length, often with wet hands, and mostly listens.

Constraints: plain CSS and vanilla JS with no build step, no CDN (Google Fonts is unreachable from the host and leaks the reader's IP), light and dark mode, and WCAG AA.

## Considered Options
* **Kitchen ticket + spice colours.** Paper and ink like the order tickets on a restaurant pass: a black band at the top of each step, a big step number, heavy printed rules and a few dashed tear lines. One action colour (turmeric) and two status colours (curry leaf, chilli). Condensed signage type for headings and numbers.
* **Cook's exercise book.** A ruled CR-book page with a handwritten-style Sinhala face. Warm and local, but body text in a script-like face reads poorly at arm's length, and the ruled lines fight with Sinhala's tall vowel signs.
* **The catalogue's default for restaurants.** UI UX Pro Max (uipro-cli 2.2.3), row 36 of `products.csv` and row 16 of `ui-reasoning.csv`, suggests "Vibrant & Block-based + Motion-Driven", warm orange, red and brown, and hero food photography. This suits a restaurant selling to customers, not a cook reading a method. We have no photos, and motion-heavy styling works against the chef's need for a calm page.
* **Keep the current look and polish it.** The cheapest option, but it doesn't meet the goal.

Two sub-choices were made alongside:
* **Type source:** system fonts only; Google Fonts; or self-hosted subsets. System Sinhala fonts vary a lot (Iskoola Pota on Windows, Sinhala Sangam MN on Apple, Noto on Android), so the chef's page would look different on every phone.
* **Sinhala faces:** Noto Sans Sinhala, Yaldevi, Gemunu Libre, Abhaya Libre (serif). Yaldevi is lovely but light and wide, which costs line length at 21 px. Abhaya is a book serif. Noto Sans Sinhala is the most legible at body size. Gemunu Libre (designed in Sri Lanka by Mooniak) is condensed and reads like shop signage.

## Decision Outcome
Chosen option: **"Kitchen ticket + spice colours"**, with **self-hosted subsets** of **Noto Sans Sinhala** (body), **Gemunu Libre** (headings and numbers, in both scripts) and **Schibsted Grotesk** (the sender's English body).

It is the only option that comes from the job itself (a step is an order on the pass), gives the chef one big, obvious thing to press, and stays legible in both themes. The rest of UI UX Pro Max's guidance still applies: its priority order (accessibility and touch first, style last), "Accessible & Ethical" and "Voice-First Multimodal" for the chef, and "Minimal & Direct" for the sender.

### Consequences
* Good, because the chef's page downloads about half what it did (130 KB against about 251 KB, fonts included) and never waits on a third-party host.
* Good, because every pair of colours has been measured in both themes (body text 16.5:1, smallest caption 4.7:1).
* Good, because the identity lives in about 40 tokens in one CSS file, so a later change is one edit.
* Bad, because the font subsets are binary files in the repo. Rebuilding them needs fonttools.
* Bad, because Gemunu Libre ships only one weight (700), so headings can't step down by weight, only by size.
* Neutral: turmeric on white is only 1.7:1, so every turmeric button carries a 2 px ink border. This is part of the look, not a workaround that can be removed.

## More Information
* Icons: Lucide (ISC) and Simple Icons (CC0, for the WhatsApp and YouTube marks), copied as an inline SVG sprite. Credits are in `app/static/ICONS-LICENSE.txt`.
* Fonts: `@fontsource-variable/*` 5.3.0, under the SIL Open Font License. The licences are in `app/static/fonts/`.
