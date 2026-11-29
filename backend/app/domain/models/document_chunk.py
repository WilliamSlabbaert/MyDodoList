"""Domain layer: searchable pieces of attachments and search results. No framework or database imports."""
from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentChunk:
    """A piece of an attachment's text, as stored for search. Its vector is stored with it but never loaded back."""

    attachment_id: int
    index: int  # 0-based position in the file
    text: str
    page: int | None  # PDF page the chunk starts on; None for Word/Markdown
    heading: str | None  # nearest heading above the chunk


@dataclass(frozen=True)
class ChunkMatch:
    """A search result: the chunk, where it comes from, and how close its meaning is to the question (1 = same)."""

    chunk: DocumentChunk
    filename: str
    event_id: int
    score: float
