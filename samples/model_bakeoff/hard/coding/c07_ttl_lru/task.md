Write a class `TTLCache(capacity: int, ttl: float, clock=time.monotonic)`.

- `put(key, value)` stores a value; `get(key, default=None)` returns it, or `default` if missing or expired.
- An entry expires `ttl` seconds after it was last **put** (reading does not extend its life). An entry whose age is
  exactly `ttl` is already expired.
- At most `capacity` live entries are kept. When a put would exceed capacity, first drop all expired entries; if it
  is still full, evict the least recently used entry (both `get` hits and `put` count as use).
- `len(cache)` returns the number of live (non-expired) entries.
- Raise `ValueError` if capacity < 1 or ttl <= 0. `clock` returns seconds and is injected by the tests.
