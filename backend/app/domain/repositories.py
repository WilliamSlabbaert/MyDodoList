"""Domain layer: persistence ports. Infrastructure implements them; services depend only on them."""
import datetime as dt
from typing import Protocol, TypeVar

from app.domain.models import Attachment, Event, EventCounts, Task, TaskCounts

T = TypeVar("T")

# A half-open UTC window [start, end).
Window = tuple[dt.datetime, dt.datetime]


class Repository(Protocol[T]):
    """Plain CRUD shared by every entity. Keep it small: entity-specific queries go in the narrower ports below."""

    def list(self) -> list[T]:
        """Every row, in the entity's natural display order."""
        ...

    def get(self, id: int) -> T | None:
        """The entity with this id, or None when it doesn't exist."""
        ...

    def add(self, entity: T) -> T:
        """Insert a new entity (its id is ignored) and return a copy with the generated id set."""
        ...

    def update(self, entity: T) -> T:
        """Overwrite the stored row with entity.id. Callers check existence first; returns the entity."""
        ...

    def delete(self, id: int) -> bool:
        """Remove the entity; True if a row was deleted, False if it didn't exist."""
        ...


class TaskRepository(Repository[Task], Protocol):
    def list_due_between(self, start: dt.date, end: dt.date, done: bool | None, limit: int) -> list[Task]:
        """Tasks due in [start, end], optionally only done/open ones, at most `limit` rows."""
        ...

    def counts(self, due_between: tuple[dt.date, dt.date] | None) -> TaskCounts:
        """Counts over all tasks, or only those due in the inclusive date range."""
        ...


class EventRepository(Repository[Event], Protocol):
    def list_starting_between(self, timed: Window, all_day: Window, limit: int) -> list[Event]:
        """Timed events starting in `timed` plus all-day events in `all_day`, at most `limit`."""
        ...

    def counts(self, windows: tuple[Window, Window] | None, now: dt.datetime, today_all_day: dt.datetime) -> EventCounts:
        """Counts over all events, or only those in (timed, all_day) windows. A timed event is past when it started
        before `now`; an all-day event when its date is before `today_all_day` (00:00 UTC of the viewer's today)."""
        ...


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

    def delete(self, event_id: int, attachment_id: int) -> bool:
        """True if the file was removed, False if it didn't exist on this event."""
        ...
