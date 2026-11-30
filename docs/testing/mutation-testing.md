# Mutation testing

**Tool:** [mutmut](https://github.com/boxed/mutmut) 3.8.1. Configuration is in `[tool.mutmut]` in `backend/pyproject.toml`.
**Run:** `make mutation`. It takes about 30 seconds for 470 mutants.
**Date:** 2026-11-27; re-run on 2026-11-30 (§3).

## 1. What mutation testing checks

Coverage only shows that a line *ran* during the tests. Mutation testing checks that the tests would *notice* if that line were wrong.

mutmut makes hundreds of small changes ("mutants") to the code, one at a time. For example, it changes `<` to `<=`, `and` to `or`, `True` to `False`, drops an argument or changes a string. It then runs the unit tests against each changed version:

- **Killed:** a test failed. The tests caught the change, which is good.
- **Survived:** every test still passed. Either a behaviour is untested, or the change makes no difference (an *equivalent* mutant).
- **Mutation score:** (killed + timed out) ÷ all mutants.

## 2. Which code was mutated

These are the platform's decision modules: a wrong `<` in any of them would silently change what happens to a user's project or account.

| Module | What it decides |
|---|---|
| `manager/retry.py` | Whether a failed task is retried, failed, blocked or dead-lettered, and how long to wait |
| `manager/executor.py` | The order tasks run in, which tasks are blocked, and when a project is finished |
| `manager/watchdog.py` | When an agent's task is timed out or abandoned |
| `services/accounts/security.py` | Password hashing, the password policy, email checks and tokens |
| `services/accounts/ratelimit.py` | When login and registration attempts are refused (brute-force protection) |
| `core/llm/classify.py` | Turning a model's loose answer into one allowed option with a confidence |

The tests run against each mutant are `tests/whitebox/`, `tests/manager/`, `tests/services/` and `tests/core/llm/`.

## 3. Results

| Module | Mutants | Survived (run 1) | Score (run 1) | Survived (run 2) | **Score (run 2)** |
|---|---|---|---|---|---|
| `manager/retry.py` | 55 | 5 | 90.9 % | 0 | **100 %** |
| `services/accounts/ratelimit.py` | 40 | 9 | 77.5 % | 0 | **100 %** |
| `manager/executor.py` | 47 | 6 | 87.2 % | 1 | **97.9 %** |
| `manager/watchdog.py` | 44 | 3 | 93.2 % | 1 | **97.7 %** |
| `services/accounts/security.py` | 126 | 32 | 74.6 % | 4 | **96.8 %** |
| `core/llm/classify.py` | 158 | 28 | 82.3 % | 20 | **87.3 %** |
| **Total** | **470** | **83** | **82.3 %** | **26** | **94.5 %** |

- **Run 1** used the existing unit tests and the new white-box tests.
- **Run 2** came after adding `backend/tests/whitebox/test_mutation_killers.py`.
- One mutant timed out in both runs (an endless loop in `executor.blocked`); a timeout counts as killed.
- **Re-run on 2026-11-30**, after `core/llm/classify.py` gained two lines for the Decider (commit "LLM: Decider client"): **471 mutants** (classify now 159), 444 killed, 1 timeout, **26 survived: score 94.5 %**, the same as run 2. The survivors are the same ones; the list is in [`results/mutation-survivors.txt`](results/mutation-survivors.txt).

## 4. What the surviving mutants taught us (run 1 → run 2)

Most survivors in run 1 were **boundary values** that no test checked exactly. One test was added per behaviour:

| Surviving mutant (example) | Missing test | Added test |
|---|---|---|
| `len(password) < 10` → `<= 10` | A password of exactly 10 characters | `test_password_length_boundaries` |
| `len(set(lowered)) < 4` → `< 5` | Exactly 4 different characters | `test_password_distinct_character_boundary` |
| `len(local) >= 4` → `> 4` | A 4-letter email name inside the password | `test_password_name_and_email_boundaries` |
| `"qwertyuiop"` → `"QWERTYUIOP"` in the common list | Each common password individually | `test_every_common_password_is_refused_in_any_case` |
| `hits[0] <= now - window` → `<` | A hit exactly one window old | `test_hit_exactly_one_window_old_no_longer_counts` |
| `len(self._hits) > 10_000` → `>= 10_000` | Exactly 10 000 keys | `test_cleanup_starts_only_above_10000_keys_and_keeps_active_ones` |
| `hits[0]` → `hits[1]` in `retry_after` | Two hits, wait time from the oldest | `test_retry_after_uses_the_oldest_hit_and_is_at_least_one_second` |
| `lease_until <= now` → `<` | An ack deadline reached exactly | `test_ack_deadline_reached_exactly_counts_as_timed_out` |
| `now - orphaned_at >= grace` → `>` | Exactly at the end of the grace period | `test_abandoned_exactly_at_the_end_of_the_grace_period` |
| `all(...) and any(...)` → `or` in `outcome` | A failed task while another is still running | `test_a_failure_with_work_still_running_is_not_yet_a_failed_project` |
| `should_retry(c, agent_says_retryable)` → `should_retry(c, None)` | The agent's own "not retryable" | `test_decide_passes_the_agents_opinion_and_the_requested_delay` |
| `requested_s or 0.0` → `or 1.0` | A delay step under 1 second | `test_backoff_without_a_requested_delay_keeps_a_small_step` |
| `round(confidence, 4)` → `5` | The rounding of probabilities | `test_false_and_bool_answers_map_to_exact_lowercase_options` |

## 5. The 26 mutants that still survive

The full list is in [`results/mutation-survivors.txt`](results/mutation-survivors.txt). We reviewed each one. 24 are **equivalent**: the program behaves the same, so no test can kill them.

- **`classify.build_messages` (8):** changes to the prompt wording sent to the model, such as `"State:"` → `"XXState:XX"`. The prompt text is not a behaviour of the code. The recorded-answer tests cover the model side.
- **`classify.build_schema` (9):** renaming the internal Pydantic model, or removing `extra="ignore"`, which is already Pydantic's default.
- **`classify._canonical` (2):** `"yes"` → `"YES"`. The very next line looks the answer up case-insensitively, so it becomes `"yes"` again.
- **`classify._clamp` (1):** `and` → `or`. The only values that reach the changed branch are strings, which then fail float validation exactly as before.
- **`security._b64` / `_unb64` (3):** different padding characters. Python's base64 decoder ignores extra padding, so every value still round-trips (tested for 1–17 bytes).
- **`security.new_token` (1):** `token_urlsafe(32)` → `token_urlsafe(None)`. `None` means the default, which is 32.
- **`watchdog.agent_vouches` (1):** `if e.agent_id` → `if e.agent_id or True`. `agents.get(None)` returns `None` either way.

The other 2 are in `executor.blocked`: `changed = False` → `None` (falsy, so equivalent) and → `True`. The `True` version loops forever. mutmut counts it as survived because the only test that reaches it stops at the first pass in mutmut's per-test selection. Run on its own, the test suite does hang on this mutant, so the behaviour is protected.

## 6. How to repeat

```bash
cd backend
uv run --with mutmut mutmut run        # mutate and test (~30 s)
uv run --with mutmut mutmut results    # list surviving mutants
uv run --with mutmut mutmut show <id>  # the diff of one mutant
```

mutmut works in `backend/mutants/`, which is git-ignored.
