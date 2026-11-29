# Sinhala recipe assistant: design

Status: built and deployed · 29 Nov 2026 · decisions live in [`decisions/`](decisions/)

## 1. Who uses it and what "done" means

| Person | Device | What they do | What success looks like |
|---|---|---|---|
| **The sender** | Phone or laptop, reads English | Pastes a YouTube link, checks the result, taps **Share on WhatsApp** | One paste, one tap. A result in a few minutes. |
| **The chef** (cook) | Smartphone, WhatsApp, reads and speaks Sinhala only | Opens the link from WhatsApp, **listens** step by step while cooking, asks questions out loud | The chef cooks the dish without asking anyone for help. |

The bar: the chef has to be able to *cook* from it, will mostly *listen*, and every result must come straight from the tool, never edited by hand.

## 2. Flow

```
Sender: paste ──────► [1 Extract] ──► [2 Adapt to Sinhala] ──► [3 Check] ──► [4 Voice] ──► recipe page
                     Gemini watches   cook-ready, metric,      script, numbers,  per-step      │
                     the video        local swaps, SL kitchen  schema; retry     audio clips   ▼
                                                                                         Share on WhatsApp
Chef: opens link ──► listens / reads step by step ──► taps 🎤 and asks ──► [5 Answer] ──► Sinhala text + audio
```

1. **Extract** (English, structured JSON). Gemini gets the YouTube URL directly ([ADR-0002](decisions/0002-gemini-reads-youtube-directly.md)) and returns title, servings, ingredients (quantity, unit, *where it came from*: spoken, on screen, description, or estimated), equipment, steps (time, temperature, visual cue), and what it left out (sponsor talk, variations).
2. **Adapt** (Sinhala, structured JSON). Not a translation ([ADR-0003](decisions/0003-two-stage-extract-then-adapt.md)): grams/ml plus a familiar kitchen measure (tea cup, tablespoon), °C and gas-flame level, Sri Lankan substitutes, a stovetop/pan alternative when the recipe needs an oven, colloquial spoken Sinhala, and an honest "the video didn't say, about this much" for estimated amounts.
3. **Check** ([ADR-0004](decisions/0004-sinhala-quality-guards.md)): Sinhala-script-only check, numbers match the English extraction, schema valid. On failure, regenerate once with the error fed back, then fall back to the next model.
4. **Voice** ([ADR-0005](decisions/0005-voice-gemini-tts.md)): a separate *spoken* script (numbers written as Sinhala words, short sentences), one audio clip for the ingredient list and one per step, plus a "play all" track. Every clip is transcribed back and recorded again if it doesn't match the script ([ADR-0013](decisions/0013-hear-every-clip-back.md)).
5. **Answer** ([ADR-0006](decisions/0006-follow-up-voice-and-text.md)): the question (voice or text) goes to Gemini with the full recipe as context. The reply is short spoken Sinhala, shown as text and played as audio. Scaling ("for six people") uses the structured quantities, so numbers are calculated rather than guessed.

## 3. UI direction

**The look: calm screens in one green** ([ADR-0012](decisions/0012-calm-screens-one-green.md), details in [visual-design.md](visual-design.md)). A sage-grey page, lists in one white sheet, black to mark where you are and one green for the thing to press, so the step, its play button and the mic are the only strong shapes on the chef's screen.

**Chef page: "listen first, cook mode".** Inspired by the cook modes in recipe apps (NYT Cooking, Google's recipe cook mode): one step on screen at a time, big type, screen kept awake.
- Large Sinhala type (Noto Sans Sinhala body at 18 px, steps at 24 px, Yaldevi bold titles), high contrast, no English apart from the video link.
- One big ▶ per step. Next/back buttons sized for wet or floury fingers (at least 56 px). Ingredients are a tick-off list with their own ▶.
- A fixed 🎤 **ප්‍රශ්නයක් අහන්න** (ask a question) button: tap to talk (tap again to send), or type. The answer is read aloud automatically.
- Screen Wake Lock so the phone doesn't lock mid-recipe. Audio files are cached after the first play.
- An "original video" link at the bottom, for when the chef wants to see a technique.

**Sender's pages: minimal and in English.** A paste box, a progress indicator for the two-to-three-minute pipeline, a preview of the Sinhala page with an English side-by-side (so the sender can sanity-check), **Share on WhatsApp** (`wa.me/?text=`), and a list of past recipes.

## 4. Architecture

One small Python service ([ADR-0007](decisions/0007-stack-and-hosting.md)): FastAPI with server-rendered HTML and a little vanilla JS, Gemini via the `google-genai` SDK, recipes stored as JSON plus MP3s in object storage. Jobs run in the background and the page polls, so the 25–70 s extraction never hits a request timeout. Access: a password on the sender's side, an unguessable per-recipe link for the chef ([ADR-0008](decisions/0008-access-password-and-share-links.md)).

## 5. How we'll know the Sinhala is right

- **Automatic** on every run: script check, number match, schema, and a "could the chef cook this?" self-review (every ingredient used in a step, every step has its amounts, no step depends on watching the video).
- **Human**: a native Sinhala speaker scores all 5 test videos against a short rubric: clear, natural, cookable, correct amounts, sounds right when played. Plus 5 follow-up questions per recipe (substitution, scaling, timing, "what if it burns", equipment). Prompt fixes go back into the pipeline and the videos are re-run; nothing is edited by hand.
- **Unseen videos**: 2–3 cooking videos we haven't tuned on, run with the final settings.

## 6. Out of scope (on purpose)

WhatsApp automation (a share button is enough), user accounts, editing recipes by hand, offline mode, a native app, and languages other than Sinhala.
