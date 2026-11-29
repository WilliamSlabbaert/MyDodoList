"""API layer: HTTP routes for the todo list. Maps DTOs <-> Task entities and delegates to TodoService."""
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.schemas import TaskCreate, TaskOut, TaskUpdate
from app.application.services.todo_service import TodoService
from app.domain.models.task import Task


def get_todo_service(request: Request) -> TodoService:
    return request.app.state.todo_service


Service = Annotated[TodoService, Depends(get_todo_service)]
router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut])
def list_tasks(svc: Service) -> list[Task]:
    return svc.list()


@router.post("", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, svc: Service) -> Task:
    return svc.create(Task(id=None, **body.model_dump()))


@router.get("/{id}", response_model=TaskOut)
def get_task(id: int, svc: Service) -> Task:
    return svc.get(id)


@router.patch("/{id}", response_model=TaskOut)
def update_task(id: int, body: TaskUpdate, svc: Service) -> Task:
    return svc.update(id, body.model_dump(exclude_unset=True))


@router.delete("/{id}", status_code=204)
def delete_task(id: int, svc: Service) -> None:
    svc.delete(id)
