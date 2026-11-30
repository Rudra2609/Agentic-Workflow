import inspect, itertools
import solution
from solution import merge_sorted

def test_basic():
    assert list(merge_sorted([1, 4, 7], [2, 5, 8], [3, 6, 9])) == list(range(1, 10))
    assert list(merge_sorted([], [1], [])) == [1]
    assert list(merge_sorted()) == []

def test_lazy_with_infinite():
    evens = itertools.count(0, 2)
    odds = itertools.count(1, 2)
    assert list(itertools.islice(merge_sorted(evens, odds), 7)) == [0, 1, 2, 3, 4, 5, 6]

def test_pulls_minimally():
    pulled = []
    def src(name, values):
        for v in values:
            pulled.append(name)
            yield v
    g = merge_sorted(src("a", [1, 2, 3]), src("b", [10, 20]))
    assert next(g) == 1
    assert pulled.count("a") <= 2 and pulled.count("b") <= 1

def test_stable_ties():
    a = [(1, "a"), (2, "a")]
    b = [(1, "b"), (2, "b")]
    out = list(merge_sorted([x[0] for x in a], [x[0] for x in b]))
    assert out == [1, 1, 2, 2]
    class K:
        def __init__(self, k, tag): self.k, self.tag = k, tag
        def __lt__(self, o): return self.k < o.k
        def __le__(self, o): return self.k <= o.k
        def __gt__(self, o): return self.k > o.k
        def __ge__(self, o): return self.k >= o.k
        def __eq__(self, o): return self.k == o.k
    res = list(merge_sorted([K(1, "first"), K(2, "first")], [K(1, "second")]))
    assert [r.tag for r in res] == ["first", "second", "first"]

def test_no_heapq_merge():
    assert "heapq.merge" not in inspect.getsource(solution) and "from heapq import merge" not in inspect.getsource(solution)
