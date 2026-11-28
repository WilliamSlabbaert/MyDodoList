"""Domain layer: chat entities + the LLM port (with tool calling). No framework or provider imports."""
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

Role = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class ToolSpec:
    """A tool the model may call: name, when to use it, and its arguments as JSON Schema."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """The model asking to run a tool. `arguments` is None when the model sent unparseable JSON."""

    id: str
    name: str
    arguments: dict[str, Any] | None


@dataclass(frozen=True)
class ChatMessage:
    """One turn of the conversation, in provider-neutral form."""

    role: Role
    content: str
    tool_calls: tuple[ToolCall, ...] = ()  # assistant turns that requested tools
    tool_call_id: str | None = None  # tool turns: which call this result answers
    # The provider's original assistant message, sent back unchanged (it can hold data such as
    # thinking blocks that the provider requires during tool use). Opaque to everything but the adapter.
    raw: Any = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class LLMReply:
    """The model's answer: text for the user and/or tool calls to run before it can finish."""

    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    raw: Any = field(default=None, compare=False, repr=False)


class LLMUnavailableError(Exception):
    """The language model couldn't produce a reply (provider down, misconfigured, timed out)."""


class LLMClient(Protocol):
    def complete(self, messages: list[ChatMessage], tools: list[ToolSpec] | None = None) -> LLMReply:
        """One model call over the whole conversation, offering `tools`. Raises LLMUnavailableError on any failure."""
        ...
