"""Domain layer: a calendar event and its counts. No framework or database imports."""
import datetime as dt
from dataclasses import dataclass


@dataclass
class Event:
    id: int | None
    title: str
    starts_at: dt.datetime  # timezone-aware, stored and returned in UTC
    # All-day events belong to a calendar date, not an instant: starts_at is 00:00 UTC of that date and is
    # never shifted into the viewer's timezone (see local_date in event_service).
    all_day: bool = False
    location: str | None = None  # free text, e.g. "Room 4B" or an address


@dataclass(frozen=True)
class EventCounts:
    """Events have no done flag: 'past' = already happened, 'upcoming' = still ahead."""

    total: int
    past: int
    upcoming: int
