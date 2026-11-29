"""Offline tests for the logs and the base data: record shape, context, redaction, failed attempts."""
import importlib
import json
import logging
import threading
from types import SimpleNamespace as NS

import pytest
from google.genai import errors

from app import gemini, obs


@pytest.fixture
def lines(monkeypatch):
    """Every record written during the test, as the JSON Cloud Logging would receive."""
    out = []

    class Keep(logging.Handler):
        def emit(self, record):
            out.append(json.loads(obs.JsonFormatter().format(record)))

    h = Keep()
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(h)
    root.setLevel(logging.INFO)
    tok = obs.bind()
    yield out
    obs.unbind(tok)
    root.removeHandler(h)
    root.setLevel(old_level)


def reply(inp=100, out=20, thought=5):
    return NS(text="{}", parsed=None, function_calls=None,
              candidates=[NS(finish_reason=NS(name="STOP"), content=None)],
              usage_metadata=NS(prompt_token_count=inp, candidates_token_count=out, thoughts_token_count=thought,
                                cached_content_token_count=0,
                                prompt_tokens_details=[NS(modality=NS(name="VIDEO"), token_count=90),
                                                       NS(modality=NS(name="TEXT"), token_count=10)]))


def fake_client(monkeypatch, script):
    script = list(script)

    class Models:
        def generate_content(self, model, contents, config):
            r = script.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

    monkeypatch.setattr(gemini, "client", lambda: NS(models=Models()))
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    monkeypatch.setattr(gemini, "_exhausted", {})


def test_an_event_carries_its_context_and_no_empty_fields(lines):
    obs.bind(op="recipe", recipe="tok1")
    obs.event("recipe_stage", stage="extract", seconds=1.5, nothing=None)
    rec = lines[-1]
    assert rec["severity"] == "INFO" and rec["message"] == "recipe_stage" and rec["event"] == "recipe_stage"
    assert rec["op"] == "recipe" and rec["recipe"] == "tok1" and rec["seconds"] == 1.5
    assert "nothing" not in rec and rec["time"].endswith("Z")


def test_ordinary_log_lines_pick_up_the_context_and_a_stack_trace(lines):
    obs.bind(op="question", recipe="tok2", trace="projects/p/traces/abc")
    try:
        raise ValueError("boom")
    except ValueError:
        logging.getLogger("web").exception("question failed")
    rec = lines[-1]
    assert rec["severity"] == "ERROR" and rec["recipe"] == "tok2" and rec["error_type"] == "ValueError"
    assert "Traceback" in rec["message"] and "boom" in rec["message"]
    assert rec["logging.googleapis.com/trace"] == "projects/p/traces/abc" and "trace" not in rec


def test_secrets_are_never_written(lines):
    obs.event("login_failed", password="hunter2", api_key="abc", stage="x")
    assert lines[-1]["password"] == "[redacted]" and lines[-1]["api_key"] == "[redacted]"
    assert "hunter2" not in json.dumps(lines[-1])


def test_worker_threads_keep_the_context_only_through_in_context(lines):
    obs.bind(recipe="tok3")
    seen = {}
    t = threading.Thread(target=obs.in_context(lambda: seen.update(obs.context())))
    t.start()
    t.join()
    assert seen["recipe"] == "tok3"
    bare = {}
    t = threading.Thread(target=lambda: bare.update(obs.context()))
    t.start()
    t.join()
    assert bare == {}


def test_every_attempt_is_recorded_failed_ones_too(monkeypatch, lines):
    monkeypatch.setenv("EXTRACT_MODELS", "model-a,model-b")
    busy = errors.APIError(503, {"error": {"message": "overloaded", "status": "UNAVAILABLE"}})
    fake_client(monkeypatch, [busy, busy, reply()])
    usage = gemini.Usage()
    obs.bind(op="recipe", recipe="tok4")
    _, model = gemini.generate("extract", "x", usage=usage)
    assert model == "model-b"
    assert [(c["model"], c["attempt"], c["ok"]) for c in usage.calls] == [
        ("model-a", 1, False), ("model-a", 2, False), ("model-b", 1, True)]
    failed, ok = usage.calls[0], usage.calls[-1]
    assert failed["http_code"] == 503 and failed["input_tokens"] == 0 and "overloaded" in failed["error"]
    assert ok["input_tokens"] == 100 and ok["output_tokens"] == 25 and ok["thinking_tokens"] == 5
    assert ok["input_by_type"] == {"video": 90, "text": 10} and ok["finish"] == "STOP"
    assert {"usd_per_m_in", "usd_per_m_out", "at", "seconds"} <= set(ok)
    calls = [r for r in lines if r.get("event") == "model_call"]
    assert [c["severity"] for c in calls] == ["WARNING", "WARNING", "INFO"]
    assert all(c["recipe"] == "tok4" and c["stage"] == "extract" for c in calls)


def test_cost_comes_from_the_recorded_tokens_only(monkeypatch):
    fake_client(monkeypatch, [reply(inp=1_000_000, out=0, thought=0)])
    usage = gemini.Usage()
    gemini.generate("qa", "x", usage=usage, models=["gemini-3.8-flash"])
    assert usage.total_usd() == gemini.PRICES["gemini-3.8-flash"][0]
    assert "cost_usd" not in usage.calls[0] and "usd" not in usage.calls[0]  # derived, so not stored per call


def test_a_take_is_recorded_for_each_recording(monkeypatch, tmp_path, lines):
    from app import voice
    scores = iter([0.4, 0.02])
    monkeypatch.setattr(voice, "_record", lambda prompt, usage, stage: b"mp3")
    monkeypatch.setattr(voice, "hear", lambda mp3, usage=None, stage="listen": "x")
    monkeypatch.setattr(voice, "cer", lambda ref, hyp: next(scores))
    monkeypatch.setattr(voice, "VERIFY", True)
    usage = gemini.Usage()
    voice.speak("විනාඩි 5ක්", tmp_path / "a.mp3", usage, stage="tts-1")
    assert [(t["take"], t["off_script"]) for t in usage.takes] == [(1, 0.4), (2, 0.02)]
    takes = [r for r in lines if r.get("event") == "clip_take"]
    assert [t["severity"] for t in takes] == ["WARNING", "INFO"]


def test_a_failed_recipe_keeps_what_it_spent(monkeypatch, tmp_path, lines):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_PASSWORD", "")
    from app import store, web
    importlib.reload(store)
    importlib.reload(web)

    def boom(url, usage):
        usage.calls.append({"stage": "extract", "model": "m", "ok": False, "input_tokens": 0, "output_tokens": 0})
        raise RuntimeError("extract: all models failed")

    monkeypatch.setattr(web.pipeline, "extract", boom)
    web._job("tok5", "https://www.youtube.com/watch?v=Gynu6NydVJQ")
    st = store.get_status("tok5")
    assert st["state"] == "error" and st["usage"][0]["stage"] == "extract" and st["stages"][0]["stage"] == "extract"
    crash = [r for r in lines if r["severity"] == "ERROR"][-1]
    assert crash["event"] == "recipe_failed" and crash["stage"] == "extract" and crash["error_type"] == "RuntimeError"
    assert crash["recipe"] == "tok5" and crash["video_id"] == "Gynu6NydVJQ" and "Traceback" in crash["message"]
    assert crash["error"] == "extract: all models failed"
    assert [r["event"] for r in lines if r.get("event", "").startswith("recipe_")][:2] == ["recipe_started", "recipe_stage"]


def test_trace_name_needs_a_project(monkeypatch):
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    monkeypatch.delenv("GCP_PROJECT", raising=False)
    assert obs.trace_for("abc/1;o=1") is None
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "proj")
    assert obs.trace_for("abc/1;o=1") == "projects/proj/traces/abc"
    assert obs.trace_for(None) is None


def test_nothing_in_the_app_logs_free_text():
    """Every record is a named event with fields, so one filter works everywhere. A bare log.info(...) or print()
    in app code would break that."""
    import re
    from pathlib import Path
    bad = []
    for f in sorted(Path(obs.__file__).parent.glob("*.py")):
        if f.name == "obs.py":
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\blog(ger|ging)?\.(debug|info|warning|error|exception|critical)\(|^\s*print\(", line):
                if "__main__" not in line and f.name != "numbers_si.py":  # its self-check prints when run by hand
                    bad.append(f"{f.name}:{n}")
    assert bad == []


def test_event_names_are_snake_case_and_listed_in_the_docs():
    import re
    from pathlib import Path
    app = Path(obs.__file__).parent
    names = set()
    for f in app.glob("*.py"):
        names |= set(re.findall(r'obs\.(?:event|failure)\(\s*"([^"]+)"', f.read_text(encoding="utf-8")))
    assert names and all(re.fullmatch(r"[a-z]+(_[a-z]+)+", n) for n in names)
    doc = (app.parent / "docs" / "observability.md").read_text(encoding="utf-8")
    assert sorted(n for n in names if f"`{n}`" not in doc) == []

