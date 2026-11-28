"""Application layer: use cases. Depends on the domain only."""
from dataclasses import replace
from typing import Any, Generic, TypeVar

from app.domain.repositories import Repository

T = TypeVar("T")


class NotFoundError(Exception):
    pass


# ponytail: one generic CRUD service; give tasks/events their own class when they gain distinct business rules
class CrudService(Generic[T]):
    def __init__(self, repo: Repository[T], name: str):
        self.repo = repo
        self.name = name

    def list(self) -> list[T]:
        return self.repo.list()

    def get(self, id: int) -> T:
        entity = self.repo.get(id)
        if entity is None:
            raise NotFoundError(f"{self.name} {id} not found")
        return entity

    def create(self, entity: T) -> T:
        return self.repo.add(entity)

    def update(self, id: int, changes: dict[str, Any]) -> T:
        changes.pop("id", None)
        return self.repo.update(replace(self.get(id), **changes))

    def delete(self, id: int) -> None:
        if not self.repo.delete(id):
            raise NotFoundError(f"{self.name} {id} not found")
