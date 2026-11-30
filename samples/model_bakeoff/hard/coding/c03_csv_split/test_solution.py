import pytest
from solution import split_csv_line

def test_simple():
    assert split_csv_line("a,b,c") == ["a", "b", "c"]
    assert split_csv_line("a,,b") == ["a", "", "b"]
    assert split_csv_line("") == [""]
    assert split_csv_line(",") == ["", ""]
    assert split_csv_line(" a , b ") == [" a ", " b "]

def test_quoted():
    assert split_csv_line('"a,b",c') == ["a,b", "c"]
    assert split_csv_line('"say ""hi""",x') == ['say "hi"', "x"]
    assert split_csv_line('""') == [""]
    assert split_csv_line('a,""') == ["a", ""]
    assert split_csv_line('"x",""""') == ["x", '"']

@pytest.mark.parametrize("bad", ['a"b,c', '"abc', '"a"b,c', '"a",b"'])
def test_invalid(bad):
    with pytest.raises(ValueError):
        split_csv_line(bad)
