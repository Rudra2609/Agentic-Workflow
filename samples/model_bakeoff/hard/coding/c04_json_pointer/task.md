Write `resolve(doc, pointer: str)` implementing JSON Pointer (RFC 6901) lookup on Python dicts/lists.

- `""` returns the whole document. Otherwise the pointer must start with `/`; it is split on `/` into reference
  tokens, and in each token `~1` means `/` and `~0` means `~` (decode `~1` before `~0`).
- For a dict, the token is a key. For a list, the token must be a non-negative decimal index without leading
  zeros (`"0"` is fine, `"01"` is not); `"-"` is not a valid index for lookup.
- Raise `KeyError` when a key or index does not exist or the token is invalid for a list, and when trying to step
  into a value that is neither a dict nor a list. Raise `ValueError` if a non-empty pointer does not start with `/`.
