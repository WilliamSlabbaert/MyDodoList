"""Application layer: calendar event use cases."""
import datetime as dt
from zoneinfo import ZoneInfo

from app.application.errors import InvalidInputError
from app.application.services.crud_service import CrudService
from app.domain.models import Event


def local_date(event: Event, tz: ZoneInfo) -> dt.date:
    """The calendar date an event falls on for a viewer in `tz` (all-day events keep their own date)."""
    return event.starts_at.date() if event.all_day else event.starts_at.astimezone(tz).date()


class EventService(CrudService[Event]):
    """Event-specific rules go here; plain CRUD is inherited."""

    entity_name = "Event"

    def validate(self, event: Event) -> Event:
        if event.starts_at.tzinfo is None:
            raise InvalidInputError("starts_at must include a timezone")
        starts_at = event.starts_at.astimezone(dt.UTC)
        if event.all_day and starts_at.time() != dt.time(0):
            raise InvalidInputError("all-day events must start at 00:00 UTC on their date (e.g. 2026-12-08T00:00:00Z)")
        event.starts_at = starts_at
        return event

    def list_between(self, start: dt.date | None, end: dt.date | None, tz: ZoneInfo) -> list[Event]:
        """Events whose local date (in `tz`) is within [start, end]; an open bound means no limit on that side."""
        # ponytail: filters in Python over the full list; move into a repository query when event counts get large
        return [
            e for e in self.list()
            if (start is None or local_date(e, tz) >= start) and (end is None or local_date(e, tz) <= end)
        ]
