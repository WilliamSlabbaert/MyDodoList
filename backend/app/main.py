"""Composition root: wires infrastructure -> services -> API. Run from backend/: uvicorn app.main:app --reload"""
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import routes
from app.application.services import CrudService, NotFoundError
from app.infrastructure.sqlite import Database, SqliteEventRepository, SqliteTaskRepository

BACKEND_DIR = Path(__file__).resolve().parents[1]


def create_app(db_path: str | None = None) -> FastAPI:
    db = Database(db_path or os.environ.get("DODO_DB", str(BACKEND_DIR / "dodo.db")))

    app = FastAPI(title="MyDodoList")
    app.state.task_service = CrudService(SqliteTaskRepository(db), "Task")
    app.state.event_service = CrudService(SqliteEventRepository(db), "Event")

    @app.exception_handler(NotFoundError)
    def not_found(_: Request, exc: NotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    app.include_router(routes.tasks)
    app.include_router(routes.events)
    return app


app = create_app()
