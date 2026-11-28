"""Domain layer: persistence ports. Infrastructure implements them; services depend only on them."""
import datetime as dt
from typing import Protocol, TypeVar

from app.domain.models import Event, Task, TaskCounts

T = TypeVar("T")


class Repository(Protocol[T]):
    """Plain CRUD shared by every entity. Keep it small: entity-specific queries go in the narrower ports below."""

    def list(self) -> list[T]: ...
    def get(self, id: int) -> T | None: ...
    def add(self, entity: T) -> T: ...
    def update(self, entity: T) -> T: ...
    def delete(self, id: int) -> bool: ...


class TaskRepository(Repository[Task], Protocol):
    def list_due_between(self, start: dt.date, end: dt.date, done: bool | None, limit: int) -> list[Task]:
        """Tasks due in [start, end], optionally only done/open ones, at most `limit` rows."""
        ...

    def counts(self) -> TaskCounts: ...


class EventRepository(Repository[Event], Protocol):
    def list_starting_between(
        self, timed: tuple[dt.datetime, dt.datetime], all_day: tuple[dt.datetime, dt.datetime], limit: int
    ) -> list[Event]:
        """Timed events starting in [timed) plus all-day events in [all_day) (UTC, end exclusive), at most `limit`."""
        ...
