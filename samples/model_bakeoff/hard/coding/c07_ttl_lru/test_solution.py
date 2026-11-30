import pytest
from solution import TTLCache

class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t

def test_expiry_boundary():
    c = Clock(); cache = TTLCache(2, 10, clock=c)
    cache.put("a", 1)
    c.t = 9.99; assert cache.get("a") == 1
    c.t = 10.0; assert cache.get("a") is None
    assert cache.get("a", "x") == "x"

def test_get_does_not_extend():
    c = Clock(); cache = TTLCache(2, 10, clock=c)
    cache.put("a", 1)
    c.t = 5; cache.get("a")
    c.t = 10; assert cache.get("a") is None

def test_put_refreshes():
    c = Clock(); cache = TTLCache(2, 10, clock=c)
    cache.put("a", 1); c.t = 8; cache.put("a", 2); c.t = 15
    assert cache.get("a") == 2

def test_lru_eviction():
    c = Clock(); cache = TTLCache(2, 100, clock=c)
    cache.put("a", 1); cache.put("b", 2)
    cache.get("a")
    cache.put("c", 3)
    assert cache.get("b") is None and cache.get("a") == 1 and cache.get("c") == 3

def test_expired_dropped_before_lru():
    c = Clock(); cache = TTLCache(2, 10, clock=c)
    cache.put("old", 1); c.t = 6; cache.put("fresh", 2)
    cache.get("old")
    c.t = 11
    cache.put("new", 3)
    assert cache.get("fresh") == 2 and cache.get("new") == 3

def test_len_counts_live():
    c = Clock(); cache = TTLCache(3, 10, clock=c)
    cache.put("a", 1); c.t = 5; cache.put("b", 2)
    assert len(cache) == 2
    c.t = 12
    assert len(cache) == 1

def test_invalid():
    with pytest.raises(ValueError):
        TTLCache(0, 1)
    with pytest.raises(ValueError):
        TTLCache(1, 0)
