"""Helpers shared by the test files (fixtures live in conftest.py)."""
import datetime as dt
import json
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response

from app.domain.llm import ChatMessage, LLMReply, LLMUnavailableError, ToolCall, ToolSpec


class FakeLLM:
    """Stands in for the LLMClient port. Replies follow `script` (str = text answer, list = tool calls);
    the last entry repeats. Records every (messages, tools) it was sent."""

    def __init__(self, *script: str | list[ToolCall], fail: bool = False) -> None:
        self.script = list(script) or ["pong"]
        self.fail = fail
        self.calls: list[list[ChatMessage]] = []
        self.tools_seen: list[list[ToolSpec] | None] = []

    def complete(self, messages: list[ChatMessage], tools: list[ToolSpec] | None = None) -> LLMReply:
        self.calls.append(list(messages))
        self.tools_seen.append(tools)
        if self.fail:
            raise LLMUnavailableError("provider down")
        step = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        return LLMReply(text=step) if isinstance(step, str) else LLMReply(text="", tool_calls=tuple(step))


def ask(client: TestClient, text: str, timezone: str = "UTC") -> Response:
    """Send one user message to the chat endpoint."""
    return client.post("/api/chat", json={"messages": [{"role": "user", "content": text}], "timezone": timezone})


def tool_results(llm: FakeLLM) -> dict[str, Any]:
    """The tool results sent back to the model in its second call, by tool-call id."""
    return {m.tool_call_id: json.loads(m.content) for m in llm.calls[1] if m.role == "tool"}


def as_utc(iso: str) -> dt.datetime:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def seed_tasks_and_events(client: TestClient, today: dt.date) -> None:
    """Tasks: Pay rent (today), Old thing (-2 days), Someday idea (undated), Already done (today, done).
    Events: Standup today 09:30Z, Far away trip all-day in 40 days."""
    client.post("/api/tasks", json={"title": "Pay rent", "due": str(today)})
    client.post("/api/tasks", json={"title": "Old thing", "due": str(today - dt.timedelta(days=2))})
    client.post("/api/tasks", json={"title": "Someday idea"})
    done = client.post("/api/tasks", json={"title": "Already done", "due": str(today)}).json()
    client.patch(f"/api/tasks/{done['id']}", json={"done": True})
    client.post("/api/events", json={"title": "Standup", "starts_at": f"{today}T09:30:00Z"})
    far = today + dt.timedelta(days=40)
    client.post("/api/events", json={"title": "Far away trip", "starts_at": f"{far}T00:00:00Z", "all_day": True})
