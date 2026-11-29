import pytest
from solution import SlidingWindowLimiter

class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t

def test_limit_and_window_boundary():
    c = Clock(); lim = SlidingWindowLimiter(2, 10, clock=c)
    assert lim.allow("u") and lim.allow("u")
    assert not lim.allow("u")
    c.t = 9.999; assert not lim.allow("u")
    c.t = 10.0; assert lim.allow("u")

def test_rejected_not_recorded():
    c = Clock(); lim = SlidingWindowLimiter(1, 10, clock=c)
    assert lim.allow("u")
    c.t = 5; assert not lim.allow("u")
    c.t = 10; assert lim.allow("u")

def test_clients_independent_and_remaining():
    c = Clock(); lim = SlidingWindowLimiter(3, 5, clock=c)
    lim.allow("a"); lim.allow("a")
    assert lim.remaining("a") == 1 and lim.remaining("b") == 3
    c.t = 5; assert lim.remaining("a") == 3

def test_memory_bounded():
    c = Clock(); lim = SlidingWindowLimiter(5, 1, clock=c)
    for i in range(10000):
        c.t = i * 0.5
        lim.allow("u")
    stored = [v for v in vars(lim).values() if isinstance(v, dict)]
    assert stored and all(len(x) <= 1 for x in stored)
    sizes = [len(v) for d in stored for v in d.values() if hasattr(v, "__len__")]
    assert max(sizes) <= 5

def test_invalid():
    with pytest.raises(ValueError):
        SlidingWindowLimiter(0, 1)
    with pytest.raises(ValueError):
        SlidingWindowLimiter(1, 0)
