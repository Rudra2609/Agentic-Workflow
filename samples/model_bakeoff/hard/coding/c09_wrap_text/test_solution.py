import pytest
from solution import wrap

def test_greedy():
    assert wrap("the quick brown fox jumps", 10) == ["the quick", "brown fox", "jumps"]

def test_exact_fit():
    assert wrap("aaaa bbbb", 9) == ["aaaa bbbb"]
    assert wrap("aaaa bbbb", 8) == ["aaaa", "bbbb"]

def test_long_word():
    assert wrap("abcdefghij xy", 4) == ["abcd", "efgh", "ij", "xy"]
    assert wrap("abcdefghij x", 4) == ["abcd", "efgh", "ij x"]

def test_long_word_continuation():
    assert wrap("hi abcdefgh ok", 3) == ["hi", "abc", "def", "gh", "ok"]
    assert wrap("abcdefg z", 3) == ["abc", "def", "g z"]

def test_paragraphs():
    text = "one two\n\n\n   \nthree four five\nsix"
    assert wrap(text, 9) == ["one two", "", "three", "four five", "six"]

def test_whitespace_runs():
    assert wrap("  a\t\tb   c  ", 5) == ["a b c"]

def test_empty_and_invalid():
    assert wrap("", 5) == []
    assert wrap("   \n\n  ", 5) == []
    with pytest.raises(ValueError):
        wrap("x", 0)
