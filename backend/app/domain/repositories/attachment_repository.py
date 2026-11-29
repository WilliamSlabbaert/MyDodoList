"""Domain layer: persistence port for files attached to events."""
from typing import Protocol

from app.domain.models.attachment import Attachment


class AttachmentRepository(Protocol):
    """Files on events. Every call is scoped to one event, so an id from another event never matches."""

    def list_for_event(self, event_id: int) -> list[Attachment]:
        """The event's attachments (metadata only), oldest first."""
        ...

    def add(self, event_id: int, filename: str, content_type: str, data: bytes) -> Attachment:
        """Store a file on the event and return its metadata."""
        ...

    def get_file(self, event_id: int, attachment_id: int) -> tuple[Attachment, bytes] | None:
        """Metadata plus the file's bytes, or None when it doesn't exist on this event."""
        ...

    def filenames_by_event(self, event_ids: list[int]) -> dict[int, list[str]]:
        """For each given event that has attachments, their file names (oldest first). One query for all events."""
        ...

    def delete(self, event_id: int, attachment_id: int) -> bool:
        """True if the file was removed, False if it didn't exist on this event."""
        ...
