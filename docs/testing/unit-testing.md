# Unit testing (white box)

**Backend:** PyTest 8 with `pytest-asyncio`, `hypothesis` (property tests) and `pytest-cov` (coverage).
**Frontend:** Vitest 4 with Testing Library and `@vitest/coverage-v8`.
**Date of the run:** 2026-11-30 (re-run after the shared brief, the combined judge and the attack-test fixes).

| | Tests | Result | Statement coverage | Branch coverage |
|---|---|---|---|---|
| Backend (`make test` / `make coverage`) | **1,754** | 1,754 passed (+ 4 full-stack), 1 skipped, 2 expected failures | **91.1 %** (26,241 / 28,798) | **82.6 %** (6,858 / 8,298) |
| Frontend (`npm run test:coverage`) | **224** | 224 passed | 71.0 % | 60.9 % |
| Core decision modules (§4) | — | — | **100 %** | **100 %** |

The full per-package numbers are in [`results/coverage-backend.md`](results/coverage-backend.md).

## 1. How the unit tests were written

**White box.** Each module's tests are written with its code open: every `if`, loop and `except` gets an input that sends execution down that path. Branch coverage is switched on (`branch = true` in `pyproject.toml`), so a test must take both sides of every `if`, not just reach the line.

Techniques used throughout:

| Technique | Example |
|---|---|
| **Statement and branch coverage** | `tests/whitebox/test_manager_whitebox.py` gives the retry policy every outcome: retry, dead-letter, fail, block |
| **Boundary values** | Passwords of exactly 9, 10, 256 and 257 characters; a rate-limit hit exactly one window old (`test_mutation_killers.py`) |
| **Error paths** | A corrupt replay-cache file, a write interrupted by a full disk, a malformed password hash (`test_llm_whitebox.py`) |
| **Fakes instead of real services** | The model is `FakeLLM` (scripted answers), the bus is in memory, and storage is a temporary folder, so unit tests need no network, model or Docker |
| **Property-based tests** | `hypothesis` generates random task graphs and checks the planner's validator always ends in a valid graph (`tests/planning/`) |
| **Recorded answers (replay)** | Agent tests replay real model answers from `samples/llm_cache/`, so they are repeatable and use no API key |
| **Integration tests** (`@pytest.mark.integration`) | The same code against the real Postgres and RabbitMQ (`make infra-up`); skipped automatically when Docker is off |

## 2. Where the tests are

| Folder | Tests | Covers |
|---|---|---|
| `backend/tests/core/` | 260 | Message bus, LLM gateway, key pool, replay cache, contracts, runtime |
| `backend/tests/manager/` | 69 | Task states, retries, approvals, stop, replan |
| `backend/tests/refine/` | 62 | Self-reflection and refinement (Member 4) |
| `backend/tests/whitebox/` | 77 | **New:** white-box tests for the core decision modules (§4) |
| `backend/tests/coding/` | 61 | Coding agent (Member 7) |
| `backend/tests/docgen/` | 54 | Documentation agent (Member 9) |
| `backend/tests/testing/` | 51 | Testing agent and sandbox (Member 8) |
| `backend/tests/models/` | 49 | Model registry, router, benchmarks (Member 11) |
| `backend/tests/planning/` | 48 | Planning agent (Member 3) |
| `backend/tests/verify/` | 47 | Verification agent (Member 6) |
| `backend/tests/doc_intel/` | 46 | Document intelligence (Member 2) |
| `backend/tests/research/` | 43 | Research agent (Member 5) |
| `backend/tests/db/` · `services/` · `api/` | 38 · 37 · 34 | Database migrations, accounts and artifacts, the HTTP API |
| `backend/tests/review/` | 41 | Final review and recovery (Member 10) |
| `backend/tests/blackbox/` | 38 functions (31 cases + 50 attack cases) | **New:** black-box API tests ([system-testing.md](system-testing.md)) |
| `backend/tests/e2e/` | 24 | Whole-platform scenarios ([system-testing.md](system-testing.md)) |
| `frontend/tests/`, `frontend/src/features/**/*.test.ts(x)` | 224 | Dashboard logic and components; **new:** `plain.test.ts`, `config.test.ts`, `format.whitebox.test.ts` |

("Tests" here counts test functions. Parametrised tests run once per case, which is why pytest reports 1,754.)

Each member's own testing notes are in `docs/members/N/testing.md`.

## 3. How to run

```bash
make test                                   # all backend tests (integration tests skip when Docker is off)
make infra-up && make test                  # including the Postgres/RabbitMQ integration tests
make coverage                               # backend + frontend coverage; HTML in reports/coverage-backend/
cd backend && uv run pytest tests/whitebox  # only the new white-box tests (< 1 s)
cd frontend && npm test                     # frontend unit tests
```

## 4. 100 % coverage: what was reached, and why not everywhere

The instructions ask for 100 % code coverage. We reached it where it matters most and measured the rest honestly.

**These modules are at 100 % statement and 100 % branch coverage:**

| Module | Why it matters | Tests added |
|---|---|---|
| `core/contracts/*` (8 files) | The message formats every agent depends on | `test_contracts_whitebox.py` |
| `core/llm/cache.py`, `classify.py`, `fake.py` | Offline replay of model answers, typed decisions, the test model | `test_llm_whitebox.py` |
| `manager/retry.py`, `executor.py`, `watchdog.py`, `config.py` | What happens to a failed or abandoned task | `test_manager_whitebox.py` |
| `services/accounts/security.py`, `ratelimit.py` | Passwords, tokens, brute-force protection | `test_accounts_whitebox.py` |
| `services/registry/*`, `services/context/*` | Agent registry, shared context | (already complete) |
| `frontend/src/lib/format.ts`, `config.ts`, `featureRegistry.ts` | Formatting and backend address shown to users | `format.whitebox.test.ts`, `config.test.ts` |

In total **92 of 310 backend files** are at 100 %. The list is in [`results/coverage-backend.md`](results/coverage-backend.md).

**Where the remaining 9.2 % of backend statements are:**

| Code | Coverage | Why it is not unit-tested |
|---|---|---|
| `agents/models/bench/run.py`, `speed.py`, `warmup.py` | 0 % | They time real local models (tokens per second, memory) and need Ollama with downloaded models. Their results are in `docs/members/11/eval.md` |
| `agents/testing/sandbox/stages.py` | 0 % | It runs **inside** the Docker sandbox image, not in the test process. It is exercised by the sandbox integration tests, which coverage of the host process cannot see |
| `agents/models/finetune/*` | 45–48 % | LoRA training needs MLX and a GPU run of about 30 minutes; the data preparation part is tested |
| `core/bus/rabbitmq.py` reconnect paths | partly | Broker crashes in the middle of a publish are hard to stage reliably; the main restart cases are integration-tested |
| Frontend pages and panels (`*.tsx`) | 60–90 % | Rendering is covered by the GUI tests in a real browser ([gui-testing.md](gui-testing.md)), not by unit tests |

## 5. Quality of the tests, not just their number

Coverage only proves code *ran*. Mutation testing checks whether the tests would notice a bug: 470 deliberately broken versions of the core modules were created, and the tests caught **94.5 %** of them. See [mutation-testing.md](mutation-testing.md).
