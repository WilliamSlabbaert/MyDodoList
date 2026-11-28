"""Application layer: todo-list use cases (Task entities)."""
from app.application.services.crud_service import CrudService
from app.domain.models import Task


class TodoService(CrudService[Task]):
    """Todo-specific rules go here; plain CRUD is inherited."""

    entity_name = "Task"
