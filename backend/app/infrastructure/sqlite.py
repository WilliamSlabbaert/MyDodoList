"""Infrastructure layer: SQLite implementations of the domain Repository port."""
import datetime as dt
import sqlite3
import threading
from dataclasses import replace

from app.domain.models import Event, Task

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT    NOT NULL,
    due   TEXT,
    done  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    date  TEXT NOT NULL,
    time  TEXT
);
"""


class Database:
    # ponytail: one connection behind a lock (FastAPI runs sync routes in a threadpool); swap for a pool if writes contend
    def __init__(self, path: str):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._lock = threading.Lock()

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock, self._conn:  # inner `with conn` commits or rolls back
            return self._conn.execute(sql, params)


def _iso(value: dt.date | dt.time | None) -> str | None:
    return value.isoformat() if value else None


class SqliteTaskRepository:
    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def _to_entity(row: sqlite3.Row) -> Task:
        return Task(
            id=row["id"],
            title=row["title"],
            due=dt.date.fromisoformat(row["due"]) if row["due"] else None,
            done=bool(row["done"]),
        )

    def list(self) -> list[Task]:
        rows = self.db.query("SELECT * FROM tasks ORDER BY done, due IS NULL, due, id")
        return [self._to_entity(r) for r in rows]

    def get(self, id: int) -> Task | None:
        rows = self.db.query("SELECT * FROM tasks WHERE id = ?", (id,))
        return self._to_entity(rows[0]) if rows else None

    def add(self, task: Task) -> Task:
        cur = self.db.execute(
            "INSERT INTO tasks (title, due, done) VALUES (?, ?, ?)", (task.title, _iso(task.due), task.done)
        )
        return replace(task, id=cur.lastrowid)

    def update(self, task: Task) -> Task:
        self.db.execute(
            "UPDATE tasks SET title = ?, due = ?, done = ? WHERE id = ?", (task.title, _iso(task.due), task.done, task.id)
        )
        return task

    def delete(self, id: int) -> bool:
        return self.db.execute("DELETE FROM tasks WHERE id = ?", (id,)).rowcount > 0


class SqliteEventRepository:
    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def _to_entity(row: sqlite3.Row) -> Event:
        return Event(
            id=row["id"],
            title=row["title"],
            date=dt.date.fromisoformat(row["date"]),
            time=dt.time.fromisoformat(row["time"]) if row["time"] else None,
        )

    def list(self) -> list[Event]:
        rows = self.db.query("SELECT * FROM events ORDER BY date, time IS NOT NULL, time, id")
        return [self._to_entity(r) for r in rows]

    def get(self, id: int) -> Event | None:
        rows = self.db.query("SELECT * FROM events WHERE id = ?", (id,))
        return self._to_entity(rows[0]) if rows else None

    def add(self, event: Event) -> Event:
        cur = self.db.execute(
            "INSERT INTO events (title, date, time) VALUES (?, ?, ?)", (event.title, _iso(event.date), _iso(event.time))
        )
        return replace(event, id=cur.lastrowid)

    def update(self, event: Event) -> Event:
        self.db.execute(
            "UPDATE events SET title = ?, date = ?, time = ? WHERE id = ?",
            (event.title, _iso(event.date), _iso(event.time), event.id),
        )
        return event

    def delete(self, id: int) -> bool:
        return self.db.execute("DELETE FROM events WHERE id = ?", (id,)).rowcount > 0
