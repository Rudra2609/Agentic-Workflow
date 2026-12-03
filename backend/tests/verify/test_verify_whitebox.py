"""White-box unit and branch-coverage tests for Member 6 (`hmap.agents.verify`).

Targets every branch, exception path, edge boundary, and HTTP/agent/hook flow across all 14 verification
modules using in-memory adapters (`InMemoryArtifactStore`, `FakeLLM`) so they run fast on every OS.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from hmap.agents.research.clean import page_from_text
from hmap.agents.research.model import Hit, Page, sha256_text
from hmap.agents.verify import agent as verify_agent
from hmap.agents.verify import (
    aggregate,
    benchmark,
    claims,
    compare,
    entail,
    hooks,
    independent,
    mechanical,
    pipeline,
    textual,
)
from hmap.agents.verify.entail import EntailAnswer, Usage
from hmap.agents.verify.independent import Queries
from hmap.agents.verify.model import (
    REPORT_TYPE,
    RESEARCH_REPORT_TYPE,
    TRACE_TYPE,
    AtomCheck,
    ClaimCheck,
    Comparison,
    Judgement,
    L1Result,
    Passage,
    Quote,
    VerificationTrace,
)
from hmap.api.app import create_app
from hmap.core.config import Settings
from hmap.core.contracts import (
    DomainEvent,
    ResearchReport,
    TaskAssign,
    VerificationReport,
)
from hmap.core.contracts.capabilities import VERIFY_CLAIMS
from hmap.core.contracts.common import utcnow
from hmap.core.contracts.domain import Claim, Evidence, Source
from hmap.core.contracts.examples import artifact
from hmap.core.errors import Cancelled
from hmap.core.llm import FakeLLM
from hmap.core.plugins import ProjectStopped
from hmap.core.runtime.base import AgentContext
from hmap.system import HmapSystem, SystemConfig
from tests.api.helpers import signed_in


def _page(text: str = "Worker pools default to 20 threads in this runtime.",
          url: str = "https://example.org/docs", *, final_url: str | None = None,
          published: str | None = None) -> Page:
    p = page_from_text(text, url=url, title="Docs", kind="web", provider="seed", min_chars=5)
    return p.model_copy(update={"final_url": final_url, "published": published})


class _CancelledLLM:
    async def generate(self, *args: Any, **kwargs: Any) -> Any:
        raise Cancelled("task cancelled")


class _BrokenLLM:
    async def generate(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")


# ------------------------------------------------------------------------------------------------ textual & claims


def test_textual_empty_and_boundary_cases() -> None:
    assert textual.overlap("", "anything here") == 0.0
    assert textual.overlap("the and is of", "the and is of") == 0.0
    assert textual.content_words("the a process") == ["process"]
    assert textual.content_words("tests run reliably") == ["test", "run", "reliably"]
    assert textual.host("not-a-url") == ""
    assert textual.host("https://WWW.Example.Org/a") == "example.org"
    assert textual.site("localhost") == ""
    assert textual.site("http://localhost") == "localhost"
    assert textual.numbers("1,200ms and 10.50") == {"1200", "10.5"}


def test_claims_empty_pieces_and_unworthy_multiline_fallback() -> None:
    assert claims.split_claim("   ") == [""]
    assert claims.split_claim("First valid sentence; ; Second valid sentence") == [
        "First valid sentence",
        "Second valid sentence",
    ]
    assert claims.split_claim("All systems work reliably; only when warmed") == [
        "All systems work reliably; only when warmed",
    ]
    raw = "Why did this fail?; Unknown in all saved logs"
    atoms = claims.atomize("C9", raw)
    assert len(atoms) == 1 and atoms[0].atom_id == "C9" and atoms[0].check_worthy
    assert atoms[0].text == raw


# ------------------------------------------------------------------------------------------ mechanical & benchmark


def test_mechanical_redirects_empty_and_benchmark_missing_paths(tmp_path: Path) -> None:
    assert not mechanical.passed([])
    p = _page("Exact text inside page.", url="https://old.example.org/a", final_url="https://new.example.org/b/")
    q = Quote(id="E1", url="https://new.example.org/b", quote="Exact text inside page.",
              content_sha256=p.content_sha256)
    res = mechanical.check_quote(q, p)
    assert res.ok and res.reason == "ok"

    jl = tmp_path / "bench.jsonl"
    row = {"id": "V1", "kind": "clean", "claim": "Threads run.", "evidence": [], "expected": {"verdict": "VERIFIED"}}
    jl.write_text("\n" + json.dumps(row) + "\n   \n", encoding="utf-8")
    loaded = benchmark.load(jl)
    assert len(loaded) == 1 and loaded[0].id == "V1"
    assert benchmark.page_file("pages/does_not_exist_12345.json") is None


async def test_benchmark_load_page_none_and_without_counter() -> None:
    assert await benchmark.load_page(Quote(id="E1", url="https://x.test", quote="q", content_sha256="a" * 64)) is None
    item = benchmark.load()[0]
    res = await benchmark.verify_item(item, VerifyDeps_none(), use_counter=False)
    assert res.claim_id == item.id


def VerifyDeps_none() -> pipeline.VerifyDeps:
    return pipeline.VerifyDeps(llm=None, load_page=benchmark.load_page)


# ------------------------------------------------------------------------------------------------ L2 entailment


async def test_entail_empty_passages_cancelled_and_guard_branches() -> None:
    usage = Usage()
    empty = await entail.judge(None, "Claim text", [], usage=usage)
    assert empty.label == "not_enough" and empty.by == "rules" and "no passage" in empty.rationale

    rule_missing = await entail.judge(None, "Latency dropped to 99ms today",
                                      [("https://x.test", "Latency remained steady yesterday.")])
    assert rule_missing.label == "not_enough" and "99" in rule_missing.rationale

    with pytest.raises(Cancelled):
        await entail.judge(_CancelledLLM(), "Claim", [("https://x.test", "Passage")])  # type: ignore[arg-type]

    broken_usage = Usage()
    fb = await entail.judge(_BrokenLLM(), "Worker pools use 20 threads",  # type: ignore[arg-type]
                            [("https://x.test", "Worker pools use 20 threads here.")], usage=broken_usage)
    assert fb.by == "rules" and fb.label == "supports" and broken_usage.errors == ["RuntimeError"]

    # guard skipped when label != supports, and swapped answer runs without guard when use_guard=False
    llm = FakeLLM(default=None).on_schema(EntailAnswer, EntailAnswer(verdict="refutes"),
                                          EntailAnswer(verdict="supports"))
    j = await entail.judge(llm, "Uses 999 workers", [("https://x.test", "Uses 10 workers")], use_guard=False)
    assert j.label == "refutes" and j.unsure and j.guard == ""


# ------------------------------------------------------------------------------------------- L3 independent retrieval


class _CancellingProvider:
    name = "cancel"

    async def search(self, query: str, k: int = 5) -> list[Hit]:
        raise Cancelled("stop")


class _FailingProvider:
    name = "broken"

    async def search(self, query: str, k: int = 5) -> list[Hit]:
        raise RuntimeError("network error")


class _StaticProvider:
    name = "static"

    def __init__(self, urls: list[str]) -> None:
        self._urls = urls

    async def search(self, query: str, k: int = 5) -> list[Hit]:
        return [Hit(provider="static", url=u, query=query) for u in self._urls[:k]]


async def test_independent_cancelled_failures_and_filters() -> None:
    assert independent.rule_query("Worker pools scale; worker pools shrink") == "worker pool scale shrink"

    with pytest.raises(Cancelled):
        await independent.make_queries(_CancelledLLM(), "Workers scale", Usage())  # type: ignore[arg-type]

    usage = Usage()
    assert await independent.make_queries(_BrokenLLM(), "Workers scale", usage) == ["worker scale"]  # type: ignore[arg-type]
    assert usage.errors == ["RuntimeError"]
    empty_q_llm = FakeLLM(default=None).on_schema(Queries, Queries(queries=["   ", ""]))
    assert await independent.make_queries(empty_q_llm, "Workers scale", Usage()) == ["worker scale"]
    assert await independent.make_queries(None, "the and is", Usage()) == []

    short_and_low = _page("Too short. Unrelated apples bananas carrots grapes oranges grow in orchards yearly.")
    assert independent.best_passages("Worker pools handle concurrent clients quickly", short_and_low) == []

    async def missing_lookup(hit: Hit) -> Page | None:
        return None

    with pytest.raises(Cancelled):
        await independent.retrieve("Workers scale", providers=[_CancellingProvider()],
                                   lookup=missing_lookup, exclude_urls=set(), llm=None, usage=Usage())

    prov_fail = _FailingProvider()
    prov_ok = _StaticProvider(["https://cited.test/a/", "https://miss.test/b", "https://miss.test/b/"])
    out = await independent.retrieve("Workers scale", providers=[prov_fail, prov_ok], lookup=missing_lookup,
                                     exclude_urls={"https://cited.test/a"}, llm=None, usage=Usage())
    assert out.pages_seen == 0 and out.passages == []


# ------------------------------------------------------------------------------------------------ L4 & aggregate


async def test_compare_no_conflict_matching_numbers_and_newer_source() -> None:
    assert compare.signals("released in 2020 with 10 threads", "in 2020 with 10 threads now") == []
    p_low = Passage(url="https://o.test/1", host="o.test", text="unrelated statement here", overlap=0.2,
                    published="2024-01-01")
    [comp] = await compare.compare("JWTs are stateless", [p_low], llm=None, usage=Usage())
    assert comp.judgement is not None and comp.judgement.label == "not_enough" and comp.judgement.by == "rules"
    assert compare.newer_source([comp]) == ""

    c_old = Comparison(
        passage=Passage(url="https://old.test/a", host="old.test", text="refute 1", published="2023-01-01"),
        judgement=Judgement(label="refutes", rationale="contradicts"),
    )
    c_new = Comparison(
        passage=Passage(url="https://new.test/b", host="new.test", text="refute 2", published="2025-05-01"),
        judgement=Judgement(label="refutes"),
    )
    assert "new.test (2025-05-01)" in compare.newer_source([c_old, comp, c_new])


def test_aggregate_guard_explanation_r6_mixed_and_followup_dedup() -> None:
    a_r5 = AtomCheck(atom_id="C1", text="Pool uses 99 threads", l1=[L1Result(evidence_id="E1", ok=True, reason="ok")],
                     l2=Judgement(label="not_enough", rationale="no figure", guard="number guard: missing 99"))
    aggregate.decide(a_r5, frozenset({"l1", "l2"}))
    assert "number guard: missing 99" in a_r5.explanation

    ok_comp = Comparison(passage=Passage(url="https://a.test", host="a.test", text="neutral", overlap=0.6),
                         judgement=Judgement(label="supports"))
    bad_old = Comparison(
        passage=Passage(url="https://b.test", host="b.test", text="other text", published="2022-01-01"),
        judgement=Judgement(label="refutes", rationale="wrong"),
    )
    bad_new = Comparison(
        passage=Passage(url="https://c.test", host="c.test", text="newer text", published="2025-02-01"),
        judgement=Judgement(label="refutes", rationale=""),
    )
    a_r6 = AtomCheck(atom_id="C2", text="x", l1=[L1Result(evidence_id="E1", ok=True, reason="ok")],
                     l2=Judgement(label="supports"), l4=[ok_comp, bad_old, bad_new])
    aggregate.decide(a_r6, frozenset({"l1", "l2", "l3", "l4"}))
    assert "c.test (2025-02-01)" in a_r6.explanation and "a.test" not in a_r6.explanation

    a_skip = AtomCheck(atom_id="C3.a", text="why?", check_worthy=False, verdict="VERIFIED", row="skip")
    claim_skip = ClaimCheck(claim_id="C3", text="Why?", atoms=[a_skip])
    aggregate.roll_up(claim_skip)
    assert claim_skip.verdict == "VERIFIED"

    c_dup1 = ClaimCheck(claim_id="C1", text="HTTP uses TCP.", verdict="UNSUPPORTED")
    c_dup2 = ClaimCheck(claim_id="C2", text="HTTP uses TCP", verdict="NEEDS_MORE_RESEARCH")
    c_conf = ClaimCheck(claim_id="C3", text="TLS 1.3 adds latency.", verdict="CONFLICTING")
    c_more = ClaimCheck(claim_id="C4", text="DNS caches TTLs.", verdict="UNSUPPORTED")
    qs = aggregate.follow_up_questions([c_dup1, c_dup2, c_conf, c_more], limit=2)
    assert qs == ["Is it true that HTTP uses TCP?", "Is it true that DNS caches TTLs?"]
    qs3 = aggregate.follow_up_questions([c_dup1, c_dup2, c_conf, c_more], limit=3)
    assert qs3 == [
        "Is it true that HTTP uses TCP?",
        "Is it true that DNS caches TTLs?",
        "Which sources are right about: TLS 1.3 adds latency?",
    ]


# ------------------------------------------------------------------------------------------------ pipeline


async def test_pipeline_skip_atom_progress_callback_and_error_note() -> None:
    p = _page("TCP guarantees ordered byte delivery between sockets.", url="https://doc.test/tcp")
    ev = Evidence(id="E1", url=p.url, quote="TCP guarantees ordered byte delivery",
                  content_sha256=p.content_sha256, retrieved_at=utcnow())
    report = ResearchReport(
        task_id="T-R",
        claims=[
            Claim(id="C1", text="Not found", evidence_ids=["E1"]),
            Claim(id="C2", text="TCP guarantees ordered byte delivery", evidence_ids=["E1"]),
        ],
        evidence=[ev],
        sources=[Source(url=p.url, title="TCP", retrieved_at=utcnow(), content_sha256=p.content_sha256)],
        stop_reason="covered",
    )
    prog: list[tuple[int, int]] = []

    async def load_p(q: Quote) -> Page | None:
        return p

    async def on_prog(done: int, total: int) -> None:
        prog.append((done, total))

    deps = pipeline.VerifyDeps(llm=_BrokenLLM(), load_page=load_p, layers=frozenset({"l1", "l2"}),  # type: ignore[arg-type]
                               progress=on_prog)
    trace = VerificationTrace(task_id="T-V", project_id="P-1")
    out = await pipeline.verify_report(report, deps, trace)
    assert len(prog) == 2 and sorted(prog) == [(1, 2), (2, 2)]
    assert trace.claims[0].atoms[0].row == "skip"
    assert any("model call(s) failed" in n for n in trace.notes)
    assert out.claim_verdicts[0].verdict == "VERIFIED"

    # Second pass with no errors and no progress callback, exercising full L1->L2->L3->L4 path
    other_page = _page("TCP never guarantees ordered byte delivery in this mode.", url="https://other.test/t")

    async def lookup_other(hit: Hit) -> Page | None:
        return other_page

    llm_l34 = (
        FakeLLM(default=None)
        .on_schema(EntailAnswer, EntailAnswer(verdict="supports"), EntailAnswer(verdict="supports"),
                   EntailAnswer(verdict="refutes"))
        .on_schema(Queries, Queries(queries=["tcp ordered delivery"]))
    )
    deps_clean = pipeline.VerifyDeps(
        llm=llm_l34, load_page=load_p,
        providers=[_StaticProvider(["https://other.test/t"])],
        lookup=lookup_other,
        layers=frozenset({"l1", "l2", "l3", "l4"}),
        progress=None,
    )
    trace_clean = VerificationTrace(task_id="T-V2", project_id="P-1")
    await pipeline.verify_report(report, deps_clean, trace_clean)
    assert trace_clean.notes == [] and trace_clean.claims[1].verdict == "CONFLICTING"


# ------------------------------------------------------------------------------------------------ hooks & agent


class _FakeManagerHandle:
    def __init__(self, tasks: dict[str, dict[str, Any]], artifacts_store: Any) -> None:
        self.tasks = tasks
        self.artifacts = artifacts_store
        self.created: list[dict[str, Any]] = []
        self.emitted: list[DomainEvent] = []

    async def get_task(self, task_id: str) -> dict[str, Any]:
        return self.tasks[task_id]

    async def create_task(self, project_id: str, capability: str, objective: str, **kw: Any) -> str:
        tid = f"T-new-{len(self.created) + 1}"
        self.created.append({"project_id": project_id, "capability": capability, "objective": objective, **kw})
        return tid

    async def emit(self, event: DomainEvent) -> None:
        self.emitted.append(event)


async def test_hooks_result_refs_missing_report_and_report_json() -> None:
    system = HmapSystem.in_memory()
    rr_ref = artifact("rr-real", RESEARCH_REPORT_TYPE).model_copy(update={"access_scope": "P-1"})
    vr_body = VerificationReport(
        task_id="T1", research_report_ref=rr_ref,
        claim_verdicts=[], follow_up_questions=["Is TLS 1.3 faster?"],
    )
    vr_ref = await system.artifacts.put(
        vr_body.model_dump_json().encode(), project_id="P-1", artifact_type=REPORT_TYPE,
        media_type="application/json", created_by="verify", artifact_id="vr-T1",
    )
    mh = _FakeManagerHandle(
        tasks={
            "T1": {
                "project_id": "P-1",
                "executions": [
                    {"status": "FAILED", "result_refs": []},
                    {"status": "SUCCEEDED", "result_refs": [vr_ref.model_dump(mode="json")]},
                ],
            },
            "T2": {"project_id": "P-1", "executions": [{"status": "FAILED", "result_refs": []}]},
        },
        artifacts_store=system.artifacts,
    )
    refs = await hooks.result_refs(mh, mh.tasks["T1"])  # type: ignore[arg-type]
    assert len(refs) == 1 and refs[0].artifact_id == "vr-T1"
    assert await hooks.result_refs(mh, mh.tasks["T2"]) == []  # type: ignore[arg-type]
    assert hooks.report_json(b'{"ok": true}') == {"ok": True}

    # event with no verification-report ref exits early without creating follow-ups or emitting
    ev = DomainEvent(event_type="task.completed", aggregate_id="T2", project_id="P-1", data={})
    await hooks.on_verified.fn(ev, mh)  # type: ignore[arg-type]
    assert mh.created == [] and mh.emitted == []

    # Valid report stored -> on_verified emits VERIFICATION_COMPLETED and creates follow-up research + recheck
    ev_ok = DomainEvent(event_type="task.completed", aggregate_id="T1", project_id="P-1", data={})
    await hooks.on_verified.fn(ev_ok, mh)  # type: ignore[arg-type]
    assert len(mh.created) == 2 and len(mh.emitted) == 1
    assert mh.emitted[0].data["round"] == 0 and mh.emitted[0].data["follow_up"] is not None


async def test_agent_branches_delay_providers_corrupt_trace_and_missing_page(tmp_path: Path) -> None:
    p = _page("CPython GIL ensures one thread runs Python bytecode.", url="https://docs.python.org/3/faq")
    system = HmapSystem.in_memory()
    rp_ref = await system.artifacts.put(
        p.model_dump_json().encode(), project_id="P-1", artifact_type="research-page",
        media_type="application/json", created_by="research", artifact_id="rp-1",
    )
    ev = Evidence(id="E1", url=p.url, quote="CPython GIL ensures one thread", content_sha256=p.content_sha256,
                  retrieved_at=utcnow(), page_artifact=None)
    missing_art = artifact("rp-missing", "research-page").model_copy(update={"access_scope": "P-1"})
    ev_bad_ref = Evidence(id="E2", url=p.url, quote="runs Python bytecode",
                          content_sha256=sha256_text("other"), retrieved_at=utcnow(), page_artifact=missing_art)
    ev_good_ref = Evidence(id="E3", url=p.url, quote="CPython GIL ensures one thread",
                           content_sha256=p.content_sha256, retrieved_at=utcnow(), page_artifact=rp_ref)
    report = ResearchReport(
        task_id="T-R",
        claims=[
            Claim(id="C1", text="CPython GIL runs one thread", evidence_ids=["E1", "E2"]),
            Claim(id="C2", text="CPython GIL executes bytecode", evidence_ids=["E3"]),
            Claim(id="C3", text="One thread runs bytecode", evidence_ids=["E3"]),
        ],
        evidence=[ev, ev_bad_ref, ev_good_ref],
        sources=[Source(url=p.url, title="FAQ", retrieved_at=utcnow(), content_sha256=p.content_sha256)],
        stop_reason="covered",
    )
    rr_ref = await system.artifacts.put(
        report.model_dump_json().encode(), project_id="P-1", artifact_type=RESEARCH_REPORT_TYPE,
        media_type="application/json", created_by="research", artifact_id="rr-1",
    )
    # Seed a corrupt existing vt-<task_id> + vr-<task_id> to exercise _existing's JSON decode fallback
    await system.artifacts.put(b"{}", project_id="P-1", artifact_type=REPORT_TYPE,
                               media_type="application/json", created_by="verify", artifact_id="vr-T-V")
    await system.artifacts.put(b"not-valid-json", project_id="P-1", artifact_type=TRACE_TYPE,
                               media_type="application/json", created_by="verify", artifact_id="vt-T-V")

    settings = Settings(research_mode="local",
                        research_providers=("wikipedia", "arxiv", "ddg", "local", "unknown_prov"),
                        verify_independent=False, verify_cache_dir=tmp_path / "vcache",
                        research_cache_dir=tmp_path / "rcache")
    from hmap.agents.research.corpus import CORPUS_DIR, PageStore

    store = PageStore([CORPUS_DIR])
    client = httpx.AsyncClient()
    try:
        local_provs = verify_agent.providers_for(settings, "local", store, client)
        assert len(local_provs) == 1
        cached_provs = verify_agent.providers_for(settings, "cached", store, client)
        assert len(cached_provs) == 4
    finally:
        await client.aclose()

    task = TaskAssign(
        task_id="T-V", execution_id="E-1", capability=VERIFY_CLAIMS, objective="verify",
        project_id="P-1", artifact_refs=[rr_ref], acceptance_criteria=[], context_refs=[],
        inputs={"research_report": rr_ref.model_dump(mode="json"), "stub_delay_s": 0.02, "research_mode": "bogus"},
    )
    ctx = AgentContext(task=task, agent_id="verify-wb", llm=FakeLLM(default=None),
                       artifacts=system.artifacts, context=system.contexts, logger=None)
    res = await verify_agent.VerifyAgent(settings=settings).handle(task, ctx)
    assert len(res.artifact_refs) == 2

    # Idempotent redelivery hits _existing happy path -> returns same refs
    res_again = await verify_agent.VerifyAgent(settings=settings).handle(task, ctx)
    assert res_again.artifact_refs == res.artifact_refs and "redelivered" in res_again.summary

    # report_ref_of from artifact_refs (without inputs.research_report) + handle with no report + default lookup
    task_from_refs = TaskAssign(
        task_id="T-V-NONE", execution_id="E-2", capability=VERIFY_CLAIMS, objective="verify",
        project_id="P-1", artifact_refs=[rr_ref], acceptance_criteria=[], context_refs=[],
    )
    assert verify_agent.report_ref_of(task_from_refs) == rr_ref
    task_no_ref = TaskAssign(
        task_id="T-V-NONE", execution_id="E-3", capability=VERIFY_CLAIMS, objective="verify",
        project_id="P-1", artifact_refs=[], acceptance_criteria=[], context_refs=[],
    )
    res_none = await verify_agent.VerifyAgent(settings=settings).handle(task_no_ref, ctx)
    assert res_none.summary == "no research findings to verify"

    # Full VerifyAgent run with verify_independent=True using default fetcher lookup
    settings_l3 = Settings(research_mode="local", research_providers=("local",),
                           verify_independent=True, verify_cache_dir=tmp_path / "vcache",
                           research_cache_dir=tmp_path / "rcache")
    llm_sup = FakeLLM(default=None).on_schema(EntailAnswer, EntailAnswer(verdict="supports"))
    task_l3 = TaskAssign(
        task_id="T-V-L3", execution_id="E-4", capability=VERIFY_CLAIMS, objective="verify l3",
        project_id="P-1", artifact_refs=[rr_ref], acceptance_criteria=[], context_refs=[],
    )
    ctx_l3 = AgentContext(task=task_l3, agent_id="verify-wb", llm=llm_sup,
                          artifacts=system.artifacts, context=system.contexts, logger=None)
    res_l3 = await verify_agent.VerifyAgent(settings=settings_l3).handle(task_l3, ctx_l3)
    assert len(res_l3.artifact_refs) == 2


# ------------------------------------------------------------------------------------------------ router


@pytest.fixture
def mem_client() -> Iterator[TestClient]:
    system = HmapSystem.in_memory(config=SystemConfig(heartbeat_s=0.2, watchdog_interval_s=0.05))
    with TestClient(create_app(system, run_agents=False)) as c:
        signed_in(c)
        yield c


def test_router_security_corrupt_trace_and_followup_error_branches(
    mem_client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sec = mem_client.get("/api/verify/security")
    assert sec.status_code == 200 and {"enforced", "table", "keys", "revoked", "refused"}.issubset(sec.json())
    assert len(mem_client.get("/api/verify/table").json()) == 8

    pid = mem_client.post("/api/projects", json={"name": "router-wb"}).json()["project_id"]
    # Missing trace/report -> 404 on get_run and follow-up
    assert mem_client.get(f"/api/verify/runs/{pid}/T-nope").status_code == 404
    assert mem_client.post(f"/api/verify/runs/{pid}/T-nope/follow-up", json={}).status_code == 404

    system: HmapSystem = mem_client.app.state.system  # type: ignore[attr-defined]

    async def seed_artifacts() -> None:
        # 1. Step with no research report ref -> 409 on follow-up
        vr_empty = VerificationReport(task_id="T-empty", research_report_ref=None, claim_verdicts=[],
                                      follow_up_questions=[])
        vt_empty = VerificationTrace(task_id="T-empty", project_id=pid, status="done")
        await system.artifacts.put(vr_empty.model_dump_json().encode(), project_id=pid, artifact_type=REPORT_TYPE,
                                   media_type="application/json", created_by="verify", artifact_id="vr-T-empty")
        await system.artifacts.put(vt_empty.model_dump_json().encode(), project_id=pid, artifact_type=TRACE_TYPE,
                                   media_type="application/json", created_by="verify", artifact_id="vt-T-empty")

        # 2. Step whose research_report ref points to missing artifact + round >= HARD_MAX_ROUNDS
        missing_rr = artifact("rr-missing", RESEARCH_REPORT_TYPE).model_copy(update={"access_scope": pid})
        vr_cap = VerificationReport(task_id="T-cap", research_report_ref=missing_rr, claim_verdicts=[],
                                    follow_up_questions=["Is this true?"])
        vt_cap = VerificationTrace(
            task_id="T-cap", project_id=pid, research_report=missing_rr, status="done",
            round=3, follow_up_questions=["Is this true?"],
            claims=[ClaimCheck(claim_id="C1", text="HTTP uses TCP.", evidence_ids=[])],
        )
        await system.artifacts.put(vr_cap.model_dump_json().encode(), project_id=pid, artifact_type=REPORT_TYPE,
                                   media_type="application/json", created_by="verify", artifact_id="vr-T-cap")
        await system.artifacts.put(vt_cap.model_dump_json().encode(), project_id=pid, artifact_type=TRACE_TYPE,
                                   media_type="application/json", created_by="verify", artifact_id="vt-T-cap")

        # 3. Step ready for real research report load, claim_ids, explicit questions & ProjectStopped test
        rr_real = ResearchReport(
            task_id="T-R",
            claims=[Claim(id="C1", text="HTTP uses TCP.", evidence_ids=["E1"])],
            evidence=[Evidence(id="E1", url="https://doc.test/http", quote="HTTP uses TCP",
                               content_sha256="a" * 64, retrieved_at=utcnow())],
            sources=[Source(url="https://doc.test/http", title="HTTP Spec", retrieved_at=utcnow())],
            stop_reason="covered",
        )
        rr_real_ref = await system.artifacts.put(
            rr_real.model_dump_json().encode(), project_id=pid, artifact_type=RESEARCH_REPORT_TYPE,
            media_type="application/json", created_by="research", artifact_id="rr-ok",
        )
        vr_ok = VerificationReport(task_id="T-ok", research_report_ref=rr_real_ref, claim_verdicts=[],
                                   follow_up_questions=["Fallback q?"])
        vt_ok = VerificationTrace(
            task_id="T-ok", project_id=pid, research_report=rr_real_ref, status="done", round=0,
            claims=[ClaimCheck(claim_id="C1", text="HTTP uses TCP.", evidence_ids=["E1"])],
        )
        await system.artifacts.put(vr_ok.model_dump_json().encode(), project_id=pid, artifact_type=REPORT_TYPE,
                                   media_type="application/json", created_by="verify", artifact_id="vr-T-ok")
        await system.artifacts.put(vt_ok.model_dump_json().encode(), project_id=pid, artifact_type=TRACE_TYPE,
                                   media_type="application/json", created_by="verify", artifact_id="vt-T-ok")

    mem_client.portal.call(seed_artifacts)  # type: ignore[union-attr]

    # Empty research report -> 409 on follow-up, and get_run handles research_report=None cleanly (126->131)
    empty_detail = mem_client.get(f"/api/verify/runs/{pid}/T-empty")
    assert empty_detail.status_code == 200 and empty_detail.json()["research_questions"] == []
    r_empty = mem_client.post(f"/api/verify/runs/{pid}/T-empty/follow-up", json={})
    assert r_empty.status_code == 409 and "no research report" in r_empty.json()["detail"]

    # Seed an unrelated task in the project so _children tests parent_task_id != task_id (109->107)
    async def seed_other_task() -> None:
        await system.manager.create_task(pid, VERIFY_CLAIMS, "unrelated task", parent_task_id="T-other")

    mem_client.portal.call(seed_other_task)  # type: ignore[union-attr]

    # Missing research_report artifact is caught gracefully in get_run + list_tasks error falls back to []
    async def broken_list_tasks(*args: Any, **kwargs: Any) -> list[Any]:
        raise RuntimeError("db error")

    orig_list = system.manager.list_tasks
    monkeypatch.setattr(system.manager, "list_tasks", broken_list_tasks)
    detail = mem_client.get(f"/api/verify/runs/{pid}/T-cap")
    assert detail.status_code == 200 and detail.json()["follow_ups"] == []
    monkeypatch.setattr(system.manager, "list_tasks", orig_list)

    # Round cap reached -> 409
    r_cap = mem_client.post(f"/api/verify/runs/{pid}/T-cap/follow-up", json={})
    assert r_cap.status_code == 409 and "limit" in r_cap.json()["detail"]

    # Explicit questions branch, claim_ids branch & default (empty) branch + list_runs/get_run with children
    assert len(mem_client.get(f"/api/verify/runs/{pid}").json()) == 3
    r_def = mem_client.post(f"/api/verify/runs/{pid}/T-ok/follow-up", json={})
    assert r_def.status_code == 202
    r_cid = mem_client.post(f"/api/verify/runs/{pid}/T-ok/follow-up", json={"claim_ids": ["C1"]})
    assert r_cid.status_code == 202
    ok_detail = mem_client.get(f"/api/verify/runs/{pid}/T-ok")
    assert ok_detail.status_code == 200 and len(ok_detail.json()["follow_ups"]) >= 2
    assert ok_detail.json()["trace"]["claims"][0]["evidence"][0]["title"] == "HTTP Spec"
    r_q = mem_client.post(f"/api/verify/runs/{pid}/T-ok/follow-up", json={"questions": ["  Does HTTP use TLS?  "]})
    assert r_q.status_code == 202 and set(r_q.json()) == {"research_task_id", "verify_task_id"}

    # ProjectStopped -> 409
    async def stopped_create(*args: Any, **kwargs: Any) -> str:
        raise ProjectStopped(pid)

    monkeypatch.setattr(system.manager, "create_task", stopped_create)
    r_stop = mem_client.post(f"/api/verify/runs/{pid}/T-ok/follow-up", json={"questions": ["Stopped?"]})
    assert r_stop.status_code == 409 and pid in r_stop.json()["detail"]
