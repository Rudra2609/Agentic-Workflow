import pytest
from solution import compare

ORDER = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11",
         "1.0.0-rc.1", "1.0.0", "1.0.1", "1.1.0", "2.0.0", "10.0.0"]

def test_spec_order():
    for i in range(len(ORDER)):
        for j in range(len(ORDER)):
            expected = (i > j) - (i < j)
            assert compare(ORDER[i], ORDER[j]) == expected, (ORDER[i], ORDER[j])

def test_build_metadata_ignored():
    assert compare("1.0.0+build.5", "1.0.0+other") == 0
    assert compare("1.0.0-rc.1+b", "1.0.0-rc.1") == 0

def test_numeric_not_lexical():
    assert compare("1.10.0", "1.9.0") == 1
    assert compare("1.0.0-2", "1.0.0-10") == -1

@pytest.mark.parametrize("bad", ["1.0", "1.0.0.0", "01.0.0", "1.0.0-", "a.b.c", "1.0.0-01", ""])
def test_invalid(bad):
    with pytest.raises(ValueError):
        compare(bad, "1.0.0")
