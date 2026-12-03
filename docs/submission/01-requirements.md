# 1. Requirements specification

**Project:** Hierarchical Multi-Agent AI Project Execution Platform (hmap) · IT314 Group 23
**Live:** https://hmap-group23.vercel.app

The platform takes a project brief (an uploaded document or a typed goal), splits it into a plan, and has a team of
specialised AI agents carry it out: read the brief, plan, research, fact-check, write code, test it, document it and
review the result against the original requirements. The user follows the work live and approves the plan.

Sources for these requirements: the elicitation interviews (`Ellicitation/interview-student-1..3.md`), the sprint
specifications (`docs/sprints/`) and the acceptance tests (`docs/testing/acceptance-testing.md`).

## 1.1 Users (actors)

| Actor | Description |
|---|---|
| **Student / non-programmer** | Has an assignment or project brief and wants finished, checked work without writing code. |
| **Reviewer** (teacher / team lead) | Wants to see why the platform says the work is done, and can accept or reject the final verdict. |
| **Administrator / operator** | Runs the platform, manages models and API keys, keeps it healthy. |
| **AI agents** (system actors) | Document intelligence, planning, research, verification, coding, testing, documentation, review, model router. |
| **External services** (system actors) | Cloud LLM providers (Groq, Gemini, OpenRouter), web search sources, local LLM (Ollama). |

## 1.2 Functional requirements

| ID | Requirement | Sprint / owner |
|---|---|---|
| **Accounts** | | |
| FR-01 | A user can sign up with name, email and a password of at least 10 characters with a number, an uppercase letter, a lowercase letter and a special character; a live checklist shows the rules while typing, and weak passwords are refused with a reason. | 1 |
| FR-02 | A user can sign in, sign out and reset a forgotten password. | 1 |
| FR-03 | A user sees and opens only their own projects. | 1 |
| FR-04 | On the deployed version, sign-up is limited to allowed email domains (`@dau.ac.in`); model settings are admin-only. | 1 |
| **Project input** | | |
| FR-05 | A user can start a project by typing a goal in plain language. | 1 |
| FR-06 | A user can upload PDF, DOCX, text, Markdown and image briefs, and whole folders (up to 20 files, 25 MB each). | 1, 2 |
| FR-07 | Unsupported, empty or disguised files are refused with a clear message. | 1 |
| **Understanding the brief** | | |
| FR-08 | The system extracts requirements, constraints, deliverables and evaluation criteria from the brief, including scanned pages (OCR). | 2 |
| FR-09 | Each extracted item links back to the place in the document it came from. | 2 |
| FR-10 | The user can view and edit the extracted requirements. | 2 |
| **Planning** | | |
| FR-11 | The system turns the requirements into a task graph with dependencies, priorities, an assigned agent and acceptance criteria per task. | 3 |
| FR-12 | The plan includes a requirement-to-task coverage matrix; every requirement is covered by at least one task. | 3 |
| FR-13 | No task runs until the user approves the plan; the user can reject it with a comment, or choose automatic approval. | 1, 3 |
| **Execution** | | |
| FR-14 | The Manager assigns each ready task to an available agent with the matching capability and tracks its state. | 1 |
| FR-15 | Every agent receives the shared project brief (full requirements and submission guidelines) with its task and can ask the Manager for missing context. | 1 |
| FR-16 | The user can stop a project, and can send a change request; finished steps are kept. | 1 |
| FR-17 | Each agent's output is critiqued and revised before it is handed on (self-reflection). | 4 |
| **Research and verification** | | |
| FR-18 | The research agent searches sources, extracts quoted evidence and writes a report in which every claim cites a source. | 5 |
| FR-19 | The verification agent checks every claim against its evidence, detects unsupported or conflicting claims and asks for follow-up research. | 6 |
| **Code** | | |
| FR-20 | The coding agent writes and edits code for coding tasks, runs checks and debugs its own failures. | 7 (split) |
| FR-21 | Generated code is run in an isolated sandbox (no network, resource limits): static analysis, unit, integration and security tests. | 8 |
| FR-22 | Test failures are sent back to the coding agent for a fix, for a bounded number of rounds. | 8 |
| **Documentation and review** | | |
| FR-23 | The system generates README, API, architecture and report documents from the actual code, and checks every claim against the code. | 9 |
| FR-24 | The final reviewer marks each requirement PASS / PARTIAL / FAIL with evidence, traces failures to the responsible task and has it redone. | 10 |
| FR-25 | A reviewer can accept or override the final verdict. | 10 |
| FR-26 | The user can download the finished submission as one zip, and the plan as an HTML/Word document. | 1 |
| **Monitoring and models** | | |
| FR-27 | The dashboard shows each step's state in plain language, a live activity feed, and the test, research and review results. | 1, all |
| FR-28 | The system routes each model call by role (reasoner, coder, judge, fast, embed) to a cloud or local model, with fallback. | 1, 11 |
| FR-29 | An administrator can view the model registry, routing decisions and benchmark results, and enable or disable models. | 11 |
| FR-30 | A public Help page explains getting started, account and password rules, common problems, and what each project and step state means. | 1 |

## 1.3 Non-functional requirements

| ID | Category | Requirement | How it is checked |
|---|---|---|---|
| NFR-01 | Performance | The dashboard stays responsive for a class demo: p95 < 500 ms with 20 concurrent users and no failed requests (measured: 116 ms, 0 errors). | Load test, `docs/testing/non-functional-testing.md` |
| NFR-02 | Performance | A small project (TCP chat brief) completes in under 5 minutes with cloud models. | Timed demo run |
| NFR-03 | Reliability | No task is lost if an agent crashes, a message is duplicated, or the Manager/API restarts. | Chaos and restart tests (E2E-06…12) |
| NFR-04 | Reliability | The platform keeps working with no cloud keys at all (local model fallback). | `tests/core/llm/test_key_pool.py` |
| NFR-05 | Security | Users cannot read or change other users' projects, tasks or files through any API route. | 117 attack tests, `docs/testing/system-testing.md` §5 |
| NFR-06 | Security | Passwords hashed (scrypt) and must meet length and character rules; sessions with CSRF protection; login attempts rate-limited (10 per 5 minutes). | ST-01…06, ST-12…17, ST-32…35 |
| NFR-07 | Security | Generated code runs without network access, as a non-root user, with memory, CPU and process limits. | Sandbox tests, `docs/members/8/threat-model.md` |
| NFR-08 | Security | API keys never appear in logs, traces, artifacts, responses or the repository (only fingerprints). | Secret-leak tests, `make security` |
| NFR-09 | Usability | A non-programmer can do everything through the dashboard; states and events are shown in plain sentences. | GUI tests GUI-01…13 |
| NFR-10 | Usability | The dashboard works on a phone-width screen. | GUI-13 (desktop + phone screenshots) |
| NFR-11 | Portability | Runs on a 16 GB laptop (local models ≤ 9B, 4-bit). | `docs/members/11/sizing.md` |
| NFR-12 | Maintainability | Each agent is a plug-in in its own folder; adding an agent does not require changing the Manager. | Ownership check, plug-in discovery |
| NFR-13 | Testability | All tests run offline with scripted (fake) or recorded (replay) model answers; ≥ 90 % line coverage of the backend. | 1,754 tests; coverage 91.1 % |
| NFR-14 | Traceability | Every requirement can be traced to its tasks, the code that implements it, and the review evidence. | Coverage matrix + review report |

## 1.4 Use cases

```mermaid
flowchart LR
  S([Student]) --- UC1[UC-01 Manage account]
  S --- UC2[UC-02 Start project from a brief]
  S --- UC3[UC-03 Review extracted requirements]
  S --- UC4[UC-04 Approve or reject the plan]
  S --- UC5[UC-05 Follow progress / stop / change]
  S --- UC6[UC-06 Download submission]
  R([Reviewer]) --- UC7[UC-07 Accept or override final verdict]
  A([Administrator]) --- UC8[UC-08 Manage models and keys]
  A --- UC9[UC-09 Monitor platform health]
  UC2 -.include.-> UC10[UC-10 Execute plan with agents]
  UC10 -.include.-> UC11[Research + verify]
  UC10 -.include.-> UC12[Write + test code]
  UC10 -.include.-> UC13[Generate docs + final review]
  UC10 --- LLM([LLM providers])
```

### UC-02 Start a project from a brief

| | |
|---|---|
| **Actor** | Student |
| **Precondition** | Signed in |
| **Main flow** | 1. Student types a goal or uploads documents. 2. System validates the files and stores them. 3. Document intelligence extracts the requirements. 4. Planning builds the task graph. 5. System shows the plan and waits for approval (UC-04). |
| **Alternative** | 2a. A file is unsupported, empty or disguised → refused with a reason; nothing starts. 3a. The model fails on part of the document → keyword rules fill in and the user is asked to check. |
| **Postcondition** | Project in state `AWAITING_APPROVAL` with a plan. |

### UC-04 Approve or reject the plan

| | |
|---|---|
| **Actor** | Student |
| **Main flow** | 1. Student opens the plan graph. 2. Approves it. 3. Manager marks the first tasks READY and starts assigning them. |
| **Alternative** | 2a. Student rejects with a comment → planning revises the plan. 2b. Automatic approval chosen → step 2 is skipped. |

### UC-05 Follow progress, stop or change

| | |
|---|---|
| **Actor** | Student |
| **Main flow** | 1. Dashboard shows each task's state and a live event feed. 2. Student opens results (requirements, research, code, tests, docs, review). |
| **Alternative** | 2a. Student presses Stop → running work is cancelled, project `CANCELLED`. 2b. Student sends a change request → plan is revised, finished tasks kept. |

### UC-07 Accept or override the final verdict

| | |
|---|---|
| **Actor** | Reviewer |
| **Main flow** | 1. Reviewer opens the review report (each requirement PASS / PARTIAL / FAIL with evidence). 2. Accepts it with notes → project `COMPLETED`. |
| **Alternative** | 2a. Overrides a requirement's verdict → the change is recorded as "set by a person". |

### UC-08 Manage models and keys

| | |
|---|---|
| **Actor** | Administrator |
| **Main flow** | 1. Opens the Models page: registry, routing decisions, benchmark table. 2. Enables, disables or pins a model; re-syncs the registry. |
| **Note** | API keys are set only in the server environment, never through the UI. |

## 1.5 User stories (product backlog)

| ID | User story | Sprint | Acceptance criteria |
|---|---|---|---|
| US-01 | As a student, I want my own account so that my projects stay private. | 1 | Sign up with a ≥10-character password; weak ones refused; sign in/out; nobody else opens my projects; guessing slowed after 10 tries. |
| US-02 | As a non-programmer, I want to upload my assignment or type a goal so that the AI team starts working on it. | 1, 2 | Goal or PDF/DOCX/text/image/folder accepted; bad files refused clearly; no terminal or code needed. |
| US-03 | As a student, I want to see the requirements it found so that I know it understood my brief. | 2 | Requirements, constraints, deliverables and criteria listed; each links to its source; editable. |
| US-04 | As a student, I want to review the plan so that the work goes the way I want. | 3 | Plan shown as a graph; nothing runs before approval; reject with comment; auto-approve option. |
| US-05 | As a student, I want to see progress in plain language and be able to stop it. | 1 | Plain-language states update live; feed in sentences; Stop works; change request keeps finished work. |
| US-06 | As a student writing a report, I want sources and checked facts so that I can trust the content. | 5, 6 | Every claim cites a quoted source; made-up quotes caught. |
| US-07 | As a student with a programming assignment, I want code that runs and passes tests. | 7, 8 | Code written for coding steps; run and tested in a sandbox; failures sent back; results visible. |
| US-08 | As a student, I want documentation and a final check against my requirements so that I know the work is complete. | 9, 10 | Docs from real code; PASS/PARTIAL/FAIL per requirement with evidence; failed steps redone; zip download. |
| US-09 | As an operator, I want the platform to keep working when cloud keys run out. | 11, 1 | No keys → local model; rate-limited key cools down; recovers from crashes and restarts. |
| US-10 | As an agent developer, I want each agent to see the full brief so that work handed between agents doesn't lose requirements. | 1 | Brief pinned to every task; stale brief triggers a refresh. |
| US-11 | As a reviewer, I want the review to explain where a problem is, not only that there is one. | 10, 1 | Combined judge locates and explains issues; evaluated against the single judge. |
| US-12 | As an administrator, I want to see which model answered each call and why. | 11 | Routing decisions logged with reason and shown on the Models page. |

All acceptance criteria for US-01…US-09 were tested: 31 / 31 pass (`docs/testing/acceptance-testing.md`).
