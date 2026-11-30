# Backend coverage report (2026-11-30)

Command: `make coverage` (`pytest -m 'not slow' --cov`, branch coverage on). 1,754 tests passed (plus the 4 full-stack tests run on their own), 1 skipped, 2 expected failures (xfail: Member 6's open findings F1, F2). Infrastructure (Postgres + RabbitMQ) was running, so the integration tests ran too.

| | Total | Covered | Coverage |
|---|---|---|---|
| Statements | 28,798 | 26,241 | **91.1 %** |
| Branches | 8,298 | 6,858 | **82.6 %** |
| Combined (coverage.py) | | | **89.2 %** |

## By package

| Package | Statements | Statement % | Branch % |
|---|---|---|---|
| `agents/docgen` | 3,109 | 92.7 % | 85.7 % |
| `agents/refine` | 2,267 | 89.8 % | 75.1 % |
| `agents/testing` | 2,230 | 82.9 % | 73.5 % |
| `agents/coding` | 2,116 | 91.9 % | 82.0 % |
| `agents/models` | 1,927 | 70.7 % | 64.3 % |
| `agents/research` | 1,834 | 93.5 % | 86.0 % |
| `agents/review` | 1,631 | 92.2 % | 84.2 % |
| `agents/planning` | 1,582 | 92.1 % | 81.8 % |
| `manager` | 1,568 | 95.9 % | 88.2 % |
| `core/llm` | 1,495 | 97.7 % | 93.5 % |
| `agents/doc_intel` | 1,477 | 97.4 % | 92.4 % |
| `core` | 1,129 | 93.4 % | 84.7 % |
| `core/bus` | 1,020 | 93.0 % | 80.2 % |
| `core/runtime` | 937 | 89.8 % | 84.6 % |
| `agents/verify` | 892 | 94.6 % | 84.5 % |
| `core/contracts` | 747 | 100.0 % | 98.1 % |
| `api/routers` | 498 | 93.6 % | 85.7 % |
| `services/accounts` | 406 | 94.8 % | 81.2 % |
| `agents/pipeline` | 336 | 94.9 % | 83.3 % |
| `obs` | 299 | 88.3 % | 76.8 % |
| `services/artifact` | 250 | 95.2 % | 89.1 % |
| `agents/ops` | 222 | 91.4 % | 82.9 % |
| `api` | 176 | 97.2 % | 82.4 % |
| `db` | 173 | 87.9 % | 65.6 % |
| `services/registry` | 133 | 100.0 % | 100.0 % |
| `system.py` | 130 | 87.7 % | 77.8 % |
| `agents/stubs` | 110 | 96.4 % | 100.0 % |
| `services/context` | 103 | 100.0 % | 100.0 % |
| `__init__.py` | 1 | 100.0 % | — |

## Files at 100 % statement and branch coverage (92 of 310)

`__init__.py`, `agents/coding/model.py`, `agents/coding/plugin.py`, `agents/coding/templates/__init__.py`, `agents/doc_intel/agent.py`, `agents/doc_intel/cache.py`, `agents/doc_intel/chunking.py`, `agents/doc_intel/extract/llm.py`, `agents/doc_intel/model.py`, `agents/doc_intel/structure.py`, `agents/docgen/model.py`, `agents/docgen/plugin.py`, `agents/models/backends/__init__.py`, `agents/models/model.py`, `agents/models/plugin.py`, `agents/ops/plugin.py`, `agents/planning/skeleton.py`, `agents/planning/templates.py`, `agents/refine/__init__.py`, `agents/refine/adapters/__init__.py`, `agents/refine/critics/__init__.py`, `agents/refine/critics/programmatic.py`, `agents/refine/revisers/__init__.py`, `agents/research/model.py`, `agents/research/providers/__init__.py`, `agents/research/providers/local.py`, `agents/review/checks/__init__.py`, `agents/review/checks/deliverables.py`, `agents/review/checks/placeholder.py`, `agents/review/checks/stub.py`, `agents/review/checks/tests.py`, `agents/review/checks/verification.py`, `agents/review/model.py`, `agents/review/plugin.py`, `agents/review/stop.py`, `agents/stubs/plugin.py`, `agents/testing/plugin.py`, `agents/testing/refine_loop.py`, `agents/testing/stages/integration.py`, `agents/verify/mechanical.py`, `agents/verify/model.py`, `agents/verify/plugin.py`, `api/app.py`, `core/bus/__init__.py`, `core/bus/base.py`, `core/bus/stores.py`, `core/bus/topics.py`, `core/contracts/__init__.py`, `core/contracts/capabilities.py`, `core/contracts/common.py`, `core/contracts/domain.py`, `core/contracts/events.py`, `core/contracts/examples.py`, `core/contracts/export.py`, `core/contracts/messages.py`, `core/contracts/states.py`, `core/ids.py`, `core/llm/__init__.py`, `core/llm/base.py`, `core/llm/cache.py`, `core/llm/classify.py`, `core/llm/errors.py`, `core/llm/fake.py`, `core/llm/providers/__init__.py`, `core/llm/providers/base.py`, `core/runtime/lifecycle.py`, `db/__init__.py`, `db/tables.py`, `manager/__init__.py`, `manager/assignment.py`, `manager/brief.py`, `manager/config.py`, `manager/executor.py`, `manager/hooks.py`, `manager/records.py`, `manager/retry.py`, `manager/transitions.py`, `manager/watchdog.py`, `obs/__init__.py`, `services/accounts/base.py`, `services/accounts/pg.py`, `services/accounts/ratelimit.py`, `services/accounts/security.py`, `services/artifact/base.py`, `services/artifact/memory.py`, `services/artifact/pg_meta.py`, `services/context/base.py`, `services/context/memory.py`, `services/context/pg.py`, `services/registry/base.py`, `services/registry/memory.py`, `services/registry/pg.py`

## Lowest files (where the remaining gap is)

| File | Statements | Missed | Statement coverage |
|---|---|---|---|
| `agents/models/bench/run.py` | 48 | 48 | 0.0 % |
| `agents/models/bench/speed.py` | 71 | 71 | 0.0 % |
| `agents/models/warmup.py` | 47 | 47 | 0.0 % |
| `agents/testing/sandbox/stages.py` | 139 | 139 | 0.0 % |
| `agents/models/finetune/train.py` | 71 | 39 | 45.1 % |
| `agents/models/finetune/eval.py` | 98 | 48 | 51.0 % |
| `agents/models/store.py` | 108 | 41 | 62.0 % |
| `agents/models/bench/sets.py` | 77 | 29 | 62.3 % |
| `agents/refine/diff.py` | 51 | 19 | 62.7 % |
| `agents/coding/review_hook.py` | 66 | 22 | 66.7 % |
| `agents/models/backends/local.py` | 82 | 22 | 73.2 % |
| `core/runtime/host.py` | 219 | 57 | 74.0 % |

The HTML report with every line marked is generated by `make coverage` into `reports/coverage-backend/index.html` (not committed: it is ~300 generated files).
