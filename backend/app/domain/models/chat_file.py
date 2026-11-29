"""Domain layer: a record of a file attached in the chat. No framework or database imports."""
import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class ChatFile:
    """Only the file's name and type are kept: its contents are read for one reply and then discarded."""

    id: int
    filename: str
    content_type: str  # as reported by the browser, e.g. "application/pdf"
    size: int  # bytes
    uploaded_at: dt.datetime  # UTC
