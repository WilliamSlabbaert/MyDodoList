"""Application layer: the tools Dodo may call, and the fixed mapping from tool name to service.

Reads are minimised: the model can never read "everything". Task and event lists need an explicit date range
(at most MAX_RANGE_DAYS) and are filtered and capped in the database; counts return numbers only.
Writes are create-only (no edit/complete/delete) and go through the same services and validation as the API;
each one is reported back as an `action` so the UI can show it. Unknown tools and bad arguments go back to
the model as an error result.
"""
import datetime as dt
import json
import re
from dataclasses import asdict, dataclass
from typing import Any
from zoneinfo import ZoneInfo

from app.application.errors import InvalidInputError, NotFoundError
from app.application.services.document_index_service import DocumentIndexService
from app.application.services.event_file_service import EventFileService, EventFileText
from app.application.services.event_service import EventService, local_date
from app.application.services.todo_service import TodoService
from app.domain.llm import ToolCall, ToolSpec
from app.domain.models.document_chunk import ChunkMatch
from app.domain.models.event import Event
from app.domain.models.task import Task

WRITE_TOOLS = frozenset({"create_task", "create_event"})
MAX_RESULTS = 50  # rows per tool call
MAX_RANGE_DAYS = 31  # longest date range a single call may cover
MAX_TITLE = 500  # same limit as the API's Title type
MAX_LOCATION = 200  # same limit as the API's Location type
MAX_SEARCH_RESULTS = 5  # file chunks per search_files call
MAX_QUERY = 300  # characters in a search_files query
# ponytail: matches below this similarity are dropped, so Dodo says "not found" instead of answering from an unrelated
# paragraph. 0.45 is a starting point from a few live Gemini checks (related text scored about 0.55-0.70); tune it on
# real files.
MIN_SEARCH_SCORE = 0.45
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


@dataclass(frozen=True)
class ToolResult:
    content: str  # JSON text for the model
    action: dict[str, Any] | None = None  # set when the tool changed data, reported to the UI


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
    ToolSpec(
        name="create_task",
        description=(
            "Add a new task to the user's list. Only use when the user asks to add a task. "
            "Returns the created task."
        ),
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": f"Short task title, at most {MAX_TITLE} characters."},
                "due": {"type": "string", "description": "Optional due date, YYYY-MM-DD."},
            },
            "required": ["title"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="create_event",
        description=(
            "Add a new calendar event. Only use when the user asks to add an event and you know its date. "
            "Leave 'time' out for an all-day event. Returns the created event."
        ),
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": f"Short event title, at most {MAX_TITLE} characters."},
                "date": {"type": "string", "description": "Event date, YYYY-MM-DD."},
                "time": {"type": "string", "description": "Optional start time, 24-hour HH:MM in the user's timezone."},
                "location": {
                    "type": "string",
                    "description": f"Optional place or address, at most {MAX_LOCATION} characters.",
                },
            },
            "required": ["title", "date"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="read_event_files",
        description=(
            "Read the text of the files attached to one event (an invite, ticket, agenda, notes). Use it when the "
            "answer may be in an event's files; list_events shows which events have files and their ids. "
            "Returns each file's text, or a note when a file can't be read (for example a photo)."
        ),
        parameters={
            "type": "object",
            "properties": {"event_id": {"type": "integer", "description": "The event's id, from list_events."}},
            "required": ["event_id"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="search_files",
        description=(
            "Search the text of all files attached to events by meaning (not exact words). Use it when the user asks "
            "about something in their files but you don't know which event it's in, or an event's files are too long "
            "to read whole. Returns the best-matching passages with their file, page and event, or none if nothing "
            "matches well."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": f"What to look for, as a short self-contained phrase (at most {MAX_QUERY} characters), "
                    "e.g. 'team dinner start time'.",
                },
                "event_id": {"type": "integer", "description": "Optional: search only this event's files (id from list_events)."},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    ),
]


def _check_args(args: dict[str, Any], allowed: set[str]) -> None:
    unknown = set(args) - allowed
    if unknown:
        raise ValueError(f"unknown argument(s): {', '.join(sorted(unknown))}")


def _title(args: dict[str, Any]) -> str:
    title = args.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("'title' is required")
    if len(title.strip()) > MAX_TITLE:
        raise ValueError(f"'title' can be at most {MAX_TITLE} characters")
    return title.strip()


def _location(args: dict[str, Any]) -> str | None:
    location = args.get("location")
    if location is None or (isinstance(location, str) and not location.strip()):
        return None
    if not isinstance(location, str):
        raise ValueError("'location' must be text")
    if len(location.strip()) > MAX_LOCATION:
        raise ValueError(f"'location' can be at most {MAX_LOCATION} characters")
    return location.strip()


def _parse_dates(args: dict[str, Any]) -> tuple[dt.date, dt.date]:
    start, end = dt.date.fromisoformat(args["from"]), dt.date.fromisoformat(args["to"])
    if start > end:
        raise ValueError("'from' must not be after 'to'")
    return start, end


def _required_range(args: dict[str, Any], allowed: set[str]) -> tuple[dt.date, dt.date]:
    """The 'from'/'to' range a list tool must be given, at most MAX_RANGE_DAYS long."""
    _check_args(args, allowed)
    if not args.get("from") or not args.get("to"):
        raise ValueError("'from' and 'to' are both required")
    start, end = _parse_dates(args)
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"the range can cover at most {MAX_RANGE_DAYS} days; split it into smaller ranges")
    return start, end


def _optional_range(args: dict[str, Any]) -> tuple[dt.date | None, dt.date | None]:
    """The optional 'from'/'to' range of a count tool: both dates, or (None, None) for everything."""
    _check_args(args, {"from", "to"})
    if bool(args.get("from")) != bool(args.get("to")):
        raise ValueError("give both 'from' and 'to', or neither")
    if not args.get("from"):
        return None, None
    return _parse_dates(args)


def _scope(start: dt.date | None, end: dt.date | None) -> dict[str, str] | str:
    return {"from": start.isoformat(), "to": end.isoformat()} if start and end else "all"


def _event_for_model(event: Event, tz: ZoneInfo, filenames: list[str]) -> dict[str, Any]:
    """An event as the model sees it: its id (for read_event_files), local date and time; location and file names
    only when there are any (fewer tokens)."""
    item: dict[str, Any] = {
        "id": event.id,
        "title": event.title,
        "date": local_date(event, tz).isoformat(),
        "time": None if event.all_day else event.starts_at.astimezone(tz).strftime("%H:%M"),
    }
    if event.location:
        item["location"] = event.location
    if filenames:
        item["files"] = filenames
    return item


def _file_for_model(file: EventFileText) -> dict[str, Any]:
    """An event file as the model sees it: its text, or a note saying why it wasn't read (or was cut short)."""
    item: dict[str, Any] = {"filename": file.filename, "type": file.content_type}
    if file.text is not None:
        item["text"] = file.text
    if file.note:
        item["note"] = file.note
    return item


def _match_for_model(match: ChunkMatch, event_title: str) -> dict[str, Any]:
    """A search hit as the model sees it: where it comes from (for citing), how well it matches, and its text."""
    item: dict[str, Any] = {"event_id": match.event_id, "event": event_title, "filename": match.filename}
    if match.chunk.page is not None:
        item["page"] = match.chunk.page
    item["score"] = round(match.score, 2)
    item["text"] = match.chunk.text
    return item


def _error(message: str) -> ToolResult:
    return ToolResult(json.dumps({"error": message}))


class ChatTools:
    specs = SPECS

    def __init__(
        self, todos: TodoService, events: EventService, files: EventFileService, search: DocumentIndexService
    ) -> None:
        self.todos = todos
        self.events = events
        self.files = files
        self.search = search

    def run(self, call: ToolCall, tz: ZoneInfo) -> ToolResult:
        """Execute one tool call for a user in `tz`. Always returns JSON for the model (results or an error);
        write tools also return the action they performed."""
        handlers = {
            "list_tasks": self._list_tasks,
            "list_events": self._list_events,
            "count_tasks": self._count_tasks,
            "count_events": self._count_events,
            "create_task": self._create_task,
            "create_event": self._create_event,
            "read_event_files": self._read_event_files,
            "search_files": self._search_files,
        }
        handler = handlers.get(call.name)
        if handler is None:
            return _error(f"unknown tool {call.name!r}")
        if call.arguments is None:
            return _error("arguments were not valid JSON")
        try:
            return handler(call.arguments, tz)
        except NotFoundError as exc:
            return _error(str(exc))  # e.g. an event id that doesn't exist
        except (ValueError, TypeError, InvalidInputError) as exc:
            return _error(f"invalid arguments: {exc}")

    # --- read tools: bounded by a date range and a row cap, or numbers only ---

    def _list_tasks(self, args: dict[str, Any], _tz: ZoneInfo) -> ToolResult:
        start, end = _required_range(args, {"from", "to", "status"})
        status = args.get("status", "open")
        if status not in ("open", "done", "all"):
            raise ValueError("status must be open, done or all")
        tasks = self.todos.list_due_between(start, end, status, limit=MAX_RESULTS + 1)  # +1 reveals truncation
        payload = {
            "tasks": [{"title": t.title, "due": t.due.isoformat(), "done": t.done} for t in tasks[:MAX_RESULTS]],
            "truncated": len(tasks) > MAX_RESULTS,
        }
        return ToolResult(json.dumps(payload))

    def _list_events(self, args: dict[str, Any], tz: ZoneInfo) -> ToolResult:
        start, end = _required_range(args, {"from", "to"})
        events = self.events.list_between(start, end, tz, limit=MAX_RESULTS + 1)  # +1 reveals truncation
        shown = events[:MAX_RESULTS]
        filenames = self.files.filenames_by_event([e.id for e in shown])  # one query for all of them
        payload = {
            "events": [_event_for_model(e, tz, filenames.get(e.id, [])) for e in shown],
            "truncated": len(events) > MAX_RESULTS,
        }
        return ToolResult(json.dumps(payload))

    def _count_tasks(self, args: dict[str, Any], _tz: ZoneInfo) -> ToolResult:
        start, end = _optional_range(args)
        counts = asdict(self.todos.counts(start, end))
        return ToolResult(json.dumps({"scope": _scope(start, end), **counts}))

    def _count_events(self, args: dict[str, Any], tz: ZoneInfo) -> ToolResult:
        start, end = _optional_range(args)
        counts = asdict(self.events.counts(tz, start, end))
        return ToolResult(json.dumps({"scope": _scope(start, end), **counts}))

    def _read_event_files(self, args: dict[str, Any], _tz: ZoneInfo) -> ToolResult:
        _check_args(args, {"event_id"})
        event_id = args.get("event_id")
        if not isinstance(event_id, int) or isinstance(event_id, bool):
            raise ValueError("'event_id' must be a whole number from list_events")
        event = self.events.get(event_id)  # NotFoundError for an unknown id
        payload: dict[str, Any] = {"event": event.title, "files": [_file_for_model(f) for f in self.files.read(event_id)]}
        if not payload["files"]:
            payload["note"] = "this event has no files"
        return ToolResult(json.dumps(payload))

    def _search_files(self, args: dict[str, Any], _tz: ZoneInfo) -> ToolResult:
        """The question becomes a vector (embedding) and pgvector finds the closest stored file chunks."""
        _check_args(args, {"query", "event_id"})
        query = args.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError("'query' is required")
        if len(query) > MAX_QUERY:
            raise ValueError(f"'query' can be at most {MAX_QUERY} characters")
        event_id = args.get("event_id")
        if event_id is not None and (not isinstance(event_id, int) or isinstance(event_id, bool)):
            raise ValueError("'event_id' must be a whole number from list_events")
        if not self.search.enabled:
            return _error("file search is off on this server; use read_event_files for a specific event instead")
        matches = [m for m in self.search.search(query.strip(), MAX_SEARCH_RESULTS, event_id) if m.score >= MIN_SEARCH_SCORE]
        titles = {event_id: self.events.get(event_id).title for event_id in {m.event_id for m in matches}}
        payload: dict[str, Any] = {"results": [_match_for_model(m, titles[m.event_id]) for m in matches]}
        if not matches:
            payload["note"] = "nothing in the files matched well enough"
        return ToolResult(json.dumps(payload))

    # --- write tools: create only, through the services (same validation as the API) ---

    def _create_task(self, args: dict[str, Any], _tz: ZoneInfo) -> ToolResult:
        _check_args(args, {"title", "due"})
        due = dt.date.fromisoformat(args["due"]) if args.get("due") else None
        task = self.todos.create(Task(id=None, title=_title(args), due=due))
        created = {"title": task.title, "due": due.isoformat() if due else None}
        action = {"type": "task_created", "title": task.title, "date": created["due"], "time": None}
        return ToolResult(json.dumps({"created_task": created}), action)

    def _create_event(self, args: dict[str, Any], tz: ZoneInfo) -> ToolResult:
        _check_args(args, {"title", "date", "time", "location"})
        title = _title(args)
        location = _location(args)
        if not args.get("date"):
            raise ValueError("'date' is required")
        day = dt.date.fromisoformat(args["date"])
        time = args.get("time") or None
        if time is None:  # all-day events are stored at 00:00 UTC of their date
            starts_at = dt.datetime.combine(day, dt.time(0), tzinfo=dt.UTC)
        elif _HHMM.match(time):  # the user's local wall-clock time; the service stores it as UTC
            starts_at = dt.datetime.combine(day, dt.time.fromisoformat(time), tzinfo=tz)
        else:
            raise ValueError("'time' must be 24-hour HH:MM")
        event = self.events.create(
            Event(id=None, title=title, starts_at=starts_at, all_day=time is None, location=location)
        )
        created = {"title": event.title, "date": day.isoformat(), "time": time}
        return ToolResult(
            json.dumps({"created_event": {**created, "location": location}}), {"type": "event_created", **created}
        )
