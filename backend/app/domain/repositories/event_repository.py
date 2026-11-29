"""Domain layer: persistence port for calendar events."""
import datetime as dt
from typing import Protocol

from app.domain.models.event import Event, EventCounts
from app.domain.repositories.repository import Repository

# A half-open UTC window [start, end).
Window = tuple[dt.datetime, dt.datetime]


class EventRepository(Repository[Event], Protocol):
    def list_starting_between(self, timed: Window, all_day: Window, limit: int) -> list[Event]:
        """Timed events starting in `timed` plus all-day events in `all_day`, at most `limit`."""
        ...

    def counts(self, windows: tuple[Window, Window] | None, now: dt.datetime, today_all_day: dt.datetime) -> EventCounts:
        """Counts over all events, or only those in (timed, all_day) windows. A timed event is past when it started
        before `now`; an all-day event when its date is before `today_all_day` (00:00 UTC of the viewer's today)."""
        ...
