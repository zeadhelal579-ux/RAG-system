"""Limit login, upload, and chat traffic with bounded per-client time windows."""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from app.core.errors import Problem

WINDOW_SECONDS = 60
LIMITS = {"login": 10, "upload": 10, "chat": 20}
MAX_KEYS = 10000


class RateLimiter:
    def __init__(self, enabled: bool):
        self.enabled = enabled
        self.lock = Lock()
        self.hits: dict[tuple[str, str], deque[float]] = {}
        self.sweep_after = 0.0

    def check(self, action: str, subject: str) -> None:
        if not self.enabled:
            return
        now = monotonic()
        cutoff = now - WINDOW_SECONDS
        key = (action, subject)
        with self.lock:
            if now >= self.sweep_after:
                self.hits = {entry: hits for entry, hits in self.hits.items() if hits[-1] > cutoff}
                self.sweep_after = now + WINDOW_SECONDS
            if key not in self.hits and len(self.hits) >= MAX_KEYS:
                raise rate_problem(WINDOW_SECONDS)
            hits = self.hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= LIMITS[action]:
                raise rate_problem(ceil(hits[0] - cutoff))
            hits.append(now)


def rate_problem(seconds: int) -> Problem:
    return Problem("RATE_LIMITED", [{"retry_after_seconds": seconds}], retry_after=seconds)
