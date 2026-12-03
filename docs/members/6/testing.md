# Testing — Member 6 (Sprint 6, item 6.12)

All tests run offline with the `fake` model or the replay cache; integration tests run when `make infra-up` is up
and skip (with the reason) otherwise.

```bash
cd backend
uv run pytest tests/verify -q                       # 69 tests: verification + security (+1 integration)
uv run pytest tests/verify/security -q              # the security suite alone (also run by scripts/security_check.sh)
uv run python -m tests.verify.eval.run_eval         # the benchmark (replay), see eval.md
```

| File | What | Kind |
|---|---|---|
| `tests/verify/test_layers.py` | atomizer vs 25 gold splits; L1 on every benchmark item (15/15 fake quotes, 0 false fails) and each failure reason; L2 both orders, unsure, number guard, rules fallback; L3 own queries + cited pages excluded; L4 signals, rules and model; **every decision-table row**; roll-up; follow-up questions | unit (fake model) |
| `tests/verify/test_agent_api.py` | the agent on the in-memory bus: a tampered quote → UNSUPPORTED with reason; verification.completed; **one follow-up round** (research with `follow_up_of` + re-check depending on it) and **no third round**; the API (runs, detail with evidence, table, "request more research"), ownership (404 for another user); no report → "nothing to verify"; injected failure → retry; **idempotent redelivery** (same artifacts) | integration in memory |
| `tests/verify/test_integration_real.py` | the same on **RabbitMQ + Postgres**; a forged message on the real broker is refused and lands in `security_audit` | integration (infra) |
| `tests/verify/security/test_security_layer.py` | keyring file 0600 + shared; env keyring; token issue / expiry / wrong agent / retired key / revoke; signed envelopes (changed payload, other sender, unsigned); signer renewal at half-life and after rotation; on the bus: seeded tokens keep agents working; **5 forgery kinds refused + audited** (unsigned, unregistered sender, other capability, impersonating heartbeat, agent sending a command, changed in transit); commands only from the Manager; **rotation while a task runs, then retire, then revoke**; audit-only mode | unit + in memory |
| `tests/verify/security/test_injection.py` | the injection regression suite (design §7, security-report §3); known findings F1–F3 are `xfail(strict)` | in memory |
| `tests/verify/security/test_limits_and_secrets.py` | upload bytes must match the type (415); write rate limit (429, per client); other user's project / artifacts hidden, anonymous 401; oversized message refused; **every listener binds 127.0.0.1** (compose, scripts, Makefile, Next.js, metrics); **no key, agent secret or token** in logs, events, the agents page, bus messages or artifacts | in memory + static |
| `frontend/src/features/verify/*.test.ts(x)` | logic (sorting, layer lines, event key, excerpt); the panel (flagged first, layer lines, quote next to the saved page, "request more research") | vitest |

Changed Member 1 tests: `tests/db/test_migrations.py` (migration 006 indexes), the contract snapshot
`tests/contracts/snapshots/Envelope.schema.json` (additive `auth`). The whole backend suite: 1032 passed with infra
(2026-10-18), no regressions.

Demos: `scripts/demo_sprint_6.sh` (memory, and on RabbitMQ + Postgres with agents in their own process when infra is
up), `scripts/demo_chaos.sh` (3 rounds on `make demo`).

---

## White-Box & Mutation Testing (Member 6 Verification & Security)

- **Mutation Testing Report:** See [`mutation-testing.md`](mutation-testing.md) and [`docs/testing/mutation testing/Member 6 - Om Sutariya/`](../../testing/mutation%20testing/Member%206%20-%20Om%20Sutariya/).
- **White-Box Evidence Folder:** See [`docs/testing/whitebox testing/Member 6 - Om Sutariya/`](../../testing/whitebox%20testing/Member%206%20-%20Om%20Sutariya/).

| Suite / Scope | Command | Latest Observed Result | Coverage |
|---|---|---|---|
| **Member 6 White-Box + Killers** (`test_layers.py` + `test_verify_whitebox.py` + `test_verify_mutation_killers.py`) | `uv run pytest tests/verify/test_layers.py tests/verify/test_verify_whitebox.py tests/verify/test_verify_mutation_killers.py -q --cov=hmap.agents.verify --cov-branch` | **65 passed** in 7.97s (`12` white-box + `21` mutation-killer items added) | **100%** statements (`892/892`), **100%** branches (`200/200`) across all 14 `hmap.agents.verify` modules |
| **Member 6 AST Mutation Testing** (`hmap.agents.verify.*`, 13 logic modules) | Windows AST `MetaPathFinder` engine (`908` mutants across 4 iterative waves) | **811 / 908 killed+timeout (`89.3%`)** (`805` killed, `6` timeout, `97` survived — up from `46.3%` in Run 1) | `100.0%` on `claims`, `mechanical`, `entail`, `independent`, `model`; `100%` non-equiv on `textual` |
| **Full Member 6 Non-Integration** (`tests/verify -m "not integration"`) on Windows | `uv run pytest tests/verify -m "not integration" -q` | **95 passed, 5 failed, 1 deselected, 1 xfailed** in 77.01s | All 5 failures are Windows-only OS incompatibilities in shared `LocalFSArtifactStore` / POSIX `0o600` (see below) |
| **Backend Test Collection & Static Checks** | `pytest --collect-only -q`, `ruff check`, `mypy src/hmap/agents/verify` | **1,881 tests collected** (`1,848` prior + `33` Member 6 tests); `ruff` `0` issues; `mypy` `0` issues (15 files) | Baseline repo snapshot (`docs/testing/`): `1,754` backend tests at `91.1%` stmts / `82.6%` branches |
| **Frontend Vitest Suite** | `cd frontend && npm run test:coverage` | **35 test files passed, 230 passed** in 4.23s | Overall: `71.28%` Stmts / `61.08%` Branch; `features/verify`: `74.26%` Stmts (`VerifyPanel.tsx` `85.91%`, `logic.ts` `92.85%`) |

### Windows Environment Findings (Observed, Non-Member-6 Root Causes)

1. **`LocalFSArtifactStore.write_once` on Windows NTFS (`backend/src/hmap/services/artifact/local.py:44-56`):** Marks `path` read-only (`0o444`) while a hardlinked `tmp` path still exists, then calls `tmp.unlink()`. On Windows NTFS both hardlinks share the read-only attribute, causing `PermissionError: [WinError 5] Access is denied` on every `LocalFSArtifactStore.put()` (accounting for 4 of the 5 Windows failures in `tests/verify`). Member 6 white-box tests use `HmapSystem.in_memory()` (`InMemoryArtifactStore`) for cross-platform determinism without modifying Member 1's artifact service.
2. **POSIX Keyring Mode (`backend/tests/verify/security/test_security_layer.py::test_keyring_file_is_private_and_shared`):** Asserts `stat.S_IMODE(...) == 0o600` (`384`), which returns `0o666` (`438`) on Windows without POSIX permission bits.
3. **`mutmut 3.8.1` on Windows:** Calls `os.fork()`, which is POSIX-only; Member 6 mutation testing ran via an equivalent single-site AST `MetaPathFinder` engine across identical operator categories in isolated child subprocesses.

