"""Domain layer: a file attached to an event. No framework or database imports."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Attachment:
    """A file attached to an event. Metadata only: the bytes are fetched separately, on download."""

    id: int
    event_id: int
    filename: str
    content_type: str  # as reported by the uploader; only shown, never trusted for serving
    size: int  # bytes
