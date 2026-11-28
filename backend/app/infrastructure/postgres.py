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

from app.domain.models import Attachment, Event, EventCounts, Task, TaskCounts
from app.domain.repositories import Window

_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


class Database:
    """Connection pool + schema bootstrap.

    `schema` lets tests run in a throwaway schema. Tables are schema-qualified in SQL instead of
    relying on `SET search_path`, because Neon's pooled endpoint (PgBouncer, transaction mode)
    doesn't keep session settings between transactions.
    """

    def __init__(self, url: str, schema: str = "public") -> None:
        if not _IDENTIFIER.match(schema):
            raise ValueError(f"invalid schema name: {schema!r}")
        self.schema = schema
        # prepare_threshold=None: PgBouncer in transaction mode can't use server-side prepared statements.
        # ponytail: small fixed pool; size it from load once there is real traffic.
        self.pool = ConnectionPool(
            url, min_size=1, max_size=5, open=True, kwargs={"prepare_threshold": None, "row_factory": dict_row}
        )
        tasks, events, attachments = self.table("tasks"), self.table("events"), self.table("event_attachments")
        with self.pool.connection() as conn:
            conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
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
    """TaskRepository on Postgres (contracts documented on the port in domain/repositories.py)."""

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
    """EventRepository on Postgres (contracts documented on the port in domain/repositories.py)."""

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
    """AttachmentRepository on Postgres (contracts documented on the port in domain/repositories.py)."""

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
