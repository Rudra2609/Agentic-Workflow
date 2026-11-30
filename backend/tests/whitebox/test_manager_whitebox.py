"""White-box tests: the Manager's pure decision code (config validation, retry policy, watchdog, executor).

These functions decide what happens to a failed or abandoned task, so every branch is exercised directly."""

import random
from datetime import UTC, datetime, timedelta

import pytest

from hmap.core.contracts import AgentState, ExecutionStatus, ProjectState, TaskGraph, TaskState
from hmap.core.contracts.domain import PlanTask
from hmap.core.errors import ErrorCode
from hmap.manager import retry
from hmap.manager.config import ManagerConfig
from hmap.manager.executor import NaiveTopologicalExecutor
from hmap.manager.records import ExecutionRecord, TaskRecord
from hmap.manager.watchdog import ack_timed_out, agent_gone, agent_vouches, scan_orphans
from hmap.services.registry.base import AgentRecord

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)

# ------------------------------------------------------------------ config.py


def test_config_defaults_are_valid() -> None:
    cfg = ManagerConfig()
    assert cfg.max_retries == 3 and cfg.retry_delays_s


@pytest.mark.parametrize("kwargs", [
    {"retry_delays_s": ()},                      # branch: empty delays
    {"max_retries": -1}, {"retry_jitter": -0.1}, {"ack_timeout_s": 0}, {"offline_grace_s": -1},
])
def test_config_rejects_invalid_values(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        ManagerConfig(**kwargs)


# ------------------------------------------------------------------ retry.py


def test_to_code_maps_unknown_codes_to_internal_agent() -> None:
    assert retry.to_code("TIMEOUT") == ErrorCode.TIMEOUT
    assert retry.to_code("NOT_A_REAL_CODE") == ErrorCode.INTERNAL_AGENT   # branch: except ValueError


def test_never_retry_and_blocking_codes_are_not_retried() -> None:
    assert not retry.should_retry(ErrorCode.INVALID_TASK, agent_says_retryable=True)
    assert not retry.should_retry(ErrorCode.MISSING_CONTEXT)


def test_should_retry_uses_the_taxonomy_unless_the_agent_says_otherwise() -> None:
    assert retry.should_retry(ErrorCode.TIMEOUT)                                   # taxonomy: retryable
    assert not retry.should_retry(ErrorCode.TIMEOUT, agent_says_retryable=False)  # agent overrides
    assert retry.should_retry(ErrorCode.INTERNAL_AGENT, agent_says_retryable=True)


def test_backoff_delay_steps_jitter_and_requested_delay() -> None:
    cfg = ManagerConfig(retry_delays_s=(5.0, 30.0), retry_jitter=0.1)
    rng = random.Random(1)
    assert 5.0 <= retry.backoff_delay(0, cfg, rng) <= 5.5
    assert 30.0 <= retry.backoff_delay(9, cfg, rng) <= 33.0         # index past the end uses the last step
    assert retry.backoff_delay(0, cfg, rng, requested_s=100.0) == 100.0   # a larger Retry-After wins


@pytest.mark.parametrize(("code", "used", "action"), [
    (ErrorCode.DEPENDENCY, 0, retry.FailureAction.BLOCK),
    (ErrorCode.WRONG_RESULT, 0, retry.FailureAction.FAIL),
    (ErrorCode.TIMEOUT, 3, retry.FailureAction.DEAD_LETTER),
    (ErrorCode.TIMEOUT, 0, retry.FailureAction.RETRY),
])
def test_decide_every_action(code: ErrorCode, used: int, action: retry.FailureAction) -> None:
    decision = retry.decide(code, retries_used=used, config=ManagerConfig(), rng=random.Random(0))
    assert decision.action == action
    assert (decision.delay_s > 0) == (action == retry.FailureAction.RETRY)


# ------------------------------------------------------------------ watchdog.py


def _exec(eid: str, status: ExecutionStatus = ExecutionStatus.ACTIVE, *, agent: str | None = "a1",
          lease: datetime | None = None, orphaned: datetime | None = None) -> ExecutionRecord:
    return ExecutionRecord(execution_id=eid, task_id="t", attempt=1, status=status, agent_id=agent,
                           lease_until=lease, orphaned_at=orphaned, created_at=NOW, updated_at=NOW)


def _agent(state: AgentState = AgentState.AVAILABLE, running: tuple[str, ...] = ()) -> AgentRecord:
    return AgentRecord(agent_id="a1", plugin="p", capabilities=["x"], protocol_version="1.0", state=state,
                       max_slots=1, available_slots=1, current_execution_ids=list(running), lease_until=NOW,
                       last_heartbeat=NOW)


def test_ack_timeout_only_for_pending_with_an_expired_lease() -> None:
    late = _exec("e1", ExecutionStatus.PENDING, lease=NOW - timedelta(seconds=1))
    fresh = _exec("e2", ExecutionStatus.PENDING, lease=NOW + timedelta(seconds=30))
    no_lease = _exec("e3", ExecutionStatus.PENDING)
    active = _exec("e4", lease=NOW - timedelta(seconds=1))
    assert ack_timed_out([late, fresh, no_lease, active], NOW) == [late]


def test_agent_gone_branches() -> None:
    assert not agent_gone(None, {})                                   # branch: no agent assigned
    assert agent_gone("a1", {})                                       # deregistered
    assert agent_gone("a1", {"a1": _agent(AgentState.OFFLINE)})       # offline
    assert not agent_gone("a1", {"a1": _agent()})


def test_scan_orphans_every_outcome() -> None:
    grace = timedelta(seconds=15)
    done = _exec("done", ExecutionStatus.SUCCEEDED)                                   # branch: not in flight
    new = _exec("new")                                                                # agent just went away
    back = _exec("back", orphaned=NOW - timedelta(seconds=5))                         # agent came back
    waiting = _exec("wait", orphaned=NOW - timedelta(seconds=5))                      # still in grace
    gone = _exec("gone", orphaned=NOW - timedelta(seconds=20))                        # grace over
    agents_offline = {"a1": _agent(AgentState.OFFLINE)}
    scan = scan_orphans([done, new, waiting, gone], agents_offline, NOW, grace)
    assert [e.execution_id for e in scan.newly_orphaned] == ["new"]
    assert [e.execution_id for e in scan.abandoned] == ["gone"]
    assert scan.recovered == []
    scan = scan_orphans([back], {"a1": _agent(running=("back",))}, NOW, grace)
    assert [e.execution_id for e in scan.recovered] == ["back"]
    assert not agent_vouches(_exec("x", agent=None), {})
    # branch: not orphaned and the agent is still live -> nothing to do
    healthy = scan_orphans([_exec("ok")], {"a1": _agent(running=("ok",))}, NOW, grace)
    assert healthy.newly_orphaned == healthy.abandoned == healthy.recovered == []


# ------------------------------------------------------------------ executor.py


def _task(tid: str, state: TaskState, deps: tuple[str, ...] = ()) -> TaskRecord:
    return TaskRecord(task_id=tid, project_id="p", capability="x", objective="o", depends_on=list(deps),
                      state=state, created_at=NOW, updated_at=NOW)


def test_order_is_topological() -> None:
    graph = TaskGraph(project_id="p", tasks=[
        PlanTask(id="c", title="C", agent_capability="x", depends_on=["a", "b"]),
        PlanTask(id="a", title="A", agent_capability="x"),
        PlanTask(id="b", title="B", agent_capability="x", depends_on=["a"]),
    ])
    assert NaiveTopologicalExecutor().order(graph) == ["a", "b", "c"]


def test_order_raises_on_a_cycle_that_skipped_validation() -> None:
    # branch: defensive "dependency cycle" (TaskGraph normally rejects cycles, so build one without validation)
    tasks = [PlanTask(id="a", title="A", agent_capability="x", depends_on=["b"]),
             PlanTask(id="b", title="B", agent_capability="x", depends_on=["a"])]
    graph = TaskGraph.model_construct(project_id="p", tasks=tasks)
    with pytest.raises(ValueError, match="cycle"):
        NaiveTopologicalExecutor().order(graph)


def test_outcome_branches() -> None:
    ex = NaiveTopologicalExecutor()
    assert ex.outcome([]) is None                                                   # branch: no tasks
    assert ex.outcome([_task("a", TaskState.COMPLETED)]) == ProjectState.COMPLETED
    assert ex.outcome([_task("a", TaskState.FAILED), _task("b", TaskState.BLOCKED, ("a",))]) == ProjectState.FAILED
    assert ex.outcome([_task("a", TaskState.COMPLETED), _task("b", TaskState.CREATED)]) is None


def test_blocked_propagates_transitively() -> None:
    tasks = [_task("a", TaskState.FAILED), _task("b", TaskState.CREATED, ("a",)), _task("c", TaskState.CREATED, ("b",)),
             _task("d", TaskState.CREATED)]                                    # d has no bad dependency
    assert NaiveTopologicalExecutor().blocked(tasks) == {"b": ["a"], "c": ["b"]}


def test_ready_needs_completed_dependencies_and_no_pending_approval() -> None:
    a = _task("a", TaskState.COMPLETED)
    b = _task("b", TaskState.CREATED, ("a",))
    c = _task("c", TaskState.CREATED, ("b",))
    d = _task("d", TaskState.CREATED).model_copy(update={"needs_approval": True})
    e = _task("e", TaskState.CREATED, ("missing",))
    assert NaiveTopologicalExecutor().ready([a, b, c, d, e]) == ["b"]
