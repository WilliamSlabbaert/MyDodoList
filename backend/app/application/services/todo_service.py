"""Application layer: todo-list use cases (Task entities)."""
import datetime as dt
from typing import Literal

from app.application.services.crud_service import CrudService
from app.domain.models import Task

TaskStatus = Literal["open", "done", "all"]


class TodoService(CrudService[Task]):
    """Todo-specific rules go here; plain CRUD is inherited."""

    entity_name = "Task"

    def list_filtered(
        self, start: dt.date | None = None, end: dt.date | None = None, status: TaskStatus = "open"
    ) -> list[Task]:
        """Tasks by status and due-date range (inclusive). With any range set, undated tasks are left out."""
        ranged = start is not None or end is not None
        # ponytail: filters in Python over the full list; move into a repository query when task counts get large
        return [
            t for t in self.list()
            if (status == "all" or t.done == (status == "done"))
            and (not ranged or (t.due is not None and (start is None or t.due >= start) and (end is None or t.due <= end)))
        ]
