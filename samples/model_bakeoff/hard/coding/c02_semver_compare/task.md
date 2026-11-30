Write `compare(a: str, b: str) -> int` for Semantic Versioning 2.0.0 versions: return -1 if a < b, 0 if equal, 1 if a > b.

- A version is `MAJOR.MINOR.PATCH`, optionally followed by `-PRERELEASE` and/or `+BUILD`.
- Compare MAJOR, MINOR, PATCH numerically.
- A version with a pre-release has lower precedence than the same version without one (`1.0.0-alpha < 1.0.0`).
- Pre-release identifiers (split on `.`) are compared left to right: numeric identifiers compare numerically,
  alphanumeric ones compare in ASCII order, a numeric identifier is lower than an alphanumeric one, and if all
  shared identifiers are equal the version with more identifiers is higher.
- Build metadata (`+...`) is ignored for precedence.
- Raise `ValueError` for anything that is not a valid version (e.g. `"1.0"`, `"01.0.0"`, `"1.0.0-"`).
