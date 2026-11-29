"""Helpers shared by the test files (fixtures live in conftest.py)."""
import datetime as dt
import io
import json
import re
import zlib
from typing import Any

import docx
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


def make_pdf(*pages: str) -> bytes:
    """A minimal valid PDF with one line of text per page (Helvetica), built by hand so tests need no files."""
    page_ids = [4 + 2 * i for i in range(len(pages))]  # each page is followed by its content stream
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(pages)} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for page_id, text in zip(page_ids, pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


def make_docx() -> bytes:
    document = docx.Document()
    document.add_heading("Trip plan", level=0)  # level 0 = the "Title" style
    document.add_heading("Flights", level=2)
    document.add_paragraph("Depart 09:30 from gate D4.")
    document.add_paragraph("Passport", style="List Bullet")
    table = document.add_table(rows=2, cols=2)
    for (row, col), text in {(0, 0): "Day", (0, 1): "City", (1, 0): "Mon", (1, 1): "Lyon"}.items():
        table.cell(row, col).text = text
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class FakeEmbedder:
    """Stands in for the embedding provider (free, offline, deterministic). Each word adds to one of DIMENSIONS slots
    (picked by a stable hash), so texts that share words get similar vectors and search behaves sensibly."""

    DIMENSIONS = 64

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail  # True = behave like a provider that is down

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if self.fail:
            raise RuntimeError("embedding provider unavailable")
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.DIMENSIONS
        for word in re.findall(r"[a-z]+", text.lower()):
            vector[zlib.crc32(word.encode()) % self.DIMENSIONS] += 1.0
        length = sum(v * v for v in vector) ** 0.5 or 1.0
        return [v / length for v in vector] if any(vector) else [1.0] + [0.0] * (self.DIMENSIONS - 1)
