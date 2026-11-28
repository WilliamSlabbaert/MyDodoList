"""Application layer: chat use case. Depends on the domain's LLM port only, never on a provider."""
from app.domain.llm import ChatMessage, LLMClient

SYSTEM_PROMPT = (
    "You are Dodo, the assistant inside the MyDodoList app. "
    "Help the user plan and manage their tasks and events. Be brief and friendly."
)


class ChatService:
    def __init__(self, llm: LLMClient, system_prompt: str = SYSTEM_PROMPT):
        self.llm = llm
        self.system_prompt = system_prompt

    def reply(self, messages: list[ChatMessage]) -> str:
        # The system prompt is owned here, never by the client, so callers can't override it.
        return self.llm.complete([ChatMessage("system", self.system_prompt), *messages])
