"""Domain layer: persistence port for searchable chunks of attachments and their vectors."""
from typing import Protocol

from app.domain.models.document_chunk import ChunkMatch, DocumentChunk


class ChunkRepository(Protocol):
    """Searchable chunks of attachments, each stored with its vector. Deleting an attachment deletes its chunks."""

    def replace_for_attachment(self, attachment_id: int, chunks: list[DocumentChunk], vectors: list[list[float]]) -> int:
        """Store the attachment's chunks with their vectors (same order), replacing any it had, in one transaction.
        Returns how many were stored."""
        ...

    def list_for_attachment(self, attachment_id: int) -> list[DocumentChunk]:
        """The attachment's chunks in file order (without vectors)."""
        ...

    def delete_for_attachment(self, attachment_id: int) -> int:
        """Remove the attachment's chunks; returns how many were removed."""
        ...

    def search(self, query_vector: list[float], limit: int, event_id: int | None = None) -> list[ChunkMatch]:
        """The `limit` chunks closest in meaning to the query vector, best first, optionally from one event only."""
        ...
