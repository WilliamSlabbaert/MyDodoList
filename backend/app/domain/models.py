"""Domain layer: pure entities. No framework or database imports."""
import datetime as dt
from dataclasses import dataclass


@dataclass
class Task:
    id: int | None
    title: str
    due: dt.date | None = None
    done: bool = False


@dataclass(frozen=True)
class TaskCounts:
    total: int
    completed: int
    open: int


@dataclass(frozen=True)
class EventCounts:
    """Events have no done flag: 'past' = already happened, 'upcoming' = still ahead."""

    total: int
    past: int
    upcoming: int


@dataclass
class Event:
    id: int | None
    title: str
    starts_at: dt.datetime  # timezone-aware, stored and returned in UTC
    # All-day events belong to a calendar date, not an instant: starts_at is 00:00 UTC of that date and is
    # never shifted into the viewer's timezone (see local_date in event_service).
    all_day: bool = False
