# Visual design: calm screens in one green

How the app looks and why. The decision and the options we drew are in [ADR-0012](decisions/0012-calm-screens-one-green.md), which replaces the minimalist cookbook look ([ADR-0011](decisions/0011-minimalist-cookbook-look.md)). The product and system design is in [design.md](design.md).

> This file is `visual-design.md` rather than `DESIGN.md` because `docs/design.md` already exists. The two names would collide on macOS and Windows, which ignore case.

## 1. Concept

Grey carries the screen, black marks where you are, and one green marks the thing to press. Each screen has one focal point: a single filled green button or tile. Everything else is outlined or plain. Lists (ingredients, steps, recipes, review sections) sit in one white sheet with inset dividers instead of a stack of cards.

A little warmth keeps it from feeling clinical: faint grain on artwork, tiles and thumbnails, a hand-drawn pot on the progress page and the 404s, an Instrument Serif italic second line on headlines, and a short handwritten note (Caveat) on artwork.

## 2. Principles

1. **Listening first.** The first thing on the chef's page is a green "listen to the ingredients" tile. In cook mode every step has a large play button, Next reads the new step aloud, and every answer is read aloud.
2. **One thing at a time.** Cook mode shows one step. The ask bar has one big button.
3. **Arm's length, wet hands.** Sinhala body text is 18 px with a 1.75 line height, and the step text is 24 px. Next, Back, the mic and the keyboard button are 56 to 64 px, in the bottom half for the thumb.
4. **One focal point.** One filled green control per screen. Secondary actions are outlined (1.5 px, `--border-control`).
5. **It works without JavaScript.** Every play control is a link to the MP3, and the whole recipe, every step included, is readable with scripts off. JavaScript adds cook mode, ticks, seek bars and questions.
6. **Nothing moves the layout.** Labels that change reserve their width, fonts use `font-display: swap`, and pictures have a fixed aspect ratio with a placeholder behind them.
7. **Never leave someone wondering where they are.** In-page links glide (instantly under reduced motion), the place you land on glows soft green for a moment and takes focus, and there is always a way back: "උඩටම යන්න" on the chef's page, "All recipes" in words on the sender's.

## 3. Tokens

All tokens live at the top of `app/static/app.css`. Dark mode follows the system setting (`prefers-color-scheme`) until someone presses the sun/moon button in the top bar or the chef's title row. That choice is stored in `localStorage` and in a cookie (`theme`), set as `data-theme` on `<html>` before the page paints, and wins over the system setting on every page. It is applied again when a page comes back from the Back button, becomes visible again, or another tab changes it, so no page keeps an older look.

### Colour

Two primitive ramps, twelve steps each, every step with one job: 1–2 pages, 3–5 fills, 6–8 lines, 9–10 solid, 11–12 text. The neutral is a sage grey (OKLCH hue 160), the accent a green (hue 152). Components use only the semantic tokens.

| Token | Light | Dark | Role |
|---|---|---|---|
| `--bg` | `n-2` `#F5F8F6` | `#141715` | the page |
| `--surface` | `#FFFFFF` | `n-3` `#1B1F1D` | sheets, fields, tiles |
| `--surface-2` | `n-3` `#EBF0ED` | `n-5` `#272D2A` | quiet fills: substitutes, cues, icon circles |
| `--border` | `n-6` | `n-6` | dividers |
| `--border-control` | `n-9` `#839088` | `#6C7871` | the edge of a field or outlined button |
| `--text` | `n-12` `#17211B` | `#EEF1EF` | titles and body |
| `--text-2` | `n-11` `#5A675F` | `#AAB4AE` | secondary text |
| `--accent` | `a-9` `#038342` | `#1B8245` | the one filled control, with white text |
| `--accent-text` | `a-11` `#146C39` | `#86D29B` | green text: "working", soft ticks |
| `--accent-subtle` | `a-3` `#E0F7E5` | `#102B19` | soft fills: ticked boxes, playing discs, the lead tile |
| `--danger-text` | `#BE2323` | `#FF8579` | errors, "Didn't work" |

Measured contrast (WCAG 2), light / dark:

| Pair | Light | Dark |
|---|---|---|
| `--text` on `--bg` | 15.5 | 15.9 |
| `--text` on `--surface` | 16.5 | 14.6 |
| `--text-2` on `--bg` | 5.5 | 8.5 |
| `--text-2` on `--surface-2` | 5.1 | 6.6 |
| white on `--accent` | 4.9 | 4.9 |
| `--accent-text` on `--accent-subtle` | 5.8 | 8.5 |
| `--danger-text` on `--surface` | 6.1 | 7.0 |
| `--border-control` on `--surface` (non-text) | 3.3 | 3.6 |

Rules:
* Green is for the thing to press or the state of a thing (ticked, playing, working), and every state also has a word or an icon.
* Black (`--text` as a fill) marks where you are: the current step number and the mic at rest. The mic turns green while recording.
* Errors use `--danger-text` with an icon.

### Type

| Family (CSS name) | Source | Used for |
|---|---|---|
| `SRA Sinhala` | Noto Sans Sinhala, 400–700 | all Sinhala text; its digits file covers numbers inside Sinhala |
| `SRA Yaldevi` | Yaldevi, 700 | Sinhala recipe titles and section headings |
| `SRA Urbanist` | Urbanist, 500–800 | all English text |
| `SRA Flair` | Instrument Serif italic | the second line of a headline |
| `SRA Hand` | Caveat, 600 | the short handwritten note on artwork ("1:42 so far") |

Sinhala lines run at 1.7 to 1.75 because the vowel signs above and below need room. Numbers that change (the elapsed clock, tallies) use tabular figures. Headings use `text-wrap: balance` and paragraphs `text-wrap: pretty`.

### Space, shape and motion

* **Space:** 4, 8, 12, 16, 20, 24, 32, 40, 48, 64 and 80 px. The page gutter is 16 px on phones and 32 px from 600 px up. The chef's page is at most 40 rem wide.
* **Controls:** 24, 32, 40, 48, 56 and 64 px.
* **Corners:** 8 px inside a sheet, 24 px for sheets and tiles, 32 px for big panels, round for controls.
* **Motion:** `--ease-out: cubic-bezier(.2, .8, .2, 1)` with 120, 200 and 320 ms. The new step slides in from the side you're moving towards, the answer sheet rises from the ask bar. In-page links scroll smoothly (`scroll-behavior` on `html`), and the heading or step you land on fades from soft green over 1.6 s once scrolling stops. Under `prefers-reduced-motion` the slide, spinners and smooth scrolling stop; the landing glow is a colour fade and stays.

## 4. Components

| Component | Where | Notes |
|---|---|---|
| **Headline** (`.hi`) | home, sign in, progress, 404 | Urbanist, with an Instrument Serif italic second line. |
| **Field** (`.field`, `.field-input`, `.sub`) | home, sign in | A round white field with a leading icon. The submit arrow stays grey until something is typed. |
| **List sheet** (`.glist`, `.gr`) | home, review sections | Thumbnail, title, a status line and a chevron, with inset dividers. "Writing the Sinhala" shows in green with a spinner, "Didn't work" in red with an icon. |
| **Big art** (`.big-art`, `.hand`) | progress, 404s | The hand-drawn pot on a soft green panel, with the elapsed time written by hand. |
| **Stages** (`.stages`, `.stage`) | progress | Five rows: a soft green circle with a check when done, a ring with a spinner for the current one, an empty ring for the rest. |
| **Review header** (`.r-head`, `.send-row`) | review | The video picture, both titles, made-in time, checks and cost, then the one green button "Share on WhatsApp" (WhatsApp), an outlined "Copy link" and "Open the recipe page". |
| **Review sections** (`.gsec`) | review | Ingredients, steps, tips, what the video didn't say, the chef's questions and how it was made, each a row that opens in place. Ingredients and steps show what the tool understood next to what the chef reads; on a phone the EN and SI labels hang in their own column. |
| **Bento** (`.bento`, `.tile`) | chef top | The green lead tile plays the ingredients clip (its link covers the tile) and carries that clip's seek bar where the progress line used to be; the white tile glides to cook mode and shows the number of steps. |
| **Ingredient row** (`.ings`, `.ing`, `.check`) | chef | A round checkbox, the name, the amount, then the note and the substitute ("නැත්නම් …") in a quiet fill. Ticked rows are struck through and the tally shows "2 / 16". |
| **Step** (`.step`, `.step-no`, `.step-bar`, `.cue`) | chef cook mode | The number in a black circle, "පියවර 12න් 2" and the time, a progress line, the step at 24 px, "බලාගන්න" (what to look for), then the green play button, its seek bar (the step's duration sits beside its number). Next or Back pressed low on a long step scrolls the new step's start into view; a jump from "සියලුම පියවර" glides to the step, lights it and moves focus to it. |
| **Ask bar** (`.askbar`, `.mic`, `.square`, `.ask-form`) | chef, floating at the bottom | A white pill: keyboard button, "ප්‍රශ්නයක් අහන්න / කතා කරන්න, නැත්නම් ලියන්න", and a black mic. Recording shows a cancel button, level bars, a clock and a green send button. |
| **Answer sheet** (`.sheet[data-sheet]`) | above the ask bar | One thing at a time. While an answer is on its way: a single wait line (one spinner, one progress line) whose words move from hearing the question to finding the answer to preparing the voice; the ask bar below rests, dimmed, with no spinner of its own. Then the written answer, its play button and seek bar appear together with the voice already playing. If the voice takes more than 30 seconds, or the phone won't start it by itself, the written answer shows and the play button carries the state. The question's words are not echoed in the sheet. Every answer is also kept in "ඔබේ ප්‍රශ්න" lower on the page; the two seek bars move together. |
| **Seek bar** (`.seek`, `.seek-in`, `.seek-t`) | under every clip: lead tile, each step, the whole recipe, answers, review steps | A native range input: a 6 px `--accent-track` line filled with `--accent` up to a 24 px `--accent` dot, whose clear border makes a 44 px hit area. Elapsed time on the left, the clip's length on the right (read from the MP3 header by `ui.mp3_seconds`, so it shows before anything loads). Dragging seeks live (at most every 150 ms); letting go of a clip that isn't playing plays it from there; a clip that isn't loaded yet starts where its bar was put. Arrows move 5 s. Screen readers hear "තත්පර 12, මුළු විනාඩි 1 තත්පර 5" / "12 s of 1 min 5 s". `static/seek.js` drives it; hidden without JavaScript, where the play link opens the phone's own player. The dot touches the line's very start at 0:00 and its very end when the clip is over; its 44 px touch area reaches 10 px past the line on each side. |
| **To the top** (`.to-top`) | every page | One round 48 px button with an up arrow, floating at the bottom right once the page has been scrolled about a screen down. On the chef's page it rides just above the ask bar and steps aside while the answer sheet is open; on a wide screen it sits in the margin beside the column, so it never covers a control. Its label for screen readers is "උඩටම යන්න" on the chef's side and "Back to top" on the sender's. Needs JavaScript. |
| **Back** (`.btn-back`, `.page-end`) | progress, review | "← All recipes" in words at the top (it used to be an icon alone), and "Back to top" and "All recipes" at the end of the review page. |

Icons are one inline SVG sprite per page (`ui.sprite()`): Lucide line icons, plus the WhatsApp and YouTube marks from Simple Icons. The pot artwork and its sketchy-line filters come from `ui.pot_art()` and `ui.doodles()`.

## 5. Verification

Checked on 29 Nov 2026 against a local run with fixture recipes (the five test videos, one in progress, one failed).

* **Screens:** home, sign in (with and without a wrong password), progress, error, review (closed and every section open), both 404s, and the chef's page (top, ticked ingredients, cook mode, recording, typing, the answer sheet, all steps) at 390 px in light and dark, and at 1280 px.
* **Flow:** password gate, WhatsApp share text, chef link without the password, every audio clip, a typed question, a follow-up, and a spoken question through a fake microphone, all against the real models. The answer starts playing about 7 s after sending.
* **No JavaScript:** the chef's page shows all 12 steps with 14 working audio links, and hides the ask bar.
* **Reflow:** no horizontal scroll at 320, 360 or 390 px on any page, with every review section open.
* **Contrast:** the pairs in the table above, measured in both themes.
* **Tests:** `python3 -m pytest -q tests` passes (46 tests at the time; 53 now).
* **Seek bars and navigation (checked later, 29 Nov 2026):** in Chromium at 375 px light and dark and at 1280 px: dragging the ingredients, step and answer bars, letting go on an idle answer (it plays from there), Next playing the next step while the previous bar resets, pause and resume on the review page, the step-by-step tile, a jump from "සියලුම පියවර", and "උඩටම යන්න". Clip lengths match `ffprobe` to the millisecond.

### Page weight (cold cache, bytes on the wire, 390 px, without audio or thumbnails)

| Page | Total | Fonts | HTML + CSS + JS |
|---|---|---|---|
| Chef | 157 KB | 127 KB | 30 KB |
| Review | 114 KB | 91 KB | 22 KB |
| Home | 60 KB | 42 KB | 17 KB |
| Progress | 44 KB | 27 KB | 17 KB |
| Sign in | 59 KB | 42 KB | 17 KB |

The cookbook chef's page was 172 KB. After the first visit, fonts, CSS and JS are cached for a year (`Cache-Control: immutable` on versioned URLs). Font URLs carry `?v=3`, which must be bumped if a font file changes.

## 6. Fonts and icons

All fonts are under the SIL OFL 1.1; the licence texts are in `app/static/fonts/`. They were cut with fonttools (subset, then the weight axis instanced where there is one), saved as woff2 with no hinting.

| File | From | Characters | Weights | Size |
|---|---|---|---|---|
| `noto-sans-sinhala-si.woff2` | Noto Sans Sinhala | SI | 400–700 | 65 KB |
| `noto-sans-sinhala-num.woff2` | Noto Sans Sinhala, Latin file | NUM | 400–700 | 5 KB |
| `yaldevi-700-si.woff2` | Yaldevi | SI | 700 | 35 KB |
| `urbanist.woff2` | Urbanist | basic Latin and punctuation | 500–800 | 20 KB |
| `instrument-serif-italic.woff2` | Instrument Serif italic | basic Latin and punctuation | 400 | 22 KB |
| `caveat.woff2` | Caveat | digits, letters and punctuation, kerning only | 600 | 7 KB |

* SI is `U+0964-0965, 0D80-0DFF, 200B-200D, 25CC`: the Sinhala block, dandas, joiners and the dotted circle.
* NUM is digits, punctuation, fractions and the degree sign. It is declared after the Sinhala file, so Sinhala text with digits gets its digits from it.

Icons: Lucide (`lucide-static`, ISC) and Simple Icons (CC0). The SVG paths are copied into `app/ui.py`, and credits are in `app/static/ICONS-LICENSE.txt`.

## 7. Sinhala strings to check

New with this look:

| Where | Sinhala | Meaning |
|---|---|---|
| Lead tile | අමුද්‍රව්‍ය අහන්න | Listen to the ingredients |
| Under it | මුලින්ම මේක අහලා බඩු ලෑස්ති කරගන්න | Listen to this first and get everything ready |
| Second tile | පියවරෙන් පියවර · පියවර 12 | Step by step · 12 steps |
| Servings | 3 දෙනෙකුට | For 3 people |
| Ask bar | ප්‍රශ්නයක් අහන්න · කතා කරන්න, නැත්නම් ලියන්න | Ask a question · Speak, or type |
| All steps | සියලුම පියවර | All the steps |
| Floating button | උඩටම යන්න | Go right to the top |
| Seek bar label (screen readers) | පියවර 3: ඉස්සරහට හෝ පස්සට යන්න | Step 3: go forward or back |
| Seek bar position (screen readers) | තත්පර 12, මුළු විනාඩි 1 තත්පර 5 | 12 seconds, of 1 minute 5 seconds in all |

Unchanged from before: "ලෑස්ති කරගත්ත ඒවා ලකුණු කරන්න." (tick what you've got ready), "නැත්නම්" (or else), "පියවර 12න් 2" (step 2 of 12), "බලාගන්න" (watch for).

## 8. Known gaps

* YouTube thumbnails can't load in the build sandbox, so local screenshots use a placeholder picture. Real devices show the video's own picture.
* The chef's page relies on `ask.js` for questions; its markup contract is in the header of that file.
