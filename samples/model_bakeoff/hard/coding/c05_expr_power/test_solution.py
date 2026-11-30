import inspect, math, pytest
import solution
from solution import evaluate

@pytest.mark.parametrize("expr,val", [
    ("1 + 2 * 3", 7), ("(1 + 2) * 3", 9), ("2 ^ 3 ^ 2", 512), ("(2 ^ 3) ^ 2", 64), ("-2 ^ 2", -4),
    ("(-2) ^ 2", 4), ("2 ^ -1", 0.5), ("10 / 4", 2.5), ("8 - 3 - 2", 3), ("--3", 3), ("3.5 * 2", 7),
    ("2 * -3", -6), ("100 / 10 / 5", 2), ("1 - -1", 2)])
def test_values(expr, val):
    assert math.isclose(evaluate(expr), val)

@pytest.mark.parametrize("bad", ["", "1 +", "(1 + 2", "1 + 2)", "2 ** 3", "abc", "1 2", "()"])
def test_invalid(bad):
    with pytest.raises(ValueError):
        evaluate(bad)

def test_div_zero():
    with pytest.raises(ZeroDivisionError):
        evaluate("1 / (2 - 2)")

def test_no_eval():
    src = inspect.getsource(solution)
    assert "eval(" not in src.replace("evaluate(", "") and "exec(" not in src and "import ast" not in src
