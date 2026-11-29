# Visual design: the minimalist cookbook

How the app looks and why. The decision and the options we drew are in [ADR-0011](decisions/0011-minimalist-cookbook-look.md), which replaces the earlier "kitchen ticket" look ([ADR-0009](decisions/0009-visual-identity.md)). The product and system design is in [design.md](design.md).

> This file is `visual-design.md` rather than `DESIGN.md` because `docs/design.md` already exists. The two names would collide on macOS and Windows, which ignore case.

## 1. Concept

Every page is laid out like a page in a printed minimalist cookbook. The page is white, with a light serif title and a line icon in a soft saffron circle. A thin rule sits under each section heading and a short saffron dash closes each cover. Facts sit in a quiet row of three, and the buttons are square and dark. Nothing is boxed in a card. The only colour that stands out is saffron, and it is used for decoration and for marking where you are, never for something you have to read.

On the chef's page this calm is the point. The step, its play button and the mic are the only strong shapes on screen, so the eye goes straight to them.

## 2. Principles

1. **Listening first.** On the chef's page the most obvious control is always a play button. Next reads the new step aloud, and the answer to a question is read aloud.
2. **One thing at a time.** Cook mode shows one step. The ask bar has one big button.
3. **Arm's length, wet hands.** Sinhala body text is 19 px with a 1.8 line height, and the step text is 22 px. Next, Back, the mic and the keyboard button are 56 to 60 px tall, in the bottom half for the thumb.
4. **Quiet, not decorated.** 1 px rules, square corners, no gradients, no glass and no cards. The only shadows are on the answer sheet and the timer chips, so they read as sitting above the page.
5. **It works without JavaScript.** Every play control is a link to the MP3, and the whole recipe, every step included, is readable with scripts off. JavaScript adds cook mode, timers, ticks and questions.
6. **Nothing moves the layout.** Labels that change reserve their width, fonts use `font-display: swap`, and pictures have a fixed aspect ratio with a placeholder behind them.

## 3. Tokens

All tokens live at the top of `app/static/app.css`. Dark mode follows the system setting (`prefers-color-scheme`).

### Colour

| Token | Light | Dark | Role | Contrast on the page (light / dark) |
|---|---|---|---|---|
| `--paper` | `#ffffff` | `#161616` | the page | |
| `--ink` | `#303030` | `#ededed` | titles, strong text, primary buttons | 13.2 / 15.5 |
| `--text` | `#3a3a3a` | `#e2e2e2` | body | 11.4 / 14.0 |
| `--soft` | `#555555` | `#c2c2c2` | secondary text, ledes | 7.5 / 10.2 |
| `--muted` | `#6e6e6e` | `#a6a6a6` | labels, meta | 5.1 / 7.4 (4.6 / 6.5 on `--wash`) |
| `--rule` | `#d6d6d6` | `#3c3c3c` | the rule under a heading | decoration |
| `--hair` | `#e8e8e8` | `#2a2a2a` | lines between rows | decoration |
| `--wash` | `#f4f4f2` | `#222220` | picture placeholder, quiet fills | |
| `--tint` | `#f6e6be` | `#4a3d1f` | saffron circles: icons, step number, play discs | ink on it 10.7 / 9.1 |
| `--deep` | `#c4962c` | `#d9ae4e` | the short dash, the "working" dot, the current-step underline | decoration only (2.7 on white) |
| `--warn` | `#8a5a00` | `#e7b65a` | "approximate" tags | 5.9 / 9.7 |
| `--bad` | `#b3261e` | `#ff8a80` | errors | 6.5 / 7.9 |
| `--ok` | `#2d6a46` | `#7fd1a1` | ready, checks passed | 6.4 / 9.9 |
| `--rec` | `#c0392b` | `#e0574a` | recording and time's up, as text or a ring | 5.4 / 4.9 |
| `--rec-fill` | `#c0392b` | `#c0392b` | the same red as a fill under white text | white on it 5.4 |

Rules:
* Saffron is never text and never the only sign of a state. The current step in "all steps" is underlined in saffron and also carries `aria-current`; the "working" dot sits next to the words.
* Status always has a word or an icon as well as a colour: a check and "Ready to send", "Didn't work", "නවත්වන්න".
* Primary buttons are an ink fill, secondary buttons a 1 px ink outline. In dark mode they swap with the tokens.

### Type

| Family (CSS name) | Source | Used for |
|---|---|---|
| `SRA Serif` | Noto Serif Sinhala, 400–500 | Sinhala headings: recipe title, section headings, "step 2 of 3", the question in the sheet |
| `SRA Sinhala` | Noto Sans Sinhala, 400–700 | all Sinhala body text |
| `SRA Garamond` | EB Garamond, 400–500 | English headings on the sender's pages |
| `SRA Figures` | EB Garamond digits and punctuation only, 400–500 | the chef's step numbers and timers |
| `SRA Jost` | Jost, 400–500 | English body text, and any Latin letters inside Sinhala text (for example the C in 175°C) |

Scale. **Chef page:** body 1.1875 rem / 1.8, step text 1.375 rem / 1.75, title 1.875 rem / 1.4, section heading 1.5 rem / 1.5, step number 2.125 rem in a 64 px circle. **Sender's pages:** body 1 rem / 1.6, `.display` 2.625 rem (2.375 rem on the review page), `.h-2` 1.75 rem.

Sinhala lines run at 1.75 to 1.8 because the vowel signs above and below need room. Numbers that change (timers, the elapsed clock, tallies) use tabular figures. Headings use `text-wrap: balance` and paragraphs `text-wrap: pretty`.

### Space, shape and motion

* **Space:** 4, 8, 12, 16, 24, 32, 48 and 64 px (`--s1` to `--s8`). The page gutter is 24 px on phones and 32 px from 600 px up. The chef's page is at most 40 rem wide.
* **Shape:** square corners everywhere except the circles (badges, step number, play discs, timer ring). Badges are 56 px (36 px small).
* **Motion:** `--ease-out: cubic-bezier(.2, .8, .2, 1)` with 120, 200 and 320 ms. The new step slides 12 px in from the side you're moving towards. The sheet rises from the ask bar. The timer icon shakes when time is up. Under `prefers-reduced-motion` the slide, shake and spinners stop.

## 4. Components

| Component | Where | Notes |
|---|---|---|
| **Cover** (`.cover`, `.badge`, `.display`, `.lede`, `.dash`) | home, sign in, progress, error, both 404s | Centred icon circle, serif title, a short lede and the saffron dash. |
| **Recipe index** (`.index`, `.index-row`) | home | Thumbnail, English title, Sinhala title, then the state and how long ago. On phones the state moves under the title so nothing is cut off. |
| **Stages** (`.stages`, `.stage`) | progress | Five rows: a filled ink circle with a check when done, a saffron circle with a spinner for the current one, an empty ring for the rest. An elapsed clock above. |
| **Error** (`.is-error`, `.err-detail`) | progress page when a job fails | A plain sentence ("Something went wrong while making it. Trying again usually works.") with the raw pipeline message folded away under "Technical details". Known messages, such as "This video doesn't look like a cooking recipe.", are shown as they are. |
| **Review header** (`.r-head`) | review | Picture, "Ready to send", both titles, then "Send to the chef" (WhatsApp), "Copy link" and "See the chef's page". |
| **Side by side** (`.sbs-row`) | review | What the tool understood from the video on the left, what the chef reads on the right, aligned by ingredient; every step has a small play button. |
| **How it was made** (`.details`) | review aside | Checks, fix rounds, time, cost, models and the video. "Make it again" asks for a second press. |
| **Facts** (`.facts`) | chef top | Three columns with a line icon each: total time, servings, number of steps. |
| **Play button** (`.play`, `.disc`, `.meter`) | chef intro, every step, play-all, answers | A link to the MP3 with a saffron disc. Playing turns the disc ink. A hairline meter fills under the label. |
| **Ingredient row** (`.ing`) | chef | Amount on the left, name with note and substitute in the middle, a 28 px round checkbox on the right; the whole row is the label. Ticked rows go muted, and the count shows "2 / 4". |
| **Step** (`.step`, `.step-no`, `.step-bar`, `.cue`) | chef cook mode | The number in a saffron circle, "පියවර 3න් 2" and the time, a progress line, the step, then "බලාගන්න" (what to look for), then play and timer. |
| **Timer** (`.timer`, `.dock`) | steps with a duration | Starts from the button and keeps running while you move between steps; other steps' timers sit as chips above the ask bar. Time's up turns it red, beeps three times every 4 s and vibrates. Timers survive a reload. |
| **Ask bar** (`.askbar`, `.mic`, `.square`, `.ask-form`) | chef, fixed at the bottom | A white bar with a hairline on top. The mic is a full-width ink button, with a square keyboard button beside it. Recording turns the mic red with live level bars and a clock, and shows a cancel button. |
| **Answer sheet** (`.sheet`) | above the ask bar | The question with a mic or keyboard icon, then the wait line, then the answer and its play button. Every answer is also kept in "ඔබේ ප්‍රශ්න" lower on the page. |

Icons are one inline SVG sprite per page (`ui.sprite()`): Lucide line icons, plus the WhatsApp and YouTube marks from Simple Icons. No emoji are used as icons.

## 5. Verification

Checked on 29 Nov 2026 against a local run with fixture recipes (one ready, one in progress, one failed). The scripts are not part of the app.

* **Screens:** home, sign in (with and without a wrong password), progress, error, review, both 404s, and the chef's page (top, ingredients with ticks, cook mode, a running timer, recording, typing, the answer sheet, all steps) at 390 px, in light and dark.
* **Questions end to end:** a typed question with the answer endpoint stubbed: the bar goes to "sending", the sheet shows the answer and plays it, and the answer is added to "ඔබේ ප්‍රශ්න". No page errors.
* **No JavaScript:** the chef's page shows every ingredient and every step with working audio links, and hides the JavaScript-only controls.
* **Reflow:** no horizontal scroll at 320, 360 or 390 px on home, review, error or the chef's page. Desktop (1280 px) shows the review page in two columns with the details aside.
* **Fonts:** the titles, step numbers, ingredients, and the English labels inside Sinhala blocks all render in the self-hosted faces (checked with the browser's platform-font report), with no system fallback.
* **Contrast:** the token pairs in the table above, in both themes. Every text pair passes AA.
* **Tests:** `python3 -m pytest -q tests` passes (29 tests).

### Page weight (cold cache, bytes on the wire, 390 px)

| Page | Total | Fonts | HTML + CSS + JS |
|---|---|---|---|
| Chef | 172 KB | 147 KB | 25 KB |
| Review | 190 KB | 174 KB | 16 KB |
| Home | 139 KB | 124 KB | 14 KB |
| Progress | 68 KB | 53 KB | 14 KB |
| Sign in | 67 KB | 53 KB | 14 KB |

The kitchen-ticket chef's page was about 130 KB. The difference is the serif Sinhala face (50 KB), which is what gives the titles their cookbook feel. After the first visit, fonts, CSS and JS are cached for a year (`Cache-Control: immutable` on versioned URLs). Font URLs carry `?v=2`, which must be bumped if a font file changes.

## 6. Fonts and icons

Sources: `@fontsource-variable/noto-sans-sinhala`, `noto-serif-sinhala`, `eb-garamond` and `jost`, all 5.3.0, under the SIL OFL 1.1. The licence texts are in `app/static/fonts/`. They were cut with fonttools: subset first, then the weight axis instanced to the range below.

| File | From | Characters | Weight axis | Size |
|---|---|---|---|---|
| `noto-sans-sinhala-si.woff2` | Noto Sans Sinhala, Sinhala file | SI | 400–700 | 65 KB |
| `noto-sans-sinhala-num.woff2` | Noto Sans Sinhala, Latin file | NUM | 400–700 | 5 KB |
| `noto-serif-sinhala-si.woff2` | Noto Serif Sinhala, Sinhala file | SI | 400–500 | 49 KB |
| `eb-garamond-latin.woff2` | EB Garamond, Latin file | LATIN | 400–500 | 36 KB |
| `eb-garamond-num.woff2` | EB Garamond, Latin file | NUM | 400–500 | 10 KB |
| `jost-latin.woff2` | Jost, Latin file | LATIN | 400–500 | 16 KB |

* SI is `U+0964-0965, 0D80-0DFF, 200B-200D, 25CC`: the Sinhala block, dandas, joiners and the dotted circle.
* NUM is `U+0020-0040, 005B-005F, 007B-007E, 00A0, 00B0, 00B7, 00BC-00BE, 00D7, 2013-2014, 2018-201D, 2026, 2044, 2212`: digits, punctuation and fractions.
* LATIN is basic Latin, Latin-1, typographic quotes and dashes, arrows and the euro sign.
* Where one family has two files, the smaller one is declared last, so a page that needs only digits downloads only that file. `SRA Figures` is a separate family so the sender's pages never load it.
* Options: `layout_features=*`, all name records kept, no hinting, woff2.

Icons: Lucide (`lucide-static`, ISC) and Simple Icons (CC0). The SVG paths are copied into `app/ui.py`, and credits are in `app/static/ICONS-LICENSE.txt`.

## 7. Sinhala strings to check

These are new with this look. Everything else on the chef's page is unchanged from before.

| Where | Sinhala | Meaning |
|---|---|---|
| Facts | මුළු කාලය · කී දෙනෙකුට · පියවර | Total time · For how many · Steps |
| Intro play button | අමුද්‍රව්‍ය අහන්න | Listen to the ingredients |
| Under it | මුලින්ම මේක අහලා බඩු ලෑස්ති කරගන්න | Listen to this first and get everything ready |
| Ingredients note | ලෑස්ති කරගත්ත ඒවා ලකුණු කරන්න. | Tick the ones you've got ready. |
| Checkbox name (screen readers) | {ingredient} ලෑස්තියි | {ingredient} is ready |
| Substitute | නැත්නම් {substitute} | Or else {substitute} |
| Step heading | පියවර 3න් 2 | Step 2 of 3 |
| Step time | විනාඩි 2ක් පමණ | About 2 minutes |
| Cue label | බලාගන්න | Watch for |
| Jump links name (screen readers) | මේ පිටුවේ | On this page |

"පියවර 3න් 2" and "බලාගන්න" are the two we are least sure sound natural.

## 8. Known gaps

* YouTube thumbnails can't load in the build sandbox, so local screenshots use a placeholder picture. Real devices show the video's own picture.
* The chef's page relies on `ask.js` for questions; its markup contract is in the header of that file.
* We plan to revisit the design once the whole flow is working end to end.
