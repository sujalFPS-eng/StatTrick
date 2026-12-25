"""Gemini's free limit: once it is reached, the app carries on and stops asking for a while. No network."""
import pytest

from api import llm, news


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
    monkeypatch.setattr(llm, "_used", {"day": 0, "calls": 0, "paused_until": 0.0})
    items = [{"title": "A joins B", "source": "BBC", "link": "https://x", "published": None}]
    assert news.build_roundup(items)["sentences"] == []       # no error for the visitor
    with pytest.raises(RuntimeError):
        llm.generate("hello")
    assert len(calls) == 1
    llm._used["paused_until"] = 0.0
    with pytest.raises(errors.ClientError):
        llm.generate("hello")
    assert len(calls) == 2
