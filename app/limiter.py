from collections import defaultdict, deque
from math import ceil
from threading import Lock
from time import monotonic
from fastapi import HTTPException

class MemoryRateLimiter:
    """One-process sliding window, keyed by known client ID, never by its token."""
    def __init__(self, limit=60, window_seconds=60, clock=monotonic):
        if limit < 1 or window_seconds <= 0:
            raise ValueError("Invalid rate limit")
        self.limit, self.window, self.clock = limit, window_seconds, clock
        self.history = defaultdict(deque)
        self.lock = Lock()

    def check(self, client_id):
        with self.lock:
            now = self.clock()
            recent = self.history[client_id]
            while recent and recent[0] <= now - self.window:
                recent.popleft()
            if len(recent) >= self.limit:
                wait = max(1, ceil(recent[0] + self.window - now))
                raise HTTPException(429, "Лимит запросов исчерпан",
                                    headers={"Retry-After": str(wait)})
            recent.append(now)
