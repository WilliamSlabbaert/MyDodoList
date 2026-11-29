"""Domain layer: persistence port for the log of files attached in the chat (names and types, never contents)."""
from typing import Protocol

from app.domain.models.chat_file import ChatFile


class ChatFileRepository(Protocol):
    def add(self, filename: str, content_type: str, size: int) -> ChatFile:
        """Record a chat file (the time is set by the database) and return the record."""
        ...

    def list_recent(self, limit: int) -> list[ChatFile]:
        """The most recently attached chat files, newest first, at most `limit`."""
        ...
