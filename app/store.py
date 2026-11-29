"""File-based storage. On Cloud Run DATA_DIR is a Cloud Storage bucket mounted as a volume (ADR-0007)."""
from __future__ import annotations

import json
import os
import secrets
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
    out = []
    for vid, tok in index().items():
        st = get_status(tok) or {}
        r = get_recipe(tok) if st.get("state") == "done" else None
        out.append({"token": tok, "video_id": vid, "state": st.get("state", "?"), "updated": st.get("updated", 0),
                    "title": r["english"]["title"] if r else vid,
                    "title_si": r["sinhala"]["title_si"] if r else ""})
    return sorted(out, key=lambda x: -x["updated"])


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
