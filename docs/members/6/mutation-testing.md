# Member 6 — Mutation Testing Report (`hmap.agents.verify.*`)

**Owner:** Om Sutariya (Member 6 — Research verification & security)  
**Scope:** All 13 logic modules in `backend/src/hmap/agents/verify/` (`__init__.py` and the 5-line `plugin.py` wiring excluded)  
**Latest Verified Run:** Run 4 (post Wave 3 mutation-killer suite, 65 tests passing)

---

## 1. Engine & Environment Note

- **Linux / CI (`pyproject.toml` `[tool.mutmut]`):** `mutmut 3.8.1` is configured in `backend/pyproject.toml` (covering Member 1 decision modules with 471 mutants at 94.5%; see [`../../testing/mutation-testing.md`](../../testing/mutation-testing.md)).
- **Windows Execution Constraint:** `mutmut` relies on POSIX `os.fork()`, which is unavailable on Windows (`win32`, Python 3.11.18). To execute live mutation testing against Member 6's modules locally on Windows, each single-site AST mutant (`<` ↔ `<=`, `>` ↔ `>=`, `==` ↔ `!=`, `in` ↔ `not in`, `is` ↔ `is not`, `and` ↔ `or`, `not x` ↔ `x`, `True` ↔ `False`, `+` ↔ `-`, `*` ↔ `/`, `0` → `1`, `n` → `n + 1`, and functional string literals wrapped as `XX...XX`, skipping docstrings, annotations, Pydantic `Field` descriptions, and logger strings) was injected in-memory via a `MetaPathFinder` import hook inside isolated child `pytest` subprocesses (`18s` timeout; timeouts counted as killed).
- **Control Check:** Clean unmutated control suite (`test_layers.py`, `test_verify_whitebox.py`, `test_verify_mutation_killers.py` — **65 tests**) passed cleanly before every wave (`0` failures, `6.52s` in Run 4 control check).

---

## 2. Iterative Mutation Score Progression

| Pass | Test Suite Applied | Total Mutants | Killed | Timeout | Survived | Mutation Score |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Run 1 (Baseline)** | `test_layers.py` (32) + `test_verify_whitebox.py` (12) | 908 | 414 | 6 | 488 | **46.3%** |
| **Run 2 (Wave 1)** | + Initial `test_verify_mutation_killers.py` | 908 | 566 | 6 | 336 | **63.0%** |
| **Run 3 (Wave 2)** | + Stopwords, exact error messages, `router` & `agent` assertions | 908 | 766 | 6 | 136 | **85.0%** |
| **Run 4 (Final)** | + Default-deps `VerifyAgent`, `R3..R8`, `follow_ups`, audit, `pipeline` | **908** | **805** | **6** | **97** | **89.3%** |

Net improvement from baseline white-box coverage alone (`100%` statement & branch coverage in Run 1 = `46.3%` mutation score) to Run 4 (`89.3%`) eliminated **391 surviving mutants (+43.0 percentage points)** — demonstrating the classic gap between 100% line/branch coverage and assertion completeness.

---

## 3. Per-Module Mutation Breakdown (Run 1 → Run 4)

| Module | LOC Logic File | Mutants | Run 1 Score | Run 4 Killed | Run 4 Timeout | Run 4 Survived | Run 4 Score | Non-Equivalent Note |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `claims` | `src/hmap/agents/verify/claims.py` | 36 | 83.3% | 36 | 0 | **0** | **100.0%** | All mutants killed |
| `mechanical` | `src/hmap/agents/verify/mechanical.py` | 33 | 72.7% | 33 | 0 | **0** | **100.0%** | All mutants killed |
| `entail` | `src/hmap/agents/verify/entail.py` | 61 | 57.4% | 61 | 0 | **0** | **100.0%** | All mutants killed |
| `independent` | `src/hmap/agents/verify/independent.py` | 37 | 35.1% | 37 | 0 | **0** | **100.0%** | All mutants killed |
| `model` | `src/hmap/agents/verify/model.py` | 37 | 54.1% | 37 | 0 | **0** | **100.0%** | All mutants killed |
| `compare` | `src/hmap/agents/verify/compare.py` | 38 | 63.2% | 37 | 0 | 1 | **97.4%** | `"; "` join substring check |
| `aggregate` | `src/hmap/agents/verify/aggregate.py` | 133 | 54.1% | 126 | 0 | 7 | **94.7%** | 5 redundant/equivalent, 2 substring/tie |
| `pipeline` | `src/hmap/agents/verify/pipeline.py` | 33 | 63.6% | 31 | 0 | 2 | **93.9%** | Semaphore `max(1, 1)` & `round(..., 3)` |
| `benchmark` | `src/hmap/agents/verify/benchmark.py` | 27 | 55.6% | 25 | 0 | 2 | **92.6%** | `[:3]` counter slice & default kwarg |
| `hooks` | `src/hmap/agents/verify/hooks.py` | 54 | 44.4% | 49 | 0 | 5 | **90.7%** | 2 `log.info` args + 3 `mode="json"` on `ArtifactRef` |
| `router` | `src/hmap/agents/verify/router.py` | 170 | 35.9% | 145 | 0 | 25 | **85.3%** | `getattr` fallbacks, detail strings, child dict `.get` values |
| `textual` | `src/hmap/agents/verify/textual.py` | 144 | 27.1% | 117 | 0 | 27 | **81.2%** | **100% non-equiv killed** (27/27 redundant/equiv) |
| `agent` | `src/hmap/agents/verify/agent.py` | 105 | 40.0% | 71 | 6 | 28 | **73.3%** | Delay loop, live `http_client`/disk `PageStore` defaults, `_existing` |
| **TOTAL** | **`hmap.agents.verify.*`** | **908** | **46.3%** | **805** | **6** | **97** | **89.3%** | **+43.0 pp over Run 1** |

---

## 4. Surviving Mutant Triage (`97` Remaining in Run 4)

Full machine-readable mutant logs (`908` records) and exact per-line triage are archived in [`docs/testing/mutation testing/Member 6 - Om Sutariya/survivor_triage.md`](../../testing/mutation%20testing/Member%206%20-%20Om%20Sutariya/survivor_triage.md).

1. **Mathematically Equivalent / Redundant Code (`36` mutants — 37.1% of survivors):**
   - `textual` (all `27` remaining):
     - `7` contractions (`"can't"`, `"doesn't"`, `"don't"`, `"isn't"`, `"aren't"`, `"wasn't"`, `"won't"`) in `NEGATIONS` are shadowed by `or "n't" in normalise(text)` (`textual.py:58`).
     - `16` one- and two-letter words (`a, an, or, of, to, in, on, is, be, by, as, at, it, do, so, if`) in `_STOP` are shadowed by `or len(w) < 3` (`textual.py:30`).
     - `2` numeric character-set strips (`.rstrip("0").rstrip(".")` at `textual.py:49` cannot differ under `XX0XX` / `XX.XX` since digit sequences cannot contain `'X'`).
     - `2` domain-label boundary checks (`len(parts) >= 2` → `> 2` / `>= 3` at `textual.py:74` produces identical `".".join(parts[-2:]) == host(url)` for 2-label domains).
   - `aggregate` (`5`): `R1` rule-note guard when `l2` is absent on `R1`; `atom.l2 is not None and row.id in ("R3".."R8")` (`l2=None` never enters `R3..R8`); `R3` in `("R1", "R3")` (`l1` always passed on `R3`); `CONFLICTING: 2 -> 3` preserves `SEVERITY` ordering.
   - `hooks` (`3`): `model_dump(mode="json")` on `ArtifactRef` (all fields are JSON-native primitives).
   - `benchmark` (`1`): `[:3]` counter passage slice (`item.counter` has ≤ 3 entries).
2. **Logging / Observability-Only Arguments (`2` mutants):**
   - `hooks#32`, `hooks#33` (`round=round_ + 1` inside `log.info(...)`).
3. **Timing / Concurrency / Floating-Point Precision (`4` mutants):**
   - `pipeline#23` (`Semaphore(max(1, 1))`), `pipeline#31` (`round(trace.seconds, 3)`), `agent#3, #5` (`stub_delay_s` loop bounds).
4. **Defensive Fallbacks, Loose Substring Checks & Live I/O Configuration (`55` mutants):**
   - `compare#26` (`'; '` checked with substring `in`), `aggregate#87, #90` (`' — '` substring & tied `min` confidence), `benchmark#27` (`verify_item(..., use_counter=True)` default kwarg), `agent` (`26` mutants in `VerifyAgent` mode fallback, `"pages"` cache dir subpaths, `research_max_fetch_mb * 1024 * 1024`, `_existing` equality combinations, progress ratio), `router` (`25` mutants in `getattr(pol, ...)`, `recent(50)`, `_summary` defaults, `_children` dict `.get(...)` values, `/follow-up` HTTP 409 literal checks).

---

## 5. Verification Tests Added for Member 6

- **White-box branch & edge suite:** [`backend/tests/verify/test_verify_whitebox.py`](../../../backend/tests/verify/test_verify_whitebox.py) (**12 tests**, bringing all 14 `hmap.agents.verify` modules to **100% statement (`892/892`) and 100% branch (`200/200`) coverage**).
- **Mutation-killer suite (Waves 1–3):** [`backend/tests/verify/test_verify_mutation_killers.py`](../../../backend/tests/verify/test_verify_mutation_killers.py) (**21 collected test items**, exercising boundaries, exact rationales, API schemas/shapes, hook payloads, default-deps `VerifyAgent`, and audit counters).
