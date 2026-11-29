"""Application layer: todo-list use cases (Task entities)."""
import datetime as dt
from typing import Literal

from app.application.errors import InvalidInputError
from app.application.services.crud_service import CrudService
from app.domain.models.task import Task, TaskCounts
from app.domain.repositories.task_repository import TaskRepository

TaskStatus = Literal["open", "done", "all"]


class TodoService(CrudService[Task]):
    """Todo-specific rules go here; plain CRUD is inherited."""

    entity_name = "Task"
    repo: TaskRepository

    def __init__(self, repo: TaskRepository) -> None:
        super().__init__(repo)

    def list_due_between(self, start: dt.date, end: dt.date, status: TaskStatus, limit: int) -> list[Task]:
        """Tasks due in [start, end] (inclusive), filtered and limited in the database. Undated tasks never match."""
        if start > end:
            raise InvalidInputError("'from' must not be after 'to'")
        done = None if status == "all" else status == "done"
        return self.repo.list_due_between(start, end, done, limit)

    def counts(self, start: dt.date | None = None, end: dt.date | None = None) -> TaskCounts:
        """Total / completed / open, without loading any tasks. With a range: only tasks due in [start, end]
        (undated tasks never match); without one: all tasks."""
        if (start is None) != (end is None):
            raise InvalidInputError("give both 'from' and 'to', or neither")
        if start and end and start > end:
            raise InvalidInputError("'from' must not be after 'to'")
        return self.repo.counts((start, end) if start and end else None)
