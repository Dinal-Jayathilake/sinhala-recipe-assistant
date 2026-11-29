"""Offline tests for per-stage model/thinking settings and 429 handling in app.gemini (no network)."""
from types import SimpleNamespace as NS

import pytest
from google.genai import errors

from app import gemini


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ("TEXT_MODELS", "EXTRACT_MODELS", "ADAPT_MODELS", "QA_MODELS", "TTS_MODELS",
              "EXTRACT_THINKING", "ADAPT_THINKING", "ADAPT_FIX_THINKING", "QA_THINKING"):
        monkeypatch.delenv(k, raising=False)
    gemini._exhausted.clear()


def test_stage_names_pick_their_own_chain(monkeypatch):
    monkeypatch.setenv("EXTRACT_MODELS", "a, b")
    monkeypatch.setenv("QA_MODELS", "q")
    assert gemini.models_for("extract") == ["a", "b"]
    assert gemini.models_for("extract-fix") == ["a", "b"]
    assert gemini.models_for("qa") == ["q"]
    assert gemini.models_for("adapt-fix1") == gemini.DEFAULT_MODELS["adapt"]
    assert gemini.models_for("tts-intro") == gemini.DEFAULT_MODELS["tts"]


def test_text_models_is_still_a_fallback_for_text_stages_only(monkeypatch):
    monkeypatch.setenv("TEXT_MODELS", "old")
    monkeypatch.setenv("ADAPT_MODELS", "new")
    assert gemini.models_for("extract") == ["old"]
    assert gemini.models_for("adapt") == ["new"]
    assert gemini.models_for("tts-3") == gemini.DEFAULT_MODELS["tts"]
    assert gemini.models_for("judge") == ["old"]


def test_thinking_most_specific_setting_wins(monkeypatch):
    monkeypatch.setenv("ADAPT_THINKING", "low")
    monkeypatch.setenv("ADAPT_FIX_THINKING", "default")
    assert gemini.thinking_for("adapt") == "low"
    assert gemini.thinking_for("adapt-fix2") is None
    assert gemini.thinking_for("tts-1") is None


def test_thinking_config_only_for_models_that_take_it():
    assert gemini.thinking_config("gemini-3.8-flash-tts", "low") is None
    assert gemini.thinking_config("gemini-2.5-flash", "low") is None
    assert gemini.thinking_config("gemini-2.5-flash", "512").thinking_budget == 512
    assert gemini.thinking_config("gemini-3.8-flash", "low").thinking_level.value == "LOW"


def err429(quota_id: str, retry: str = "3s"):
    return errors.APIError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota", "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": quota_id, "quotaValue": "100"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry}]}})


class FakeModels:
    def __init__(self, script):
        self.script, self.calls = script, []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        outcome = self.script[model].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return NS(usage_metadata=NS(prompt_token_count=1, candidates_token_count=1, thoughts_token_count=0))


def fake(monkeypatch, script):
    fm = FakeModels(script)
    monkeypatch.setattr(gemini, "client", lambda: NS(models=fm))
    sleeps = []
    monkeypatch.setattr(gemini.time, "sleep", sleeps.append)
    return fm, sleeps


def test_daily_quota_skips_to_next_model_without_waiting(monkeypatch):
    fm, sleeps = fake(monkeypatch, {"a": [err429("GenerateRequestsPerDayPerProjectPerModel", "9000s")], "b": ["ok", "ok"]})
    _, model = gemini.generate("tts-1", "x", models=["a", "b"], attempts_per_model=3)
    assert model == "b" and sleeps == [] and fm.calls == ["a", "b"]
    _, model = gemini.generate("tts-2", "x", models=["a", "b"], attempts_per_model=3)
    assert model == "b" and fm.calls == ["a", "b", "b"]  # a is not asked again today


def test_per_minute_quota_waits_the_suggested_delay_then_retries(monkeypatch):
    fm, sleeps = fake(monkeypatch, {"a": [err429("GenerateRequestsPerMinutePerProjectPerModel", "2s"), "ok"]})
    _, model = gemini.generate("tts-1", "x", models=["a"], attempts_per_model=3)
    assert model == "a" and sleeps == [2.0]


def test_no_wait_after_the_last_attempt_on_a_model(monkeypatch):
    fm, sleeps = fake(monkeypatch, {"a": [err429("PerMinute", "5s"), err429("PerMinute", "5s")], "b": ["ok"]})
    _, model = gemini.generate("qa", "x", models=["a", "b"], attempts_per_model=2)
    assert model == "b" and sleeps == [5.0]


def test_a_more_specific_stage_setting_wins(monkeypatch):
    monkeypatch.setenv("TTS_MODELS", "t")
    monkeypatch.setenv("TTS_QA_MODELS", "fast")
    assert gemini.models_for("tts-qa") == ["fast"]
    assert gemini.models_for("tts-intro") == ["t"]
    assert gemini.models_for("tts-12") == ["t"]


def test_default_thinking_for_qa_and_fix_rounds_only():
    assert gemini.thinking_for("qa") == "low"
    assert gemini.thinking_for("adapt-fix1") == "low"
    assert gemini.thinking_for("adapt") is None
    assert gemini.thinking_for("extract") is None


def test_a_general_env_setting_beats_a_specific_default(monkeypatch):
    monkeypatch.setenv("ADAPT_THINKING", "high")
    assert gemini.thinking_for("adapt-fix1") == "high"
