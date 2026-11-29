import time
from collections import OrderedDict

class TTLCache:
    def __init__(self, capacity: int, ttl: float, clock=time.monotonic):
        if capacity < 1 or ttl <= 0:
            raise ValueError("bad capacity or ttl")
        self.capacity, self.ttl, self.clock = capacity, ttl, clock
        self._d = OrderedDict()  # key -> (value, put_time)

    def _expired(self, put_time, now):
        return now - put_time >= self.ttl

    def _purge(self):
        now = self.clock()
        for k in [k for k, (_, t) in self._d.items() if self._expired(t, now)]:
            del self._d[k]

    def get(self, key, default=None):
        item = self._d.get(key)
        if item is None:
            return default
        if self._expired(item[1], self.clock()):
            del self._d[key]
            return default
        self._d.move_to_end(key)
        return item[0]

    def put(self, key, value):
        now = self.clock()
        if key in self._d:
            del self._d[key]
        if len(self._d) >= self.capacity:
            self._purge()
        while len(self._d) >= self.capacity:
            self._d.popitem(last=False)
        self._d[key] = (value, now)

    def __len__(self):
        self._purge()
        return len(self._d)
