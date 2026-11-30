import time
from collections import deque

class SlidingWindowLimiter:
    def __init__(self, limit: int, window: float, clock=time.monotonic):
        if limit < 1 or window <= 0:
            raise ValueError("bad limit or window")
        self.limit, self.window, self.clock = limit, window, clock
        self._calls = {}

    def _trim(self, client):
        q = self._calls.get(client)
        if q is None:
            return deque()
        now = self.clock()
        while q and now - q[0] >= self.window:
            q.popleft()
        return q

    def allow(self, client: str) -> bool:
        q = self._trim(client)
        if len(q) >= self.limit:
            return False
        q.append(self.clock())
        self._calls[client] = q
        return True

    def remaining(self, client: str) -> int:
        return self.limit - len(self._trim(client))
