"""Application layer: calendar event use cases."""
import datetime as dt

from app.application.services.crud_service import CrudService
from app.domain.models import Event


class EventService(CrudService[Event]):
    """Event-specific rules go here; plain CRUD is inherited."""

    entity_name = "Event"

    def list_between(self, start: dt.date | None = None, end: dt.date | None = None) -> list[Event]:
        """Events in a date range (inclusive); an open bound means no limit on that side."""
        # ponytail: filters in Python over the full list; move into a repository query when event counts get large
        return [e for e in self.list() if (start is None or e.date >= start) and (end is None or e.date <= end)]
