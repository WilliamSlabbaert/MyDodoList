"""API layer: HTTP routes for the assistant chat. Maps DTOs <-> ChatMessage and delegates to ChatService."""
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.api.rate_limit import chat_rate_limit
from app.api.schemas import ChatFileOut, ChatRequest, ChatResponse
from app.application.services.chat_file_service import MAX_CHAT_FILE_BYTES, ChatFileService, ChatFileUpload
from app.application.services.chat_service import ChatResult, ChatService
from app.domain.llm import ChatMessage


def get_chat_service(request: Request) -> ChatService:
    return request.app.state.chat_service


def get_chat_file_service(request: Request) -> ChatFileService:
    return request.app.state.chat_file_service


Service = Annotated[ChatService, Depends(get_chat_service)]
FileService = Annotated[ChatFileService, Depends(get_chat_file_service)]
router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse, dependencies=[Depends(chat_rate_limit)])
def send_chat(body: ChatRequest, svc: Service) -> ChatResponse:
    result = svc.reply(_messages(body), ZoneInfo(body.timezone))
    return _response(result)


@router.post("/with-files", response_model=ChatResponse, dependencies=[Depends(chat_rate_limit)])
def send_chat_with_files(
    payload: Annotated[str, Form(description="The same JSON body as POST /api/chat")],
    files: Annotated[list[UploadFile], File(description="Up to 5 files for the latest message")],
    svc: Service,
    file_svc: FileService,
) -> ChatResponse:
    # Files need a multipart form, so the usual JSON body travels as one text field and is validated the same way.
    try:
        body = ChatRequest.model_validate_json(payload)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
    # Read one byte past the limit: enough for the service to reject an oversized file without loading all of it.
    uploads = [
        ChatFileUpload(f.filename or "file", f.content_type or "", f.file.read(MAX_CHAT_FILE_BYTES + 1)) for f in files
    ]
    read = file_svc.read(uploads)
    result = svc.reply(_messages(body), ZoneInfo(body.timezone), read)
    return _response(
        result,
        files=[
            ChatFileOut(
                filename=f.record.filename,
                content_type=f.record.content_type,
                readable=f.text is not None,
                note=f.note,
            )
            for f in read
        ],
    )


def _messages(body: ChatRequest) -> list[ChatMessage]:
    return [ChatMessage(m.role, m.content) for m in body.messages]


def _response(result: ChatResult, files: list[ChatFileOut] | None = None) -> ChatResponse:
    return ChatResponse(reply=result.reply, actions=result.actions, files=files or [])
