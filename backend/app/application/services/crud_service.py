"""Application layer: shared CRUD behaviour for entity services. Depends on the domain only."""
from dataclasses import replace
from typing import Any, Generic, TypeVar

from app.application.errors import NotFoundError
from app.domain.repositories.repository import Repository

T = TypeVar("T")


class CrudService(Generic[T]):
    """Base for TodoService and EventService. Subclasses set `entity_name` and hold their own rules."""

    entity_name = "Item"

    def __init__(self, repo: Repository[T]) -> None:
        self.repo = repo

    def list(self) -> list[T]:
        """Every entity, in the repository's display order."""
        return self.repo.list()

    def get(self, id: int) -> T:
        """The entity with this id; raises NotFoundError if there is none."""
        entity = self.repo.get(id)
        if entity is None:
            raise NotFoundError(f"{self.entity_name} {id} not found")
        return entity

    def create(self, entity: T) -> T:
        """Validate and store a new entity; returns it with its id set."""
        return self.repo.add(self.validate(entity))

    def update(self, id: int, changes: dict[str, Any]) -> T:
        """Apply `changes` (field name -> new value) to an existing entity, re-validate and store it."""
        updated = replace(self.get(id), **changes)
        return self.repo.update(self.validate(updated))

    def validate(self, entity: T) -> T:
        """Hook for entity rules on create/update; return the (possibly normalized) entity or raise InvalidInputError."""
        return entity

    def delete(self, id: int) -> None:
        """Remove the entity; raises NotFoundError if there is none."""
        if not self.repo.delete(id):
            raise NotFoundError(f"{self.entity_name} {id} not found")
