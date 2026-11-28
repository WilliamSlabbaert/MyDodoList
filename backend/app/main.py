"""Composition root: wires infrastructure -> services -> API.

Run from backend/:  uvicorn app.main:create_app --factory --reload
(factory mode: importing this module doesn't open a database connection)
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.controllers import chat_controller, event_controller, todo_controller
from app.application.errors import NotFoundError
from app.application.services.chat_service import ChatService
from app.application.services.event_service import EventService
from app.application.services.todo_service import TodoService
from app.domain.llm import LLMClient, LLMUnavailableError
from app.infrastructure.litellm_client import LiteLLMClient
from app.infrastructure.postgres import Database, PostgresEventRepository, PostgresTaskRepository

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Settings: backend/.env (gitignored; template in .env.example). Real environment variables win over the file.
load_dotenv(BACKEND_DIR / ".env")

OFFLINE_REPLY = "I'm not connected to an AI provider yet. This reply comes from the backend's offline mock."


DEFAULT_ANTHROPIC_MODEL = "anthropic/claude-opus-5-5"


def default_llm() -> LLMClient:
    """Pick the chat model from config.

    - ANTHROPIC_API_KEY set, LLM_MODEL empty -> Claude Opus 5.5 with that key
    - LLM_MODEL set -> that LiteLLM model; anthropic/* models get ANTHROPIC_API_KEY passed explicitly
    - neither -> offline mock (no provider contacted)
    """
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY") or None
    model = os.environ.get("LLM_MODEL") or (DEFAULT_ANTHROPIC_MODEL if anthropic_key else None)
    if model:
        return LiteLLMClient(model, api_key=anthropic_key if model.startswith("anthropic/") else None)
    return LiteLLMClient("openai/dodo-offline-mock", mock_response=OFFLINE_REPLY)


def database_url() -> str:
    url = os.environ.get("DODO_DB")
    if not url:
        raise RuntimeError("DODO_DB is not set: put your Postgres connection string in backend/.env (see .env.example)")
    return url


def create_app(db_url: str | None = None, db_schema: str = "public", llm: LLMClient | None = None) -> FastAPI:
    db = Database(db_url or database_url(), schema=db_schema)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        db.close()

    app = FastAPI(title="MyDodoList", lifespan=lifespan)
    app.state.todo_service = TodoService(PostgresTaskRepository(db))
    app.state.event_service = EventService(PostgresEventRepository(db))
    app.state.chat_service = ChatService(llm or default_llm())

    @app.exception_handler(NotFoundError)
    def not_found(_: Request, exc: NotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(LLMUnavailableError)
    def llm_unavailable(_: Request, _exc: LLMUnavailableError):
        # Provider details are logged by the client; the browser gets a generic message.
        return JSONResponse(status_code=503, content={"detail": "The assistant is unavailable right now."})

    for controller in (todo_controller, event_controller, chat_controller):
        app.include_router(controller.router)
    return app
