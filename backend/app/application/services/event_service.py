"""Application layer: calendar event use cases."""
import datetime as dt
from zoneinfo import ZoneInfo

from app.application.errors import InvalidInputError
from app.application.services.crud_service import CrudService
from app.domain.models import Event
from app.domain.repositories import EventRepository


def local_date(event: Event, tz: ZoneInfo) -> dt.date:
    """The calendar date an event falls on for a viewer in `tz` (all-day events keep their own date)."""
    return event.starts_at.date() if event.all_day else event.starts_at.astimezone(tz).date()


def _midnight(day: dt.date, tz: dt.tzinfo) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(0), tzinfo=tz).astimezone(dt.UTC)


class EventService(CrudService[Event]):
    """Event-specific rules go here; plain CRUD is inherited."""

    entity_name = "Event"
    repo: EventRepository

    def __init__(self, repo: EventRepository):
        super().__init__(repo)

    def validate(self, event: Event) -> Event:
        if event.starts_at.tzinfo is None:
            raise InvalidInputError("starts_at must include a timezone")
        starts_at = event.starts_at.astimezone(dt.UTC)
        if event.all_day and starts_at.time() != dt.time(0):
            raise InvalidInputError("all-day events must start at 00:00 UTC on their date (e.g. 2026-12-08T00:00:00Z)")
        event.starts_at = starts_at
        return event

    def list_between(self, start: dt.date, end: dt.date, tz: ZoneInfo, limit: int) -> list[Event]:
        """Events on local dates [start, end] for a viewer in `tz`, filtered and limited in the database."""
        if start > end:
            raise InvalidInputError("'from' must not be after 'to'")
        after_end = end + dt.timedelta(days=1)
        timed = (_midnight(start, tz), _midnight(after_end, tz))  # the viewer's local days, as UTC instants
        all_day = (_midnight(start, dt.UTC), _midnight(after_end, dt.UTC))  # all-day events are stored at 00:00Z
        return self.repo.list_starting_between(timed, all_day, limit)
