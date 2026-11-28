"""Application layer: the read-only tools Dodo may call, and the fixed mapping from tool name to service.

The model only chooses a tool name and arguments; everything here validates them and runs the existing
services. Unknown tools and bad arguments come back to the model as an error result, never as an exception.
"""
import datetime as dt
import json
from typing import Any
from zoneinfo import ZoneInfo

from app.application.services.event_service import EventService, local_date
from app.application.services.todo_service import TodoService
from app.domain.llm import ToolCall, ToolSpec

MAX_RESULTS = 100  # keeps a single tool result small enough for the model's context

_DATE = {"type": "string", "description": "Date as YYYY-MM-DD (inclusive)."}

SPECS = [
    ToolSpec(
        name="list_tasks",
        description=(
            "Read the user's tasks. Optionally filter by due-date range (inclusive) and status. "
            "When a date range is given, tasks without a due date are left out; call again without dates to see them."
        ),
        parameters={
            "type": "object",
            "properties": {
                "from": _DATE,
                "to": _DATE,
                "status": {"type": "string", "enum": ["open", "done", "all"], "description": "Default: open."},
            },
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="list_events",
        description=(
            "Read the user's calendar events, optionally within a date range (inclusive, in the user's timezone). "
            "Times are 24-hour HH:MM in the user's timezone; all-day events have time null."
        ),
        parameters={
            "type": "object",
            "properties": {"from": _DATE, "to": _DATE},
            "additionalProperties": False,
        },
    ),
]


def _dates(args: dict[str, Any], allowed: set[str]) -> tuple[dt.date | None, dt.date | None]:
    unknown = set(args) - allowed
    if unknown:
        raise ValueError(f"unknown argument(s): {', '.join(sorted(unknown))}")
    start, end = (dt.date.fromisoformat(args[k]) if args.get(k) else None for k in ("from", "to"))
    if start and end and start > end:
        raise ValueError("'from' must not be after 'to'")
    return start, end


class ChatTools:
    specs = SPECS

    def __init__(self, todos: TodoService, events: EventService):
        self.todos = todos
        self.events = events

    def run(self, call: ToolCall, tz: ZoneInfo) -> str:
        """Execute one tool call for a user in `tz`; always returns JSON text for the model (results or an error)."""
        handlers = {"list_tasks": self._list_tasks, "list_events": self._list_events}
        handler = handlers.get(call.name)
        if handler is None:
            return json.dumps({"error": f"unknown tool {call.name!r}"})
        if call.arguments is None:
            return json.dumps({"error": "arguments were not valid JSON"})
        try:
            return json.dumps(handler(call.arguments, tz))
        except (ValueError, TypeError) as exc:
            return json.dumps({"error": f"invalid arguments: {exc}"})

    def _list_tasks(self, args: dict[str, Any], _tz: ZoneInfo) -> dict[str, Any]:
        start, end = _dates(args, {"from", "to", "status"})
        status = args.get("status", "open")
        if status not in ("open", "done", "all"):
            raise ValueError("status must be open, done or all")
        tasks = self.todos.list_filtered(start, end, status)
        return {
            "tasks": [
                {"title": t.title, "due": t.due.isoformat() if t.due else None, "done": t.done}
                for t in tasks[:MAX_RESULTS]
            ],
            "truncated": len(tasks) > MAX_RESULTS,
        }

    def _list_events(self, args: dict[str, Any], tz: ZoneInfo) -> dict[str, Any]:
        start, end = _dates(args, {"from", "to"})
        events = self.events.list_between(start, end, tz)
        return {
            # Dates/times in the user's timezone; all-day events have no time.
            "events": [
                {
                    "title": e.title,
                    "date": local_date(e, tz).isoformat(),
                    "time": None if e.all_day else e.starts_at.astimezone(tz).strftime("%H:%M"),
                }
                for e in events[:MAX_RESULTS]
            ],
            "truncated": len(events) > MAX_RESULTS,
        }
