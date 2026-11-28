"""Infrastructure layer: LiteLLM implementation of the domain LLMClient port (incl. tool calling)."""
import json
import logging
import os
from typing import Any

# Use LiteLLM's bundled model price list instead of downloading it from the internet on import.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm  # noqa: E402  (must come after the env var above)

from app.domain.llm import ChatMessage, LLMReply, LLMUnavailableError, ToolCall, ToolSpec  # noqa: E402

log = logging.getLogger(__name__)


def _to_provider(m: ChatMessage) -> Any:
    """Domain message -> LiteLLM (OpenAI-style) message."""
    if m.raw is not None:
        # The model's own assistant turn, passed back unchanged: LiteLLM's documented pattern for tool loops,
        # and it keeps provider-only data (e.g. Claude's thinking blocks) that must accompany tool results.
        return m.raw
    if m.role == "tool":
        return {"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content}
    message: dict[str, Any] = {"role": m.role, "content": m.content}
    if m.tool_calls:
        message["tool_calls"] = [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.arguments or {})}}
            for c in m.tool_calls
        ]
    return message


def _tool_schema(t: ToolSpec) -> dict[str, Any]:
    return {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}


def _parse_arguments(raw: str | None) -> dict[str, Any] | None:
    """Tool arguments arrive as a JSON string; never string-match them. None = not a valid JSON object."""
    try:
        parsed = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


class LiteLLMClient:
    """Any LiteLLM model string works, e.g. "claude-haiku-5-5" or "openai/gpt-4o-mini".

    With `mock_response` set, LiteLLM answers locally and never contacts a provider.
    """

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        mock_response: str | None = None,
        timeout: float = 60.0,
        max_tokens: int = 2048,  # caps each reply's length (and cost); thinking tokens count towards it
        num_retries: int = 2,  # LiteLLM retries rate limits, 5xx and timeouts before giving up
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.mock_response = mock_response
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.num_retries = num_retries

    def complete(self, messages: list[ChatMessage], tools: list[ToolSpec] | None = None) -> LLMReply:
        """One LiteLLM completion; any provider error is logged and re-raised as LLMUnavailableError."""
        extra: dict[str, Any] = {"tools": [_tool_schema(t) for t in tools]} if tools else {}
        try:
            response = litellm.completion(
                model=self.model,
                messages=[_to_provider(m) for m in messages],
                api_key=self.api_key,  # explicit key from config; None = LiteLLM's own env lookup
                mock_response=self.mock_response,
                timeout=self.timeout,
                max_tokens=self.max_tokens,
                num_retries=self.num_retries,
                **extra,
            )
        # LiteLLM raises many provider-specific exception types; translate them all into the domain error.
        except Exception as exc:
            log.exception("LLM call failed (model=%s)", self.model)
            raise LLMUnavailableError(str(exc)) from exc
        msg = response.choices[0].message
        calls = tuple(
            ToolCall(c.id, c.function.name, _parse_arguments(c.function.arguments)) for c in (msg.tool_calls or [])
        )
        return LLMReply(text=msg.content or "", tool_calls=calls, raw=msg)
