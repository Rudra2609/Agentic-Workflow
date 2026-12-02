"""``/api/health`` under a slow or failing broker (issue #29).

Over the Tailscale tunnel one slow RabbitMQ inspection made the whole dashboard show "Server: unreachable". The health
answer is now cached for 5 s, one refresh runs at a time, a caller waits at most ``HEALTH_DEPTHS_TIMEOUT_S`` for it,
and a slow or failing broker returns the last known depths marked ``queues_stale`` instead of an error.
"""

import asyncio
import time
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from hmap.api.routers import system


class Bus:
    def __init__(self, *, delay: float = 0.0, fail: bool = False) -> None:
        self.delay, self.fail, self.calls = delay, fail, 0
        self.depths = {"hmap.manager": 0}

    async def queue_depths(self) -> dict[str, int]:
        self.calls += 1
        await asyncio.sleep(self.delay)
        if self.fail:
            raise ConnectionError("broker went away")
        return dict(self.depths)


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    system._health_cache.clear()
    system._health_refresh.clear()
    monkeypatch.setattr(system, "HEALTH_DEPTHS_TIMEOUT_S", 0.05)
    yield
    system._health_cache.clear()
    system._health_refresh.clear()


async def health(bus: Bus) -> dict[str, Any]:
    return await system.health(SimpleNamespace(bus=bus))  # type: ignore[arg-type]


async def test_answer_is_cached_so_the_broker_is_asked_once() -> None:
    bus = Bus()
    first, second = await health(bus), await health(bus)
    assert first == second == {"status": "ok", "bus": "Bus", "queues": {"hmap.manager": 0}}
    assert bus.calls == 1 and system.HEALTH_CACHE_S == 5.0


async def test_a_slow_broker_does_not_make_health_slow_or_fail() -> None:
    bus = Bus(delay=0.3)
    started = time.perf_counter()
    body = await health(bus)
    assert time.perf_counter() - started < 0.25                       # waited only the short timeout
    assert body["status"] == "ok" and body["queues"] == {} and body["queues_stale"] is True
    await health(bus)
    assert bus.calls == 1                                             # no second refresh piled on
    await asyncio.sleep(0.35)                                         # the slow refresh finishes in the background
    body = await health(bus)
    assert body == {"status": "ok", "bus": "Bus", "queues": {"hmap.manager": 0}}


async def test_a_failing_broker_keeps_the_last_known_depths() -> None:
    bus = Bus()
    await health(bus)
    bus.fail, bus.depths = True, {"hmap.manager": 99}
    system._health_cache[id(bus)] = (0.0, {"hmap.manager": 0}, False)  # make the cached answer old
    body = await health(bus)
    assert body["status"] == "ok" and body["queues"] == {"hmap.manager": 0} and body["queues_stale"] is True
