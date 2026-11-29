"""Infrastructure layer: Postgres implementations of the domain Repository port."""
# Deferred annotations: the repositories have a method named `list`, which would otherwise shadow the
# builtin in later annotations like `-> list[Task]` inside the same class body.
from __future__ import annotations

import datetime as dt
import re
from dataclasses import replace
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.domain.models.attachment import Attachment
from app.domain.models.chat_file import ChatFile
from app.domain.models.document_chunk import ChunkMatch, DocumentChunk
from app.domain.models.event import Event, EventCounts
from app.domain.models.task import Task, TaskCounts
from app.domain.repositories.event_repository import Window

_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


class Database:
    """Connection pool + schema bootstrap.

    `schema` lets tests run in a throwaway schema. Tables are schema-qualified in SQL instead of
    relying on `SET search_path`, because Neon's pooled endpoint (PgBouncer, transaction mode)
    doesn't keep session settings between transactions.
    """

    def __init__(self, url: str, schema: str = "public", vector_dimensions: int = 768) -> None:
        if not _IDENTIFIER.match(schema):
            raise ValueError(f"invalid schema name: {schema!r}")
        if not 1 <= vector_dimensions <= 2000:  # pgvector can only index vectors up to 2000 long
            raise ValueError(f"vector_dimensions must be between 1 and 2000, got {vector_dimensions}")
        self.schema = schema
        # prepare_threshold=None: PgBouncer in transaction mode can't use server-side prepared statements.
        # check: Neon closes idle connections (and pauses the database after a few idle minutes), so a pooled
        # connection can be dead when it's handed out. Checking first costs one tiny round-trip per request and
        # replaces a dead connection instead of failing the request. max_idle retires idle connections early.
        # ponytail: small fixed pool; size it from load once there is real traffic.
        self.pool = ConnectionPool(
            url,
            min_size=1,
            max_size=5,
            max_idle=120,
            check=ConnectionPool.check_connection,
            open=True,
            kwargs={"prepare_threshold": None, "row_factory": dict_row},
        )
        tasks, events, attachments = self.table("tasks"), self.table("events"), self.table("event_attachments")
        chunks, chat_files = self.table("event_attachment_chunks"), self.table("chat_files")
        with self.pool.connection() as conn:
            conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            # pgvector: the `vector` column type and similarity search. Installed once per database (in `public`).
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {tasks} (
                    id    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    title TEXT    NOT NULL,
                    due   DATE,
                    done  BOOLEAN NOT NULL DEFAULT FALSE
                )""")
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {events} (
                    id        INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    title     TEXT        NOT NULL,
                    starts_at TIMESTAMPTZ NOT NULL,
                    all_day   BOOLEAN     NOT NULL DEFAULT FALSE,
                    location  TEXT
                )""")
            # Databases created before `location` existed get the column added in place (safe to repeat).
            conn.execute(f"ALTER TABLE {events} ADD COLUMN IF NOT EXISTS location TEXT")
            # Files live in their own table so listing events never loads file bytes.
            # ON DELETE CASCADE: deleting an event deletes its files too.
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {attachments} (
                    id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    event_id     INTEGER NOT NULL REFERENCES {events} (id) ON DELETE CASCADE,
                    filename     TEXT    NOT NULL,
                    content_type TEXT    NOT NULL,
                    size         INTEGER NOT NULL,
                    data         BYTEA   NOT NULL
                )""")
            conn.execute(f"CREATE INDEX IF NOT EXISTS event_attachments_event_idx ON {attachments} (event_id)")
            # Searchable pieces of each attachment's text, with their vectors. The vector length is fixed here: a
            # different embedding model or EMBEDDING_DIMENSIONS needs this table dropped and the files re-indexed.
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {chunks} (
                    id            INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    attachment_id INTEGER NOT NULL REFERENCES {attachments} (id) ON DELETE CASCADE,
                    chunk_index   INTEGER NOT NULL,
                    text          TEXT    NOT NULL,
                    page          INTEGER,
                    heading       TEXT,
                    embedding     vector({int(vector_dimensions)}) NOT NULL,
                    UNIQUE (attachment_id, chunk_index)
                )""")
            # Files attached in the chat: name and type only, the contents are never stored.
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS {chat_files} (
                    id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    filename     TEXT        NOT NULL,
                    content_type TEXT        NOT NULL,
                    size         INTEGER     NOT NULL,
                    uploaded_at  TIMESTAMPTZ NOT NULL DEFAULT now()
                )""")
            # HNSW: pgvector's fast nearest-neighbour index, using cosine distance (direction = meaning).
            conn.execute(
                f"CREATE INDEX IF NOT EXISTS event_attachment_chunks_embedding_idx ON {chunks} "
                "USING hnsw (embedding vector_cosine_ops)"
            )
            # Date-range queries (the chatbot's tools) hit these instead of scanning whole tables.
            conn.execute(f"CREATE INDEX IF NOT EXISTS tasks_due_idx ON {tasks} (due)")
            conn.execute(f"CREATE INDEX IF NOT EXISTS events_starts_at_idx ON {events} (starts_at)")

    def table(self, name: str) -> str:
        """Schema-qualified, quoted table name for SQL. Safe to interpolate: the schema is validated in
        __init__ and table names are internal constants, never user input."""
        return f'"{self.schema}"."{name}"'

    def query(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        """SELECT, or a write with RETURNING. The pool commits when the block exits cleanly."""
        with self.pool.connection() as conn:
            return conn.execute(sql, params).fetchall()

    def execute(self, sql: str, params: tuple = ()) -> int:
        """Write without RETURNING; returns the affected row count."""
        with self.pool.connection() as conn:
            return conn.execute(sql, params).rowcount

    def close(self) -> None:
        self.pool.close()


class PostgresTaskRepository:
    """TaskRepository on Postgres (contracts documented on the port in domain/repositories/)."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.table = db.table("tasks")

    def list(self) -> list[Task]:
        rows = self.db.query(f"SELECT id, title, due, done FROM {self.table} ORDER BY done, due NULLS LAST, id")
        return [Task(**r) for r in rows]

    def get(self, id: int) -> Task | None:
        rows = self.db.query(f"SELECT id, title, due, done FROM {self.table} WHERE id = %s", (id,))
        return Task(**rows[0]) if rows else None

    def list_due_between(self, start: dt.date, end: dt.date, done: bool | None, limit: int) -> list[Task]:
        where, params = "due BETWEEN %s AND %s", [start, end]
        if done is not None:
            where += " AND done = %s"
            params.append(done)
        rows = self.db.query(
            f"SELECT id, title, due, done FROM {self.table} WHERE {where} ORDER BY due, id LIMIT %s", (*params, limit)
        )
        return [Task(**r) for r in rows]

    def counts(self, due_between: tuple[dt.date, dt.date] | None) -> TaskCounts:
        where, params = ("WHERE due BETWEEN %s AND %s", due_between) if due_between else ("", ())
        row = self.db.query(
            f"SELECT count(*) AS total, count(*) FILTER (WHERE done) AS completed FROM {self.table} {where}", params
        )[0]
        return TaskCounts(total=row["total"], completed=row["completed"], open=row["total"] - row["completed"])

    def add(self, task: Task) -> Task:
        row = self.db.query(
            f"INSERT INTO {self.table} (title, due, done) VALUES (%s, %s, %s) RETURNING id",
            (task.title, task.due, task.done),
        )[0]
        return replace(task, id=row["id"])

    def update(self, task: Task) -> Task:
        self.db.execute(
            f"UPDATE {self.table} SET title = %s, due = %s, done = %s WHERE id = %s",
            (task.title, task.due, task.done, task.id),
        )
        return task

    def delete(self, id: int) -> bool:
        return self.db.execute(f"DELETE FROM {self.table} WHERE id = %s", (id,)) > 0


# Timed events by their instant, all-day events by their 00:00Z date; params: timed start/end, all-day start/end.
_IN_WINDOWS = "((NOT all_day AND starts_at >= %s AND starts_at < %s) OR (all_day AND starts_at >= %s AND starts_at < %s))"


_EVENT_COLUMNS = "id, title, starts_at, all_day, location"


def _event_from_row(row: dict[str, Any]) -> Event:
    # psycopg returns timestamptz in the session's timezone; the domain always works in UTC.
    return Event(
        id=row["id"],
        title=row["title"],
        starts_at=row["starts_at"].astimezone(dt.UTC),
        all_day=row["all_day"],
        location=row["location"],
    )


class PostgresEventRepository:
    """EventRepository on Postgres (contracts documented on the port in domain/repositories/)."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.table = db.table("events")

    def list(self) -> list[Event]:
        rows = self.db.query(f"SELECT {_EVENT_COLUMNS} FROM {self.table} ORDER BY starts_at, id")
        return [_event_from_row(r) for r in rows]

    def get(self, id: int) -> Event | None:
        rows = self.db.query(f"SELECT {_EVENT_COLUMNS} FROM {self.table} WHERE id = %s", (id,))
        return _event_from_row(rows[0]) if rows else None

    def list_starting_between(self, timed: Window, all_day: Window, limit: int) -> list[Event]:
        rows = self.db.query(
            f"SELECT {_EVENT_COLUMNS} FROM {self.table} WHERE {_IN_WINDOWS} ORDER BY starts_at, id LIMIT %s",
            (*timed, *all_day, limit),
        )
        return [_event_from_row(r) for r in rows]

    def counts(self, windows: tuple[Window, Window] | None, now: dt.datetime, today_all_day: dt.datetime) -> EventCounts:
        where, params = "", ()
        if windows:
            timed, all_day = windows
            where, params = f"WHERE {_IN_WINDOWS}", (*timed, *all_day)
        row = self.db.query(
            f"""SELECT count(*) AS total,
                       count(*) FILTER (WHERE (NOT all_day AND starts_at < %s) OR (all_day AND starts_at < %s)) AS past
                FROM {self.table} {where}""",
            (now, today_all_day, *params),
        )[0]
        return EventCounts(total=row["total"], past=row["past"], upcoming=row["total"] - row["past"])

    def add(self, event: Event) -> Event:
        row = self.db.query(
            f"INSERT INTO {self.table} (title, starts_at, all_day, location) VALUES (%s, %s, %s, %s) RETURNING id",
            (event.title, event.starts_at, event.all_day, event.location),
        )[0]
        return replace(event, id=row["id"])

    def update(self, event: Event) -> Event:
        self.db.execute(
            f"UPDATE {self.table} SET title = %s, starts_at = %s, all_day = %s, location = %s WHERE id = %s",
            (event.title, event.starts_at, event.all_day, event.location, event.id),
        )
        return event

    def delete(self, id: int) -> bool:
        return self.db.execute(f"DELETE FROM {self.table} WHERE id = %s", (id,)) > 0


_ATTACHMENT_COLUMNS = "id, event_id, filename, content_type, size"  # everything except the bytes


class PostgresAttachmentRepository:
    """AttachmentRepository on Postgres (contracts documented on the port in domain/repositories/)."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.table = db.table("event_attachments")

    def list_for_event(self, event_id: int) -> list[Attachment]:
        rows = self.db.query(f"SELECT {_ATTACHMENT_COLUMNS} FROM {self.table} WHERE event_id = %s ORDER BY id", (event_id,))
        return [Attachment(**r) for r in rows]

    def add(self, event_id: int, filename: str, content_type: str, data: bytes) -> Attachment:
        row = self.db.query(
            f"""INSERT INTO {self.table} (event_id, filename, content_type, size, data)
                VALUES (%s, %s, %s, %s, %s) RETURNING {_ATTACHMENT_COLUMNS}""",
            (event_id, filename, content_type, len(data), data),
        )[0]
        return Attachment(**row)

    def filenames_by_event(self, event_ids: list[int]) -> dict[int, list[str]]:
        if not event_ids:
            return {}
        rows = self.db.query(
            f"SELECT event_id, filename FROM {self.table} WHERE event_id = ANY(%s) ORDER BY event_id, id",
            (event_ids,),
        )
        names: dict[int, list[str]] = {}
        for row in rows:
            names.setdefault(row["event_id"], []).append(row["filename"])
        return names

    def get_file(self, event_id: int, attachment_id: int) -> tuple[Attachment, bytes] | None:
        rows = self.db.query(
            f"SELECT {_ATTACHMENT_COLUMNS}, data FROM {self.table} WHERE event_id = %s AND id = %s",
            (event_id, attachment_id),
        )
        if not rows:
            return None
        row = rows[0]
        data = bytes(row.pop("data"))  # psycopg returns BYTEA as bytes or memoryview
        return Attachment(**row), data

    def delete(self, event_id: int, attachment_id: int) -> bool:
        deleted = self.db.execute(f"DELETE FROM {self.table} WHERE event_id = %s AND id = %s", (event_id, attachment_id))
        return deleted > 0


def _vector_literal(vector: list[float]) -> str:
    """A vector in pgvector's text format, "[0.1,0.2,...]", passed as a normal %s parameter and cast with ::vector.
    Avoids a separate pgvector Python package for one conversion."""
    return "[" + ",".join(repr(float(value)) for value in vector) + "]"


_CHUNK_COLUMNS = "c.attachment_id, c.chunk_index, c.text, c.page, c.heading"


def _chunk_from_row(row: dict[str, Any]) -> DocumentChunk:
    return DocumentChunk(
        attachment_id=row["attachment_id"],
        index=row["chunk_index"],
        text=row["text"],
        page=row["page"],
        heading=row["heading"],
    )


class PostgresChunkRepository:
    """ChunkRepository on Postgres + pgvector (contracts documented on the port in domain/repositories/)."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.table = db.table("event_attachment_chunks")
        self.attachments = db.table("event_attachments")

    def replace_for_attachment(self, attachment_id: int, chunks: list[DocumentChunk], vectors: list[list[float]]) -> int:
        if len(chunks) != len(vectors):
            raise ValueError(f"got {len(chunks)} chunks but {len(vectors)} vectors")
        rows = [
            (attachment_id, chunk.index, chunk.text, chunk.page, chunk.heading, _vector_literal(vector))
            for chunk, vector in zip(chunks, vectors)
        ]
        # One connection block = one transaction: the old chunks are only gone if the new ones are all stored.
        with self.db.pool.connection() as conn:
            conn.execute(f"DELETE FROM {self.table} WHERE attachment_id = %s", (attachment_id,))
            with conn.cursor() as cursor:
                cursor.executemany(
                    f"""INSERT INTO {self.table} (attachment_id, chunk_index, text, page, heading, embedding)
                        VALUES (%s, %s, %s, %s, %s, %s::vector)""",
                    rows,
                )
        return len(rows)

    def list_for_attachment(self, attachment_id: int) -> list[DocumentChunk]:
        rows = self.db.query(
            f"SELECT {_CHUNK_COLUMNS} FROM {self.table} c WHERE c.attachment_id = %s ORDER BY c.chunk_index",
            (attachment_id,),
        )
        return [_chunk_from_row(r) for r in rows]

    def delete_for_attachment(self, attachment_id: int) -> int:
        return self.db.execute(f"DELETE FROM {self.table} WHERE attachment_id = %s", (attachment_id,))

    def search(self, query_vector: list[float], limit: int, event_id: int | None = None) -> list[ChunkMatch]:
        # <=> is pgvector's cosine distance (0 = same direction); similarity = 1 - distance.
        where, params = ("WHERE a.event_id = %s", (event_id,)) if event_id is not None else ("", ())
        vector = _vector_literal(query_vector)
        rows = self.db.query(
            f"""SELECT {_CHUNK_COLUMNS}, a.filename, a.event_id, 1 - (c.embedding <=> %s::vector) AS score
                FROM {self.table} c JOIN {self.attachments} a ON a.id = c.attachment_id
                {where}
                ORDER BY c.embedding <=> %s::vector
                LIMIT %s""",
            (vector, *params, vector, limit),
        )
        return [
            ChunkMatch(chunk=_chunk_from_row(r), filename=r["filename"], event_id=r["event_id"], score=float(r["score"]))
            for r in rows
        ]


_CHAT_FILE_COLUMNS = "id, filename, content_type, size, uploaded_at"


def _chat_file_from_row(row: dict[str, Any]) -> ChatFile:
    # psycopg returns timestamptz in the session's timezone; the domain always works in UTC.
    return ChatFile(**{**row, "uploaded_at": row["uploaded_at"].astimezone(dt.UTC)})


class PostgresChatFileRepository:
    """ChatFileRepository on Postgres (contracts documented on the port in domain/repositories/)."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.table = db.table("chat_files")

    def add(self, filename: str, content_type: str, size: int) -> ChatFile:
        row = self.db.query(
            f"INSERT INTO {self.table} (filename, content_type, size) VALUES (%s, %s, %s) RETURNING {_CHAT_FILE_COLUMNS}",
            (filename, content_type, size),
        )[0]
        return _chat_file_from_row(row)

    def list_recent(self, limit: int) -> list[ChatFile]:
        rows = self.db.query(f"SELECT {_CHAT_FILE_COLUMNS} FROM {self.table} ORDER BY id DESC LIMIT %s", (limit,))
        return [_chat_file_from_row(r) for r in rows]
