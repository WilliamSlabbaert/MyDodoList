"""Application layer: calendar event use cases."""
import datetime as dt
from dataclasses import replace
from zoneinfo import ZoneInfo

from app.application.errors import InvalidInputError
from app.application.services.crud_service import CrudService
from app.domain.models.event import Event, EventCounts
from app.domain.repositories.event_repository import EventRepository


def local_date(event: Event, tz: ZoneInfo) -> dt.date:
    """The calendar date an event falls on for a viewer in `tz` (all-day events keep their own date)."""
    return event.starts_at.date() if event.all_day else event.starts_at.astimezone(tz).date()


def _midnight(day: dt.date, tz: dt.tzinfo) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(0), tzinfo=tz).astimezone(dt.UTC)


class EventService(CrudService[Event]):
    """Event-specific rules go here; plain CRUD is inherited."""

    entity_name = "Event"
    repo: EventRepository

    def __init__(self, repo: EventRepository) -> None:
        super().__init__(repo)

    def validate(self, event: Event) -> Event:
        """Require a timezone-aware start and store it as UTC; all-day events must sit at 00:00 UTC."""
        if event.starts_at.tzinfo is None:
            raise InvalidInputError("starts_at must include a timezone")
        starts_at = event.starts_at.astimezone(dt.UTC)
        if event.all_day and starts_at.time() != dt.time(0):
            raise InvalidInputError("all-day events must start at 00:00 UTC on their date (e.g. 2026-12-08T00:00:00Z)")
        return replace(event, starts_at=starts_at)  # a copy: never change the caller's object

    def list_between(self, start: dt.date, end: dt.date, tz: ZoneInfo, limit: int) -> list[Event]:
        """Events on local dates [start, end] for a viewer in `tz`, filtered and limited in the database."""
        return self.repo.list_starting_between(*_windows(start, end, tz), limit)

    def counts(
        self, tz: ZoneInfo, start: dt.date | None = None, end: dt.date | None = None, now: dt.datetime | None = None
    ) -> EventCounts:
        """Total / past / upcoming for a viewer in `tz`, without loading any events. With a range: only events on
        local dates [start, end]; without one: all events."""
        if (start is None) != (end is None):
            raise InvalidInputError("give both 'from' and 'to', or neither")
        now = now or dt.datetime.now(dt.UTC)
        today_all_day = _midnight(now.astimezone(tz).date(), dt.UTC)  # all-day events before the viewer's today
        windows = _windows(start, end, tz) if start and end else None
        return self.repo.counts(windows, now, today_all_day)


def _windows(start: dt.date, end: dt.date, tz: ZoneInfo) -> tuple[tuple[dt.datetime, dt.datetime], ...]:
    """UTC windows covering local dates [start, end]: (timed events in the viewer's days, all-day events at 00:00Z)."""
    if start > end:
        raise InvalidInputError("'from' must not be after 'to'")
    after_end = end + dt.timedelta(days=1)
    return (_midnight(start, tz), _midnight(after_end, tz)), (_midnight(start, dt.UTC), _midnight(after_end, dt.UTC))
