"""Domain layer: pure entities. No framework or database imports."""
import datetime as dt
from dataclasses import dataclass


@dataclass
class Task:
    id: int | None
    title: str
    due: dt.date | None = None
    done: bool = False


@dataclass
class Event:
    id: int | None
    title: str
    date: dt.date
    time: dt.time | None = None
