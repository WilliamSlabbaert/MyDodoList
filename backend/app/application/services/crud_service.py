"""Application layer: shared CRUD behaviour for entity services. Depends on the domain only."""
from dataclasses import replace
from typing import Any, Generic, TypeVar

from app.application.errors import NotFoundError
from app.domain.repositories import Repository

T = TypeVar("T")


class CrudService(Generic[T]):
    """Base for TodoService and EventService. Subclasses set `entity_name` and hold their own rules."""

    entity_name = "Item"

    def __init__(self, repo: Repository[T]):
        self.repo = repo

    def list(self) -> list[T]:
        return self.repo.list()

    def get(self, id: int) -> T:
        entity = self.repo.get(id)
        if entity is None:
            raise NotFoundError(f"{self.entity_name} {id} not found")
        return entity

    def create(self, entity: T) -> T:
        return self.repo.add(self.validate(entity))

    def update(self, id: int, changes: dict[str, Any]) -> T:
        return self.repo.update(self.validate(replace(self.get(id), **changes)))

    def validate(self, entity: T) -> T:
        """Hook for entity rules on create/update; return the (possibly normalized) entity or raise InvalidInputError."""
        return entity

    def delete(self, id: int) -> None:
        if not self.repo.delete(id):
            raise NotFoundError(f"{self.entity_name} {id} not found")
