"""Gemini's free limit: once it is reached, the app carries on and stops asking for a while. No network."""
from collections import defaultdict

import pytest

from api import guard, llm, news


@pytest.fixture(autouse=True)
def nothing_failed_yet(monkeypatch):
    monkeypatch.setattr(llm, "_failing", defaultdict(lambda: guard.Breaker(fails=3, rest=300)))


def test_a_model_that_keeps_failing_is_left_alone(monkeypatch):
    from google import genai
    calls = []

    class Models:
        def generate_content(self, **_):
            calls.append(1)
            raise TimeoutError

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setattr(genai, "Client", lambda **_: type("C", (), {"models": Models()})())
    monkeypatch.setattr(llm, "_used", {"day": 0, "calls": 0})
    monkeypatch.setattr(llm, "_paused_until", {})
    for _ in range(6):
        with pytest.raises((TimeoutError, RuntimeError)):
            llm.generate("hello")
    assert len(calls) == llm._used["calls"] == 3 * len(llm.MODELS)


def test_reaching_the_free_limit_pauses_the_calls(monkeypatch):
    from google import genai
    from google.genai import errors
    calls = []

    class Models:
        def generate_content(self, **_):
            calls.append(1)
            raise errors.ClientError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota"}})

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setattr(genai, "Client", lambda **_: type("C", (), {"models": Models()})())
    monkeypatch.setattr(llm, "_used", {"day": 0, "calls": 0})
    monkeypatch.setattr(llm, "_paused_until", {})
    items = [{"title": "A joins B", "source": "BBC", "link": "https://x", "published": None}]
    assert news.build_roundup(items)["sentences"] == []       # no error for the visitor
    with pytest.raises(RuntimeError):
        llm.generate("hello")
    assert len(calls) == len(llm.MODELS)
    llm._paused_until.clear()
    with pytest.raises(errors.ClientError):
        llm.generate("hello")
    assert len(calls) == 2 * len(llm.MODELS)


def test_a_failure_is_logged_without_the_key(monkeypatch, caplog):
    from google import genai
    from google.genai import errors

    class Models:
        def generate_content(self, **_):
            raise errors.ClientError(403, {"error": {"code": 403, "status": "PERMISSION_DENIED", "message": "Consumer 'api_key:secret-key' has been suspended."}})

    monkeypatch.setenv("GEMINI_API_KEY", "secret-key")
    monkeypatch.setattr(genai, "Client", lambda **_: type("C", (), {"models": Models()})())
    monkeypatch.setattr(llm, "_used", {"day": 0, "calls": 0})
    monkeypatch.setattr(llm, "_paused_until", {})
    monkeypatch.setattr(llm.log, "propagate", True)
    with pytest.raises(errors.ClientError):
        llm.generate("hello")
    assert "PERMISSION_DENIED" in caplog.text and "secret-key" not in caplog.text


def test_the_next_model_steps_in_when_one_is_too_busy(monkeypatch):
    from google import genai
    from google.genai import errors

    class Models:
        def generate_content(self, model, **_):
            if model == llm.MODELS[0]:
                raise errors.ServerError(504, {"error": {"code": 504, "status": "DEADLINE_EXCEEDED", "message": "late"}})
            return type("R", (), {"text": '{"ok": true}'})()

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setattr(genai, "Client", lambda **_: type("C", (), {"models": Models()})())
    monkeypatch.setattr(llm, "_used", {"day": 0, "calls": 0})
    assert llm.generate_json("hello") == {"ok": True} and llm._used["calls"] == 2
