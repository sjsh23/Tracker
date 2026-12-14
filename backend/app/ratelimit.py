"""In-memory sliding-window rate limit for /ingest.

On Vercel every function instance has its own counter, so with several
instances the real limit is higher, and a cold start resets it. The ingest
token is the real guard; this only slows down a flood (docs/api.md section 4).
"""

import math
import time
from collections import deque
from collections.abc import Callable
from threading import Lock


class SlidingWindow:
    def __init__(
        self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window_s = window_s
        self._clock = clock
        self._hits: deque[float] = deque()
        self._lock = Lock()

    def hit(self) -> int | None:
        """Count one request. Return None if allowed, else the seconds to wait."""
        with self._lock:
            now = self._clock()
            while self._hits and self._hits[0] <= now - self.window_s:
                self._hits.popleft()
            if len(self._hits) >= self.limit:
                return max(1, math.ceil(self._hits[0] + self.window_s - now))
            self._hits.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


ingest_limiter = SlidingWindow(limit=30, window_s=60)
