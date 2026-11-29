Write `split_csv_line(line: str) -> list[str]` that splits one CSV line (RFC 4180 style, comma separator).

- Fields may be quoted with double quotes. Inside a quoted field, commas are literal and `""` stands for one `"`.
- Unquoted fields are returned as-is (no trimming). Empty fields are empty strings: `"a,,b"` -> `["a", "", "b"]`,
  and `""` (the empty line) -> `[""]`.
- A quote character inside an unquoted field, text after a closing quote other than a comma, or an unterminated
  quoted field must raise `ValueError`.
