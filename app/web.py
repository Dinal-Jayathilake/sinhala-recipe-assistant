"""Web app: the sender's side (password) and the chef's side (unguessable link). ADR-0007, ADR-0008."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import threading
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from . import obs, pipeline, qa, store, ui, voice
from .gemini import Usage

obs.setup()

ROOT = Path(__file__).resolve().parent
PASSWORD = os.environ.get("APP_PASSWORD", "")
SECRET = os.environ.get("APP_SECRET", "") or hashlib.sha256((PASSWORD + "salt-si-recipes").encode()).hexdigest()
QUESTIONS_PER_RECIPE_PER_DAY = int(os.environ.get("QA_LIMIT", "80"))

app = FastAPI(title="Sinhala recipe assistant", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
tpl = Jinja2Templates(directory=ROOT / "templates")
ui.install(app, tpl)


@app.middleware("http")
async def request_context(req: Request, call_next):
    """Tie every line written while serving a request to that request (and to Cloud Run's own request log line),
    and record requests that fail or crash. Successful requests are already in Cloud Run's request log."""
    tok = obs.bind(trace=obs.trace_for(req.headers.get("x-cloud-trace-context")), path=req.url.path)
    t = time.time()
    try:
        resp = await call_next(req)
        if resp.status_code >= 500:
            obs.event("request_failed", level=logging.ERROR, method=req.method, status=resp.status_code,
                      seconds=round(time.time() - t, 2))
        return resp
    except Exception:
        obs.failure("request_crashed", method=req.method, seconds=round(time.time() - t, 2))
        raise
    finally:
        obs.unbind(tok)

# ---------- auth (the sender's side only) ----------

COOKIE = "sra_auth"


def _sig() -> str:
    return hmac.new(SECRET.encode(), b"ok", hashlib.sha256).hexdigest()


def authed(req: Request) -> bool:
    return not PASSWORD or hmac.compare_digest(req.cookies.get(COOKIE, ""), _sig())


def need_auth(req: Request):
    if not authed(req):
        raise HTTPException(status_code=303, headers={"Location": "/login?next=" + urllib.parse.quote(req.url.path)})


@app.get("/login", response_class=HTMLResponse)
def login_page(req: Request, next: str = "/", bad: int = 0):
    return tpl.TemplateResponse(req, "login.html", {"next": next, "bad": bad})


@app.post("/login")
def login(password: str = Form(...), next: str = Form("/")):
    if PASSWORD and not hmac.compare_digest(password.strip(), PASSWORD):
        obs.event("login_failed", level=logging.WARNING)  # the attempt, never what was typed
        time.sleep(1)
        return RedirectResponse(f"/login?bad=1&next={urllib.parse.quote(next)}", status_code=303)
    # Only same-site paths: "//host" and "/\\host" are read by browsers as another site.
    safe = next.startswith("/") and not next.startswith(("//", "/\\"))
    resp = RedirectResponse(next if safe else "/", status_code=303)
    resp.set_cookie(COOKIE, _sig(), max_age=60 * 60 * 24 * 60, httponly=True, samesite="lax",
                    secure=os.environ.get("SECURE_COOKIES", "1") == "1")
    return resp


# ---------- jobs ----------

_running: set[str] = set()
_jobs_lock = threading.Lock()


def _job(token: str, url: str):
    usage = Usage()
    t0 = time.time()
    obs.bind(op="recipe", recipe=token, video_id=pipeline.video_id(url), trace=None, path=None)
    obs.event("recipe_started")
    stages: list[dict] = []  # base data: when each stage started and how long it took

    def stage(name: str, fn):
        t = time.time()
        try:
            return fn()
        finally:
            stages.append({"stage": name, "at": obs.now_iso(t), "seconds": round(time.time() - t, 2)})
            obs.event("recipe_stage", **stages[-1])

    try:
        store.set_status(token, "watching", "Watching the video", started=t0)
        ex, ex_model = stage("extract", lambda: pipeline.extract(url, usage))
        if not ex.is_recipe:
            obs.event("recipe_rejected", level=logging.WARNING, reason="not_a_recipe")
            store.set_status(token, "error", "This video doesn't look like a cooking recipe.", usage=usage.calls)
            return
        store.set_status(token, "adapting", "Writing the Sinhala recipe")
        si, si_model, remaining, rounds = stage("adapt", lambda: pipeline.adapt(ex, usage))
        store.set_status(token, "voicing", "Recording the Sinhala audio")
        recipe = {
            "token": token, "video_id": pipeline.video_id(url), "video_url": pipeline.canonical_url(url),
            "english": ex.model_dump(mode="json"), "sinhala": si.model_dump(mode="json"),
            "checks": {"passed": not remaining, "remaining_problems": remaining, "fix_rounds": rounds},
            "models": {"extract": ex_model, "adapt": si_model},
        }
        recipe["audio"] = stage("voice", lambda: voice.voice_recipe(recipe["sinhala"], store.rdir(token) / "audio",
                                                                    usage))
        recipe.update({"usage": usage.calls, "takes": usage.takes, "stages": stages, "cost_usd": usage.total_usd(),
                       "seconds": round(time.time() - t0, 1), "created": time.time()})
        store.save_recipe(token, recipe)
        store.set_status(token, "done", "Ready")
        obs.event("recipe_done", seconds=recipe["seconds"], fix_rounds=rounds, checks_passed=not remaining,
                  steps=len(recipe["sinhala"]["steps"]), ingredients=len(recipe["sinhala"]["ingredients"]))
    except Exception as e:
        obs.failure("recipe_failed", seconds=round(time.time() - t0, 2),
                    stage=(stages[-1]["stage"] if stages else None))
        # keep what a failed run spent: it never reaches a recipe.json
        store.set_status(token, "error", f"Something went wrong: {str(e)[:300]}", usage=usage.calls,
                         takes=usage.takes, stages=stages)
    finally:
        with _jobs_lock:
            _running.discard(token)


def start_job(token: str, url: str):
    with _jobs_lock:
        if token in _running:
            return
        _running.add(token)
    store.set_status(token, "queued", "Starting", started=time.time())
    threading.Thread(target=obs.in_context(_job), args=(token, url), daemon=True).start()


# ---------- the sender's side ----------

@app.get("/", response_class=HTMLResponse)
def home(req: Request, removed: int = 0):
    need_auth(req)
    return tpl.TemplateResponse(req, "home.html", {"recipes": store.list_recipes(), "removed": bool(removed)})


@app.post("/new")
def new(req: Request, url: str = Form(...), redo: int = Form(0)):
    need_auth(req)
    try:
        vid = pipeline.video_id(url.strip())
    except ValueError as e:
        return tpl.TemplateResponse(req, "home.html", {"recipes": store.list_recipes(), "error": str(e), "url": url},
                                    status_code=400)
    token = store.token_for_video(vid)
    st = store.get_status(token) or {}
    if redo or st.get("state") in (None, "error") or (st.get("state") not in ("done",) and token not in _running):
        start_job(token, url.strip())
    return RedirectResponse(f"/h/{token}", status_code=303)


def with_fresh_audio(token: str, recipe: Optional[dict]) -> Optional[dict]:
    """The recipe with a version on every clip name ("step-1.mp3?v=1795940467"). Clips are cached for a year, and
    making a recipe again writes new audio under the same names, so without the version a phone that played the
    old clip keeps playing it. The version is when the recipe was last written."""
    audio = (recipe or {}).get("audio")
    if not audio:
        return recipe
    try:
        v = int((store.rdir(token) / "recipe.json").stat().st_mtime)
    except OSError:
        return recipe
    tag = lambda name: f"{name}?v={v}" if name else name  # noqa: E731
    fresh = {k: tag(n) for k, n in audio.items() if isinstance(n, str)}
    fresh["steps"] = {k: tag(n) for k, n in (audio.get("steps") or {}).items()}
    return {**recipe, "audio": {**audio, **fresh}}


@app.get("/h/{token}", response_class=HTMLResponse)
def sender_view(req: Request, token: str, busy: int = 0):
    need_auth(req)
    st = store.get_status(token)
    if not st:
        raise HTTPException(404)
    # The stored recipe is loaded whatever the status: while a finished recipe is being made again its recipe.json
    # stays (the cook's link keeps working), and the page shows that recipe's header with the stages under it.
    recipe = with_fresh_audio(token, store.get_recipe(token))
    remake = bool(recipe) and st["state"] not in ("done", "error")
    chef_url = str(req.base_url).rstrip("/") + f"/r/{token}"
    if req.headers.get("x-forwarded-proto") == "https":
        chef_url = chef_url.replace("http://", "https://")
    share = None
    if recipe and st["state"] == "done":
        msg = f"{recipe['sinhala']['title_si']}\n🍳 රෙසිපිය අහන්න / කියවන්න:\n{chef_url}"
        share = "https://wa.me/?text=" + urllib.parse.quote(msg)
    fresh = st["state"] == "done" and time.time() - float(st.get("updated") or 0) < 120  # "Updated just now"
    return tpl.TemplateResponse(req, "sender.html", {"st": st, "r": recipe, "token": token, "chef_url": chef_url,
                                                   "share": share, "qa": good_answers(token), "remake": remake,
                                                   "fresh": fresh, "busy": bool(busy)})


@app.post("/h/{token}/delete")
def delete_recipe(req: Request, token: str):
    """Remove a recipe, its audio and its questions; the cook's link stops working. Refused while its job runs."""
    need_auth(req)
    try:
        store.rdir(token)
    except ValueError:
        raise HTTPException(404)
    with _jobs_lock:  # held while deleting, so a job can't start on a half-removed folder
        if token in _running:
            return RedirectResponse(f"/h/{token}?busy=1", status_code=303)
        found = store.delete_recipe(token)
    if not found:
        raise HTTPException(404)
    obs.event("recipe_removed", recipe=token)
    return RedirectResponse("/?removed=1", status_code=303)


@app.get("/api/status/{token}")
def status(token: str):
    st = store.get_status(token)
    if not st:
        raise HTTPException(404)
    return {k: st.get(k) for k in ("state", "message", "started", "updated")}


# ---------- chef's side ----------

def good_answers(token: str) -> list[dict]:
    """Stored answers worth showing or giving the model as history. Before the 29 Nov fix an answer could be saved
    with the model's JSON in it (and its voice read that JSON out), so those are left out rather than shown again.
    So is a question that arrived garbled ("?????" from a client that mangled the Sinhala): there is nothing to read."""
    return [q for q in store.qa_log(token) if q.get("answer_si") and "{" not in q["answer_si"]
            and any(ch.isalpha() for ch in (q.get("heard_si") or q.get("asked_text") or ""))]


@app.get("/r/{token}", response_class=HTMLResponse)
def chef(req: Request, token: str):
    r = with_fresh_audio(token, store.get_recipe(token))
    if not r:
        raise HTTPException(404, "not found")
    lang = ui.cook_lang(req)  # ?lang=si|en, else the `lang` cookie, else Sinhala
    resp = tpl.TemplateResponse(req, "chef.html", {"r": r, "token": token, "lang": lang, "t": ui.STRINGS[lang],
                                                   "c": ui.cook_view(r, lang)})
    if req.query_params.get("lang") in ui.LANGS:  # the switch without JavaScript: remember the choice
        resp.set_cookie("lang", lang, max_age=60 * 60 * 24 * 365, samesite="lax")
    return resp


@app.get("/r/{token}/a/{name}")
def audio(token: str, name: str):
    if "/" in name or not name.endswith(".mp3"):
        raise HTTPException(404)
    p = store.rdir(token) / "audio" / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})


_qa_counts: dict[tuple[str, str], int] = defaultdict(int)
_qa_audio: dict[tuple[str, int], threading.Event] = {}
_qa_audio_lock = threading.Lock()
SAY = {
    "limit": "අද ප්‍රශ්න ගොඩක් අහලා. හෙට ආයෙත් උත්සාහ කරන්න.",
    "too_short": "ප්‍රශ්නය ඇහුණේ නෑ. බොත්තම ඔබලා ටිකක් වෙලා කතා කරන්න.",
    "unclear": "සමාවෙන්න, ප්‍රශ්නය හරියට ඇහුණේ නෑ. ආයෙත් ටිකක් ළඟින් කියන්න.",
    "server": "සමාවෙන්න, දැන් උත්තර දෙන්න බැරි වුණා. ආයෙත් අහන්න.",
}


def _qa_mp3(token: str, qid: int) -> Path:
    return store.rdir(token) / "audio" / f"qa-{qid}.mp3"


def ensure_qa_audio(token: str, qid: int, text: str) -> threading.Event:
    """Start the spoken answer at most once per question; the returned event is set when the attempt finishes.

    It used to be made lazily on the first GET of the mp3, so a browser retry started a second TTS run that
    overwrote the file while the first response was still streaming it.
    """
    key = (token, qid)
    with _qa_audio_lock:
        ev = _qa_audio.get(key)
        if ev is not None:
            return ev
        ev = _qa_audio[key] = threading.Event()
        if _qa_mp3(token, qid).exists():
            ev.set()
            return ev

    def run():
        obs.bind(op="answer_audio", recipe=token, question=qid, trace=None, path=None)
        usage = Usage()
        try:
            voice.speak(text, _qa_mp3(token, qid), usage, stage="tts-qa", retries=1)  # one re-take: he is waiting
        except Exception:
            obs.failure("answer_audio_failed")
            with _qa_audio_lock:
                _qa_audio.pop(key, None)  # allow one more try on the next request
        finally:
            if usage.calls:  # the voice calls belong with the question's own base data
                try:
                    store.add_qa_usage(token, qid, usage.calls, usage.takes)
                except Exception:
                    obs.failure("answer_audio_usage_not_saved")
            ev.set()

    threading.Thread(target=obs.in_context(run), daemon=True).start()
    return ev


@app.post("/r/{token}/ask")
async def ask(token: str, text: str = Form(""), audio_file: UploadFile | None = File(None)):
    r = await run_in_threadpool(store.get_recipe, token)
    if not r:
        raise HTTPException(404)
    day = time.strftime("%Y-%m-%d")
    if _qa_counts[(token, day)] >= QUESTIONS_PER_RECIPE_PER_DAY:
        return JSONResponse({"error": SAY["limit"], "reason": "limit"}, status_code=429)
    data = await audio_file.read() if audio_file else None
    if not text.strip() and not data:
        raise HTTPException(400, "empty question")
    _qa_counts[(token, day)] += 1
    usage = Usage()
    obs.bind(op="question", recipe=token)
    t0 = time.time()
    # sizes only: what he asked is in qa.json, not in the logs
    obs.event("question_asked", by_voice=bool(data), audio_bytes=len(data) if data else None,
              text_chars=len(text.strip()) or None)

    def work():
        # Blocking work (ffmpeg + a ~10 s Gemini call) runs in the thread pool. Run inline in this async handler,
        # it froze the whole server, status polling and audio included, for every question.
        history = good_answers(token)
        ans = qa.answer(r, text=text.strip() or None, audio=data, history=history, usage=usage)
        item = {"asked_text": text.strip(), "by_voice": bool(data), **ans, "usage": usage.calls,
                "cost_usd": usage.total_usd()}
        qid = store.add_qa(token, item)
        obs.bind(question=qid)
        ensure_qa_audio(token, qid, ans.get("speech_si") or ans["answer_si"])
        return qid, ans

    try:
        qid, ans = await run_in_threadpool(obs.in_context(work))
    except (qa.TooShort, qa.Unclear) as e:
        reason = "too_short" if isinstance(e, qa.TooShort) else "unclear"
        obs.event("question_not_heard", reason=reason, seconds=round(time.time() - t0, 2))
        return JSONResponse({"error": SAY[reason], "reason": reason}, status_code=422)
    except Exception:
        obs.failure("question_failed", seconds=round(time.time() - t0, 2))
        return JSONResponse({"error": SAY["server"], "reason": "server"}, status_code=502)
    obs.event("question_answered", question=qid, seconds=round(time.time() - t0, 2), model=ans.get("model"),
              scaled=bool(ans.get("scaled")))
    return {"id": qid, "heard_si": ans.get("heard_si", ""), "answer_si": ans["answer_si"],
            "answer_en": ans.get("answer_en") or "", "question_en": ans.get("question_en") or "",
            "audio": f"/r/{token}/qa/{qid}.mp3"}


@app.get("/r/{token}/qa/{qid}.mp3")
def qa_audio(token: str, qid: int):
    p = _qa_mp3(token, qid)
    if not p.exists():
        item = next((q for q in store.qa_log(token) if q["id"] == qid), None)
        if not item:
            raise HTTPException(404)
        ensure_qa_audio(token, qid, item.get("speech_si") or item["answer_si"]).wait(timeout=90)
        if not p.exists():
            raise HTTPException(503, "audio not ready", headers={"Retry-After": "3"})
    return FileResponse(p, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/health")
def health():
    return {"ok": True}
