"""Domain layer: persistence port for tasks."""
import datetime as dt
from typing import Protocol

from app.domain.models.task import Task, TaskCounts
from app.domain.repositories.repository import Repository


class TaskRepository(Repository[Task], Protocol):
    def list_due_between(self, start: dt.date, end: dt.date, done: bool | None, limit: int) -> list[Task]:
        """Tasks due in [start, end], optionally only done/open ones, at most `limit` rows."""
        ...

    def counts(self, due_between: tuple[dt.date, dt.date] | None) -> TaskCounts:
        """Counts over all tasks, or only those due in the inclusive date range."""
        ...
