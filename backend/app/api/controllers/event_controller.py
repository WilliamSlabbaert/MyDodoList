"""API layer: HTTP routes for calendar events. Maps DTOs <-> Event entities and delegates to EventService."""
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.schemas import EventCreate, EventOut, EventUpdate
from app.application.services.event_service import EventService
from app.domain.models.event import Event


def get_event_service(request: Request) -> EventService:
    return request.app.state.event_service


Service = Annotated[EventService, Depends(get_event_service)]
router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=list[EventOut])
def list_events(svc: Service) -> list[Event]:
    return svc.list()


@router.post("", response_model=EventOut, status_code=201)
def create_event(body: EventCreate, svc: Service) -> Event:
    return svc.create(Event(id=None, **body.model_dump()))


@router.get("/{id}", response_model=EventOut)
def get_event(id: int, svc: Service) -> Event:
    return svc.get(id)


@router.patch("/{id}", response_model=EventOut)
def update_event(id: int, body: EventUpdate, svc: Service) -> Event:
    return svc.update(id, body.model_dump(exclude_unset=True))


@router.delete("/{id}", status_code=204)
def delete_event(id: int, svc: Service) -> None:
    svc.delete(id)
