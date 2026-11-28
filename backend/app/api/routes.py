"""API layer: HTTP routes. Maps DTOs <-> domain entities and delegates to services."""
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.schemas import EventCreate, EventOut, EventUpdate, TaskCreate, TaskOut, TaskUpdate
from app.application.services import CrudService
from app.domain.models import Event, Task


def _task_service(request: Request) -> CrudService[Task]:
    return request.app.state.task_service


def _event_service(request: Request) -> CrudService[Event]:
    return request.app.state.event_service


TaskSvc = Annotated[CrudService[Task], Depends(_task_service)]
EventSvc = Annotated[CrudService[Event], Depends(_event_service)]

tasks = APIRouter(prefix="/api/tasks", tags=["tasks"])
events = APIRouter(prefix="/api/events", tags=["events"])


@tasks.get("", response_model=list[TaskOut])
def list_tasks(svc: TaskSvc):
    return svc.list()


@tasks.post("", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, svc: TaskSvc):
    return svc.create(Task(id=None, **body.model_dump()))


@tasks.get("/{id}", response_model=TaskOut)
def get_task(id: int, svc: TaskSvc):
    return svc.get(id)


@tasks.patch("/{id}", response_model=TaskOut)
def update_task(id: int, body: TaskUpdate, svc: TaskSvc):
    return svc.update(id, body.model_dump(exclude_unset=True))


@tasks.delete("/{id}", status_code=204)
def delete_task(id: int, svc: TaskSvc):
    svc.delete(id)
    return Response(status_code=204)


@events.get("", response_model=list[EventOut])
def list_events(svc: EventSvc):
    return svc.list()


@events.post("", response_model=EventOut, status_code=201)
def create_event(body: EventCreate, svc: EventSvc):
    return svc.create(Event(id=None, **body.model_dump()))


@events.get("/{id}", response_model=EventOut)
def get_event(id: int, svc: EventSvc):
    return svc.get(id)


@events.patch("/{id}", response_model=EventOut)
def update_event(id: int, body: EventUpdate, svc: EventSvc):
    return svc.update(id, body.model_dump(exclude_unset=True))


@events.delete("/{id}", status_code=204)
def delete_event(id: int, svc: EventSvc):
    svc.delete(id)
    return Response(status_code=204)
