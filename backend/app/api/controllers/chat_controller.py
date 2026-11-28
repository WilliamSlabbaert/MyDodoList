"""API layer: HTTP route for the assistant chat. Maps DTOs <-> ChatMessage and delegates to ChatService."""
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request

from app.api.rate_limit import chat_rate_limit
from app.api.schemas import ChatRequest, ChatResponse
from app.application.services.chat_service import ChatService
from app.domain.llm import ChatMessage


def get_chat_service(request: Request) -> ChatService:
    return request.app.state.chat_service


Service = Annotated[ChatService, Depends(get_chat_service)]
router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse, dependencies=[Depends(chat_rate_limit)])
def send_chat(body: ChatRequest, svc: Service) -> ChatResponse:
    result = svc.reply([ChatMessage(m.role, m.content) for m in body.messages], ZoneInfo(body.timezone))
    return ChatResponse(reply=result.reply, actions=result.actions)
