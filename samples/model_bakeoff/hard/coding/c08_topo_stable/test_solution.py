import re, pytest
from solution import topo_order

def test_basic_unique():
    assert topo_order({"b": ["a"], "c": ["a"], "d": ["b", "c"]}) == ["a", "b", "c", "d"]

def test_alphabetical_tie_break():
    assert topo_order({"z": [], "y": [], "x": ["z"]}) == ["y", "z", "x"]

def test_implicit_nodes():
    assert topo_order({"app": ["lib", "utils"]}) == ["lib", "utils", "app"]

def test_empty():
    assert topo_order({}) == []

def _check_cycle(msg, deps):
    nodes = [n.strip() for n in msg.split(":")[-1].split("->")]
    m = re.search(r"([\w]+(?: -> [\w]+)+)", msg)
    assert m, msg
    nodes = m.group(1).split(" -> ")
    assert nodes[0] == nodes[-1] and len(nodes) >= 2
    for before, after in zip(nodes, nodes[1:]):
        assert before in deps.get(after, []) or after in deps.get(before, [])

def test_cycle_reported():
    deps = {"a": [], "b": ["a", "c"], "c": ["b"], "d": ["c"]}
    with pytest.raises(ValueError) as e:
        topo_order(deps)
    _check_cycle(str(e.value), deps)

def test_self_loop():
    with pytest.raises(ValueError) as e:
        topo_order({"x": ["x"]})
    assert "x -> x" in str(e.value)
