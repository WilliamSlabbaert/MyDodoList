"""Composition root: wires infrastructure -> services -> API. Run from backend/: uvicorn app.main:app --reload"""
import os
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
from app.infrastructure.sqlite import Database, SqliteEventRepository, SqliteTaskRepository

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Settings: backend/.env (gitignored; template in .env.example). Real environment variables win over the file.
load_dotenv(BACKEND_DIR / ".env")

OFFLINE_REPLY = "I'm not connected to an AI provider yet. This reply comes from the backend's offline mock."


def default_llm() -> LLMClient:
    """LLM_MODEL set (any LiteLLM model string + that provider's API key env var) = live; unset = offline mock."""
    model = os.environ.get("LLM_MODEL")
    if model:
        return LiteLLMClient(model)
    # ponytail: no provider wired yet; LiteLLM's mock_response answers locally. Set LLM_MODEL to go live.
    return LiteLLMClient("openai/dodo-offline-mock", mock_response=OFFLINE_REPLY)


def create_app(db_path: str | None = None, llm: LLMClient | None = None) -> FastAPI:
    # `or` (not a get() default) so an empty `DODO_DB=` line in .env also falls back to the default file.
    db = Database(db_path or os.environ.get("DODO_DB") or str(BACKEND_DIR / "dodo.db"))

    app = FastAPI(title="MyDodoList")
    app.state.todo_service = TodoService(SqliteTaskRepository(db))
    app.state.event_service = EventService(SqliteEventRepository(db))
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


app = create_app()
