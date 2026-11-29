import pytest
from solution import resolve

DOC = {"foo": ["bar", "baz"], "": 0, "a/b": 1, "c%d": 2, "e^f": 3, "g|h": 4, "i\\j": 5, "k\"l": 6, " ": 7,
       "m~n": 8, "nested": {"list": [{"x": 10}, {"x": 11}]}}

def test_rfc_examples():
    assert resolve(DOC, "") == DOC
    assert resolve(DOC, "/foo") == ["bar", "baz"]
    assert resolve(DOC, "/foo/0") == "bar"
    assert resolve(DOC, "/") == 0
    assert resolve(DOC, "/a~1b") == 1
    assert resolve(DOC, "/m~0n") == 8
    assert resolve(DOC, "/ ") == 7

def test_nested():
    assert resolve(DOC, "/nested/list/1/x") == 11

def test_tilde_order():
    assert resolve({"~1": "literal"}, "/~01") == "literal"

@pytest.mark.parametrize("ptr", ["/foo/2", "/foo/-", "/foo/01", "/missing", "/foo/0/x", "/nested/list/a"])
def test_key_errors(ptr):
    with pytest.raises(KeyError):
        resolve(DOC, ptr)

def test_value_error():
    with pytest.raises(ValueError):
        resolve(DOC, "foo")
