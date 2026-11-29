"""Application layer: files attached to events."""
# Deferred annotations: this class has a method named `list`, which would otherwise shadow the builtin in later
# annotations like `-> list[DocumentChunk]` inside the same class body.
from __future__ import annotations

from app.application.errors import InvalidInputError, NotFoundError
from app.application.services.document_index_service import DocumentIndexService, IndexResult
from app.application.services.event_service import EventService
from app.domain.models.attachment import Attachment
from app.domain.models.document_chunk import DocumentChunk
from app.domain.repositories.attachment_repository import AttachmentRepository

MAX_ATTACHMENTS_PER_EVENT = 5
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB, the same limit as files in the chat
# ponytail: files are stored in Postgres (BYTEA). Fine at these limits; move the bytes to object storage
# (S3, R2, ...) if attachments grow large or numerous, keeping this service's API.


def _clean_filename(filename: str) -> str:
    """Keep only the last path segment (some browsers send a full path) and cap the length."""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:255] or "file"


class AttachmentService:
    def __init__(self, repo: AttachmentRepository, events: EventService, index: DocumentIndexService) -> None:
        self.repo = repo
        self.events = events
        self.index = index

    def list(self, event_id: int) -> list[Attachment]:
        """The event's attachments, oldest first. Raises NotFoundError when the event doesn't exist."""
        self.events.get(event_id)
        return self.repo.list_for_event(event_id)

    def add(self, event_id: int, filename: str, content_type: str, data: bytes) -> tuple[Attachment, IndexResult]:
        """Attach a file to the event (enforcing the per-event count and per-file size limits), then make its text
        searchable. The file is kept even when it can't be made searchable; the IndexResult says why."""
        if len(self.list(event_id)) >= MAX_ATTACHMENTS_PER_EVENT:
            raise InvalidInputError(f"an event can have at most {MAX_ATTACHMENTS_PER_EVENT} attachments")
        if not data:
            raise InvalidInputError("the file is empty")
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise InvalidInputError(f"files can be at most {MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB")
        attachment = self.repo.add(event_id, _clean_filename(filename), content_type or "application/octet-stream", data)
        return attachment, self.index.index_attachment(attachment, data)

    def reindex(self, event_id: int, attachment_id: int) -> IndexResult:
        """Rebuild the file's searchable chunks from its stored bytes (after a provider outage or a model change)."""
        attachment, data = self.get_file(event_id, attachment_id)
        return self.index.index_attachment(attachment, data)

    def chunks(self, event_id: int, attachment_id: int) -> list[DocumentChunk]:
        """The file's searchable chunks. Raises NotFoundError when the file isn't on this event."""
        attachment, _data = self.get_file(event_id, attachment_id)
        return self.index.list_chunks(attachment.id)

    def filenames_by_event(self, event_ids: list[int]) -> dict[int, list[str]]:
        """For each given event that has attachments, their file names (oldest first), in one query."""
        return self.repo.filenames_by_event(event_ids)

    def get_file(self, event_id: int, attachment_id: int) -> tuple[Attachment, bytes]:
        """Metadata plus bytes for a download. Raises NotFoundError when it isn't on this event."""
        found = self.repo.get_file(event_id, attachment_id)
        if found is None:
            raise NotFoundError(f"Attachment {attachment_id} not found")
        return found

    def delete(self, event_id: int, attachment_id: int) -> None:
        """Remove the file. Raises NotFoundError when it isn't on this event."""
        if not self.repo.delete(event_id, attachment_id):
            raise NotFoundError(f"Attachment {attachment_id} not found")
