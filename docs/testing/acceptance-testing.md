# Acceptance testing

Acceptance tests answer one question: **does the platform do what its users need?** Each user story has acceptance criteria written in the user's words. A story is accepted only when every criterion was seen working, either through the dashboard (GUI) or through an automated end-to-end test.

> The story numbers here follow the platform's features. If the requirements document numbers its user stories differently, keep these criteria and change only the IDs.

**Date:** 2026-11-27. **Build:** the local folder of 2026-11-27 (after Module 11). **Mode:** `make demo-replay` (recorded model answers) for the GUI runs, fake/replay models for the automated ones.

How each criterion was verified:
- **GUI:** a GUI test case in [gui-testing.md](gui-testing.md). Run by hand in Chrome with a screenshot, and/or automated in Playwright.
- **E2E / ST:** an automated test in [system-testing.md](system-testing.md).
- **Eval:** a measured result in a member's `docs/members/N/eval.md`.

## Users

- **Student / non-programmer:** has an assignment or project brief and wants finished, checked work without writing code.
- **Reviewer (teacher / team lead):** wants to see why the platform says the work is done.
- **Operator:** runs the platform and keeps it healthy.

## User stories and acceptance criteria

### US-01: Create an account and sign in
*As a student, I want my own account so that my projects stay private.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | I can sign up with my name, email and a password of 10 or more characters with a number, an uppercase letter, a lowercase letter and a special character; a live checklist shows which rules are met | GUI-02, ST-02, ST-32…35 | Pass |
| 2 | A weak password (too short, contains my name, too common) is refused with a clear reason | GUI-03, ST-01/05/06 | Pass |
| 3 | I can sign in and sign out | GUI-01, GUI-12, ST-16 | Pass |
| 4 | Nobody else can open my projects | ST-15 | Pass |
| 5 | Guessing passwords is slowed down after 10 tries | ST-13 | Pass |

### US-02: Start a project from a brief, without writing code
*As a non-programmer, I want to upload my assignment or type a goal so that the AI team starts working on it.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | I can type a goal in plain language and start a project | GUI-04 | Pass |
| 2 | I can upload a PDF, DOCX, text, Markdown or image brief, and whole folders | GUI-05, ST-23–25, ST-30 | Pass |
| 3 | Unsupported or broken files are refused with a clear message, and nothing starts | ST-26–28 | Pass |
| 4 | I never have to use a terminal, write code or edit a configuration file | GUI-01…GUI-12 (everything through the dashboard) | Pass |

### US-03: See what the platform understood
*As a student, I want to see the requirements it found so that I know it understood my brief.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | The requirements, constraints, deliverables and marking criteria are listed | GUI-06, E2E-01 | Pass |
| 2 | Each requirement points to the place in my document it came from | GUI-06 | Pass |
| 3 | I can edit a requirement | GUI-06 | Pass |

### US-04: Approve the plan before work starts
*As a student, I want to review the plan so that the work goes the way I want.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | The plan is shown as steps with their order (a graph) before anything runs | GUI-07, E2E-15 | Pass |
| 2 | Nothing runs until I approve; I can also reject it with a comment | GUI-07, E2E-15 | Pass |
| 3 | I can choose to have plans approved automatically | E2E-05 | Pass |

### US-05: Follow the work live and stop it
*As a student, I want to see progress in plain language and be able to stop it.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | Each step shows its state in plain words ("Working", "Done", "Blocked") and updates live | GUI-08 | Pass |
| 2 | The activity feed explains what happened in sentences | GUI-08, frontend `plain.test.ts` | Pass |
| 3 | I can press Stop and the work stops | GUI-09, E2E-05 | Pass |
| 4 | I can send a change request and finished steps are kept | E2E-03 | Pass |

### US-06: Get researched, fact-checked information
*As a student writing a report, I want sources and checked facts so that I can trust the content.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | Every claim in the research report cites a source, with the quoted evidence | GUI-10, E2E-02, `docs/members/5/eval.md` | Pass |
| 2 | Made-up quotes are caught by the fact-checker | `docs/members/6/eval.md` (seeded fake quotes) | Pass |

### US-07: Get working, tested code
*As a student with a programming assignment, I want code that runs and passes tests.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | The platform writes the code for the coding steps | E2E-01, `docs/members/7/eval.md` | Pass |
| 2 | The code is run and tested in an isolated sandbox, and failures are sent back for fixing | E2E-01, `docs/members/8/testing.md` | Pass |
| 3 | I can see the test results and the code changes | GUI-10 | Pass |

### US-08: Get documentation and a final verdict
*As a student, I want documentation and a final check against my requirements so that I know the work is complete.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | A README / report is generated from the real code | E2E-01, `docs/members/9/eval.md` | Pass |
| 2 | The reviewer marks each requirement PASS / PARTIAL / FAIL with evidence | GUI-11, E2E-01 | Pass |
| 3 | When something fails, the responsible step is redone automatically | `docs/members/10/eval.md`, E2E-01 | Pass |
| 4 | I can download the finished submission as one zip | GUI-11, `tests/api/test_submission.py` | Pass |

### US-09: Keep working without paid services
*As an operator, I want the platform to keep working when cloud keys run out.*

| # | Acceptance criterion | Verified by | Result |
|---|---|---|---|
| 1 | With no keys at all, every role falls back to the local model | `tests/core/llm/test_key_pool.py`, `docs/members/11/eval.md` | Pass |
| 2 | A rate-limited key cools down and the next key is used | `tests/core/llm/test_key_pool.py` | Pass |
| 3 | The platform recovers from an agent crash, a duplicate message and a server restart | E2E-06…E2E-12 | Pass |

## Summary

| Story | Criteria | Passed |
|---|---|---|
| US-01 … US-09 | 31 | 31 |

Known limits that are outside these stories (not failures of them) are listed in [README.md](README.md) §5.
