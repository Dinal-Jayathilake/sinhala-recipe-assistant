"""Logs and base data (ADR-0014).

One line of JSON per log record on stdout when running on Cloud Run (Cloud Logging reads the fields: severity,
message, time, trace), plain text elsewhere. LOG_FORMAT=json or text overrides that; LOG_LEVEL sets the level.

Two things go through here:
* ordinary log lines (log.info / warning / exception), which pick up the current context on their own, and
* events: event("model_call", stage=..., seconds=...) writes one record whose fields are the base data. Everything
  else (cost, retry rates, time per stage) is worked out from those fields, so nothing derived is stored.

The context (which recipe, which question, which request) is set once with bind() where the work starts and is
added to every record made under it, including in worker threads started with in_context().
"""
from __future__ import annotations

import contextvars
import json
import logging
import os
import sys
import time
import traceback
from typing import Any, Callable

_ctx: contextvars.ContextVar[dict] = contextvars.ContextVar("obs_ctx", default={})
SEVERITY = {"DEBUG": "DEBUG", "INFO": "INFO", "WARNING": "WARNING", "ERROR": "ERROR", "CRITICAL": "CRITICAL"}
# Never written to a log, whatever a caller passes: secrets, and what people typed or said.
REDACT = {"password", "api_key", "key", "secret", "cookie", "authorization", "token_secret"}

log = logging.getLogger("events")


def bind(**fields: Any) -> contextvars.Token:
    """Add fields to every record made from here on in this thread or task. None removes a field."""
    cur = dict(_ctx.get())
    for k, v in fields.items():
        if v is None:
            cur.pop(k, None)
        else:
            cur[k] = v
    return _ctx.set(cur)


def unbind(token: contextvars.Token) -> None:
    _ctx.reset(token)


def context() -> dict:
    return dict(_ctx.get())


def in_context(fn: Callable) -> Callable:
    """fn, run with the caller's context: threads and pool workers don't inherit it by themselves."""
    ctx = contextvars.copy_context()
    return lambda *a, **k: ctx.copy().run(fn, *a, **k)


def now_iso(t: float | None = None) -> str:
    t = time.time() if t is None else t
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int(t % 1 * 1000):03d}Z"


def event(name: str, level: int = logging.INFO, **fields: Any) -> dict:
    """One structured record. Returns the fields with the context and time added, for callers that keep them.

    Names are snake_case, subject first, then what happened: recipe_done, model_call, clip_take, question_failed.
    Levels: INFO for what is meant to happen, WARNING for something that went wrong and was handled (a retry, a
    re-take, a fallback), ERROR for something a person was let down by (use failure() inside an except block)."""
    rec = {"event": name, "at": now_iso(), **context(), **{k: v for k, v in fields.items() if v is not None}}
    log.log(level, name, extra={"fields": rec})
    return rec


def failure(name: str, **fields: Any) -> dict:
    """An ERROR event with the current exception's type, message and stack trace. Call it inside `except`."""
    exc = sys.exc_info()[1]
    rec = {"event": name, "at": now_iso(), **context(), **{k: v for k, v in fields.items() if v is not None},
           "error": str(exc)[:300] if exc else None}
    log.error(name, extra={"fields": rec}, exc_info=exc is not None)
    return rec


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "severity": SEVERITY.get(record.levelname, "DEFAULT"),
            "message": record.getMessage(),
            "time": now_iso(record.created),
            "logger": record.name,
        }
        fields = getattr(record, "fields", None)
        out.update(fields if fields is not None else context())
        trace = out.pop("trace", None)
        if trace:
            out["logging.googleapis.com/trace"] = trace
        if record.exc_info:
            # Error Reporting groups on a stack trace in the message
            out["message"] += "\n" + "".join(traceback.format_exception(*record.exc_info)).rstrip()
            out["error_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
        for k in list(out):
            if k.lower() in REDACT:
                out[k] = "[redacted]"
        return json.dumps(out, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        fields = getattr(record, "fields", None) or context()
        extra = " ".join(f"{k}={v}" for k, v in fields.items() if k not in ("event", "at") and k.lower() not in REDACT)
        line = f"{now_iso(record.created)} {record.levelname:<7} {record.name}: {record.getMessage()}"
        if extra:
            line += f"  [{extra}]"
        if record.exc_info:
            line += "\n" + "".join(traceback.format_exception(*record.exc_info)).rstrip()
        return line


def setup() -> None:
    """Idempotent. JSON on Cloud Run (K_SERVICE is set there), text on a laptop."""
    fmt = os.environ.get("LOG_FORMAT") or ("json" if os.environ.get("K_SERVICE") else "text")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if fmt == "json" else TextFormatter())
    handler._obs = True  # type: ignore[attr-defined]
    root = logging.getLogger()
    root.handlers[:] = [h for h in root.handlers if not getattr(h, "_obs", False)] + [handler]  # ours, once
    root.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())
    # uvicorn's access lines repeat what Cloud Run's request log already has; its errors go through the root handler
    logging.getLogger("uvicorn.access").disabled = bool(os.environ.get("K_SERVICE"))
    for name in ("uvicorn", "uvicorn.error"):
        lg = logging.getLogger(name)
        lg.handlers[:] = []
        lg.propagate = True
    for noisy in ("httpx", "httpx2", "httpcore", "google_genai", "google_genai.models"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def trace_for(header: str | None) -> str | None:
    """Cloud Run's X-Cloud-Trace-Context header -> the trace name that ties our lines to its request log line."""
    project = os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("GCP_PROJECT")
    if not header or not project:
        return None
    trace_id = header.split("/", 1)[0].strip()
    return f"projects/{project}/traces/{trace_id}" if trace_id else None
