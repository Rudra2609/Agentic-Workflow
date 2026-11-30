Write `wrap(text: str, width: int) -> list[str]` (greedy word wrap).

- Words are separated by any run of whitespace; paragraphs are separated by one or more blank lines (a line with
  only whitespace counts as blank). Between paragraphs, output exactly one empty string `""`.
- Fill each line greedily with words separated by single spaces, never exceeding `width` characters.
- A word longer than `width` is split into pieces of exactly `width` characters (the last piece may be shorter); a
  piece starts a new line, and the following words may continue on the line of the last piece if they fit.
- No line has leading or trailing spaces. `wrap("", w)` returns `[]`. Raise `ValueError` if width < 1.
