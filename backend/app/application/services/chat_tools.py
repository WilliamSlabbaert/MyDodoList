"""Application layer: the read-only tools Dodo may call, and the fixed mapping from tool name to service.

Data minimisation: the model can never read "everything". Task and event lists need an explicit date range
(at most MAX_RANGE_DAYS) and are filtered and capped in the database; overall totals come from count_tasks,
which returns numbers only. Unknown tools and bad arguments go back to the model as an error result.
"""
import datetime as dt
import json
from dataclasses import asdict
from typing import Any
from zoneinfo import ZoneInfo

from app.application.services.event_service import EventService, local_date
from app.application.services.todo_service import TodoService
from app.domain.llm import ToolCall, ToolSpec

MAX_RESULTS = 50  # rows per tool call
MAX_RANGE_DAYS = 31  # longest date range a single call may cover

_RANGE = {
    "from": {"type": "string", "description": "First day, YYYY-MM-DD (inclusive)."},
    "to": {"type": "string", "description": f"Last day, YYYY-MM-DD (inclusive), at most {MAX_RANGE_DAYS} days after 'from'."},
}

# Counts expose numbers only, so their range is optional and has no length limit; give both dates or neither.
_COUNT_RANGE = {
    "from": {"type": "string", "description": "Optional first day, YYYY-MM-DD (inclusive). Use together with 'to'."},
    "to": {"type": "string", "description": "Optional last day, YYYY-MM-DD (inclusive). Use together with 'from'."},
}

SPECS = [
    ToolSpec(
        name="list_tasks",
        description=(
            f"Read the user's tasks due between 'from' and 'to' (inclusive, at most {MAX_RANGE_DAYS} days). "
            "Tasks without a due date are never included. Ask for the smallest range that answers the question. "
            "For how-many questions use count_tasks instead."
        ),
        parameters={
            "type": "object",
            "properties": {
                **_RANGE,
                "status": {"type": "string", "enum": ["open", "done", "all"], "description": "Default: open."},
            },
            "required": ["from", "to"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="list_events",
        description=(
            f"Read the user's calendar events between 'from' and 'to' (inclusive, at most {MAX_RANGE_DAYS} days, "
            "in the user's timezone). Times are 24-hour HH:MM in the user's timezone; all-day events have time null. "
            "Ask for the smallest range that answers the question."
        ),
        parameters={"type": "object", "properties": _RANGE, "required": ["from", "to"], "additionalProperties": False},
    ),
    ToolSpec(
        name="count_tasks",
        description=(
            "Count the user's tasks: total, completed and open (unfinished). Numbers only. With 'from' and 'to', "
            "counts tasks due in that range (inclusive; undated tasks excluded); without them, counts all tasks."
        ),
        parameters={"type": "object", "properties": _COUNT_RANGE, "additionalProperties": False},
    ),
    ToolSpec(
        name="count_events",
        description=(
            "Count the user's events: total, past (already happened) and upcoming. Numbers only. With 'from' and "
            "'to', counts events on those dates (inclusive, user's timezone); without them, counts all events."
        ),
        parameters={"type": "object", "properties": _COUNT_RANGE, "additionalProperties": False},
    ),
]


def _range(args: dict[str, Any], allowed: set[str]) -> tuple[dt.date, dt.date]:
    unknown = set(args) - allowed
    if unknown:
        raise ValueError(f"unknown argument(s): {', '.join(sorted(unknown))}")
    if not args.get("from") or not args.get("to"):
        raise ValueError("'from' and 'to' are both required")
    start, end = dt.date.fromisoformat(args["from"]), dt.date.fromisoformat(args["to"])
    if start > end:
        raise ValueError("'from' must not be after 'to'")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"the range can cover at most {MAX_RANGE_DAYS} days; split it into smaller ranges")
    return start, end


def _optional_range(args: dict[str, Any]) -> tuple[dt.date | None, dt.date | None]:
    unknown = set(args) - {"from", "to"}
    if unknown:
        raise ValueError(f"unknown argument(s): {', '.join(sorted(unknown))}")
    if bool(args.get("from")) != bool(args.get("to")):
        raise ValueError("give both 'from' and 'to', or neither")
    if not args.get("from"):
        return None, None
    start, end = dt.date.fromisoformat(args["from"]), dt.date.fromisoformat(args["to"])
    if start > end:
        raise ValueError("'from' must not be after 'to'")
    return start, end


def _scope(start: dt.date | None, end: dt.date | None) -> dict[str, str] | str:
    return {"from": start.isoformat(), "to": end.isoformat()} if start and end else "all"


class ChatTools:
    specs = SPECS

    def __init__(self, todos: TodoService, events: EventService):
        self.todos = todos
        self.events = events

    def run(self, call: ToolCall, tz: ZoneInfo) -> str:
        """Execute one tool call for a user in `tz`; always returns JSON text for the model (results or an error)."""
        handlers = {
            "list_tasks": self._list_tasks,
            "list_events": self._list_events,
            "count_tasks": self._count_tasks,
            "count_events": self._count_events,
        }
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
        start, end = _range(args, {"from", "to", "status"})
        status = args.get("status", "open")
        if status not in ("open", "done", "all"):
            raise ValueError("status must be open, done or all")
        tasks = self.todos.list_due_between(start, end, status, limit=MAX_RESULTS + 1)  # +1 reveals truncation
        return {
            "tasks": [{"title": t.title, "due": t.due.isoformat(), "done": t.done} for t in tasks[:MAX_RESULTS]],
            "truncated": len(tasks) > MAX_RESULTS,
        }

    def _list_events(self, args: dict[str, Any], tz: ZoneInfo) -> dict[str, Any]:
        start, end = _range(args, {"from", "to"})
        events = self.events.list_between(start, end, tz, limit=MAX_RESULTS + 1)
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

    def _count_tasks(self, args: dict[str, Any], _tz: ZoneInfo) -> dict[str, Any]:
        start, end = _optional_range(args)
        return {"scope": _scope(start, end), **asdict(self.todos.counts(start, end))}

    def _count_events(self, args: dict[str, Any], tz: ZoneInfo) -> dict[str, Any]:
        start, end = _optional_range(args)
        return {"scope": _scope(start, end), **asdict(self.events.counts(tz, start, end))}
