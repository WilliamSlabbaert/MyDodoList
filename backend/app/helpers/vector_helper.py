"""Helpers: turn text into vectors (embeddings) through LiteLLM, for searching chunks by meaning.

Texts with similar meaning get vectors that are close together, so "where's my hotel booking?" can find a chunk about
"check-in at the Ibis on Monday" without sharing any words. Any LiteLLM embedding model works, e.g.
"gemini/gemini-embedding-001" (Google AI Studio, needs GEMINI_API_KEY), "voyage/voyage-3.5-lite" (VOYAGE_API_KEY) or
"text-embedding-3-small" (OPENAI_API_KEY); LiteLLM reads those keys from the environment.
"""
import logging
import math
import os
from typing import Any, Literal

# Use LiteLLM's bundled model price list instead of downloading it from the internet on import.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm  # noqa: E402  (must come after the env var above)

log = logging.getLogger(__name__)

BATCH_SIZE = 64  # texts per request; under every provider's limit (Gemini allows 100, Voyage 1000, OpenAI 2048)

Purpose = Literal["document", "query"]


class VectorError(Exception):
    """The embedding model couldn't produce vectors (provider down, wrong key, unknown model, timed out)."""


class VectorHelper:
    def __init__(
        self,
        model: str,
        dimensions: int | None = None,
        api_key: str | None = None,
        timeout: float = 60.0,
        num_retries: int = 2,
    ) -> None:
        if not model:
            raise ValueError("an embedding model is required, e.g. 'gemini/gemini-embedding-001'")
        self.model = model
        # Vector length. None = the model's default. Gemini's default is 3072, but Postgres (pgvector) can only index
        # vectors up to 2000 long, so ask for 768 (one of Google's recommended sizes, nearly the same quality).
        self.dimensions = dimensions
        self.api_key = api_key  # None = LiteLLM finds the provider's key in the environment
        self.timeout = timeout
        self.num_retries = num_retries

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """One vector per text (e.g. per chunk), in the same order. Sent in batches of BATCH_SIZE."""
        _check_texts(texts)
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            vectors.extend(self._embed(texts[start : start + BATCH_SIZE], purpose="document"))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        """The vector for a search question, to compare against document vectors."""
        _check_texts([text])
        return self._embed([text], purpose="query")[0]

    def _embed(self, texts: list[str], purpose: Purpose) -> list[list[float]]:
        options = self._purpose_options(purpose)
        if self.dimensions:
            options["dimensions"] = self.dimensions
        try:
            response = litellm.embedding(
                model=self.model,
                input=texts,
                api_key=self.api_key,
                timeout=self.timeout,
                num_retries=self.num_retries,
                **options,
            )
        except Exception as exc:  # LiteLLM raises many provider-specific types; callers only need one
            log.exception("embedding request to %s failed", self.model)
            raise VectorError(f"the embedding model {self.model!r} is unavailable") from exc
        # Providers return one item per text with its position; sort by it rather than trusting the list order.
        items = sorted(response.data, key=lambda item: item["index"])
        if len(items) != len(texts):
            raise VectorError(f"expected {len(texts)} vectors from {self.model!r}, got {len(items)}")
        return [_normalize(list(item["embedding"])) for item in items]

    def _purpose_options(self, purpose: Purpose) -> dict[str, Any]:
        """Gemini and Voyage embed search questions and documents slightly differently, which improves search.
        Each names the option differently, and other providers reject it, so it's only sent to these two."""
        if self.model.startswith("gemini/"):
            return {"task_type": "RETRIEVAL_QUERY" if purpose == "query" else "RETRIEVAL_DOCUMENT"}
        if self.model.startswith("voyage/"):
            return {"input_type": purpose}
        return {}


def _check_texts(texts: list[str]) -> None:
    """Providers reject empty strings with unclear errors; fail early with a clear one instead."""
    if any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("every text to embed must be a non-empty string")


def _normalize(vector: list[float]) -> list[float]:
    """Scale to length 1. Gemini only does this itself at its full 3072 size; doing it always means every vector can
    be compared the same way, whatever the provider or size."""
    length = math.sqrt(sum(value * value for value in vector))
    return [value / length for value in vector] if length else vector
