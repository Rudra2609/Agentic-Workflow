# Non-functional testing

Non-functional tests measure **how well** the platform works rather than what it does: speed under load, memory, reliability, security, usability and portability.

**Date:** 2026-11-27, unless a row says otherwise. On 2026-11-30 `make security` (secret and leak scans, `pip-audit`, `npm audit`, security tests, loopback check) and the full backend suite were run again: all pass (§7).
**Machine:** the presenter's MacBook (Apple silicon, 16 GB RAM). The whole platform ran locally (`make demo-replay`): API + Manager, 10 agents, Postgres, RabbitMQ and the Next.js production build.

## 1. Performance and load (`scripts/load_test.py`)

**Method:**
1. One local test account signs in.
2. *N* virtual users run at the same time for 30 seconds. Each repeats the requests the dashboard makes while someone watches a project: health, project list, project detail, tasks, files and agents.
3. Then all *N* users create a project at the same moment (the heaviest write).

**Run:** `make load-test`, or `uv --project backend run python scripts/load_test.py --users 20 --seconds 30`. The raw results are the JSON files in [`results/`](results/).

| Run | Users | Requests | Errors | Throughput | p50 | p95 | p99 | Create project (p50 / p95) |
|---|---|---|---|---|---|---|---|---|
| Before the fix | 20 | 19,608 | **0** | 649 req/s | 4.0 ms | 171 ms | 200 ms | 41 / 57 ms |
| After the fix (§1.1) | 20 | 17,892 | **0** | 594 req/s | 14.6 ms | **116 ms** | **166 ms** | 36 / 53 ms |
| Stress | 50 | 6,990 | **0** | 226 req/s | 149 ms | 652 ms | 1,046 ms | 168 / 267 ms |

**Target from the requirements:** the dashboard stays responsive (p95 < 500 ms) for a class demo (≈ 20 people at once), with no failed requests.
- **Met** at 20 users: p95 116 ms, 0 errors.
- At 50 users nothing fails, but p95 rises to 652 ms. The API runs as **one worker process**, so all requests share one CPU core. The fix for more users is to run more workers (`uvicorn --workers 4`) behind the same database. That is a configuration change, not a code change.

### 1.1 Defect found by the load test (D-03) and fixed

At 20 users, `GET /api/health` had a p50 of **158 ms**, while every other endpoint answered in 3–4 ms.

- **Cause:** every health call asks RabbitMQ for the depth of each queue, one after another, behind a single lock. Twenty dashboards polling health at the same time wait in line for each other.
- **Fix:** `backend/src/hmap/api/routers/system.py` reuses the answer for 1 second (`HEALTH_CACHE_S`). Queue depths that are one second old are fine for a status light.
- **Result:** health p50 **158 ms → 4.5 ms**, p95 203 ms → 60 ms. Overall p95 171 ms → 116 ms.

The API and end-to-end tests still pass (42 tests).

## 2. Speed of a whole project

Measured on 2026-11-23 with the team's cloud keys, routed Groq first:

| Measure | Result |
|---|---|
| Full TCP-chat project, 15 tasks (requirements → plan → research → verify → code → test → docs → review) | **1 min 29 s**, 0 model errors |
| Average model call | `gpt-oss-120b` 1.5 s, `gpt-oss-20b` 0.7 s, `qwen3.8-27b` 0.3 s |
| Before routing Groq first (Gemini 3.6 Flash first) | The writing step alone took ~23 min (13 × 503 errors, 8 timeouts) |
| Replay mode (recorded answers, no model), as used in the GUI tests | Goal → completed in ~8 s |

## 3. Memory (capacity planning for the deployment)

Measured on 2026-11-23 while running a full project:

| Process | Peak memory |
|---|---|
| API + Manager | 251 MB |
| 10 agents (one process) | 292 MB |
| RabbitMQ | 176 MB |
| Postgres | 108 MB |
| **Total** | **≈ 830 MB.** Plan for 1 GB. The number of API keys makes no difference: the models run on the providers' servers. |

## 4. Reliability and recovery

All of these are automated tests that run in every full test run (see [system-testing.md](system-testing.md) §3):

| Failure injected | Expected | Result |
|---|---|---|
| An agent crashes mid-task | The task re-runs on another agent | Pass (E2E-08) |
| The same message is delivered twice | Processed once | Pass (E2E-09) |
| A task fails every retry | Dead-lettered; its dependants BLOCKED; the project can still be stopped | Pass (E2E-10) |
| The Manager restarts with unsent messages | Outbox replayed, nothing lost | Pass (E2E-11) |
| The API server restarts | Sessions, projects, files and history survive | Pass (E2E-06) |
| All cloud keys are rate-limited | The key cools down; the next key or the local model answers | Pass (`tests/core/llm/test_key_pool.py`) |
| RabbitMQ itself restarts | No message is lost; durable subscribers carry on | Pass (`test_rabbitmq_adapter.py::test_broker_restart_loses_no_message`, `…::test_durable_subscriber_survives_bus_restart`) |

A known test-order issue: `test_workspace_survives_a_server_restart` passes on its own (6 s) and in its own run, but can hang when run straight after the whole suite in one process. It is listed in [README.md](README.md) §5.

## 5. Security (`make security`)

| Check | Result |
|---|---|
| Secret scan of the source tree | **Pass:** no keys or passwords in the code |
| Leak scan of logs, recordings and data (17,262 files on 2026-11-30) | **Pass:** none of the 10 configured secrets found |
| Security tests (`backend/tests/verify/security/`: prompt injection, limits and secrets, the signed-message security layer) | **Pass:** 31 passed, 3 expected failures (documented limits) |
| Attack tests (30 Nov): every API route attacked by a stranger and a visitor; jail, zip, injection filter, HTML ([system-testing.md §5](system-testing.md)) | **4 holes found (D-06…D-09), all fixed:** 117 / 117 pass |
| Only loopback listeners on the platform's ports | **Pass** |
| Brute-force protection, account enumeration, CSRF, access to other users' projects | **Pass:** ST-12, ST-13, ST-15, ST-17 |
| Dependency audit, frontend (`npm audit`) | **Found, then fixed (D-04):** `next` 16.3.8 had published advisories, one critical (image-optimisation RCE with SVG). Upgraded to `next` 16.4.6 and `eslint-config-next` 16.4.6; test tools updated too (`vitest` 4.1.12, `happy-dom` 21.0.4, `zod` 4.6.7 override, `typescript-eslint` patch). **Now: 0 vulnerabilities** (all dependencies, including dev tools) |
| Dependency audit, backend (`pip-audit`) | **Found, then fixed (D-04):** `pillow` 12.3.0 (42 advisories), `certifi` 2026.7.22, `opentelemetry-api` 1.45.1. Upgraded to `pillow` 13.0.0 (floor raised in `pyproject.toml`), `certifi` 2026.11.20, `opentelemetry-api`/`sdk` 1.45.2. **Now: no known vulnerabilities** |

After the upgrades the whole backend suite, the frontend check (lint, types, 224 tests, production build) and the automated GUI tests were run again (§7).

## 6. Usability and portability

| Quality | How it was tested | Result |
|---|---|---|
| Usable without programming | Every GUI test case runs through the dashboard only: no terminal, no code, no config file ([gui-testing.md](gui-testing.md)) | Pass |
| Clear error messages | GUI-01 and GUI-02 check the exact wording of each message | Pass |
| Phone and desktop screens | GUI-13: Pixel 7 and 1366 × 860, no sideways scrolling, sidebar becomes a Menu button | Pass |
| Light and dark themes | Manual run in dark theme, Playwright run in light theme | Pass |
| Runs without paid services | Every test run used fake or replayed models; the platform falls back to the local model with no keys | Pass |

## 7. Regression run after the dependency upgrades (D-04)

Run on 2026-11-27, after upgrading `next` to 16.4.6, `pillow` to 13.0.0, `certifi`, `opentelemetry-api`/`sdk` and the frontend test tools:

| Check | Result |
|---|---|
| Backend, full suite with Postgres + RabbitMQ | 1,574 passed, 1 skipped, 3 expected failures; coverage unchanged (90.8 % / 81.8 %) |
| Frontend `npm run check` (lint, types, unit tests, production build) | Pass: 224 tests, build compiled |
| Automated GUI tests (Playwright, desktop + phone) | 10 / 10 pass |
| `make security` | Pass on every line: secret scan, leak scan, `pip-audit` (no known vulnerabilities), `npm audit` (0), security tests, loopback-only listeners |

Run again on **2026-11-30**, after the shared project brief and the combined judge (commits 18–27):

| Check | Result |
|---|---|
| Backend, full suite with Postgres + RabbitMQ (`make coverage`) | 1,754 passed (+ 4 full-stack), 1 skipped, 2 expected failures (F1, F2); coverage 91.1 % / 82.6 % (with the attack tests and their fixes) |
| Frontend unit tests with coverage | Pass: 224 tests, 71.0 % / 60.9 % |
| Automated GUI tests (Playwright, desktop + phone) | 10 / 10 pass |
| `make security` | Pass on every line: secret scan, leak scan (17,262 files), `pip-audit` (no known vulnerabilities), `npm audit` (0), security tests (32 passed, 2 expected failures: F3 is now fixed), loopback-only listeners |

The first two full-suite runs that day each had one failure that passed when run alone. Both are timing races in tests under load, not defects in the platform:

- **`tests/verify/test_integration_real.py`** read the event list once, right after the second verification task completed. The `verification.completed` event is sent by a hook just after the task completes, so on a loaded laptop the test read too early. Fixed: the test now waits up to 30 s for both events.
- **`tests/doc_intel/test_integration.py`** stopped once while the test app was shutting down, after the test itself had passed. It did not happen again in two more full runs.

