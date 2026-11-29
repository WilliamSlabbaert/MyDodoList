"""Domain layer: a todo task and its counts. No framework or database imports."""
import datetime as dt
from dataclasses import dataclass


@dataclass
class Task:
    id: int | None
    title: str
    due: dt.date | None = None
    done: bool = False


@dataclass(frozen=True)
class TaskCounts:
    total: int
    completed: int
    open: int
