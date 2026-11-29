"""The Manager pins the shared project brief to every assignment (29 Nov)."""

from hmap.core.brief import brief_from_content
from hmap.core.contracts import ContextRef, ContextRequest, EventType, RequirementSet, RetryRequest
from hmap.core.contracts.domain import Constraint
from hmap.core.contracts.examples import REQUIREMENT_SET
from hmap.manager.brief import BriefKeeper, newest_requirement_set, with_brief
from hmap.services.artifact.memory import InMemoryArtifactStore
from hmap.services.context.memory import InMemoryContextStore
from tests.manager.fakes import Harness, make_harness


async def harness_with_stores() -> Harness:
    h = await make_harness()
    h.manager.artifacts = InMemoryArtifactStore()
    h.manager.contexts = InMemoryContextStore()
    h.manager.briefs = BriefKeeper(h.manager.artifacts, h.manager.contexts)
    return h


async def put_requirements(h: Harness, pid: str, rs: RequirementSet = REQUIREMENT_SET) -> None:
    await h.manager.artifacts.put(rs.model_copy(update={"project_id": pid}).model_dump_json().encode(),
                                  project_id=pid, artifact_type="requirement-set", media_type="application/json",
                                  created_by="doc_intel", artifact_id=f"rs-{pid}")


async def assign_one(h: Harness, pid: str) -> list[ContextRef]:
    if not h.agents:
        await h.agent("a1", "code.implement").register()
    worker = h.agents[0]
    await h.manager.create_task(pid, "code.implement", "build it", inputs={"requirement_ids": ["R1"]})
    await h.pump()
    (assign,) = worker.take()
    await worker.complete(assign)
    return assign.context_refs


async def test_no_requirement_set_means_no_brief() -> None:
    h = await harness_with_stores()
    pid = await h.manager.create_project("p")
    assert await assign_one(h, pid) == []
    assert h.outbox.events(EventType.CONTEXT_UPDATED.value) == []


async def test_assignment_carries_the_brief_and_a_new_requirement_set_gives_a_new_version() -> None:
    h = await harness_with_stores()
    pid = await h.manager.create_project("p")
    await put_requirements(h, pid)
    (ref1,) = await assign_one(h, pid)
    assert ref1 == ContextRef(context_id=f"CTX-brief-{pid}", version=1)
    brief = brief_from_content((await h.manager.contexts.get(ref1)).content)
    assert brief is not None and [r.id for r in brief.requirements] == ["R1", "R2"]
    assert brief.source is not None and brief.source.artifact_id == f"rs-{pid}"
    (updated,) = h.outbox.events(EventType.CONTEXT_UPDATED.value)
    assert updated.aggregate_id == ref1.context_id and updated.data["kind"] == "project-brief"

    (same,) = await assign_one(h, pid)            # unchanged requirements: same version, no new event
    assert same == ref1 and len(h.outbox.events(EventType.CONTEXT_UPDATED.value)) == 1

    edited = REQUIREMENT_SET.model_copy(update={"constraints": [
        *REQUIREMENT_SET.constraints, Constraint(id="C9", text="Submit as one zip", kind="process")]})
    await put_requirements(h, pid, edited)
    (ref2,) = await assign_one(h, pid)
    assert ref2.version == 2
    brief2 = brief_from_content((await h.manager.contexts.get(ref2)).content)
    assert brief2 is not None and any(g.id == "C9" for g in brief2.guidelines)
    assert len(h.outbox.events(EventType.CONTEXT_UPDATED.value)) == 2


async def test_keeper_reuses_the_stored_version_after_a_restart() -> None:
    artifacts, contexts = InMemoryArtifactStore(), InMemoryContextStore()
    await artifacts.put(REQUIREMENT_SET.model_dump_json().encode(), project_id="P", artifact_type="requirement-set",
                        media_type="application/json", created_by="t", artifact_id="rs-P")
    first = await BriefKeeper(artifacts, contexts).pin("P")
    again = await BriefKeeper(artifacts, contexts).pin("P")     # a fresh keeper (Manager restarted)
    assert first is not None and again is not None
    assert first.created and not again.created and again.ref == first.ref


async def test_unreadable_requirement_set_never_blocks_the_assignment() -> None:
    artifacts, contexts = InMemoryArtifactStore(), InMemoryContextStore()
    await artifacts.put(b"not json", project_id="P", artifact_type="requirement-set",
                        media_type="application/json", created_by="t", artifact_id="rs-P")
    assert await BriefKeeper(artifacts, contexts).pin("P") is None


def test_with_brief_replaces_an_older_brief_ref() -> None:
    other = ContextRef(context_id="CTX-1", version=3)
    old, new = ContextRef(context_id="CTX-brief-P", version=1), ContextRef(context_id="CTX-brief-P", version=2)
    assert with_brief([other, old], new) == [other, new]
    assert with_brief([other], None) == [other]
    assert newest_requirement_set([]) is None


async def test_context_request_is_recorded_and_a_rebase_retries_with_the_new_brief() -> None:
    h = await harness_with_stores()
    pid = await h.manager.create_project("p")
    await put_requirements(h, pid)
    worker = h.agent("a1", "code.implement")
    await worker.register()
    tid = await h.manager.create_task(pid, "code.implement", "build it")
    await h.pump()
    (first,) = worker.take()
    await worker.ack(first)
    await worker.started(first)
    await worker._send(ContextRequest(execution_id=first.execution_id, question="which format?",
                                      selectors=["C1", "page:2"]), task_id=tid)
    await h.pump()
    (asked,) = h.outbox.events(EventType.CONTEXT_REQUESTED.value, tid)
    assert asked.data["question"] == "which format?" and asked.data["selectors"] == ["C1", "page:2"]
    assert asked.data["agent_id"] == "a1"

    await put_requirements(h, pid, REQUIREMENT_SET.model_copy(update={"open_questions": []}))   # edited
    await worker._send(RetryRequest(execution_id=first.execution_id, reason="project brief changed; rebase"),
                       task_id=tid)
    await h.pump()
    assert await h.state(tid) == "RETRY_SCHEDULED"
    await h.tick(6)                                     # past the first backoff step
    (second,) = worker.take()
    assert second.task_id == tid and second.execution_id != first.execution_id
    assert [r.version for r in second.context_refs] == [2]          # the retry pins the newest brief

    # a request from an execution that is no longer active is ignored
    await worker._send(ContextRequest(execution_id=first.execution_id, question="late?"), task_id=tid)
    await h.pump()
    assert len(h.outbox.events(EventType.CONTEXT_REQUESTED.value, tid)) == 1
