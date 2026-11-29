"""Thin Gemini wrapper: per-stage model chains, retries on overload, usage logging for cost per recipe."""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Optional, Type

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

log = logging.getLogger("gemini")

# Each stage has its own fallback chain (first model that answers wins) and thinking level. Defaults come from the
# model benchmark (bench/REPORT.md, ADR-0010). The stage is picked from the name passed to generate():
# "extract", "extract-fix" -> extract; "adapt", "adapt-fix1" -> adapt; "qa", "qa-hear" -> qa; "tts-3" -> tts;
# "listen-tts-3" -> listen (hearing a clip back, voice.hear).
# Override with env vars, comma separated: EXTRACT_MODELS, ADAPT_MODELS, QA_MODELS, TTS_MODELS, LISTEN_MODELS.
# A more specific name wins when set, e.g. TTS_QA_MODELS for the spoken Q&A answers ("tts-qa") or ADAPT_FIX_MODELS
# for fix rounds.
# TEXT_MODELS (older setting) still works: it applies to every text stage that has no stage-specific variable.
DEFAULT_TEXT_MODELS = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash"]
DEFAULT_MODELS = {
    # 3.8-flash extracted best of the flash models; 4-argon was no better at 5x the cost. 3.5-flash: fast fallback.
    "extract": ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.7-flash"],
    # 4-hydrogen wrote the best-judged Sinhala and passed the checks first time in 5 of 6 runs; 3.8-flash next.
    "adapt": ["gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.7-flash"],
    "qa": ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash"],
    # Every TTS model that read Sinhala correctly, best first. Each has its own daily request quota (100/day for
    # 3.8-flash-tts on Tier 1), so a long chain multiplies recipes per day. 3.8-flash-lite-tts is left out: it
    # read a different text than it was given in 1 of 3 test clips (add it with TTS_MODELS if needed).
    "tts": ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts",
            "gemini-2.5-pro-preview-tts"],
}
# Thinking level per stage: minimal, low, medium, high, xhigh, a token budget (e.g. 2048), or "default" for the
# model's own default. Override with EXTRACT_THINKING, ADAPT_THINKING, ADAPT_FIX_THINKING, QA_THINKING, ...
# The most specific name wins: stage "adapt-fix2" reads ADAPT_FIX_THINKING, then ADAPT_THINKING.
# qa=low: same judged answer quality, scale_recipe still called, about half the wait. adapt_fix=low: a fix round
# only corrects listed problems; low thinking fixed 5 of 5 in one round, about 15 s faster.
DEFAULT_THINKING: dict[str, str] = {"qa": "low", "adapt_fix": "low", "listen": "low"}
THINKING_LEVELS = {"minimal", "low", "medium", "high", "xhigh"}


def _env_list(name: str) -> Optional[list[str]]:
    items = [m.strip() for m in os.environ.get(name, "").split(",") if m.strip()]
    return items or None


def stage_kind(stage: str) -> Optional[str]:
    s = stage.lower()
    return next((k for k in ("extract", "adapt", "qa", "tts", "listen") if s.startswith(k)), None)


def models_for(stage: str) -> list[str]:
    """Fallback chain for a stage name. Read from the environment on every call, so a restart isn't needed in tests."""
    kind = stage_kind(stage)
    names = _setting_names(stage) if kind else []
    for n in names:  # most specific env var first: TTS_QA_MODELS, then TTS_MODELS
        if v := _env_list(f"{n}_MODELS"):
            return v
    if kind != "tts" and (v := _env_list("TEXT_MODELS")):
        return v
    for n in names:
        if n.lower() in DEFAULT_MODELS:
            return DEFAULT_MODELS[n.lower()]
    return DEFAULT_TEXT_MODELS


def _setting_names(stage: str) -> list[str]:
    """'adapt-fix2' -> ['ADAPT_FIX', 'ADAPT']; 'extract' -> ['EXTRACT']."""
    words = [w for w in re.split(r"[^A-Za-z]+", stage.upper()) if w]
    return ["_".join(words[:i]) for i in range(len(words), 0, -1)]


def thinking_for(stage: str) -> Optional[str]:
    """Env vars first (most specific name first), then the defaults: ADAPT_THINKING=high also covers fix rounds."""
    if stage_kind(stage) in (None, "tts"):
        return None
    names = _setting_names(stage)
    found = [os.environ.get(f"{n}_THINKING") for n in names] + [DEFAULT_THINKING.get(n.lower()) for n in names]
    v = next((x for x in found if x is not None), None)
    if v is None:
        return None
    v = v.strip().lower()
    return None if v in ("", "default", "auto") else v


def thinking_config(model: str, level: Optional[str]) -> Optional[types.ThinkingConfig]:
    """The thinking setting this model accepts, or None (TTS, Gemma and image models take none)."""
    if not level or any(x in model for x in ("tts", "gemma", "image", "banana")):
        return None
    if level.isdigit():
        return types.ThinkingConfig(thinking_budget=int(level))
    if level in THINKING_LEVELS and not model.startswith("gemini-2"):
        return types.ThinkingConfig(thinking_level=level.upper())
    return None


# USD per 1M tokens (input, output). Update from the Gemini pricing page; used only for the cost report.
# Paid tier, standard, checked 28 Nov 2026 at https://ai.google.dev/gemini-api/docs/pricing
PRICES = {
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.7-flash": (0.75, 3.75),
    "gemini-3.5-flash": (0.50, 3.00),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-4-hydrogen": (1.50, 7.50),
    "gemini-4-argon": (4.00, 20.00),  # $2/$10 until 30 Nov 2026, doubles from 1 Dec
    "gemini-3.1-pro-preview": (2.00, 12.00),
    "gemini-3.8-flash-tts": (0.50, 9.00),
    "gemini-3.1-flash-tts-preview": (1.00, 20.00),
    "default": (1.00, 5.00),
}

# Import-time snapshots, kept for older callers. New code should call models_for(stage).
TEXT_MODELS = _env_list("TEXT_MODELS") or DEFAULT_TEXT_MODELS
TTS_MODELS = models_for("tts")

_client: Optional[genai.Client] = None
_client_lock = threading.Lock()


def client() -> genai.Client:
    global _client
    with _client_lock:
        if _client is None:
            _client = genai.Client(
                api_key=os.environ["GEMINI_API_KEY"],
                http_options=types.HttpOptions(api_version="v1beta", timeout=int(os.environ.get("GEMINI_TIMEOUT_MS", "150000"))),
            )
        return _client


@dataclass
class Usage:
    calls: list[dict] = field(default_factory=list)

    def add(self, stage: str, model: str, resp, seconds: float, thinking: Optional[str] = None):
        um = resp.usage_metadata
        call = {
            "stage": stage, "model": model, "seconds": round(seconds, 1),
            "input_tokens": getattr(um, "prompt_token_count", 0) or 0,
            "output_tokens": (getattr(um, "candidates_token_count", 0) or 0) + (getattr(um, "thoughts_token_count", 0) or 0),
        }
        if thinking:
            call["thinking"] = thinking
        self.calls.append(call)

    def total_usd(self) -> float:
        tot = 0.0
        for c in self.calls:
            pin, pout = PRICES.get(c["model"], PRICES["default"])
            tot += c["input_tokens"] / 1e6 * pin + c["output_tokens"] / 1e6 * pout
        return round(tot, 4)


RETRYABLE = (429, 500, 502, 503, 504)
MAX_WAIT_S = 30  # never sleep longer than this before retrying the same model; move on instead

# Models that hit a per-day quota, with the time they may be tried again. A daily 429 won't clear by retrying, so
# every later call skips the model straight away instead of paying a request and a backoff to rediscover it.
_exhausted: dict[str, float] = {}


def quota_info(e: errors.APIError) -> dict:
    """quotaId / quotaValue / retry delay from a 429 (google.rpc.QuotaFailure and RetryInfo details)."""
    ids, values, retry_s = [], [], None
    d = e.details if isinstance(e.details, dict) else {}
    for item in (d.get("error", d).get("details") or []):
        if not isinstance(item, dict):
            continue
        for v in item.get("violations") or []:
            ids.append(str(v.get("quotaId", "")))
            values.append(v.get("quotaValue"))
        if item.get("retryDelay"):
            try:
                retry_s = float(str(item["retryDelay"]).rstrip("s"))
            except ValueError:
                pass
    per_day = any("PerDay" in i for i in ids) or (not ids and "per day" in str(e).lower())
    return {"quota_ids": ids, "quota_values": values, "retry_s": retry_s, "per_day": per_day}


def generate(stage: str, contents, *, schema: Optional[Type[BaseModel]] = None, system: Optional[str] = None,
             models: Optional[list[str]] = None, usage: Optional[Usage] = None, config_extra: Optional[dict] = None,
             attempts_per_model: int = 2):
    """Call the first model that answers. Returns (response, model_name).

    models=None picks the chain for the stage (models_for). The stage's thinking level (thinking_for) is applied
    to models that accept one, unless config_extra already sets thinking_config. A per-day quota 429 moves on to
    the next model at once (and skips that model on later calls until its quota resets); other 429s and 5xx are
    retried after a short wait, except after the last attempt on a model.
    """
    cfg = dict(config_extra or {})
    if system:
        cfg["system_instruction"] = system
    if schema is not None:
        cfg["response_mime_type"] = "application/json"
        cfg["response_schema"] = schema
    level = None if "thinking_config" in cfg else thinking_for(stage)
    chain = models or models_for(stage)
    now = time.time()
    chain = [m for m in chain if _exhausted.get(m, 0) <= now] or chain  # all out: try anyway, quotas may have reset
    last: Exception | None = None
    for model in chain:
        mcfg = dict(cfg)
        tc = thinking_config(model, level)
        if tc is not None:
            mcfg["thinking_config"] = tc
        attempt = 0
        while attempt < attempts_per_model:
            t = time.time()
            final = attempt == attempts_per_model - 1
            try:
                resp = client().models.generate_content(model=model, contents=contents,
                                                        config=types.GenerateContentConfig(**mcfg))
                if usage is not None:
                    usage.add(stage, model, resp, time.time() - t, level if tc is not None else None)
                log.info("%s ok on %s in %.1fs", stage, model, time.time() - t)
                return resp, model
            except errors.APIError as e:
                last = e
                if e.code == 429:
                    q = quota_info(e)
                    log.warning("%s: %s attempt %d: 429 %s=%s retry %ss", stage, model, attempt + 1,
                                ",".join(q["quota_ids"]) or "quota", ",".join(map(str, q["quota_values"])), q["retry_s"])
                    if q["per_day"]:
                        _exhausted[model] = time.time() + min(q["retry_s"] or 3600, 24 * 3600)
                        break  # daily quota: retrying can't help; next model now
                    if not final:
                        time.sleep(min(q["retry_s"] or 10 * (attempt + 1), MAX_WAIT_S))
                else:
                    log.warning("%s: %s attempt %d failed: %s %s", stage, model, attempt + 1, e.code, str(e)[:160])
                    if e.code == 400 and tc is not None and "think" in str(e).lower():
                        log.warning("%s: %s rejects thinking=%s; using its default", stage, model, level)
                        mcfg.pop("thinking_config", None)
                        tc = None
                        continue  # same model, no thinking setting; doesn't count as an attempt
                    if e.code not in RETRYABLE:
                        break  # e.g. 400/404: this model can't do it; try the next one
                    if not final:
                        time.sleep(3 * (attempt + 1))
            except Exception as e:  # timeouts, connection resets
                last = e
                log.warning("%s: %s attempt %d failed: %s", stage, model, attempt + 1, str(e)[:160])
                if not final:
                    time.sleep(3)
            attempt += 1
    raise RuntimeError(f"{stage}: all models failed; last error: {last}")


def parse(resp, schema: Type[BaseModel]):
    if getattr(resp, "parsed", None) is not None:
        return resp.parsed
    return schema.model_validate(json.loads(resp.text))
