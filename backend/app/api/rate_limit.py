"""API layer: a small sliding-window rate limiter for expensive endpoints (the chat calls a paid model)."""
import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request


class RateLimiter:
    """At most `limit` requests per `window` seconds per key (the client's IP).

    ponytail: in-memory and per process; behind a proxy every client shares one IP (true in dev via the Vite proxy),
    and several workers would each keep their own count. Move to Redis + a real client id when that matters.
    """

    def __init__(self, limit: int, window: float = 60.0, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> float | None:
        """Record a request. Returns None if allowed, otherwise the seconds until a slot frees up."""
        now = self.clock()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return hits[0] + self.window - now
            hits.append(now)
            return None


def chat_rate_limit(request: Request) -> None:
    """FastAPI dependency: 429 with Retry-After once a client exceeds the chat limit."""
    limiter: RateLimiter = request.app.state.chat_limiter
    retry_after = limiter.hit(request.client.host if request.client else "unknown")
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="You're sending messages too quickly. Please wait a moment and try again.",
            headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
        )
