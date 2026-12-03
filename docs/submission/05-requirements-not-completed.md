# 5. Requirements not completed / not fully implemented

What the platform does **not** do yet, or does only partly. Sources: each member's "Limitations" section
(`docs/members/<n>/README.md`), the testing report (`docs/testing/README.md` §5) and the issues filed while testing
the deployed site (GitHub issues).

## 5.1 Not implemented

| # | Requirement / expectation | Status | Notes |
|---|---|---|---|
| N-01 | Build projects in any technology stack (e.g. React + Django + PostgreSQL) | **Not implemented** | The coding agent builds **Python** projects only (`agents/coding/prompts.py`, 4 Python templates). A brief asking for another stack is built as a Python prototype, and the plan does not yet warn the user (see 5.3). |
| N-02 | Write new test suites for the generated code in JavaScript / TypeScript | Not implemented | Test generation, mutation and fuzzing are Python only; JS projects get static checks and Node's built-in test runner (Member 8). |
| N-03 | Full documentation of JavaScript projects | Partly | Only `package.json` is read for JS; Python is documented in full (Member 9). |
| N-04 | New-account approval by email | Built but switched off | Needs a real SMTP server; the deployed version limits sign-up to `@dau.ac.in` instead. |
| N-05 | Backend on an always-on container host | Changed | The hosted plan (container host + hosted Postgres) did not fit free tiers (RAM); the backend runs on a team laptop behind a Tailscale Funnel address, with the frontend on Vercel. It is reachable only while that laptop is on. |
| N-06 | LoRA fine-tuned model served through Ollama | Partly | Ollama 0.35 no longer loads LoRA adapters; the tuned `qwen3.5:4b` is served through `mlx_lm.server` instead (6/6 answers, `docs/members/11/eval.md`). The deployed version uses cloud models only, so it does not use the tuned model. |

## 5.2 Implemented with known limits

| # | Area | Limit |
|---|---|---|
| L-01 | Local models | With only the local `qwen3.5:9b` the agents work but are slower and weaker (coding 10/18 tasks locally vs 16/18 with cloud models). Cloud keys are the normal setup. |
| L-02 | Unit-test coverage | **91.1 %** line coverage of the backend, not 100 %. Code that needs real local models (benchmark timing, LoRA training) or runs inside the Docker sandbox cannot be measured by unit tests (`docs/testing/unit-testing.md` §4). |
| L-03 | Load | At 50 concurrent users p95 rises to 652 ms (one API worker process); 20 users meets the target (116 ms). |
| L-04 | Research coverage | The research agent finds 65 % of the gold facts with cloud models; facts not in the searchable sources cannot be found (Member 5). |
| L-05 | Verification offline | Without internet the own-search layer finds 5 of 13 contradictions (12 of 13 with the counter-source available) (Member 6). |
| L-06 | Final review granularity | A failing test step marks every requirement that step covers; per-test requirement mapping is not available (Member 10). |
| L-07 | Document loaders | White (invisible) text in uploaded PDFs can still become requirements; kept as a known failing security test (F1). Hidden runs in DOCX files (F2) were fixed on 3 Dec (PR #45). |
| L-08 | Sandbox strength | Containers share the host kernel; gVisor is installed and available (`HMAP_TESTING_RUNTIME=runsc`) but off by default because it is ~30 % slower. |

## 5.3 Issues found while testing the deployed site

Team members tested the live site at the end of the project and reported what they found.

**Fixed before the deadline (GitHub issues, closed by their pull requests):**

| Issue | Area | Fix |
|---|---|---|
| #26 Research stuck on a slow model after one unrelated provider error | Model router, cloud router | A rejection teaches the router a size limit only for real "prompt too large" errors, and the limit expires after 15 minutes (PRs #27, #28). |
| #29 Health check rebuilt every second; stale execution ids on offline workers | API, registry | Health answer cached 5 s, at most 2 s wait on the broker with last known depths as fallback; expired leases clear execution ids (PR #31). |
| #30 Technology choices not extracted as constraints | Document intelligence | "Develop … using React / Django / PostgreSQL" now adds one traced technology constraint per choice (PR #35). |
| Duplicate artifacts when a document task is delivered twice | Document intelligence | Fixed artifact ids per task (PR #34). |

**Still open:**

| Problem | Area | Summary |
|---|---|---|
| Unsupported stack silently built as Python | Planning, review | See N-01. The plan does not warn the user yet, and the final review passed the Python stand-ins. Since #30, the requested technologies are at least recorded as constraints. |
| Empty run blocks and broken table rows in generated docs | Documentation | When the demo command fails, an empty code block is written; claim rewrites can break a Markdown table row. |
| "placeholder … removed" comments counted as stubs; Accept applied twice | Final review | A comment saying a placeholder was removed is read as a placeholder; repeated Accept clicks emit the event again. |
