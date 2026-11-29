"""Domain layer: the plain CRUD port every entity repository extends. Infrastructure implements it."""
from typing import Protocol, TypeVar

T = TypeVar("T")


class Repository(Protocol[T]):
    """Plain CRUD shared by every entity. Keep it small: entity-specific queries go in the narrower ports below."""

    def list(self) -> list[T]:
        """Every row, in the entity's natural display order."""
        ...

    def get(self, id: int) -> T | None:
        """The entity with this id, or None when it doesn't exist."""
        ...

    def add(self, entity: T) -> T:
        """Insert a new entity (its id is ignored) and return a copy with the generated id set."""
        ...

    def update(self, entity: T) -> T:
        """Overwrite the stored row with entity.id. Callers check existence first; returns the entity."""
        ...

    def delete(self, id: int) -> bool:
        """Remove the entity; True if a row was deleted, False if it didn't exist."""
        ...
