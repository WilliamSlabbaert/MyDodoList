"""Domain layer: the port for turning text into vectors (embeddings). Infrastructure implements it."""
from typing import Protocol


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """One vector per text, in the same order. Raises an exception when the provider is unavailable."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """The vector for a search question, comparable with document vectors."""
        ...
