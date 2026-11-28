"""Domain layer: chat entity + the LLM port. No framework or provider imports."""
from dataclasses import dataclass
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


class LLMUnavailableError(Exception):
    """The language model couldn't produce a reply (provider down, misconfigured, timed out)."""


class LLMClient(Protocol):
    def complete(self, messages: list[ChatMessage]) -> str: ...
