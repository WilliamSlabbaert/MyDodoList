"""Composition root: wires infrastructure -> services -> API.

Run from backend/:  uvicorn app.main:create_app --factory --reload
(factory mode: importing this module doesn't open a database connection)
"""
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.controllers import attachment_controller, chat_controller, event_controller, todo_controller
from app.api.rate_limit import RateLimiter
from app.application.errors import InvalidInputError, NotFoundError
from app.application.services.attachment_service import AttachmentService
from app.application.services.chat_service import ChatService
from app.application.services.chat_tools import ChatTools
from app.application.services.event_service import EventService
from app.application.services.todo_service import TodoService
from app.domain.llm import LLMClient, LLMUnavailableError
from app.infrastructure.litellm_client import LiteLLMClient
from app.infrastructure.postgres import (
    Database,
    PostgresAttachmentRepository,
    PostgresEventRepository,
    PostgresTaskRepository,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Settings: backend/.env (gitignored; template in .env.example). Real environment variables win over the file.
load_dotenv(BACKEND_DIR / ".env")

OFFLINE_REPLY = "I'm not connected to an AI provider yet. This reply comes from the backend's offline mock."


def default_llm() -> LLMClient:
    """The chat model comes only from LLM_MODEL in backend/.env; empty = offline mock (no provider contacted).

    Claude models ("claude-..." or "anthropic/claude-...") get ANTHROPIC_API_KEY passed explicitly;
    that key is never sent to another provider.
    """
    model = os.environ.get("LLM_MODEL")
    if not model:
        return LiteLLMClient("openai/dodo-offline-mock", mock_response=OFFLINE_REPLY)
    is_claude = model.startswith(("anthropic/", "claude"))
    return LiteLLMClient(
        model,
        api_key=os.environ.get("ANTHROPIC_API_KEY") if is_claude else None,
        max_tokens=_positive_int("LLM_MAX_TOKENS", 2048),
    )


def _positive_int(name: str, default: int) -> int:
    """Integer setting from the environment; empty = default. Fails at startup on a bad value, not mid-request."""
    raw = os.environ.get(name) or str(default)
    if not raw.isdigit() or int(raw) < 1:
        raise RuntimeError(f"{name} must be a positive whole number, got {raw!r}")
    return int(raw)


def database_url() -> str:
    """DODO_DB from the environment; fails at startup with a hint when it is missing."""
    url = os.environ.get("DODO_DB")
    if not url:
        raise RuntimeError("DODO_DB is not set: put your Postgres connection string in backend/.env (see .env.example)")
    return url


def create_app(
    db_url: str | None = None,
    db_schema: str = "public",
    llm: LLMClient | None = None,
    chat_rate_limit: int | None = None,
) -> FastAPI:
    db = Database(db_url or database_url(), schema=db_schema)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        db.close()

    app = FastAPI(title="MyDodoList", lifespan=lifespan)
    app.state.todo_service = TodoService(PostgresTaskRepository(db))
    app.state.event_service = EventService(PostgresEventRepository(db))
    app.state.attachment_service = AttachmentService(PostgresAttachmentRepository(db), app.state.event_service)
    app.state.chat_service = ChatService(
        llm or default_llm(), ChatTools(app.state.todo_service, app.state.event_service)
    )
    # Chat messages per client per minute (each one is a paid model call).
    app.state.chat_limiter = RateLimiter(chat_rate_limit or _positive_int("CHAT_RATE_LIMIT", 20))

    @app.exception_handler(NotFoundError)
    def not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(InvalidInputError)
    def invalid_input(_: Request, exc: InvalidInputError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(LLMUnavailableError)
    def llm_unavailable(_: Request, _exc: LLMUnavailableError) -> JSONResponse:
        # Provider details are logged by the client; the browser gets a generic message.
        return JSONResponse(status_code=503, content={"detail": "The assistant is unavailable right now."})

    for controller in (todo_controller, event_controller, attachment_controller, chat_controller):
        app.include_router(controller.router)
    return app
