# Hard model bake-off set (2026-11-22)

A harder companion to `../` (the Sprint 11 §0 bake-off data), made because several cloud models scored 1.0 on the
easy set, so it could no longer tell them apart. Same file formats and the same scoring code
(`scripts/model_bakeoff.py`): only the data is harder. All scoring is done by code — no LLM judges.

| Folder | Items | What makes it harder |
|---|---|---|
| `extraction/` | 6 documents + `gold.json` | requirements written as prose, corrections at the end that override earlier text (replication factor, marks), cancelled / optional / last-year items that must **not** be extracted, bonus marks outside the rubric |
| `planning/` | 5 projects | 8–12 requirements, long `must_precede` chains with fan-in, one project that mentions code but must deliver none |
| `critique/` | 12 outputs: 8 with one subtle planted mistake, 4 clean look-alikes | race condition behind a "thread-safe" docstring, SQL injection, slice off-by-one, flipped negation, bytes vs bits, missing test task, fast hash against a slow-hash policy, false O(log n) claim; clean items bait false alarms |
| `verify/` | 16 claim + quote pairs (5 / 6 / 5 SUPPORTED / NOT_SUPPORTED / CONTRADICTED) | quantifiers, 40 % vs 4 %, hedges, partial support, unit equivalence, version and time scope, entity swap, heavy paraphrase, double negation, correlation vs cause, dropped conditions |
| `coding/` | 10 tasks (`c*/task.md`) with hidden pytest suites | edge-case-heavy specs: duration parsing, SemVer pre-release precedence, RFC 4180 CSV, RFC 6901 JSON Pointer, right-associative power with unary minus, lazy k-way merge, TTL+LRU cache, deterministic topo sort with cycle path, greedy wrap with long words, sliding-window limiter |

Checks done when the set was made:
- `coding/_reference/` solutions pass all 10 hidden suites (proves the tests are correct); never shown to a model.
- every extraction answer key appears in its document; every rubric sums to 100.
- a hand-built correct plan scores 1.0 on all 5 planning projects.
- the clean critique snippets run correctly; the planted pagination and SQL bugs reproduce. The racy counter's bug
  (lock created but not used in `increment()`) is real but rarely shows under CPython's GIL in a quick run.

Run: `scripts/hard_bench.py` (see its docstring). Results: `results/`.

## Limits
- Still small (6/5/12/16/10 items): differences under ~8 points are noise.
- Keyword answer keys can miss a correct paraphrase, and a model that lists a cancelled item with "(cancelled)"
  instead of "no longer required" is penalised; read the raw outputs before concluding.
- The verify labels judge only the quote (e.g. h07: Python 3.12 really did remove distutils, but the quote only says
  removal was *planned*, so the label is NOT_SUPPORTED).
