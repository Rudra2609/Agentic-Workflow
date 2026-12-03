# Testing: how the platform was tested

This folder is the testing evidence for the submission. The first full run was on **2026-11-27**. After the shared project brief and the combined judge were added, the unit tests, coverage, mutation testing, the automated GUI tests and `make security` were run again on **2026-11-30**; the numbers below are from that re-run. Each document says how to repeat it.

## 1. Summary

| Kind of testing | Tool | Result | Document |
|---|---|---|---|
| **Unit testing (white box)** | PyTest, Vitest | 1,754 backend (+ 4 full-stack) + 224 frontend tests pass | [unit-testing.md](unit-testing.md) |
| **Code coverage** | pytest-cov, @vitest/coverage-v8 | Backend **91.1 %** statements / **82.6 %** branches; 13 core modules (and 92 files in all) at **100 %** | [unit-testing.md §4](unit-testing.md), [results/coverage-backend.md](results/coverage-backend.md) |
| **Mutation testing** | mutmut | 470 mutants, score **82.3 % → 94.5 %** after the added tests; re-run 30 Nov: 471 mutants, **94.5 %** | [mutation-testing.md](mutation-testing.md) |
| **System testing (black box)** | PyTest over HTTP | 35 / 35 API cases (equivalence partitioning + boundary values) and 24 end-to-end scenarios pass | [system-testing.md](system-testing.md) |
| **Attack testing (security)** | PyTest over HTTP + white box | All 95 API routes attacked by a stranger and by a visitor; jail, zip, injection filter and HTML attacked directly: **4 holes found and fixed**, 117 / 117 pass | [system-testing.md §5](system-testing.md) |
| **Acceptance testing** | GUI + E2E | 9 user stories, 31 / 31 acceptance criteria met | [acceptance-testing.md](acceptance-testing.md) |
| **GUI testing** | Chrome (manual) + Playwright (automated) | 13 / 13 manual cases with screenshots; 10 / 10 automated tests on desktop and phone (re-run 30 Nov: 10 / 10) | [gui-testing.md](gui-testing.md) |
| **Non-functional testing** | `scripts/load_test.py`, `make security`, `npm audit`, `pip-audit` | 20 users: 0 errors, p95 116 ms; 50 users: 0 errors; memory ≈ 830 MB; security checks pass, 0 known vulnerable dependencies after the upgrades | [non-functional-testing.md](non-functional-testing.md) |
| **Black-box testing of generated projects** | The deployed platform, by each team member | 7 projects built from real briefs, each with its input, the generated plan and code, and a test report; 1 non-functional study of the live site | [§6](#6-black-box-testing-of-generated-projects) |

## 2. Commands

| What | Command |
|---|---|
| All backend tests | `make test` (add `make infra-up` first for the Postgres/RabbitMQ integration tests) |
| Coverage, backend + frontend | `make coverage` |
| Mutation testing | `make mutation` |
| Black-box API tests | `cd backend && uv run pytest tests/blackbox` |
| GUI tests (needs `make demo-replay`) | `make e2e` |
| Load test (needs the API running) | `make load-test` |
| Security checks | `make security` |

No test needs a cloud API key. Models are faked or replayed from recorded answers (`HMAP_LLM_MODE=fake` / `replay`).

## 3. Files in this folder

```
docs/testing/
├── README.md                     this page
├── unit-testing.md               white-box unit tests and coverage
├── mutation-testing.md           mutmut results, before/after, surviving mutants
├── system-testing.md             black-box test cases (ST-01…35), end-to-end scenarios, defects, attack tests
├── acceptance-testing.md         user stories with acceptance criteria and results
├── gui-testing.md                manual + automated GUI test cases
├── non-functional-testing.md     load, speed, memory, reliability, security, usability
├── gui-screenshots/manual/       Chrome screenshots of the manual GUI run
├── gui-screenshots/automated/    screenshots taken by the Playwright tests
├── results/                      coverage report, load-test results (JSON), surviving mutants
├── blackbox testing/             one folder per generated project (see §6)
└── nonfunctional testing/        non-functional study of the deployed site (see §6)
```

## 4. Defects found by testing

| ID | Found by | Defect | Status |
|---|---|---|---|
| D-01 | Frontend unit test | A backend address typed with a capital `HTTPS://` produced an invalid WebSocket address `wsS://…` | **Fixed** (`frontend/src/lib/config.ts`) |
| D-02 | Mutation testing | 15 behaviours with no test, mostly exact boundary values (password length, rate-limit window, grace period) | **Fixed:** tests added |
| D-03 | Load test | `GET /api/health` was 40× slower than other endpoints under 20 users | **Fixed:** cached for 1 s (p50 158 → 4.5 ms) |
| D-04 | `make security` (dependency audit) | `next` 16.3.8 had a critical advisory; `pillow` 12.3 had 42; `certifi` and `opentelemetry-api` had 1–2 each | **Fixed:** upgraded; 0 known vulnerabilities |
| D-05 | Full-suite re-run (30 Nov) | `tests/verify/test_integration_real.py` read the events once, before the hook had sent the round-1 `verification.completed` (a race in the test, seen only under load) | **Fixed:** the test waits for the event |
| D-06 | Attack tests (30 Nov) | An unknown file id crashed the request (500 instead of 404) | **Fixed** |
| D-07 | Attack tests | A task could depend on **another user's task** and receive its result references | **Fixed:** refused as unknown |
| D-08 | Attack tests | **Any user could change the platform-wide model settings** | **Fixed:** admin role (`HMAP_ADMIN_EMAILS`) |
| D-09 | Attack tests | The prompt-injection filter missed 10 common phrasings (incl. Member 6's F3) | **Fixed:** wider patterns, look-alike letters folded |

## 5. Known limits and open items

These were found during testing and are **not** fixed in this change. They are listed so the submission is honest about them:

1. **Dependency advisories: fixed (D-04).** `next` 16.3.8 → 16.4.6 and `pillow` 12.3 → 13.0, plus `certifi`, `opentelemetry-api` and the test tools. `npm audit` and `pip-audit` now report no known vulnerabilities, and every test suite was run again afterwards.
2. **100 % coverage is not reached for the whole codebase** (91.1 %). Unit tests can't measure code that needs real local models (benchmark timing, LoRA training) or runs inside the Docker sandbox; [unit-testing.md §4](unit-testing.md) gives the full list.
3. **Throughput at 50 users.** p95 rises to 652 ms because the API runs one worker process. Running more workers is a deployment setting.
4. **One test-order issue.** `tests/e2e/test_full_stack.py::test_workspace_survives_a_server_restart` passes on its own and in its own run (6 s). It can hang when run in the same process right after the whole suite, so the coverage run executes that file separately. On 30 Nov `tests/doc_intel/test_integration.py` stopped once in the same way, while the test app shut down after the test had passed; two later full runs passed.
5. **Replay mode without a recording.** A brand-new goal in replay mode has no recorded model answer, so its coding step writes nothing. The final review correctly reports this as PARTIAL. With cloud keys or a local model, the step writes code.
6. **Hidden text in uploaded PDFs (F1; Member 2's loaders).** White text in a PDF can still become requirements. Member 6's security suite keeps it as `xfail(strict)`, so the test starts failing as a reminder when it is fixed. Word's hidden runs in a DOCX (F2) were fixed on 3 Dec (#45), and that test now passes. The attack tests (system-testing.md §5) found no other open hole.

## 6. Black-box testing of generated projects

Each team member gave the deployed platform a real project brief and tested what it produced, from the outside. Every
folder holds the brief (`input.txt`), the plan the platform made, the generated code (`source_code.zip`) and a test
report (`report.pdf`). Issues found this way were filed on GitHub and fixed (#26, #29, #30, #34, #36, #45) or listed in
[docs/submission/05-requirements-not-completed.md](../submission/05-requirements-not-completed.md).

| Project | Member | Extra material |
|---|---|---|
| [Task Manager - Khush Vadhadiya](<blackbox testing/Task Manager - Khush Vadhadiya/>) | 2 | README, testing evidence |
| [Personal Diary App - Diya Pagi](<blackbox testing/Personal Diary App - Diya Pagi/>) | 3 | |
| [Expense Tracker - Yash Agarwal](<blackbox testing/Expense Tracker - Yash Agarwal/>) | 4 | 8 issue write-ups with fixes (`issues/`) |
| [Online Book Store - Samyak Shah](<blackbox testing/Online Book Store - Samyak Shah/>) | 5 | |
| [Online Exam Portal - Om Sutariya](<blackbox testing/Online Exam Portal - Om Sutariya/>) | 6 | |
| [Attendance Management System - Aryan Kanani](<blackbox testing/Attendance Management System - Aryan Kanani/>) | 8 | Markdown plan |
| [SRS Generator - Priyam](<blackbox testing/SRS Generator - Priyam/>) | 9 | |

**Non-functional testing of the deployed site:** [Personal Diary App - Diya Pagi](<nonfunctional testing/Personal Diary App - Diya Pagi/>) (Member 3): test plan,
performance, reliability, security, usability and compatibility notes, and a PDF report.
