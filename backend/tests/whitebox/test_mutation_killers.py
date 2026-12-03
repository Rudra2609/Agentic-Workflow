"""Tests added after the first mutation run (docs/testing/mutation-testing.md).

mutmut changed the code in small ways (``<`` to ``<=``, ``and`` to ``or``, a dropped argument) and some of those
"mutants" still passed every test. Each test below pins down one behaviour a surviving mutant had changed, mostly
boundary values: exactly 10 characters, exactly on the rate-limit window, exactly at the grace period."""

import random
from datetime import timedelta

import pytest

from hmap.core.contracts import ExecutionStatus, ProjectState, TaskState
from hmap.core.errors import ErrorCode
from hmap.core.llm import classify as cls
from hmap.core.llm.base import ClassifyQuestion
from hmap.manager import retry
from hmap.manager.config import ManagerConfig
from hmap.manager.executor import NaiveTopologicalExecutor
from hmap.manager.watchdog import ack_timed_out, scan_orphans
from hmap.services.accounts import security as sec
from hmap.services.accounts.ratelimit import RateLimiter

from .test_accounts_whitebox import Clock
from .test_manager_whitebox import NOW, _agent, _exec, _task

# ------------------------------------------------------------------ password policy boundaries

NAME_MSG = "Don't include your name or email address in the password."


def test_password_length_boundaries() -> None:
    assert sec.password_problem("Abcdefg9!") is not None             # 9 characters: too short
    assert sec.password_problem("Abcdefg10!") is None                # exactly 10: allowed
    assert sec.password_problem("Ab1!" * 64) is None                 # exactly 256: allowed
    assert sec.password_problem("Ab1!" * 64 + "e") == "Use at most 256 characters."


def test_password_distinct_character_boundary() -> None:
    assert sec.password_problem("Aa1!Aa1!Aa") == "Use a less repetitive password."   # 3 distinct (case-folded)
    assert sec.password_problem("Ab1!Ab1!Ab") is None                                 # exactly 4 distinct


def test_password_name_and_email_boundaries() -> None:
    assert sec.password_problem("X-tirt-lantern1", email="tirt@example.test") == NAME_MSG   # 4-letter local part
    assert sec.password_problem("X-sam-lantern-1", email="sam@example.test") is None         # 3 letters: ignored
    assert sec.password_problem("X-ravi-lantern1", name="Ravi") == NAME_MSG                  # 4-letter name
    assert sec.password_problem("X-xxxx-lantern-7") is None        # no email / name given: nothing to compare


@pytest.mark.parametrize("common", ["Password123!", "Password@123", "P@ssw0rd123",
                                    "Welcome123!", "Qwerty123!", "Admin@12345", "LetMeIn123!", "ILoveYou12!",
                                    "Abc@123456", "Test@12345"])
def test_every_common_password_is_refused_in_any_case(common: str) -> None:
    assert sec.password_problem(common) == "This password is too common."


def test_hash_format_and_token_sizes() -> None:
    _, n, r, p, salt, digest = sec.hash_password("blue-otter-lantern").split("$")
    assert (int(n), int(r), int(p)) == (sec.SCRYPT_N, sec.SCRYPT_R, sec.SCRYPT_P)
    assert len(sec._unb64(salt)) == 16 and len(sec._unb64(digest)) == 32
    assert "=" not in salt + digest                                  # padding stripped
    for size in (1, 2, 3, 4, 5, 16, 17):                             # every padding length round-trips
        data = bytes(range(size))
        assert sec._unb64(sec._b64(data)) == data
    assert len(sec.new_token()) == 43                                # 32 random bytes, URL-safe base64
    assert sec.valid_email("a@" + "b" * 247 + ".test")               # exactly 254 characters
    assert not sec.valid_email("a@" + "b" * 248 + ".test")           # 255


# ------------------------------------------------------------------ rate limiter boundaries


def test_hit_exactly_one_window_old_no_longer_counts() -> None:
    clock = Clock()
    rl = RateLimiter(limit=1, window_s=60, clock=clock)
    assert rl.allow("ip")
    clock.now += 60                                                  # exactly the window later
    assert rl.allow("ip")


def test_retry_after_uses_the_oldest_hit_and_is_at_least_one_second() -> None:
    clock = Clock()
    rl = RateLimiter(limit=5, window_s=60, clock=clock)
    rl.allow("ip")
    clock.now += 30
    rl.allow("ip")
    assert rl.retry_after("ip") == 31                                # from the first hit, not the second
    clock.now += 29.5
    assert rl.retry_after("ip") == 1
    rl.reset("never-seen")                                           # resetting an unknown key is fine


def test_cleanup_starts_only_above_10000_keys_and_keeps_active_ones() -> None:
    clock = Clock()
    rl = RateLimiter(limit=1, window_s=10, clock=clock)
    for i in range(9_999):
        rl.allow(f"old{i}")
    clock.now += 10                                                  # old keys are exactly one window old
    rl.allow("active")
    assert len(rl._hits) == 10_000                                   # 10 000 keys: no cleanup yet
    rl.allow("another")                                              # 10 001: cleanup runs
    assert set(rl._hits) == {"active", "another"}


# ------------------------------------------------------------------ manager boundaries


def test_ack_deadline_reached_exactly_counts_as_timed_out() -> None:
    e = _exec("e", ExecutionStatus.PENDING, lease=NOW)
    assert ack_timed_out([e], NOW) == [e]


def test_abandoned_exactly_at_the_end_of_the_grace_period() -> None:
    e = _exec("e", orphaned=NOW - timedelta(seconds=15))
    scan = scan_orphans([e], {"a1": _agent()}, NOW, timedelta(seconds=15))
    assert scan.abandoned == [e]


def test_blocked_needs_a_second_pass_when_dependants_come_first() -> None:
    tasks = [_task("c", TaskState.CREATED, ("b",)), _task("b", TaskState.CREATED, ("a",)), _task("a", TaskState.FAILED),
             _task("done", TaskState.COMPLETED, ("a",))]               # not CREATED: never marked blocked
    assert NaiveTopologicalExecutor().blocked(tasks) == {"b": ["a"], "c": ["b"]}


def test_a_failure_with_work_still_running_is_not_yet_a_failed_project() -> None:
    tasks = [_task("a", TaskState.FAILED), _task("b", TaskState.RUNNING)]
    assert NaiveTopologicalExecutor().outcome(tasks) is None
    assert NaiveTopologicalExecutor().outcome([_task("a", TaskState.FAILED)]) == ProjectState.FAILED


def test_cycle_error_message() -> None:
    from hmap.core.contracts import TaskGraph
    from hmap.core.contracts.domain import PlanTask

    graph = TaskGraph.model_construct(project_id="p", tasks=[
        PlanTask(id="a", title="A", agent_capability="x", depends_on=["a"])])
    with pytest.raises(ValueError, match=r"^dependency cycle$"):
        NaiveTopologicalExecutor().order(graph)


def test_decide_passes_the_agents_opinion_and_the_requested_delay() -> None:
    cfg, rng = ManagerConfig(), random.Random(0)
    assert retry.decide(ErrorCode.TIMEOUT, retries_used=0, config=cfg, rng=rng,
                        agent_says_retryable=False).action == retry.FailureAction.FAIL
    assert retry.decide(ErrorCode.TIMEOUT, retries_used=0, config=cfg, rng=rng,
                        requested_delay_s=500.0).delay_s == 500.0


def test_backoff_without_a_requested_delay_keeps_a_small_step() -> None:
    cfg = ManagerConfig(retry_delays_s=(0.5,), retry_jitter=0.0)
    assert retry.backoff_delay(0, cfg, random.Random(0)) == 0.5


# ------------------------------------------------------------------ classify


def test_false_and_bool_answers_map_to_exact_lowercase_options() -> None:
    q = [ClassifyQuestion(name="ok", kind="bool")]
    model = cls.build_schema(q)
    parsed = model.model_validate({"ok": {"answer": False, "confidence": 0.75}})
    (answer,) = cls.to_answers(parsed, q)
    assert answer.answer == "no" and answer.probabilities == {"no": 0.75, "yes": 0.25}
    parsed = model.model_validate({"ok": {"answer": "yes", "confidence": 0.123456}})
    assert cls.to_answers(parsed, q)[0].probabilities == {"yes": 0.1235, "no": 0.8765}   # rounded to 4 places


def test_confidence_is_not_clamped_for_booleans_and_extra_keys_are_ignored() -> None:
    model = cls.build_schema([ClassifyQuestion(name="ok", kind="bool")])
    parsed = model.model_validate({"ok": {"answer": "yes", "confidence": True, "why": "x"}, "extra": 1})
    assert parsed.model_dump(by_alias=True)["ok"]["confidence"] == 1.0
    with pytest.raises(cls.LLMConfigError, match=r"^classify needs at least one question$"):
        cls.build_schema([])


@pytest.mark.parametrize(("password", "missing"), [
    ("Abcdefghij!", "number"), ("abcdefgh1!", "uppercase letter"), ("ABCDEFGH1!", "lowercase letter"),
    ("Abcdefgh12", "special character"),
])
def test_each_character_rule_is_enforced_on_its_own(password: str, missing: str) -> None:
    """Each password has everything except one kind of character (3 Dec rules)."""
    problem = sec.password_problem(password)
    assert problem is not None and missing in problem
