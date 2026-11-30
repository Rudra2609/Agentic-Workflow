Write a class `SlidingWindowLimiter(limit: int, window: float, clock=time.monotonic)` that limits calls per client.

- `allow(client: str) -> bool` returns True and records the call if that client made fewer than `limit` allowed
  calls in the last `window` seconds (a call made exactly `window` seconds ago no longer counts); otherwise returns
  False and does **not** record the call.
- Clients are independent. `remaining(client) -> int` returns how many more calls the client could make right now.
- Memory must not grow without bound for a client: drop timestamps older than the window.
- Raise `ValueError` if limit < 1 or window <= 0. `clock` returns seconds and is injected by the tests.
