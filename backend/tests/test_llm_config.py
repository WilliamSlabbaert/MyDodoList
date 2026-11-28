"""Which LLM the app builds from its environment, and what it sends to LiteLLM (no network calls)."""
from types import SimpleNamespace

import pytest

from app.domain.llm import ChatMessage
from app.infrastructure import litellm_client
from app.main import default_llm


def test_llm_selection_from_env(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    assert default_llm().mock_response is not None  # no LLM_MODEL -> offline mock, even with a key

    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")  # model name exactly as in .env
    llm = default_llm()
    assert (llm.model, llm.api_key, llm.mock_response) == ("claude-haiku-5-5", "sk-ant-test", None)

    monkeypatch.setenv("LLM_MODEL", "anthropic/claude-sonnet-5-5")
    assert (default_llm().model, default_llm().api_key) == ("anthropic/claude-sonnet-5-5", "sk-ant-test")

    monkeypatch.setenv("LLM_MODEL", "openai/gpt-4o-mini")
    assert default_llm().api_key is None  # Anthropic key is never sent to another provider


def test_litellm_client_sends_max_tokens_and_retries(monkeypatch):
    seen = {}

    def fake_completion(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="hi", tool_calls=None))])

    monkeypatch.setattr(litellm_client.litellm, "completion", fake_completion)
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.delenv("LLM_MAX_TOKENS", raising=False)
    assert default_llm().complete([ChatMessage("user", "x")]).text == "hi"
    assert (seen["max_tokens"], seen["num_retries"]) == (2048, 2)  # defaults

    monkeypatch.setenv("LLM_MAX_TOKENS", "500")
    default_llm().complete([ChatMessage("user", "x")])
    assert seen["max_tokens"] == 500


def test_bad_limit_settings_fail_at_startup(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")
    for bad in ("0", "-5", "lots"):
        monkeypatch.setenv("LLM_MAX_TOKENS", bad)
        with pytest.raises(RuntimeError, match="LLM_MAX_TOKENS"):
            default_llm()
