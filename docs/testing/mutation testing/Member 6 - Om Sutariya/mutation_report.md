# Mutation Testing Report — Member 6 (Om Sutariya)

**Project:** HMAP (Hierarchical Multi-Agent Verification & Research Platform)  
**Module Ownership:** Member 6 (`backend/src/hmap/agents/verify/*`) — 13 logic modules (`__init__.py` and 5-line `plugin.py` excluded)  
**Author:** Om Sutariya  
**Engine:** Single-site Python AST Mutator + Isolated Subprocess `MetaPathFinder` (`mutmut 3.8.1` uses POSIX `os.fork()`, unavailable on Windows; equivalent mutation operators applied)  
**Machine-Readable Results:** [`mutation_results.json`](mutation_results.json) (all `908` mutants across all 13 modules)  
**Complete 97-Mutant Triage:** [`survivor_triage.md`](survivor_triage.md)

---

## 1. Summary & Wave Progression

| Wave | White-Box / Killer Suite State | Total Mutants | Killed | Timeout | Survived | Score | Δ vs Baseline |
|---|---|---:|---:|---:|---:|---:|---:|
| **Run 1 (Baseline)** | `test_layers.py` (32) + `test_verify_whitebox.py` (12) — 100% Stmt & Branch coverage | 908 | 414 | 6 | 488 | **46.3%** | — |
| **Run 2 (Wave 1)** | Added initial [`test_verify_mutation_killers.py`](../../../../backend/tests/verify/test_verify_mutation_killers.py) | 908 | 566 | 6 | 336 | **63.0%** | +16.7 pp |
| **Run 3 (Wave 2)** | Added stopword matrix, exact error details, `router` & `agent` contracts | 908 | 766 | 6 | 136 | **85.0%** | +38.7 pp |
| **Run 4 (Final)** | Added default-deps `VerifyAgent`, `R3..R8`, `follow_ups`, audit, `pipeline` | **908** | **805** | **6** | **97** | **89.3%** | **+43.0 pp** |

---

## 2. Per-Module Score Table (Run 1 vs Run 4)

| Module | Total | Run 1 Score | Run 4 Killed | Run 4 Timeout | Run 4 Survived | Run 4 Score | Key Observations |
|---|---:|---:|---:|---:|---:|---:|---|
| `claims.py` | 36 | 83.3% | 36 | 0 | **0** | **100.0%** | Boundaries (`MIN_WORDS=3`), `.rstrip(".")`, frozen `Atom` all verified |
| `mechanical.py` | 33 | 72.7% | 33 | 0 | **0** | **100.0%** | All 5 failure reasons, URL trailing-`/` normalization (`X` edge) killed |
| `entail.py` | 61 | 57.4% | 61 | 0 | **0** | **100.0%** | `SYSTEM` prompt, `swapped=False` default & ordering, overlap boundary, tokens |
| `independent.py` | 37 | 35.1% | 37 | 0 | **0** | **100.0%** | Exact 29/30 char boundary, `round(ov, 3)`, `k=4`, `MAX_PASSAGES=4`, URL dedup |
| `model.py` | 37 | 54.1% | 37 | 0 | **0** | **100.0%** | Contract type IDs, layer tuple, field defaults (`round=0`, `status="running"`) |
| `compare.py` | 38 | 63.2% | 37 | 0 | 1 | **97.4%** | `MAX_JUDGED=3`, counter priority tie-break, multi-year formatting (`"; "` equiv substr) |
| `aggregate.py` | 133 | 54.1% | 126 | 0 | 7 | **94.7%** | All `TABLE` `.why`, `SEVERITY`, `_lower_first`, roll-up; 5 equiv/redundant survivors |
| `pipeline.py` | 33 | 63.6% | 31 | 0 | 2 | **93.9%** | `l2`/`l3`/`l4` skip logic, `unsure` & `lookup` gates, elapsed bounds |
| `benchmark.py` | 27 | 55.6% | 25 | 0 | 2 | **92.6%** | `difficulty`, `load_page`, `counter_passages` verified |
| `hooks.py` | 54 | 44.4% | 49 | 0 | 5 | **90.7%** | Round cap `>=` boundary, task inputs, `verification.completed` event payload |
| `router.py` | 170 | 35.9% | 145 | 0 | 25 | **85.3%** | Security `/security` audit, `/runs/{pid}` summary, `/follow-up` 409 & claim filter |
| `textual.py` | 144 | 27.1% | 117 | 0 | 27 | **81.2%** | **100% non-equivalent**; all 27 survivors provably redundant/equivalent (`<3`-char `_STOP`, `"n't"` in `NEGATIONS`) |
| `agent.py` | 105 | 40.0% | 71 | 6 | 28 | **73.3%** | Default-deps `VerifyAgent().handle`, `verify_independent`, `_existing` checks, progress |
| **TOTAL** | **908** | **46.3%** | **805** | **6** | **97** | **89.3%** | **391 additional mutants killed over 100%-coverage baseline** |

---

## 3. Mutation Operators Applied

1. Relational/Comparison swaps: `<` ↔ `<=`, `>` ↔ `>=`, `==` ↔ `!=`, `in` ↔ `not in`, `is` ↔ `is not`
2. Boolean operators & unary negation: `and` ↔ `or`, `not x` → `x`
3. Boolean literals: `True` ↔ `False`
4. Arithmetic & augmented assignment: `+` ↔ `-`, `*` ↔ `/`, `+=` ↔ `-=`
5. Integer boundary shifts: `0` → `1`, `n` → `n + 1`
6. Functional string literals: `"s"` → `"XXsXX"` (automatically skipping docstrings, `__future__`, type subscripts, Pydantic `Field(description=...)`, and logger event names)

---

## 4. Real Code Insights Revealed by Mutation Testing

1. **Redundant Contractions in `textual.NEGATIONS`:** All 7 contractions containing `n't` (`"can't"`, `"doesn't"`, `"don't"`, `"isn't"`, `"aren't"`, `"wasn't"`, `"won't"`) survived because `textual.negated()` (`textual.py:58`) already evaluates `or "n't" in normalise(text)`.
2. **Redundant Short Stopwords in `textual._STOP`:** All 16 one- and two-letter words (`a, an, or, of, to, in, on, is, be, by, as, at, it, do, so, if`) in `_STOP` survived because `textual.content_words()` (`textual.py:30`) already short-circuits `if w in _STOP or len(w) < 3: continue`.
3. **Unreachable `"R3"` Check in `aggregate.roll_up`:** `aggregate.py:110` checks `if worst.verdict == "UNSUPPORTED" and worst.row in ("R1", "R3"):` before collecting `[r.evidence_id for r in worst.l1 if not r.ok]`. Because `R3` only matches when L1 passed (`all r.ok is True`), `worst.l1 if not r.ok` is always empty on valid `R3` rows.
4. **Why 100% Coverage ≠ Adequate Assertions:** achieving **100% statement and branch coverage** (`892/892`, `200/200`) initially yielded only a **46.3%** mutation score because coverage merely executes branches without asserting exact error messages, boundary operators (`>= 30` vs `>= 31`, `< 3` vs `<= 3`), prompt word ordering (`swapped`), or API payload schemas. Adding assertion-dense killer tests lifted the score by **+43.0 percentage points to 89.3%**.
