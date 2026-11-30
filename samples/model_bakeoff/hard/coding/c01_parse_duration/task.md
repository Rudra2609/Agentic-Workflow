Write `parse_duration(text: str) -> int` that converts a duration such as `"1h30m15s"` to seconds.

- Units are `d` (86400 s), `h`, `m`, `s`. Each unit may appear at most once and units must appear in the order d, h, m, s.
- Each number is a non-negative integer without sign; spaces are not allowed anywhere.
- `"0s"` is valid (returns 0). The empty string, a number without a unit, an unknown unit, a repeated unit, or units
  out of order must raise `ValueError`.
