"""Application layer: calendar event use cases."""
from app.application.services.crud_service import CrudService
from app.domain.models import Event


class EventService(CrudService[Event]):
    """Event-specific rules go here; plain CRUD is inherited."""

    entity_name = "Event"
