"""API layer: request/response DTOs and validation at the trust boundary."""
import datetime as dt
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Location = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class TaskCreate(BaseModel):
    title: Title
    due: dt.date | None = None


class TaskUpdate(BaseModel):
    # Non-optional types with a None default: omitting is fine, sending explicit null is rejected.
    title: Title = None
    due: dt.date | None = None  # null clears the due date
    done: bool = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    due: dt.date | None
    done: bool


class EventCreate(BaseModel):
    title: Title
    # Timed events: the instant with its offset, e.g. 2026-12-03T19:30:00+01:00 (stored as UTC).
    # All-day events: all_day=true and 00:00 UTC of the date, e.g. 2026-12-08T00:00:00Z.
    starts_at: AwareDatetime
    all_day: bool = False
    location: Location | None = None


class EventUpdate(BaseModel):
    title: Title = None
    starts_at: AwareDatetime = None
    all_day: bool = None
    location: Location | None = None  # null clears the location


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    starts_at: dt.datetime  # always UTC ("...Z")
    all_day: bool
    location: str | None


class AttachmentOut(BaseModel):
    """File metadata; the bytes come from GET /api/events/{event_id}/attachments/{id}."""

    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    content_type: str
    size: int


class IndexOut(BaseModel):
    """What happened when a file was made searchable: chunks stored, or why none were."""

    search_chunks: int
    search_warning: str | None


class AttachmentUploadOut(AttachmentOut, IndexOut):
    """An uploaded file's metadata plus its indexing result."""


class ChunkOut(BaseModel):
    """One searchable piece of a file (its vector is never sent to clients)."""

    model_config = ConfigDict(from_attributes=True)
    index: int
    text: str
    page: int | None
    heading: str | None


class SearchResultOut(BaseModel):
    event_id: int
    attachment_id: int
    filename: str
    chunk_index: int
    page: int | None
    heading: str | None
    text: str
    score: float  # similarity of meaning to the question, 1 = identical


class ChatMessageIn(BaseModel):
    # No "system" role: the server owns the system prompt, clients can't inject one.
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class ChatRequest(BaseModel):
    messages: list[ChatMessageIn] = Field(min_length=1, max_length=50)
    # The browser's IANA timezone (e.g. "Europe/Brussels"): decides what "today" is and how event times read.
    timezone: str = "UTC"

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown timezone {value!r}") from exc
        return value


class ChatAction(BaseModel):
    """A change Dodo made while answering (create-only)."""

    type: Literal["task_created", "event_created"]
    title: str
    date: dt.date | None  # task due date, or the event's date in the user's timezone
    time: str | None  # event start HH:MM in the user's timezone; None for tasks and all-day events


class ChatFileOut(BaseModel):
    """A file attached to a chat message: what was logged, and whether Dodo could read it."""

    filename: str
    content_type: str
    readable: bool
    note: str | None  # why it couldn't be read, or that only part of it was read


class ChatResponse(BaseModel):
    reply: str
    actions: list[ChatAction] = []
    files: list[ChatFileOut] = []
