"""A small in-memory rate limit for paid Claude requests."""

import time
from collections import defaultdict, deque


class RateLimit:
    """Allow at most `limit` calls per client in a sliding window."""

    def __init__(self, limit: int, window: float = 3600.0, max_clients: int = 10_000) -> None:
        self.limit = limit
        self.window = window
        self.max_clients = max_clients
        self._calls: defaultdict[str, deque[float]] = defaultdict(deque)

    def allow(self, client: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if len(self._calls) > self.max_clients:
            self._forget_idle(now)
        calls = self._calls[client]
        while calls and calls[0] <= now - self.window:
            calls.popleft()
        if len(calls) >= self.limit:
            return False
        calls.append(now)
        return True

    def _forget_idle(self, now: float) -> None:
        for client in [
            c for c, calls in self._calls.items() if not calls or calls[-1] <= now - self.window
        ]:
            del self._calls[client]
