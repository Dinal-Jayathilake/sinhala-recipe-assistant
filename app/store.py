"""File-based storage. On Cloud Run DATA_DIR is a Cloud Storage bucket mounted as a volume (ADR-0007)."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Optional

DATA = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
_lock = threading.Lock()


def _read(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def rdir(token: str) -> Path:
    if not token.replace("-", "").replace("_", "").isalnum():
        raise ValueError("bad token")
    return DATA / "recipes" / token


def index() -> dict:
    return _read(DATA / "index.json", {})


def token_for_video(video_id: str, create: bool = True) -> Optional[str]:
    with _lock:
        idx = index()
        if video_id in idx:
            return idx[video_id]
        if not create:
            return None
        tok = secrets.token_urlsafe(16)  # 128-bit, unguessable (ADR-0008)
        idx[video_id] = tok
        _write(DATA / "index.json", idx)
        return tok


def set_status(token: str, state: str, message: str = "", **extra) -> None:
    st = get_status(token) or {}
    st.update({"state": state, "message": message, "updated": time.time(), **extra})
    st.setdefault("started", time.time())
    _write(rdir(token) / "status.json", st)


def get_status(token: str) -> Optional[dict]:
    return _read(rdir(token) / "status.json")


def save_recipe(token: str, recipe: dict) -> None:
    _write(rdir(token) / "recipe.json", recipe)


def get_recipe(token: str) -> Optional[dict]:
    return _read(rdir(token) / "recipe.json")


def list_recipes() -> list[dict]:
    """Every recipe for the sender's list. A recipe being made again still has its stored recipe.json (the cook's
    link keeps working meanwhile), so it keeps its title and is marked `remaking`."""
    out = []
    for vid, tok in index().items():
        st = get_status(tok) or {}
        state = st.get("state", "?")
        r = get_recipe(tok)
        out.append({"token": tok, "video_id": vid, "state": state, "updated": st.get("updated", 0),
                    "message": st.get("message") or "",
                    "remaking": bool(r) and state not in ("done", "error"),
                    "title": (r.get("english") or {}).get("title") or vid if r else vid,
                    "title_si": (r.get("sinhala") or {}).get("title_si", "") if r else ""})
    return sorted(out, key=lambda x: -x["updated"])


def _remove_tree(d: Path) -> None:
    """Delete a folder. shutil.rmtree first; on the Cloud Storage FUSE mount that can fail part-way (directories
    there are implied by object names), so then unlink what is left file by file, deepest first. Symlinks are
    removed, never followed."""
    if not d.exists() and not d.is_symlink():
        return
    try:
        shutil.rmtree(d)
        return
    except OSError:
        pass
    for root, dirs, files in os.walk(d, topdown=False, followlinks=False):
        for name in files + [x for x in dirs if os.path.islink(os.path.join(root, x))]:
            try:
                os.unlink(os.path.join(root, name))
            except FileNotFoundError:
                pass
        for name in dirs:
            try:
                os.rmdir(os.path.join(root, name))
            except OSError:
                pass  # a symlink (already unlinked) or a folder FUSE no longer lists
    try:
        d.rmdir()
    except FileNotFoundError:
        pass


def delete_recipe(token: str) -> bool:
    """Remove a recipe for good: its entry in index.json, then its folder (recipe.json, status.json, qa.json and the
    audio). The index goes first, so a half-finished delete never shows in the list. Returns whether there was
    anything to remove. rdir() rejects anything that isn't a plain token, so this never leaves DATA/recipes."""
    d = rdir(token)
    with _lock:
        idx = index()
        kept = {vid: tok for vid, tok in idx.items() if tok != token}
        found = len(kept) != len(idx)
        if found:
            _write(DATA / "index.json", kept)
    found = found or d.exists()
    _remove_tree(d)
    return found


def qa_log(token: str) -> list[dict]:
    return _read(rdir(token) / "qa.json", [])


def add_qa(token: str, item: dict) -> int:
    with _lock:
        log = qa_log(token)
        item["id"] = max((q.get("id", 0) for q in log), default=0) + 1  # never reuse an id, even if one was removed
        item["at"] = time.time()
        log.append(item)
        _write(rdir(token) / "qa.json", log)
        return item["id"]


def add_qa_usage(token: str, qid: int, calls: list[dict], takes: list[dict]) -> None:
    """Add the voice calls made for an answer to that question's own record."""
    with _lock:
        log = qa_log(token)
        for q in log:
            if q.get("id") == qid:
                q["usage"] = (q.get("usage") or []) + calls
                q["takes"] = (q.get("takes") or []) + takes
                _write(rdir(token) / "qa.json", log)
                return
