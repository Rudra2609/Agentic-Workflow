Write `evaluate(expr: str) -> float` for arithmetic expressions with `+ - * / ^`, unary minus and parentheses.

- Precedence from high to low: parentheses, `^` (power, **right-associative**), unary minus, `* /`, `+ -`
  (left-associative). Unary minus binds weaker than `^`, so `-2^2 == -4` and `2^-1 == 0.5` (unary minus is allowed
  as the start of a power's exponent).
- Numbers are non-negative integers or decimals like `3.25`. Spaces may appear between tokens.
- Do not use `eval`, `exec` or `ast` parsing. Raise `ValueError` for invalid input, and `ZeroDivisionError` for
  division by zero.
