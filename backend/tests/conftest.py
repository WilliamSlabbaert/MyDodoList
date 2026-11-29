"""Tests run against the real Postgres in DODO_DB, but each test gets its own throwaway schema
(created here, dropped afterwards), so the app's real tables in `public` are never touched."""
import os
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from helpers import FakeEmbedder

from app.main import create_app  # also loads backend/.env


@pytest.fixture
def make_client():
    url = os.environ.get("DODO_DB")
    if not url:
        pytest.skip("DODO_DB not set (see backend/.env.example)")
    schemas, clients = [], []

    def make(llm=None, **app_options) -> TestClient:
        # Never call the real embedding provider from tests (backend/.env may set EMBEDDING_MODEL): use a fake one,
        # with a small vector size, unless a test passes its own.
        app_options.setdefault("embedder", FakeEmbedder())
        app_options.setdefault("vector_dimensions", FakeEmbedder.DIMENSIONS)
        schema = f"test_{uuid.uuid4().hex[:10]}"
        schemas.append(schema)
        client = TestClient(create_app(url, db_schema=schema, llm=llm, **app_options))
        client.__enter__()  # runs the lifespan, so the pool is closed on teardown
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)
    with psycopg.connect(url, prepare_threshold=None, autocommit=True) as conn:
        for schema in schemas:
            conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
