"""API layer: request/response DTOs and validation at the trust boundary."""
import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class TaskCreate(BaseModel):
    title: Title
    due: dt.date | None = None


class TaskUpdate(BaseModel):
    # Non-optional types with a None default: omitting is fine, sending explicit null is rejected.
    title: Title = None
    due: dt.date | None = None  # null clears the due date
    done: bool = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    due: dt.date | None
    done: bool


class EventCreate(BaseModel):
    title: Title
    date: dt.date
    time: dt.time | None = None


class EventUpdate(BaseModel):
    title: Title = None
    date: dt.date = None
    time: dt.time | None = None  # null makes it an all-day event


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    date: dt.date
    time: dt.time | None


class ChatMessageIn(BaseModel):
    # No "system" role: the server owns the system prompt, clients can't inject one.
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class ChatRequest(BaseModel):
    messages: list[ChatMessageIn] = Field(min_length=1, max_length=50)


class ChatResponse(BaseModel):
    reply: str
