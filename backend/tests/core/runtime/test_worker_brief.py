"""The worker's side of the shared project brief (29 Nov): ``context.request`` and rebase on a stale brief."""

from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest

from hmap.core.brief import brief_content, brief_context_id, build_brief
from hmap.core.contracts import ContextRef, TaskAssign, TaskResult, make_envelope
from hmap.core.contracts.examples import REQUIREMENT_SET
from hmap.core.ids import new_execution_id, new_task_id
from hmap.core.runtime.base import AgentContext, BaseAgent
from hmap.core.runtime.worker import AgentWorker
from hmap.core.tracing import new_traceparent
from hmap.services.artifact.memory import InMemoryArtifactStore
from hmap.services.context.memory import InMemoryContextStore
from tests.core.runtime.fakes import DictInbox, FakeBus, FakeLLM

PID = "P-TEST"
BRIEF = brief_content(build_brief(REQUIREMENT_SET.model_copy(update={"project_id": PID})))


class AskingAgent(BaseAgent):
    name = "asking-test"
    capabilities = ("echo",)

    def __init__(self, *, change_brief: InMemoryContextStore | None = None) -> None:
        self.calls = 0
        self.answers: dict[str, str | None] = {}
        self.change_brief = change_brief

    async def handle(self, task: TaskAssign, ctx: AgentContext) -> TaskResult:
        self.calls += 1
        self.answers = await ctx.ask("which deliverables?", ["deliverables", "R1"])
        if self.change_brief is not None:      # requirements edited while this step runs
            await self.change_brief.create(PID, BRIEF, author="manager", context_id=brief_context_id(PID))
        ref = await ctx.put_json({"ok": True}, artifact_type="echo")
        return ctx.result([ref], evidence=["built"])


def envelope(refs: list[ContextRef]) -> Any:
    task = TaskAssign(task_id=new_task_id(), execution_id=new_execution_id(), capability="echo", objective="go",
                      acceptance_criteria=["done"], context_refs=refs, project_id=PID)
    return make_envelope(task, sender="manager", receiver="cap:echo", correlation_id=task.task_id,
                         task_id=task.task_id, project_id=PID, traceparent=new_traceparent())


@pytest.fixture
async def contexts() -> InMemoryContextStore:
    return InMemoryContextStore()


@pytest.fixture
async def make_worker(contexts: InMemoryContextStore) -> AsyncIterator[Callable[[BaseAgent], AgentWorker]]:
    workers: list[AgentWorker] = []

    def factory(agent: BaseAgent) -> AgentWorker:
        w = AgentWorker(agent, FakeBus(), FakeLLM(), InMemoryArtifactStore(), contexts, DictInbox(),
                        agent_id="agent-1", plugin="testplug", heartbeat_s=60.0, drain_timeout_s=2.0)
        workers.append(w)
        return w

    yield factory
    for w in workers:
        await w.stop("test teardown", timeout_s=0.5)


async def test_ask_sends_context_request_and_gets_answers(contexts: InMemoryContextStore,
                                                         make_worker: Callable[[BaseAgent], AgentWorker]) -> None:
    ref = await contexts.create(PID, BRIEF, author="manager", context_id=brief_context_id(PID))
    agent = AskingAgent()
    worker = make_worker(agent)
    await worker.start()
    bus: FakeBus = worker.bus  # type: ignore[assignment]
    env = envelope([ref])
    await bus.deliver("echo", env)
    replies = [e for e in bus.replies if e.execution_id == env.execution_id]
    assert [e.message_type for e in replies] == ["task.ack", "task.started", "context.request", "task.result"]
    assert replies[2].payload == {"execution_id": env.execution_id, "question": "which deliverables?",
                                  "selectors": ["deliverables", "R1"]}
    assert agent.answers["deliverables"] == "D1: server.py and client.py (zip)"
    assert (agent.answers["R1"] or "").startswith("R1 (must, functional): Accept at least 10 concurrent clients")


async def test_stale_brief_asks_for_a_rebase_without_running_the_handler(
        contexts: InMemoryContextStore, make_worker: Callable[[BaseAgent], AgentWorker]) -> None:
    old = await contexts.create(PID, BRIEF, author="manager", context_id=brief_context_id(PID))
    await contexts.create(PID, BRIEF, author="manager", context_id=brief_context_id(PID))       # now @2
    agent = AskingAgent()
    worker = make_worker(agent)
    await worker.start()
    bus: FakeBus = worker.bus  # type: ignore[assignment]
    env = envelope([old])
    delivery = await bus.deliver("echo", env)
    replies = [e for e in bus.replies if e.execution_id == env.execution_id]
    assert [e.message_type for e in replies] == ["task.ack", "task.started", "retry.request"]
    assert replies[-1].payload["reason"] == f"project brief changed (CTX-brief-{PID}@1 -> @2); rebase"
    assert agent.calls == 0 and delivery.settled == "ack"


async def test_brief_changed_during_the_run_keeps_the_work_with_a_note(
        contexts: InMemoryContextStore, make_worker: Callable[[BaseAgent], AgentWorker]) -> None:
    ref = await contexts.create(PID, BRIEF, author="manager", context_id=brief_context_id(PID))
    worker = make_worker(AskingAgent(change_brief=contexts))
    await worker.start()
    bus: FakeBus = worker.bus  # type: ignore[assignment]
    env = envelope([ref, ContextRef(context_id="CTX-not-a-brief", version=1)])
    await bus.deliver("echo", env)
    result = TaskResult.model_validate(next(e for e in bus.replies if e.message_type == "task.result").payload)
    assert result.outcome == "success"
    assert result.evidence == ["built", f"project brief changed during the run (CTX-brief-{PID}@1 -> @2)"]


async def test_brief_unknown_to_this_host_is_not_stale(make_worker: Callable[[BaseAgent], AgentWorker]) -> None:
    agent = AskingAgent()
    worker = make_worker(agent)
    await worker.start()
    bus: FakeBus = worker.bus  # type: ignore[assignment]
    await bus.deliver("echo", envelope([ContextRef(context_id=brief_context_id(PID), version=1)]))
    assert agent.calls == 1 and bus.of_type("task.result")
