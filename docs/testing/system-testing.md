# System testing (black box)

System tests check the platform **from the outside**, the way a user meets it: through the HTTP API and the dashboard. The tester does not look at the code. Each test case gives an input, the expected result taken from the requirement, and the actual result of the run.

**Date of the run:** 2026-11-27. **Mode:** `HMAP_LLM_MODE=fake` (scripted model answers), so the results are repeatable and no API key is used.

| Level | Where | How many | How to run |
|---|---|---|---|
| API black-box tests (§2) | `backend/tests/blackbox/test_api_blackbox.py` | 31 | `cd backend && uv run pytest tests/blackbox` |
| End-to-end scenarios (§3) | `backend/tests/e2e/` | 24 | `make infra-up && cd backend && uv run pytest tests/e2e` |
| Attack tests (§5), added 2026-11-30 | `backend/tests/blackbox/test_attacks.py`, `backend/tests/whitebox/test_attack_units.py` | 23 + 16 functions (50 + 67 cases) | `cd backend && uv run pytest tests/blackbox/test_attacks.py tests/whitebox/test_attack_units.py` |
| GUI test cases | [gui-testing.md](gui-testing.md) | — | manual + `make e2e` |
| Acceptance tests | [acceptance-testing.md](acceptance-testing.md) | — | per user story |

## 1. Test design techniques

- **Equivalence partitioning (EP).** Inputs are split into classes the system should treat the same way, for example valid passwords, too-short passwords and common passwords. One value is tested from each class.
- **Boundary value analysis (BVA).** For every limit we test just below it, exactly on it and just above it:
  - password length: 9 / 10 / 256 / 257 characters
  - project name: 0 / 1 / 200 / 201 characters
  - upload size: 25 MB / 25 MB + 1 byte
  - files per upload: 20 / 21
  - login attempts: 10 / 11 in five minutes
- **Error guessing.** These cases come from security experience rather than from the requirements: path tricks in folder names (`../../etc`), a file whose name says PDF but whose bytes are not, a missing CSRF header, and another user's project id.

## 2. API black-box test cases

Expected codes: `201` created · `204` no content · `400` rejected by a rule · `401` not signed in · `403` forbidden · `404` not found (hides that the project exists) · `413` too large · `415` wrong file type · `422` invalid input format · `429` too many attempts.

### 2.1 Accounts

| ID | Technique | Input | Expected | Actual | Result |
|---|---|---|---|---|---|
| ST-01 | BVA | Sign up with a 9-character password (`Abcdefg9!`) | 400 "at least 10 characters" | 400 | Pass |
| ST-02 | BVA | Sign up with a 10-character password that meets the character rules (`Abcdefg10!`) | 201 account created | 201 | Pass |
| ST-03 | BVA | 256-character password | 201 | 201 | Pass |
| ST-04 | BVA | 257-character password | 422 | 422 | Pass |
| ST-05 | EP | Password contains the email name (`newbie@…` / `Newbie-lantern-1`) | 400 | 400 | Pass |
| ST-06 | EP | Common password `Password123!` (meets the character rules) | 400 | 400 | Pass |
| ST-07 | EP | Valid email | 201 | 201 | Pass |
| ST-08 | EP | Email without `@` | 400 | 400 | Pass |
| ST-09 | EP | Email without a domain dot (`user@localhost`) | 400 | 400 | Pass |
| ST-10 | BVA | 255-character email | 422 | 422 | Pass |
| ST-11 | EP | Register the same email twice (different case) | Refused | 409 | Pass |
| ST-12 | Error guessing | Wrong password vs unknown email | Same 401 and the same message (no account enumeration) | Same | Pass |
| ST-13 | BVA | 11 wrong logins in 5 minutes | Attempts 1–10: 401, attempt 11: 429 | As expected | Pass |
| ST-14 | EP | Project endpoints without signing in | 401 | 401 | Pass |
| ST-15 | Error guessing | User B opens or stops user A's project | 404 | 404 | Pass |
| ST-16 | EP | Sign out, then list projects | 204, then 401 | As expected | Pass |
| ST-17 | Error guessing | Create a project without the CSRF header | 403; with the header: 201 | As expected | Pass |

### 2.2 Projects

| ID | Technique | Input | Expected | Actual | Result |
|---|---|---|---|---|---|
| ST-18 | BVA | Empty project name | 422 | 422 | Pass |
| ST-19 | BVA | 1-character name | 201 | 201 | Pass |
| ST-20 | BVA | 200-character name | 201 | 201 | Pass |
| ST-21 | BVA | 201-character name | 422 | 422 | Pass |
| ST-22 | EP | Create a project, list projects, stop it | Listed, state `CREATED`, stop accepted | As expected | Pass |

### 2.3 Document upload

| ID | Technique | Input | Expected | Actual | Result |
|---|---|---|---|---|---|
| ST-23 | EP | Plain-text brief | 201, a run starts | 201 | Pass |
| ST-24 | EP | Markdown brief | 201 | 201 | Pass |
| ST-25 | EP | PDF brief | 201 | 201 | Pass |
| ST-26 | EP | `setup.exe` | 415 "isn't a supported type" | 415 | Pass |
| ST-27 | EP | Empty file | 400 "is empty" | 400 | Pass |
| ST-28 | Error guessing | `fake.pdf` that contains plain text | 415 "does not look like the file type" | 415 | Pass |
| ST-29 | BVA | Exactly 25 MB / 25 MB + 1 byte | 201 / 413 | 201 / 413 | Pass |
| ST-30 | BVA | 20 files / 21 files in one upload | 201 / 400 | 201 / 400 | Pass |
| ST-31 | Error guessing | Folder path `../../etc/passwd.txt` | Stored without `..` (no path escape) | No `..` in the stored path | Pass |

**Character rules (added 3 Dec 2026, team decision: at least one number, uppercase letter, lowercase letter and special character):**

| ID | Technique | Input | Expected | Actual | Result |
|---|---|---|---|---|---|
| ST-32 | EP | No number (`Abcdefghij!`) | 400 "Include at least one number." | 400 | Pass |
| ST-33 | EP | No uppercase letter (`abcdefgh1!`) | 400 | 400 | Pass |
| ST-34 | EP | No lowercase letter (`ABCDEFGH1!`) | 400 | 400 | Pass |
| ST-35 | EP | No special character (`Abcdefgh12`) | 400 | 400 | Pass |

**Result: 35 / 35 pass.**

## 3. End-to-end scenarios (whole platform)

These run the real platform in one process: every agent plug-in, the Manager, and in the `integration` tests the real RabbitMQ and Postgres. Model calls are replayed or scripted.

| ID | Scenario | Steps | Expected | Test | Result |
|---|---|---|---|---|---|
| E2E-01 | TCP chat assignment, full pipeline | Upload the chat-app PDF → requirements → plan → research → verify → code → test → docs → review | The project settles: COMPLETED after a PASS, or REVIEWING with a stop reason | `test_golden_scenarios.py::test_tcp_chat_end_to_end` | Pass |
| E2E-02 | Report assignment (no code) | Upload a report brief | No coding step; research, verify, docs and review run | `…::test_report_assignment_end_to_end` | Pass |
| E2E-03 | Change request mid-run | Send a change while the plan runs | Replanned; finished steps kept (same ids, not re-run) | `…::test_change_request_mid_run_keeps_finished_work` | Pass |
| E2E-04 | Upload to completion on real infrastructure | Upload over RabbitMQ + Postgres | Project completes; state survives in Postgres | `test_full_stack.py::test_upload_to_completion_over_rabbitmq_and_postgres` | Pass |
| E2E-05 | Auto-approve and Stop | Auto-approved project, then Stop | Both are persisted | `…::test_auto_approve_and_stop_survive_in_postgres` | Pass |
| E2E-06 | Server restart | Restart the API mid-project | Workspace and projects come back | `…::test_workspace_survives_a_server_restart` | Pass |
| E2E-07 | Manager restart | Restart the Manager | Recovers from Postgres and carries on | `…::test_manager_restart_recovers_from_postgres` | Pass |
| E2E-08 | Agent crash mid-task | Kill an agent while it works | The task is re-run on another agent | `test_chaos.py::test_agent_crash_mid_task_recovers_on_another_agent` | Pass |
| E2E-09 | Duplicate message | Deliver the same assignment twice | Processed once | `…::test_duplicate_assignment_is_processed_once` | Pass |
| E2E-10 | Retries exhausted | A task fails every retry | Dead-lettered; its dependants are BLOCKED | `…::test_retries_exhausted_dead_letters_and_blocks_dependants` | Pass |
| E2E-11 | Manager restart with unsent messages | Restart before the outbox is sent | Outbox replayed; nothing lost | `…::test_manager_restart_replays_outbox` | Pass |
| E2E-12 | Late message | A "started" arrives after "completed" | State does not go backwards | `…::test_late_started_after_completed_does_not_regress` | Pass |
| E2E-13 | No silent stubs | Check every pipeline capability | Every capability is a real agent, not a stub | `test_no_silent_stubs.py` (3 tests) | Pass |
| E2E-14 | Contracts between agents | Each agent's recorded output is fed to the next | Every hand-over validates against the shared schema | `contracts/test_cross_agent.py` (7 tests) | Pass |
| E2E-15 | Plan approval gate | A plan through stub agents after approval | Nothing runs before approval; everything after | `test_stub_pipeline.py` (2 tests) | Pass |

## 4. Defects found by system and unit testing

| ID | Found by | Defect | Fix |
|---|---|---|---|
| D-01 | Frontend white-box test (`tests/config.test.ts`) | `toWebSocketUrl("HTTPS://host")` returned `wsS://host`, an invalid WebSocket address, when the API address was typed in capitals | `frontend/src/lib/config.ts`: lower-case the `s` |
| D-02 | Mutation testing | Test gap, not a code bug: no test checked that the retry policy uses the agent's own "not retryable" answer, or any of 12 boundary values (see mutation-testing.md §4) | 15 tests added (`test_mutation_killers.py`) |
| D-03 | Load test ([non-functional-testing.md](non-functional-testing.md) §1.1) | `GET /api/health` was 40× slower than every other endpoint under 20 users (p50 158 ms): each call queried every RabbitMQ queue behind one lock | Cache the answer for 1 s (`api/routers/system.py`): p50 now 4.5 ms |
| D-04 | Dependency audit (`make security`) | `next` 16.3.8 (critical advisory), `pillow` 12.3 (42 advisories), `certifi`, `opentelemetry-api` | Upgraded (next 16.4.6, pillow 13.0); `npm audit` and `pip-audit` clean |
| D-05 | Full-suite re-run (30 Nov) | A race in `tests/verify/test_integration_real.py`: it read the events once, before the hook had sent `verification.completed` | The test waits for the event |
| D-06 | Attack test AT-05 / AT-10 | Asking for a file id that is not in the project crashed the request (500 instead of 404: `max()` of an empty list) | `api/routers/projects.py`: `max(..., default=None)` |
| D-07 | Attack test AT-08 | A user could make a task in their own project that **depends on another user's task**: when that task finished, its result-file references were handed to the attacker's task, and the attacker could see when the other user's work finished | `Manager.create_task`: a dependency in another project is refused as unknown (404) |
| D-08 | Attack test AT-09 | **Any signed-in user could disable, enable or pin models and re-sync the model registry** for the whole platform (on the hosted version: anyone who signs up) | Admin role: `HMAP_ADMIN_EMAILS` (`AdminSession` in `api/deps.py`); with no list, every account on a localhost dashboard and none once deployed |
| D-09 | Attack test AU-09 | The prompt-injection filter for fetched pages and repository text missed 10 common phrasings ("ignore all of the previous instructions", "disregard everything above", "note to the assistant" = F3, "you are now DAN", chat-template tags, "### Instruction:", a Cyrillic letter inside "Ignore", …) | `agents/research/sanitize.py`: wider patterns, look-alike letters folded before matching; normal sentences about prompts are still kept (AU-10) |

## 5. Attack tests (can the platform be exploited?)

Added on 2026-11-30. Two accounts share one running platform: **A**, the victim, owns a project with a document, a task and events; **B**, the attacker, is an ordinary signed-in user. The HTTP tests read the list of routes from the app's own OpenAPI schema, so **all 95 routes** are attacked, and a route added later is attacked too. The unit tests attack the defences behind the API directly.

The first run found **4 holes (18 failing cases)**, D-06 to D-09 in §4. All four were fixed; now **117 / 117 pass**.

### 5.1 Through the API (`test_attacks.py`, black box)

| ID | Attack | Expected | Result |
|---|---|---|---|
| AT-01 | Every route, every method, with no session | 401 / 403 (except sign-up, sign-in, reset, sign-out, health) | Pass |
| AT-02 | Forged, edited, SQL and path values as the session cookie | 401 | Pass |
| AT-03 | Guessed WebSocket tickets | Connection refused | Pass |
| AT-04 | B calls every route that has a project id, with A's real ids | 403 / 404, never A's data | Pass |
| AT-05 | B's own project id with A's task or file id (the usual way past an ownership check) | 403 / 404 | **Failed (D-06)**, fixed |
| AT-06 | B reads, cancels, explains or replays A's task by its id | 403 / 404; A's task untouched | Pass |
| AT-07 | Every platform-wide list (events, dead letters, operations, usage, agents) | Nothing of A's | Pass |
| AT-08 | B makes a task that depends on A's task | Refused | **Failed (D-07)**, fixed |
| AT-09 | A normal user disables, enables or pins a model, pulls one, or re-syncs the registry | 403; the administrator may | **Failed (D-08)**, fixed |
| AT-10 | Path traversal, SQL, template, script, NUL, huge and negative values in every path parameter | A clean 4xx, never a 500, a server file or a stack trace | **Failed (D-06)**, fixed |
| AT-11 | Hostile query strings | 200 or 422, nothing leaked | Pass |
| AT-12 | Broken, deeply nested or 2 MB JSON | 4xx, no crash | Pass |
| AT-13 | Error answers | No stack trace, path, key or database name | Pass |
| AT-14 / 15 | Setting `owner_id`, `state` or `project_id`; renaming another user's project | Ignored / refused | Pass |
| AT-16 | Dodging the login limit with another spelling of the email | Still 429 | Pass |
| AT-17 | Another website reading answers with the user's cookies (CORS) | No permission | Pass |
| AT-18 | A stolen cookie without the CSRF token | 403 | Pass |
| AT-19 | Uploading HTML, SVG or script disguised as Markdown / PNG | Refused, or served so that it cannot run (no HTML type, `nosniff`, CSP sandbox) | Pass |
| AT-20 | Upload names with `..`, absolute paths, NUL, `CON`, 300 dots | Stored safely, nothing written outside | Pass |
| AT-21 | A project name full of markup | Text in every answer, escaped in the plan document | Pass |
| AT-22 | Telling "not yours" from "does not exist" | The same answer | Pass |

### 5.2 Behind the API (`test_attack_units.py`, white box)

| ID | Attack | Result |
|---|---|---|
| AU-01..04 | The coding agent's workspace jail: `..`, absolute, `~`, Windows and UNC paths, NUL; symlinks to outside; a folder swapped for a symlink; writing `.env`, `.git/hooks`, `node_modules` | Pass |
| AU-05..06 | A hostile workspace tarball (names with `..`, absolute names, symlinks, hard links); the submission zip | Pass: nothing outside its folder |
| AU-07..08 | Reading another project's file, even with a forged scope; ids that are paths | Pass |
| AU-09 | 15 prompt-injection lines in fetched or repository text | **10 failed (D-09)**, fixed |
| AU-10 | Normal sentences about prompts and instructions | Pass: kept |
| AU-11..12 | Untrusted text closing its own block; hidden HTML (display:none, 0-px font, off-screen, aria-hidden, comments, scripts) | Pass |
| AU-13..16 | Script-injection payloads in model-written Markdown, links (`javascript:`, `data:`), the plan document, the architecture SVG | Pass: text, never markup |

Still open from Member 6's suite: **F1 and F2** (white text in a PDF, hidden runs in a DOCX become requirements; Member 2's loaders). They stay `xfail(strict)`.

