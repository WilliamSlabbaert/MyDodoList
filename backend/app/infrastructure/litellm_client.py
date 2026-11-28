"""Infrastructure layer: LiteLLM implementation of the domain LLMClient port."""
import logging
import os
from dataclasses import asdict

# Use LiteLLM's bundled model price list instead of downloading it from the internet on import.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm  # noqa: E402  (must come after the env var above)

from app.domain.llm import ChatMessage, LLMUnavailableError  # noqa: E402

log = logging.getLogger(__name__)


class LiteLLMClient:
    """Any LiteLLM model string works, e.g. "openai/gpt-4o-mini" or "anthropic/<model>".

    With `mock_response` set, LiteLLM answers locally and never contacts a provider.
    """

    def __init__(
        self, model: str, api_key: str | None = None, mock_response: str | None = None, timeout: float = 60.0
    ):
        self.model = model
        self.api_key = api_key
        self.mock_response = mock_response
        self.timeout = timeout

    def complete(self, messages: list[ChatMessage]) -> str:
        try:
            response = litellm.completion(
                model=self.model,
                messages=[asdict(m) for m in messages],
                api_key=self.api_key,  # explicit key from config; None = LiteLLM's own env lookup
                mock_response=self.mock_response,
                timeout=self.timeout,
            )
        # LiteLLM raises many provider-specific exception types; translate them all into the domain error.
        except Exception as exc:
            log.exception("LLM call failed (model=%s)", self.model)
            raise LLMUnavailableError(str(exc)) from exc
        return response.choices[0].message.content or ""
