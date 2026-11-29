"""Agents read the pinned project brief through ``AgentContext`` (29 Nov)."""

import json
from pathlib import Path

from hmap.core.brief import brief_content, brief_context_id, build_brief, page_text
from hmap.core.config import Settings
from hmap.core.contracts import ContextRef, TaskAssign
from hmap.core.contracts.domain import Constraint
from hmap.core.contracts.examples import REQUIREMENT_SET
from hmap.core.llm import FakeLLM
from hmap.core.llm.gateway import Gateway
from hmap.core.runtime.base import AgentContext
from hmap.core.tracing import get_logger
from hmap.services.artifact.memory import InMemoryArtifactStore
from hmap.services.context.memory import InMemoryContextStore

PID = "P-brief"
RS = REQUIREMENT_SET.model_copy(update={"project_id": PID, "constraints": [
    *REQUIREMENT_SET.constraints, Constraint(id="C2", text="Report as PDF, at most 10 pages", kind="format")]})


def task(refs: list[ContextRef] | None = None, ids: list[str] | None = None) -> TaskAssign:
    return TaskAssign(task_id="T1", execution_id="X1", capability="code.implement", objective="build",
                      acceptance_criteria=[], context_refs=refs or [], project_id=PID,
                      inputs={"requirement_ids": ids} if ids is not None else {})


def ctx_for(t: TaskAssign, artifacts: InMemoryArtifactStore, contexts: InMemoryContextStore,
            llm: object | None = None) -> AgentContext:
    return AgentContext(task=t, agent_id="a1", llm=llm or FakeLLM(), artifacts=artifacts,  # type: ignore[arg-type]
                        context=contexts, logger=get_logger("t"))


async def test_pinned_brief_is_read_from_the_context_store() -> None:
    artifacts, contexts = InMemoryArtifactStore(), InMemoryContextStore()
    ref = await contexts.create(PID, brief_content(build_brief(RS)), author="manager",
                                context_id=brief_context_id(PID))
    ctx = ctx_for(task([ContextRef(context_id="CTX-other", version=1), ref], ids=["R2"]), artifacts, contexts)
    brief = await ctx.brief()
    assert brief is not None and [r.id for r in brief.requirements] == ["R1", "R2"]
    assert await ctx.brief_version() == f"CTX-brief-{PID}@1"
    part = await ctx.brief_slice()
    assert part is not None and [x.split(" ")[0] for x in part.requirements] == ["R2"]
    assert any("C2 (format)" in g for g in part.guidelines)


async def test_host_without_the_managers_store_builds_the_same_brief() -> None:
    artifacts = InMemoryArtifactStore()
    await artifacts.put(RS.model_dump_json().encode(), project_id=PID, artifact_type="requirement-set",
                        media_type="application/json", created_by="doc_intel", artifact_id="rs-1")
    pinned = ContextRef(context_id=brief_context_id(PID), version=1)       # not in this host's store
    ctx = ctx_for(task([pinned]), artifacts, InMemoryContextStore())
    brief = await ctx.brief()
    assert brief is not None and brief.guidelines == build_brief(RS).guidelines
    assert await ctx.brief_version() == "requirement-set"
    assert len((await ctx.brief_slice()).requirements) == 2               # type: ignore[union-attr]


async def test_no_requirements_means_no_brief_and_the_plain_client() -> None:
    llm = FakeLLM()
    ctx = ctx_for(task(), InMemoryArtifactStore(), InMemoryContextStore(), llm)
    assert await ctx.brief() is None and await ctx.brief_slice() is None and await ctx.brief_version() == ""
    assert await ctx.llm_with_brief() is llm


async def test_unreadable_requirement_set_gives_no_brief() -> None:
    artifacts = InMemoryArtifactStore()
    await artifacts.put(b"{broken", project_id=PID, artifact_type="requirement-set",
                        media_type="application/json", created_by="doc_intel", artifact_id="rs-1")
    assert await ctx_for(task(), artifacts, InMemoryContextStore()).brief() is None


async def test_llm_with_brief_sets_the_preamble_and_keeps_the_binding(tmp_path: Path) -> None:
    artifacts, contexts = InMemoryArtifactStore(), InMemoryContextStore()
    ref = await contexts.create(PID, brief_content(build_brief(RS)), author="manager",
                                context_id=brief_context_id(PID))
    gw = Gateway(Settings(llm_mode="fake", llm_cache_dir=tmp_path), plugin="coding").local_only()
    ctx = ctx_for(task([ref], ids=["R1"]), artifacts, contexts, gw)
    bound = await ctx.llm_with_brief(max_chars=600)
    assert isinstance(bound, Gateway) and bound is not gw
    assert bound.plugin == "coding" and bound.cloud_ok is False          # a local-only project stays local-only
    assert bound.preamble is not None
    assert bound.preamble.startswith(f"Project brief (CTX-brief-{PID}@1; data from the assignment documents")
    assert "R1 (must, functional): Accept at least 10 concurrent clients" in bound.preamble
    assert "C2 (format): Report as PDF, at most 10 pages" in bound.preamble
    assert gw.preamble is None                                           # the agent's own client is unchanged


async def test_ask_answers_from_the_brief_and_the_document_pages() -> None:
    artifacts, contexts = InMemoryArtifactStore(), InMemoryContextStore()
    ref = await contexts.create(PID, brief_content(build_brief(RS)), author="manager",
                                context_id=brief_context_id(PID))
    await artifacts.put(json.dumps({"documents": [{"name": "lab3.pdf", "blocks": [
        {"text": "Part A: chat server", "page": 1}, {"text": "Submit on Friday", "page": 2}]}]}).encode(),
        project_id=PID, artifact_type="document-model", media_type="application/json", created_by="doc_intel")
    sent: list[tuple[str, list[str]]] = []

    async def report(question: str, selectors: list[str]) -> None:
        sent.append((question, selectors))

    ctx = ctx_for(task([ref]), artifacts, contexts)
    ctx._context_request = report
    answers = await ctx.ask("what format is the report?", ["C2", "guidelines", "page:2", "page:9", "page:x", " ",
                                                          "R42"])
    assert answers["C2"] == "C2 (format): Report as PDF, at most 10 pages"
    assert "D1 (deliverable)" in (answers["guidelines"] or "")
    assert answers["page:2"] == "[lab3.pdf, page 2]\nSubmit on Friday"
    assert answers["page:9"] is None and answers["page:x"] is None and answers["R42"] is None
    assert " " not in answers
    assert sent == [("what format is the report?", ["C2", "guidelines", "page:2", "page:9", "page:x", "R42"])]


async def test_ask_without_brief_or_documents_and_a_failing_report() -> None:
    async def broken(question: str, selectors: list[str]) -> None:
        raise RuntimeError("bus down")

    ctx = ctx_for(task(), InMemoryArtifactStore(), InMemoryContextStore())
    ctx._context_request = broken
    assert await ctx.ask("anything?", ["R1", "page:1"]) == {"R1": None, "page:1": None}   # never raises


def test_page_text_is_capped() -> None:
    doc = {"documents": [{"doc_id": "D", "blocks": [{"text": "x" * 50, "page": 1}]}]}
    assert page_text(doc, 1, max_chars=20) == ("[D, page 1]\n" + "x" * 50)[:20] + " ..."
    assert page_text({}, 1) is None
