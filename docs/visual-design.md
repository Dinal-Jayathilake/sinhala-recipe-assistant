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
7. **Never leave someone wondering where they are.** In-page links glide (instantly under reduced motion), the place you land on glows soft green for a moment and takes focus, and there is always a way back: "උඩටම යන්න" on the chef's page, the app bar's back arrow ("All recipes") on the sender's.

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
| `SRA Flair` | Instrument Serif italic | the second line of a sender-side headline only; never on the cook's page |
| `SRA Hand` | Caveat, 600 | the short handwritten note on artwork ("1:42 so far") |

Sinhala lines run at 1.7 to 1.75 because the vowel signs above and below need room. Numbers that change (the elapsed clock, tallies) use tabular figures. Headings use `text-wrap: balance` and paragraphs `text-wrap: pretty`.

### Space, shape and motion

* **Space:** 4, 8, 12, 16, 20, 24, 32, 40, 48, 64 and 80 px. The page gutter is 16 px on phones and 32 px from 600 px up. The chef's page is at most 40 rem wide.
* **Controls:** 24, 32, 40, 48, 56 and 64 px.
* **Corners:** 8 px inside a sheet, 24 px for sheets and tiles, 32 px for big panels, round for controls.
* **Motion:** `--ease-out: cubic-bezier(.2, .8, .2, 1)` with 120, 200 and 320 ms. On the cook's page the new step or view slides in from the side you are moving towards (24 px, children staggered by 30 ms), a tick draws itself, the language thumb slides, the mic turns into the send arrow, and the answer sheet rises from the question bar. Under `prefers-reduced-motion` all of these, the spinners and smooth scrolling stop.

## 4. Components

| Component | Where | Notes |
|---|---|---|
| **Headline** (`.s-title`) | sender's pages | Urbanist 800, 28 px. Only the home page's second line, "Get it in Sinhala.", is Instrument Serif italic (`.tagline`); this is the one place the serif appears. Sign in and 404 put their second line in plain bold grey (`.plain`). |
| **Paste box** (`.paste`, `.paste-in`, `.paste-go`) | home, sign in | A 60 px white pill with a leading icon and a round 48 px green arrow, grey until something is typed; red ring and a red line under it on an error. |
| **Rows** (`.rows`, `.rrow`) | home, recipe | One white sheet (20 px corners), hairlines between rows. On home: a 48 px thumbnail, the English title and a plain status line (green "Ready to share · 2 h ago", "Writing the Sinhala recipe…", "Making it again · Recording the audio", red "Didn't work · not a recipe"), then a chevron. On a recipe the rows are `<details class="acc">` accordions (`.rrow.plain`): the chevron turns 90° and the body slides open (sender.js; without JS they simply open). A one-off black pill note (`.toast`) says "Recipe removed". |
| **Big art** (`.s-art`, `.s-hand`) | first make | The hand-drawn pot on a soft green panel, with the elapsed time written by hand. |
| **Stages** (`.stages`, `.stage`) | first make, making it again | A white sheet of rows: a green filled circle with a tick when done, a green spinner for the current one, an empty ring for the rest. Five rows for a first make, four (Watching the video, Writing the Sinhala recipe, Recording the audio, Ready to share) when a finished recipe is made again; both are driven by `/api/status` polling and the page reloads when the job ends. |
| **Recipe header and send card** (`.r-head`, `.status`, `.badge`, `.send`, `.round`) | recipe | English title, the Sinhala title under it in grey, then badges: green "Ready to share" ("Updated just now" for 2 minutes after it finishes), total time, "Serves N". The send card "Send it to the cook": the green "Share on WhatsApp" with a round 60 px copy-link button beside it (turns into a green tick for 1.6 s; hidden without JS), and a full-width outlined "Open the recipe page ↗". No cost, timings or model names on the page. |
| **Check the recipe / After sending** (`.group`, `.acc`, `.cols`, `.pair`, `.mini`, `.qa`) | recipe | Ingredients, Steps and Cooking tips open into two columns, "From the video" (English as extracted) and "For the cook" (Sinhala). Each step has a small play pill with its clip length (`.mini`); its seek bar appears once the clip has been started. "What the video didn't say" lists assumptions and what was left out. "Questions asked" shows how and when, the question in Sinhala with its English in grey when stored, the answer with its English, and a play pill for the spoken answer. |
| **Cook's page: three views** (`.view[data-view]`, `.appbar`, `.where`, `.track`) | cook | One page, three views switched by chef.js without a reload: *Get ready* (title, time and servings, the green lead player "Listen to the ingredients", the ingredient sheet, "Start cooking"), *Step* (the step's words at 21 px / 20 px English, the "Look for" cue card when there is one, one player "Listen to step 3", Back and Next) and *Finished* (a green tick that draws itself, "Enjoy!", the tips on a white sheet, "Listen to the whole recipe", "Watch the original video", "Start again", which returns to Get ready and clears the ticks). The sticky app bar has a back arrow (hidden on Get ready; on step 1 it goes to Get ready, later steps one step back, Finished to the last step), where you are in the middle ("Step 3 of 11"), the language switch and the light/dark button; under it a thin black line fills as the steps go by. The view, step and ticks are kept in sessionStorage (`cook:<token>`), so a refresh or a language switch keeps the place. Without JavaScript every view shows, stacked, with every step, and the play buttons are links to the MP3s. |
| **Language switch** (`.langsw`) | cook app bar | A segmented pill "සිං \| EN" whose black thumb slides to the chosen side. It sets the `lang` cookie and reloads; `?lang=si\|en` on `/r/{token}` does the same without JavaScript. The page is drawn in that language (`<html lang>`, every label from `ui.STRINGS`, recipe text from `english_view()` in English, falling back to the Sinhala piece by piece). Audio is always Sinhala. |
| **Player** (`.player`, `.player.lead`, `.disc`, `.player-lbl`) | cook, answers | One audio player everywhere: a 52 px green play disc (play, pause, spinner), what it plays in bold, the seek bar under the label. The lead player sits on light green, the others on white (grey inside the answer sheet). |
| **Ingredient sheet** (`.ings`, `.ing-row`, `.tick`) | Get ready | One white sheet of rows: a round tick (the check draws itself), the name, the amount, and, only where the recipe has one, a quiet grey line "නැත්නම්: … / Or: …". A tick dims the row; the count reads "3 / 11". When the last one is ticked, "Start cooking" pulses gently twice. |
| **Buttons** (`.go`, `.quiet`) | every view | `.go` is the one green, 60 px pill on a screen; `.quiet` is outlined. Back and Next are equal halves at the bottom of a step; on the last step Next reads "ඉවරයි / Done" with a tick. Next also reads the new step out when the cook has been listening to steps. |
| **Question bar** (`.askbar`, `.ask`, `.mic`, `.rec`) | cook, floating at the bottom | Always open: a white pill with the text box ("ප්‍රශ්නයක් අහන්න… / Ask a question…") and a round black mic. Typing turns the mic into a green up-arrow that sends; an empty box and a tap records. While recording the pill turns light green and shows a cancel button, level bars, the clock and "tap when done". |
| **Answer sheet** (`.sheet[data-sheet]`, `.sheet-top`) | above the question bar | Rises from the bar. "Answer" and an OK button, then one thing at a time: a single wait line (one spinner, one progress line) whose words move from hearing the question to finding the answer to preparing the voice; then the written answer (the English `answer_en` on the English page, else the Sinhala) and its player, with the voice already playing. If the voice takes more than 30 seconds, or the phone won't start it by itself, the written answer shows and the play button carries the state. Earlier answers are not listed on the cook's page (the sender's page shows them). |
| **Seek bar** (`.seek`, `.seek-in`, `.seek-t`) | under every clip: lead tile, each step, the whole recipe, answers, review steps | A native range input: a 6 px `--accent-track` line filled with `--accent` up to a 24 px `--accent` dot, whose clear border makes a 44 px hit area. Elapsed time on the left, the clip's length on the right (read from the MP3 header by `ui.mp3_seconds`, so it shows before anything loads). Dragging seeks live (at most every 150 ms); letting go of a clip that isn't playing plays it from there; a clip that isn't loaded yet starts where its bar was put. Arrows move 5 s. Screen readers hear "තත්පර 12, මුළු විනාඩි 1 තත්පර 5" / "12 s of 1 min 5 s". `static/seek.js` drives it; hidden without JavaScript, where the play link opens the phone's own player. The dot touches the line's very start at 0:00 and its very end when the clip is over; its 44 px touch area reaches 10 px past the line on each side. |
| **To the top** (`.to-top`) | every page | One round 48 px button with an up arrow, floating at the bottom right once the page has been scrolled about a screen down. On the chef's page it rides just above the ask bar and steps aside while the answer sheet is open; on a wide screen it sits in the margin beside the column, so it never covers a control. Its label for screen readers is "උඩටම යන්න" on the chef's side and "Back to top" on the sender's. Needs JavaScript. |
| **App bar, menu and confirm sheet** (`.appbar`, `.icon-btn`, `.menu`, `.scrim`, `.dialog`) | sender's pages | Back arrow ("All recipes") or the pot on the left, "Sinhala recipes" in the middle, the light/dark switch on the right. On a ready recipe a ⋮ "More actions" button opens a popover with "Make it again" and a red "Remove recipe"; each opens a bottom sheet that names the recipe and says what will happen, with the safe choice focused. Escape or the backdrop closes it; Tab stays inside. Without JS the same two forms sit at the end of the page. |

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
| `instrument-serif-italic.woff2` | Instrument Serif italic (home headline only) | basic Latin and punctuation | 400 | 22 KB |
| `caveat.woff2` | Caveat | digits, letters and punctuation, kerning only | 600 | 7 KB |

* SI is `U+0964-0965, 0D80-0DFF, 200B-200D, 25CC`: the Sinhala block, dandas, joiners and the dotted circle.
* NUM is digits, punctuation, fractions and the degree sign. It is declared after the Sinhala file, so Sinhala text with digits gets its digits from it.

Icons: Lucide (`lucide-static`, ISC) and Simple Icons (CC0). The SVG paths are copied into `app/ui.py`, and credits are in `app/static/ICONS-LICENSE.txt`.

## 7. The cook's page strings

Every word on the cook's page comes from one table, `ui.STRINGS = {"si": {...}, "en": {...}}`: the template gets it as `t`, chef.js and ask.js as `window.SRA.t`. `{n}` and `{total}` are filled in where they appear. Some of the Sinhala to check:

| Key | Sinhala | English |
|---|---|---|
| `where_home` | බඩු ලෑස්ති කරගන්න | Get everything ready |
| `step_of` | පියවර {total}න් {n} | Step {n} of {total} |
| `ing_listen` | අමුද්‍රව්‍ය අහන්න | Listen to the ingredients |
| `or` | නැත්නම් | Or |
| `start` | උයන්න පටන් ගන්න | Start cooking |
| `listen_step` | පියවර {n} අහන්න | Listen to step {n} |
| `look_for` | බලාගන්න | Look for |
| `prev` / `next` / `finish` | කලින් / ඊළඟ / ඉවරයි | Back / Next / Done |
| `done_h` | රසට කන්න! | Enjoy! |
| `all_listen` | මුළු රෙසිපියම අහන්න | Listen to the whole recipe |
| `video` | මුල් වීඩියෝව බලන්න | Watch the original video |
| `again` | මුල ඉඳන් ආයෙත් | Start again |
| `ask_ph` | ප්‍රශ්නයක් අහන්න… | Ask a question… |
| `answer` / `ok` | උත්තරය / හරි | Answer / OK |
| `w_find` / `w_voice` | උත්තරය හොයනවා… / හඬ ලෑස්ති කරනවා… | Finding the answer… / Preparing the voice… |
| `to_top` | උඩටම යන්න | Back to top |

The error lines (`err_*`) are the server's own Sinhala messages, with English beside them.

## 8. Known gaps

* YouTube thumbnails can't load in the build sandbox, so local screenshots use a placeholder picture. Real devices show the video's own picture.
* The chef's page relies on `ask.js` for questions; its markup contract is in the header of that file.
