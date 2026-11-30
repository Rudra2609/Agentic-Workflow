import pytest
from solution import parse_duration

def test_basic():
    assert parse_duration("1h30m15s") == 5415
    assert parse_duration("2d") == 172800
    assert parse_duration("45m") == 2700
    assert parse_duration("0s") == 0
    assert parse_duration("1d1s") == 86401

def test_large_numbers():
    assert parse_duration("100h") == 360000

@pytest.mark.parametrize("bad", ["", "10", "5x", "1m1m", "30s1m", "1h 30m", "-5s", "1.5h", "h", "m10"])
def test_invalid(bad):
    with pytest.raises(ValueError):
        parse_duration(bad)
