"""Application layer: make attachments searchable by meaning (RAG).

Upload flow: file bytes -> text (TextExtractHelper) -> sentence chunks (ChunkingHelper) -> vectors (Embedder)
-> stored in Postgres (ChunkRepository). Search flow: question -> vector -> the closest chunks.
"""
import logging
from dataclasses import dataclass

from app.domain.embedder import Embedder
from app.domain.models.attachment import Attachment
from app.domain.models.document_chunk import ChunkMatch, DocumentChunk
from app.domain.repositories.chunk_repository import ChunkRepository
from app.helpers.chunking_helper import ChunkingHelper
from app.helpers.text_extract_helper import TextExtractionError

log = logging.getLogger(__name__)

MAX_SEARCH_RESULTS = 20


@dataclass(frozen=True)
class IndexResult:
    """What indexing did with one file: how many chunks were stored, or why none were."""

    chunks: int
    warning: str | None = None


class DocumentIndexService:
    def __init__(self, chunks: ChunkRepository, embedder: Embedder | None, chunker: ChunkingHelper) -> None:
        self.chunks = chunks
        self.embedder = embedder  # None = file search is switched off (no EMBEDDING_MODEL configured)
        self.chunker = chunker

    @property
    def enabled(self) -> bool:
        return self.embedder is not None

    def index_attachment(self, attachment: Attachment, data: bytes) -> IndexResult:
        """Extract, chunk, embed and store one file. Never raises for the file's content or the provider: indexing is
        an extra on top of the upload, so problems come back as a warning and the upload itself still succeeds."""
        if self.embedder is None:
            return IndexResult(0, "file search is off (set EMBEDDING_MODEL in backend/.env)")
        try:
            pieces = self.chunker.chunk_file(attachment.filename, data)
        except TextExtractionError as exc:
            return IndexResult(0, f"not searchable: {exc}")  # e.g. a photo, a scanned PDF, an old .doc
        try:
            vectors = self.embedder.embed_documents([piece.text for piece in pieces])
        except Exception:  # any provider failure (down, wrong key, quota); details go to the server log
            log.exception("embedding attachment %s failed", attachment.id)
            return IndexResult(0, "not searchable yet: the embedding service is unavailable, try re-indexing later")
        chunks = [
            DocumentChunk(attachment.id, piece.index, piece.text, piece.page, piece.heading) for piece in pieces
        ]
        stored = self.chunks.replace_for_attachment(attachment.id, chunks, vectors)
        return IndexResult(stored)

    def list_chunks(self, attachment_id: int) -> list[DocumentChunk]:
        """The stored chunks of one attachment, in file order."""
        return self.chunks.list_for_attachment(attachment_id)

    def search(self, question: str, limit: int = 5, event_id: int | None = None) -> list[ChunkMatch]:
        """The chunks closest in meaning to the question, best first (at most MAX_SEARCH_RESULTS)."""
        if self.embedder is None:
            return []
        query_vector = self.embedder.embed_query(question)
        return self.chunks.search(query_vector, min(limit, MAX_SEARCH_RESULTS), event_id)
