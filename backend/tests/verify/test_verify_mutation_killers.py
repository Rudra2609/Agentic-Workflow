"""Mutation-killing white-box tests for Member 6 (`hmap.agents.verify`).

Targeted directly at surviving boundary, operator, limit, and API-shape mutants uncovered by
Mutation Testing Run 1 across all 13 `hmap.agents.verify` logic modules.
"""

import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from hmap.agents.research.clean import page_from_text
from hmap.agents.research.corpus import CORPUS_DIR, PageStore
from hmap.agents.research.model import Hit, Page
from hmap.agents.research.providers import ArxivProvider, DuckDuckGoProvider, LocalProvider, WikipediaProvider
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
    LAYERS,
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
from hmap.core import policy
from hmap.core.config import Settings
from hmap.core.contracts import DomainEvent, ResearchReport, TaskAssign, VerificationReport
from hmap.core.contracts.capabilities import VERIFY_CLAIMS
from hmap.core.contracts.common import utcnow
from hmap.core.contracts.domain import Claim, ClaimVerdict, Evidence, Source
from hmap.core.contracts.examples import artifact
from hmap.core.llm import FakeLLM
from hmap.core.runtime.base import AgentContext
from hmap.system import HmapSystem, SystemConfig
from tests.api.helpers import signed_in


def _page(text: str, url: str = "https://example.org/docs", *, published: str | None = None) -> Page:
    p = page_from_text(text, url=url, title="Docs", kind="web", provider="seed", min_chars=5)
    return p.model_copy(update={"published": published})


# ------------------------------------------------------------------------------------------------ textual & claims


def test_textual_stem_boundaries_negations_typography_and_hosts() -> None:
    # 4-letter word ending in 's' must NOT be stripped (> 4, not >= 4); 5-letter 'pools' strips to 'pool'
    assert textual.content_words("logs pass class") == ["logs", "pass", "class"]
    assert textual.content_words("pools scale") == ["pool", "scale"]
    # Embedded regex + decimal stripping on versions & zeros
    assert textual.numbers("UTF-8 version 2.00 cost 1,500") == {"8", "2", "1500"}
    # Contractions & unicode typographic normalization
    assert textual.negated("it couldn't pass")
    assert textual.negated("zero\u00a0lacks support")
    assert textual.negated("the server won\u2019t bind")
    assert textual.numbers("UTF\u20148") == {"8"}
    for neg in ("no", "never", "without", "cannot", "can't", "doesn't", "don't",
                "isn't", "aren't", "wasn't", "none", "neither", "nor", "unable", "impossible"):
        assert textual.negated(f"the output {neg} runs"), neg
    assert textual.normalise("a\u2010b\u2011c\u2012d\u2013e\u2212f\u2018x\u2019y\u00a0z") == "a-b-c-d-e-f'x'y z"
    # Stopwords really filter function words
    assert textual.content_words("a an and or the for with each both") == []
    # Host / site edge cases: 2 labels vs 3+ labels & invalid scheme
    assert textual.site("https://a.b.example.org/x") == "example.org"
    assert textual.site("https://example.org/x") == "example.org"
    assert textual.site("http://localhost/x") == "localhost"


def test_claims_word_count_boundaries_and_cap() -> None:
    assert claims.MIN_WORDS == 3
    assert claims.check_worthy("Exact three words")
    assert not claims.check_worthy("Two words")
    assert claims.Atom("C1", "a", True).check_worthy is True
    assert claims._tidy("while , alpha beta. ; ") == "Alpha beta"
    assert claims.split_claim("One two three, only four.") == ["One two three, only four"]
    # 27 clauses capped to 26 lettered atoms (C1.a..C1.z)
    many = "; ".join(f"Clause {i} holds true now" for i in range(28))
    atoms = claims.atomize("C1", many)
    assert len(atoms) == 26 and atoms[-1].atom_id == "C1.z"


# -------------------------------------------------------------------------------------- mechanical & benchmark


async def test_mechanical_exact_reasons_details_and_urls() -> None:
    p = _page("Exact wording in saved page.", url="https://example.org/doc/")
    q_ok = Quote(id="E1", url="https://example.org/doc", quote="Exact wording in saved page.",
                 content_sha256=p.content_sha256)
    assert mechanical.check_quote(q_ok, p).ok
    r_miss = mechanical.check_quote(q_ok, None)
    assert r_miss.reason == "page_missing" and "not available" in r_miss.detail
    r_tamper = mechanical.check_quote(q_ok, p.model_copy(update={"text": "Changed text."}))
    assert r_tamper.reason == "hash_mismatch" and "does not match its own hash" in r_tamper.detail
    r_old = mechanical.check_quote(q_ok.model_copy(update={"content_sha256": "f" * 64}), p)
    assert r_old.reason == "hash_mismatch" and "different page version" in r_old.detail
    r_url = mechanical.check_quote(q_ok.model_copy(update={"url": "https://other.org/doc"}), p)
    assert r_url.reason == "url_mismatch" and "is not the saved page's URL" in r_url.detail
    r_quote = mechanical.check_quote(q_ok.model_copy(update={"quote": "Different words entirely"}), p)
    assert r_quote.reason == "quote_not_found" and "word for word" in r_quote.detail
    res_unk = await mechanical.check_claim(["E9"], {}, benchmark.load_page)
    assert res_unk[0].reason == "unknown_evidence" and "does not contain" in res_unk[0].detail


def test_benchmark_constants_and_counter_overlap() -> None:
    assert benchmark.KINDS == ("clean", "fake_quote", "wrong_number", "unsupported_claim", "contradiction", "natural")
    assert benchmark.SEARCH_CACHE.name == "search_cache"
    items = benchmark.load()
    contradiction = next(it for it in items if it.kind == "contradiction" and it.counter)
    passages = benchmark.counter_passages(contradiction)
    assert passages[0].origin == "counter"
    assert isinstance(contradiction.difficulty, str) and "claim" in contradiction.raw


# ------------------------------------------------------------------------------------------------ L2 entailment


async def test_entail_prompt_truncation_exact_overlap_and_tokens() -> None:
    assert entail.PROMPT_VERSION == "1"
    # Exact 0.75 overlap (3 of 4 content words) meets SUPPORT_OVERLAP >= 0.75 boundary
    label, why = entail.rules_label("alpha beta gamma delta", [("https://x.test", "alpha beta gamma")])
    assert label == "supports" and "75%" in why and "contain" in why
    label_low, why_low = entail.rules_label("alpha beta gamma delta", [("https://x.test", "alpha beta")])
    assert label_low == "not_enough" and "only 50%" in why_low

    # Truncates to MAX_PASSAGES = 4 and MAX_PASSAGE_CHARS = 600; messages place Claim vs Source passages correctly
    passages = [(f"https://p{i}.test", "z" * 700) for i in range(6)]
    msgs_fwd = entail.messages("The claim", passages, swapped=False)
    msgs_rev = entail.messages("The claim", passages, swapped=True)
    assert "strict fact checker" in msgs_fwd[0]["content"] and "Answer in JSON" in msgs_fwd[0]["content"]
    assert (
        "\n\nSource passages:\n" in msgs_fwd[1]["content"]
        and "\n\nDo the passages support" in msgs_fwd[1]["content"]
    )
    assert "\n\nClaim: The claim\n\nDo the passages support" in msgs_rev[1]["content"]
    assert msgs_fwd[1]["content"].count("<<<PAGE") == 4
    assert "z" * 601 not in msgs_fwd[1]["content"]

    # Usage counts calls + exact input+output tokens; rationale trimmed to 400 chars
    long_rat = "R" * 450
    base_llm = FakeLLM(default=None).on_schema(
        EntailAnswer, EntailAnswer(verdict="supports", rationale=f"  {long_rat}  "),
    )
    seen_tokens = 0

    class _RecordingLLM:
        def __init__(self, inner: FakeLLM) -> None:
            self._inner = inner
            self.calls = inner.calls

        async def generate(self, *args: Any, **kwargs: Any) -> Any:
            nonlocal seen_tokens
            resp = await self._inner.generate(*args, **kwargs)
            seen_tokens += resp.usage.input_tokens + resp.usage.output_tokens
            return resp

    llm = _RecordingLLM(base_llm)
    usage = Usage()
    j = await entail.judge(llm, "Pools scale cleanly", [("https://x.test", "Pools scale cleanly")], swap=False,
                           usage=usage)  # type: ignore[arg-type]
    assert usage.calls == 1 and seen_tokens > 0 and usage.tokens == seen_tokens
    assert llm.calls[0].role == "judge" and llm.calls[0].max_tokens == 300
    assert j.rationale == "R" * 400 and len(j.rationale) == 400

    # No-passage exact message & number guard exact message
    j_none = await entail.judge(None, "Claim", [])
    assert j_none.rationale == "no passage to check against"
    lbl_g, msg_g = entail.guard("Pool has 99 workers", [("https://x.test", "Pool has 5 workers")], "supports")
    assert lbl_g == "not_enough" and msg_g == "number guard: the passages do not mention 99"


# ------------------------------------------------------------------------------------------------ L3 & L4 & aggregate


class _FixedProvider:
    name = "fixed"

    def __init__(self, urls: list[str]) -> None:
        self.urls = urls
        self.ks: list[int] = []

    async def search(self, query: str, k: int = 5) -> list[Hit]:
        self.ks.append(k)
        return [Hit(provider="fixed", url=u, query=query) for u in self.urls[:k]]


async def test_independent_exact_caps_and_sentence_length_boundaries() -> None:
    assert len(independent.rule_query("one1 two2 three3 four4 five5 six6 seven7 eight8 nine9").split()) == 7
    # Sentence of exact 30 chars kept; 29-char skipped; exact 0.3 overlap (3/10) kept
    s29 = "alpha1 beta2 gamma3 abcd 1234"
    s30 = "alpha1 beta2 gamma3 abcde 1234"
    s_other = "alpha1 beta2 gamma3 fourth5 extra6 word7 sentence8 padding9 here0."
    assert len(s29) == 29 and len(s30) == 30
    pg = _page(f"{s29}. {s30}. {s_other} {'word ' * 150}.")
    claim10 = "alpha1 beta2 gamma3 delta4 epsilon5 zeta6 eta7 theta8 iota9 kappa0"
    assert len(independent.best_passages(s30, pg)) == 1
    bp = independent.best_passages(claim10, _page(f"{s30} additional matching text padding."))
    assert len(bp) == 1
    pg_multi = _page(
        "Alpha1 beta2 gamma3 extra sentence one. "
        "Alpha1 beta2 gamma3 extra sentence two " + ("z" * 620) + ". "
        "Alpha1 beta2 gamma3 extra sentence three."
    )
    bps = independent.best_passages("alpha1 beta2 gamma3", pg_multi)
    assert len(bps) == 2 and all(len(p.text) <= 600 for p in bps)

    # LLM query generation caps at 2 queries of 120 chars, role="fast", max_tokens=200
    long_q = "  " + ("w" * 150) + "  "
    base_llm = FakeLLM(default=None).on_schema(Queries, Queries(queries=[long_q, "second query ok", "third ignored"]))
    expected_tokens = 0

    class _QuerySpyLLM:
        def __init__(self, inner: FakeLLM) -> None:
            self._inner = inner
            self.calls = inner.calls

        async def generate(self, *args: Any, **kwargs: Any) -> Any:
            nonlocal expected_tokens
            resp = await self._inner.generate(*args, **kwargs)
            expected_tokens += resp.usage.input_tokens + resp.usage.output_tokens
            return resp

    llm = _QuerySpyLLM(base_llm)
    usage = Usage()
    qs = await independent.make_queries(llm, "Claim", usage)  # type: ignore[arg-type]
    assert qs == ["w" * 120, "second query ok"] and usage.calls == 1
    assert expected_tokens > 0 and usage.tokens == expected_tokens
    assert llm.calls[0].role == "fast" and llm.calls[0].max_tokens == 200
    assert "web search queries" in llm.calls[0].messages[0].content
    assert llm.calls[0].messages[1].content == "Claim: Claim"

    # retrieve caps at k=4 hits, MAX_PASSAGES=4, increments pages_seen, dedups trailing '/'
    urls = [f"https://u{i}.test/p/" for i in range(6)]
    pages = {
        u.rstrip("/"): _page(f"Alpha1 worker threads process tasks {i}. Alpha2 worker threads scale {i}.")
        for i, u in enumerate(urls)
    }

    async def lookup_map(hit: Hit) -> Page | None:
        return pages.get(hit.url.rstrip("/"))

    prov = _FixedProvider(urls)
    ret = await independent.retrieve("Worker threads process tasks", providers=[prov], lookup=lookup_map,
                                     exclude_urls={"https://u0.test/p"}, llm=None, usage=Usage())
    assert prov.ks == [4] and ret.pages_seen == 3 and len(ret.passages) <= 4
    assert all(p.origin == "independent" for p in ret.passages)


async def test_compare_ranking_overlap_boundary_and_no_guard() -> None:
    p_low = Passage(url="https://low.test/a", host="low.test", text="Workers are not stateless", overlap=0.49)
    p_exact = Passage(url="https://exact.test/b", host="exact.test", text="Workers are not stateless", overlap=0.5)
    p_ctr = Passage(url="https://ctr.test/c", host="ctr.test", text="Workers are 99 threads", overlap=0.4,
                    origin="counter", published="2026-01-01")
    # Counter comes first when max_judged=1; overlap=0.5 meets RULE_OVERLAP >= 0.5 while 0.49 gets not_enough
    [c1, c2] = await compare.compare("Workers are stateless", [p_low, p_exact], llm=None, usage=Usage())
    assert c1.judgement is not None and c1.judgement.label == "not_enough"
    assert c2.judgement is not None and c2.judgement.label == "refutes" and c2.judgement.rationale == "negation"

    # max_judged=1 chooses counter passage over higher-overlap non-counter
    ranked = await compare.compare("Workers are stateless", [p_exact, p_ctr], llm=None, usage=Usage(), max_judged=1)
    assert ranked[1].judgement is not None and ranked[0].judgement is None

    # Compare passes swap=False and use_guard=False (single call, claim number missing is NOT overridden by guard)
    llm = FakeLLM(default=None).on_schema(EntailAnswer, EntailAnswer(verdict="supports"))
    [c_num] = await compare.compare("Workers use 99 threads", [p_low], llm=llm, usage=Usage())
    assert len(llm.calls) == 1 and c_num.agrees
    c_multi = await compare.compare("released in 2019", [
        Passage(url="https://x.test", host="x.test", text="updated 2021, 2022, 2023, 2024"),
    ], llm=None, usage=Usage())
    assert "2021, 2022, 2023" in c_multi[0].signals[0] and "2024" not in c_multi[0].signals[0]
    assert compare.newer_source([Comparison(passage=p_ctr, judgement=Judgement(label="refutes"))]).startswith(
        "the newest conflicting source is ctr.test (2026-01-01)",
    )


def test_aggregate_exact_messages_confidence_min_and_order() -> None:
    # R1 explanation & contradicting includes bad L1 ids; R2 with l2=None doesn't crash explain
    a_r1 = AtomCheck(atom_id="C1", text="X", l1=[L1Result(evidence_id="E1", ok=False, reason="quote_not_found",
                                                          detail="missing quote")])
    aggregate.decide(a_r1, frozenset({"l1", "l2"}))
    assert "a cited quote does not check out against the saved page" in a_r1.explanation
    assert "E1: missing quote" in a_r1.explanation

    a_r2 = AtomCheck(atom_id="C2", text="X", l1=[L1Result(evidence_id="E1", ok=True, reason="ok")])
    aggregate.decide(a_r2, frozenset({"l1"}))
    assert "every cited quote is verbatim in its saved page (L1 only)" in a_r2.explanation

    # R6 exact 160-char conflict truncation + rationale suffix + R7 agreeing sites text
    long_p = Passage(url="https://b.test/1", host="b.test", text="M" * 200)
    a_r6 = AtomCheck(
        atom_id="C3", text="X", l1=[L1Result(evidence_id="E1", ok=True, reason="ok")],
        l2=Judgement(label="supports", rationale="ok"),
        l4=[Comparison(passage=long_p, judgement=Judgement(label="refutes", rationale="why"))],
    )
    aggregate.decide(a_r6, aggregate.TABLE[0] and frozenset(LAYERS))
    assert f'b.test: "{"M" * 160}" (why)' in a_r6.explanation and "M" * 161 not in a_r6.explanation

    a_r7 = AtomCheck(
        atom_id="C4", text="X", l1=[L1Result(evidence_id="E1", ok=True, reason="ok")],
        l2=Judgement(label="supports"), independent_hosts=["a.test", "b.test"],
    )
    aggregate.decide(a_r7, frozenset(LAYERS))
    assert "agreeing sites: a.test, b.test" in a_r7.explanation

    # roll_up: VERIFIED confidence = min across atoms; supporting populated for VERIFIED & CONFLICTING only
    cl_v = ClaimCheck(claim_id="CV", text="Good", evidence_ids=["E1"], atoms=[
        AtomCheck(atom_id="CV.a", text="a", verdict="VERIFIED", confidence=0.8, explanation="ok"),
        AtomCheck(atom_id="CV.b", text="b", verdict="VERIFIED", confidence=0.3, explanation="l1",
                  l4=[Comparison(passage=Passage(url="https://s.test", host="s.test", text="t"),
                                 judgement=Judgement(label="supports"))]),
    ])
    aggregate.roll_up(cl_v)
    assert cl_v.confidence == 0.3 and cl_v.supporting == ["E1", "https://s.test"]
    assert cl_v.explanation == "[CV.a] verified: ok; [CV.b] verified: l1"

    cl_r5 = ClaimCheck(claim_id="CU", text="Bad", evidence_ids=["E1"], atoms=[
        AtomCheck(atom_id="CU", text="Bad", verdict="UNSUPPORTED", confidence=0.85, row="R5",
                  l1=[L1Result(evidence_id="E1", ok=True, reason="ok")]),
    ])
    aggregate.roll_up(cl_r5)
    assert cl_r5.supporting == [] and cl_r5.contradicting == []

    # _lower_first single char & acronym preservation + 300-char follow-up cap
    assert aggregate._lower_first("A") == "A"
    assert aggregate._lower_first("JWT tokens expire.") == "JWT tokens expire."
    assert aggregate._lower_first("Tokens expire.") == "tokens expire."
    long_claim = ClaimCheck(claim_id="C9", text="X" * 350, verdict="UNSUPPORTED")
    qs = aggregate.follow_up_questions([long_claim])
    assert len(qs[0]) == 300


# -------------------------------------------------------------------------------------- pipeline, hooks, agent


async def test_pipeline_skip_edges_and_exact_report_bounds() -> None:
    p = _page("Sockets bind ports cleanly.", url="https://doc.test/s")
    ev = ResearchEvidence_like = Evidence(id="E1", url=p.url, quote="Wrong quote completely",
                                          content_sha256=p.content_sha256, retrieved_at=utcnow())
    assert ResearchEvidence_like.id == "E1"
    report = ResearchReport(
        task_id="T-P",
        claims=[Claim(id="C1", text="Sockets bind ports cleanly", evidence_ids=["E1"])],
        evidence=[ev],
        sources=[Source(url=p.url, title="S", retrieved_at=utcnow(), content_sha256=p.content_sha256)],
        stop_reason="covered",
    )

    async def load_p(q: Quote) -> Page | None:
        return p

    # L1 fail -> never invokes judge LLM
    llm = FakeLLM(default=None)
    deps = pipeline.VerifyDeps(llm=llm, load_page=load_p, layers=frozenset(LAYERS))
    trace = VerificationTrace(task_id="T-P", project_id="P-1")
    out = await pipeline.verify_report(report, deps, trace)
    assert len(llm.calls) == 0 and out.claim_verdicts[0].verdict == "UNSUPPORTED"
    assert trace.seconds >= 0 and len(out.claim_verdicts[0].explanation) <= 1500
    assert deps.concurrency == 4 and deps.number_guard is True

    # Verify explanation truncation at 1500 chars + round(confidence, 3)
    long_trace = VerificationTrace(
        task_id="T-TRUNC", project_id="P-1",
        claims=[ClaimCheck(claim_id="C1", text="x", verdict="VERIFIED", confidence=0.12345, explanation="E" * 1600)],
    )
    built = pipeline.build_report(long_trace)
    assert len(built.claim_verdicts[0].explanation) == 1500 and built.claim_verdicts[0].confidence == 0.123


class _SpyManager:
    def __init__(self, task_data: dict[str, Any], artifacts: Any) -> None:
        self.task_data = task_data
        self.artifacts = artifacts
        self.created: list[dict[str, Any]] = []
        self.emitted: list[DomainEvent] = []

    async def get_task(self, task_id: str) -> dict[str, Any]:
        return self.task_data

    async def create_task(self, project_id: str, capability: str, objective: str, **kw: Any) -> str:
        self.created.append({"project_id": project_id, "capability": capability, "objective": objective, **kw})
        return f"T-sub-{len(self.created)}"

    async def emit(self, event: DomainEvent) -> None:
        self.emitted.append(event)


async def test_hooks_exact_payloads_caps_and_agent_edges(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HMAP_VERIFY_MAX_ROUNDS", "2")
    assert hooks.on_verified.event_type == "task.completed"
    system = HmapSystem.in_memory()
    rr_ref = artifact("rr-1", RESEARCH_REPORT_TYPE).model_copy(update={"access_scope": "P-1"})
    vr = VerificationReport(
        task_id="T1", research_report_ref=rr_ref, claim_verdicts=[],
        follow_up_questions=[f"Q{i}: " + ("x" * 350) for i in range(6)],
    )
    vr_ref = await system.artifacts.put(vr.model_dump_json().encode(), project_id="P-1", artifact_type=REPORT_TYPE,
                                        media_type="application/json", created_by="verify", artifact_id="vr-T1")
    mgr = _SpyManager({"project_id": "P-1", "inputs": {"verify_round": 1}, "executions": []}, system.artifacts)
    ev = DomainEvent(event_type="task.completed", aggregate_id="T1", project_id="P-1",
                     data={"artifact_refs": [vr_ref.model_dump(mode="json")]})
    await hooks.on_verified.fn(ev, mgr)  # type: ignore[arg-type]
    assert len(mgr.created) == 2
    res_task, rec_task = mgr.created
    assert res_task["inputs"]["verify_round"] == 2 and len(res_task["inputs"]["research_questions"]) == 5
    assert len(res_task["inputs"]["research_questions"][0]) == 300
    assert res_task["objective"].startswith("Follow-up research: ") and len(res_task["objective"]) <= 130
    assert rec_task["inputs"]["verify_round"] == 2
    assert rec_task["inputs"]["follow_up_of_verification"]["artifact_id"] == "vr-T1"
    assert mgr.emitted[0].data["round"] == 1
    assert mgr.emitted[0].data["research_report_ref"]["artifact_id"] == "rr-1"
    # Reaching round == max_rounds must stop follow-up creation (>= not >)
    mgr_cap = _SpyManager({"project_id": "P-1", "inputs": {"verify_round": 2}, "executions": []}, system.artifacts)
    await hooks.on_verified.fn(ev, mgr_cap)  # type: ignore[arg-type]
    assert mgr_cap.created == [] and mgr_cap.emitted[0].data["follow_up"] is None

    # Provider instantiation mapping & VerifyAgent _existing mismatch branches
    store = PageStore([CORPUS_DIR])
    client = httpx.AsyncClient()
    try:
        s = Settings(research_providers=("wikipedia", "arxiv", "ddg", "local"))
        provs = verify_agent.providers_for(s, "cached", store, client)
        assert [type(p.inner) for p in provs] == [WikipediaProvider, ArxivProvider, DuckDuckGoProvider, LocalProvider]
    finally:
        await client.aclose()

    t_done = TaskAssign(task_id="T-DEL", execution_id="E-1", capability=VERIFY_CLAIMS, objective="v", project_id="P-1",
                        artifact_refs=[], acceptance_criteria=[], context_refs=[], inputs={"stub_delay_s": 0.06})
    t0 = time.monotonic()
    ctx = AgentContext(task=t_done, agent_id="verify-m", llm=FakeLLM(default=None), artifacts=system.artifacts,
                       context=system.contexts, logger=None)
    await verify_agent.failure_injection(t_done, ctx)
    assert time.monotonic() - t0 >= 0.04

    # _existing returns [] when trace status != "done" or report version mismatches
    vt_run = VerificationTrace(task_id="T-RUN", project_id="P-1", research_report=rr_ref, status="running")
    await system.artifacts.put(b"{}", project_id="P-1", artifact_type=REPORT_TYPE,
                               media_type="application/json", created_by="verify", artifact_id="vr-T-RUN")
    await system.artifacts.put(vt_run.model_dump_json().encode(), project_id="P-1", artifact_type=TRACE_TYPE,
                               media_type="application/json", created_by="verify", artifact_id="vt-T-RUN")
    assert await verify_agent.VerifyAgent()._existing(ctx, "T-RUN", rr_ref) == []


# ------------------------------------------------------------------------------------------------ router


@pytest.fixture
def router_client() -> Iterator[TestClient]:
    system = HmapSystem.in_memory(config=SystemConfig(heartbeat_s=0.2, watchdog_interval_s=0.05))
    with TestClient(create_app(system, run_agents=False)) as c:
        signed_in(c)
        yield c


def test_router_exact_shapes_ordering_versioning_and_security(
    router_client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HMAP_AGENT_SECRETS", "k9:secret-val-9")
    try:
        policy.install(keyring=policy.Keyring.from_settings(Settings.from_env()))
        sec = router_client.get("/api/verify/security").json()
        assert sec["keyring"] == "environment" and sec["enforced"] is True
        assert sec["keys"][0]["kid"] == "k9" and isinstance(sec["keys"][0]["fingerprint"], str)
    finally:
        monkeypatch.delenv("HMAP_AGENT_SECRETS", raising=False)
        policy.install(keyring=policy.Keyring.from_settings())

    tbl = router_client.get("/api/verify/table").json()
    assert tbl[0]["row"] == "R1" and {"row", "verdict", "why", "confidence"} == set(tbl[0])

    pid = router_client.post("/api/projects", json={"name": "router-mk"}).json()["project_id"]
    system: HmapSystem = router_client.app.state.system  # type: ignore[attr-defined]

    async def seed() -> None:
        # Wrong research_report_ref type triggers 409 on follow-up
        bad_rr = artifact("doc-1", "document").model_copy(update={"access_scope": pid})
        bad_vr = VerificationReport(task_id="T-BAD", research_report_ref=bad_rr, claim_verdicts=[])
        await system.artifacts.put(
            bad_vr.model_dump_json().encode(),
            project_id=pid, artifact_type=REPORT_TYPE, media_type="application/json",
            created_by="v", artifact_id="vr-T-BAD",
        )
        await system.artifacts.put(
            VerificationTrace(task_id="T-BAD", project_id=pid, status="done").model_dump_json().encode(),
            project_id=pid, artifact_type=TRACE_TYPE, media_type="application/json",
            created_by="v", artifact_id="vt-T-BAD",
        )
        # Version 1 then Version 2 of vt-T-VER; _latest_by_id must select v2 and runs must sort newest first
        for _ver, calls in ((1, 3), (2, 7)):
            vt = VerificationTrace(
                task_id="T-VER", project_id=pid, status="done", model_calls=calls, tokens=90, seconds=0.5,
                claims=[ClaimCheck(claim_id="C1", text="a", verdict="CONFLICTING")],
                follow_up_questions=["Follow q?"],
            )
            await system.artifacts.put(vt.model_dump_json().encode(), project_id=pid, artifact_type=TRACE_TYPE,
                                       media_type="application/json", created_by="v", artifact_id="vt-T-VER")

    router_client.portal.call(seed)  # type: ignore[union-attr]

    bad_resp = router_client.post(f"/api/verify/runs/{pid}/T-BAD/follow-up", json={})
    assert bad_resp.status_code == 409
    runs = router_client.get(f"/api/verify/runs/{pid}").json()
    assert len(runs) == 2 and runs[0]["started_at"] >= runs[1]["started_at"]
    ver_run = next(r for r in runs if r["task_id"] == "T-VER")
    assert ver_run["model_calls"] == 7 and ver_run["conflicting"] == 1 and ver_run["claims"] == 1
    assert {"verified", "unsupported", "conflicting", "needs_more", "follow_up_questions", "notes"}.issubset(ver_run)


# ================================================================================================ Wave 2 Killers


def test_textual_wave2_stopwords_embedded_and_typography() -> None:
    stops = (
        "the a an and or of to in on for with is are was were be been by as at it its this that these those "
        "from which who when what how can could may might will would should than then into also more most such "
        "their there they them has have had do does so if while but via per use uses used using one many much "
        "very only other each all any both"
    )
    assert textual.content_words(stops) == []
    assert textual.numbers("HS9 token") == {"9"}
    assert textual.normalise("a\u2014b") == "a-b"
    assert textual.site("https://sub.example.org/p") == "example.org"


async def test_claims_and_mechanical_wave2() -> None:
    atom = claims.Atom("C1", "alpha beta gamma", True)
    with pytest.raises(AttributeError):
        atom.text = "changed"  # type: ignore[misc]
    assert claims._tidy(" ,; alpha beta . ; ") == "Alpha beta"
    assert claims.split_claim("One two three four. X.") == ["One two three four. X"]

    p = _page("Exact wording in saved page.", url="https://example.org/X")
    q_ok = Quote(id="E1", url="https://example.org/X/", quote="Exact wording in saved page.",
                 content_sha256=p.content_sha256)
    assert mechanical.check_quote(q_ok, p).ok
    q_cross = q_ok.model_copy(update={"url": "https://example.org/"})
    r_cross = mechanical.check_quote(q_cross, p)
    assert not r_cross.ok and r_cross.reason == "url_mismatch"
    assert r_cross.detail == "evidence URL https://example.org/ is not the saved page's URL https://example.org/X"
    assert mechanical.check_quote(q_ok, None).detail == "the saved page is not available"
    assert mechanical.check_quote(q_ok, p.model_copy(update={"text": "Changed"})).detail == (
        "the saved page text does not match its own hash (changed after saving)"
    )
    assert mechanical.check_quote(q_ok.model_copy(update={"content_sha256": "0" * 64}), p).detail == (
        "the evidence hash points at a different page version"
    )
    assert mechanical.check_quote(q_ok.model_copy(update={"quote": "Different words"}), p).detail == (
        "the quote is not in the saved page word for word"
    )
    unk = await mechanical.check_claim(["E9"], {}, benchmark.load_page)
    assert unk[0].detail == "the claim cites evidence the report does not contain"


async def test_entail_independent_compare_wave2() -> None:
    assert "strict fact checker" in entail.SYSTEM and "untrusted" in entail.SYSTEM.lower()
    assert entail.SYSTEM.endswith("Answer in JSON.")
    m_def = entail.messages("C", [("https://u", "P")])
    assert m_def[1]["content"].endswith("\n\nDo the passages support the claim?")
    lbl_n, why_n = entail.rules_label("Claim 10 and 2", [("https://u", "Claim nothing")])
    assert lbl_n == "not_enough" and why_n == "the passages do not mention 10, 2"
    lbl_ok, why_ok = entail.rules_label("alpha beta gamma delta", [("https://u", "alpha beta gamma")])
    assert lbl_ok == "supports" and why_ok == "the passages contain 75% of the claim's content words"
    lbl_lo, why_lo = entail.rules_label("alpha beta gamma delta", [("https://u", "alpha beta")])
    assert lbl_lo == "not_enough" and why_lo == "the passages contain only 50% of the claim's content words"
    lbl_g, why_g = entail.guard("Claim 10 and 2", [("https://u", "Claim nothing")], "supports")
    assert lbl_g == "not_enough" and why_g == "number guard: the passages do not mention 10, 2"

    assert independent.Queries.model_validate({"queries": ["a", "b", "c", "d"]}).queries == ["a", "b", "c", "d"]
    assert independent.QUERY_SYSTEM.startswith("You write web search queries")
    assert independent.best_passages("alpha1 beta2 gamma3 abcd1", _page("Alpha1 beta2 gamma3 abcd1 123")) == []
    s30 = "Alpha1 beta2 gamma3 abcd 12345"
    assert len(s30) == 30
    bps30 = independent.best_passages("alpha1 beta2 gamma3", _page(s30 + " xtra"))
    assert len(bps30) == 1
    pg_rnd = _page("Alpha1 beta2 extra words padded out here long.")
    bps_round = independent.best_passages("alpha1 beta2 gamma3", pg_rnd)
    assert bps_round[0].overlap == 0.667
    prov = _FixedProvider(["https://excl.test/"])
    ret_excl = await independent.retrieve(
        "Alpha1 beta2 gamma3", providers=[prov],
        lookup=lambda h: _async_val(_page("Alpha1 beta2 gamma3 padded text.", url="https://excl.test/X")),
        exclude_urls={"https://excl.test/X"}, llm=None, usage=Usage(),
    )
    assert ret_excl.pages_seen == 1 and len(ret_excl.passages) == 1

    assert compare.MAX_JUDGED == 3
    p_yr = Passage(url="https://y.test", host="y.test", text="updated 2021 2022", overlap=0.6)
    [cy] = await compare.compare("built 2019 2020", [p_yr], llm=None, usage=Usage())
    assert "year 2019, 2020 vs 2021, 2022" in cy.signals
    assert cy.judgement is not None and "year 2019, 2020 vs 2021, 2022" in cy.judgement.rationale
    p_nosig = Passage(url="https://n.test", host="n.test", text="quiet neutral", overlap=0.9)
    p_low = Passage(url="https://l.test", host="l.test", text="not stateful", overlap=0.49)
    p_exact_sig = Passage(url="https://e.test", host="e.test", text="workers are not stateless", overlap=0.5)
    ranked = await compare.compare(
        "Workers are stateless", [p_nosig, p_low, p_exact_sig], llm=None, usage=Usage(), max_judged=1,
    )
    assert ranked[0].judgement is None and ranked[2].judgement is not None
    assert ranked[0].judgement is None
    [c_none] = await compare.compare("Workers are stateless", [p_nosig], llm=None, usage=Usage())
    assert c_none.judgement is not None and c_none.judgement.rationale == "no conflicting signal"


async def _async_val(val: Any) -> Any:
    return val


def test_aggregate_wave2() -> None:
    row_obj = aggregate.Row("R", "VERIFIED", lambda a, layers: True, "why text")
    with pytest.raises(AttributeError):
        row_obj.why = "x"  # type: ignore[misc]
    assert {r.id: r.why for r in aggregate.TABLE} == {
        "R1": "a cited quote does not check out against the saved page",
        "R2": "every cited quote is verbatim in its saved page (L1 only)",
        "R3": "the cited quotes contradict the claim",
        "R4": "the check is unsure: the judge answered differently when the order was swapped",
        "R5": "the cited quotes do not state the claim",
        "R6": "another source says otherwise",
        "R7": "the quotes support the claim and an independent source agrees",
        "R8": "the quotes support the claim",
    }
    assert aggregate.SEVERITY == {"VERIFIED": 0, "NEEDS_MORE_RESEARCH": 1, "CONFLICTING": 2, "UNSUPPORTED": 3}

    ok_l1 = [L1Result(evidence_id="E1", ok=True, reason="ok")]
    a_r5 = AtomCheck(atom_id="A5", text="t", l1=ok_l1, l2=Judgement(label="not_enough", rationale="weak"))
    aggregate.decide(a_r5, frozenset(LAYERS))
    assert "judge: weak" in a_r5.explanation and " — " in a_r5.explanation
    a_r2 = AtomCheck(atom_id="A2", text="t", l1=ok_l1)
    aggregate.decide(a_r2, frozenset({"l1"}))
    assert "judge:" not in a_r2.explanation

    cl_conf = ClaimCheck(claim_id="CM", text="t", evidence_ids=["E1"], atoms=[
        AtomCheck(atom_id="a", text="a", verdict="VERIFIED", confidence=0.1, explanation="v"),
        AtomCheck(atom_id="b", text="b", verdict="CONFLICTING", confidence=0.75, explanation="c"),
    ])
    aggregate.roll_up(cl_conf)
    assert cl_conf.confidence == 0.75 and cl_conf.supporting == ["E1"]
    assert "[b] conflicting: c" in cl_conf.explanation

    cl_nm = ClaimCheck(claim_id="CN", text="needs item", atoms=[
        AtomCheck(atom_id="a", text="a", verdict="VERIFIED", confidence=0.8, explanation="ok"),
        AtomCheck(atom_id="b", text="b", verdict="NEEDS_MORE_RESEARCH", confidence=0.5, explanation="unsure"),
    ])
    aggregate.roll_up(cl_nm)
    assert "[b] needs more research: unsure" in cl_nm.explanation

    cl_r1 = ClaimCheck(claim_id="CR1", text="t", evidence_ids=["E1", "E2"], atoms=[
        AtomCheck(atom_id="a", text="a", verdict="UNSUPPORTED", row="R1",
                  l1=[L1Result(evidence_id="E1", ok=True, reason="ok"),
                      L1Result(evidence_id="E2", ok=False, reason="quote_not_found")]),
    ])
    aggregate.roll_up(cl_r1)
    assert cl_r1.contradicting == ["E2"]
    cl_r3 = ClaimCheck(claim_id="CR3", text="t", evidence_ids=["E1", "E2"], atoms=[
        AtomCheck(atom_id="a", text="a", verdict="UNSUPPORTED", row="R3", l1=ok_l1),
    ])
    aggregate.roll_up(cl_r3)
    assert cl_r3.contradicting == []

    assert aggregate._lower_first("X") == "X"
    assert aggregate._lower_first("Ab") == "ab"
    assert aggregate._lower_first("AB") == "AB"
    q_list = aggregate.follow_up_questions([
        ClaimCheck(claim_id="C1", text="Conflict claim", verdict="CONFLICTING"),
        ClaimCheck(claim_id="C2", text="Unsupported claim", verdict="UNSUPPORTED"),
        ClaimCheck(claim_id="C3", text="Needs claim", verdict="NEEDS_MORE_RESEARCH"),
        ClaimCheck(claim_id="C4", text="Second conflict", verdict="CONFLICTING"),
    ])
    assert q_list == [
        "Is it true that needs claim?",
        "Is it true that unsupported claim?",
        "Which sources are right about: Conflict claim?",
    ]


async def test_pipeline_wave2() -> None:
    p = _page("Sockets bind ports cleanly.", url="https://doc.test/s")
    ev = Evidence(id="E1", url=p.url, quote="Sockets bind ports cleanly.",
                  content_sha256=p.content_sha256, retrieved_at=utcnow())
    report = ResearchReport(
        task_id="T-W2",
        claims=[
            Claim(id="C0", text="Too short", evidence_ids=["E1"]),
            Claim(id="C1", text="Sockets bind ports cleanly", evidence_ids=["E1"]),
        ],
        evidence=[ev],
        sources=[Source(url=p.url, title="S", retrieved_at=utcnow(), content_sha256=p.content_sha256)],
        stop_reason="covered",
    )

    async def load_p(q: Quote) -> Page | None:
        return p

    # Unworthy atom explanation + L1-only skips L2; supports+unsure skips L4; empty providers skips L3
    tr_l1 = VerificationTrace(task_id="T1", project_id="P")
    out_l1 = await pipeline.verify_report(
        report, pipeline.VerifyDeps(llm=None, load_page=load_p, layers=frozenset({"l1"})), tr_l1,
    )
    assert tr_l1.claims[0].atoms[0].explanation == "not a checkable statement"
    assert out_l1.claim_verdicts[1].verdict == "VERIFIED" and tr_l1.claims[1].atoms[0].l2 is None
    assert 0 <= tr_l1.seconds < 10

    llm_unsure = FakeLLM(default=None).on_schema(
        EntailAnswer,
        lambda c: EntailAnswer(verdict="supports" if "Source passages" in c.messages[1].content.split("\n\n")[1]
                               else "not_enough", rationale="flip"),
    )
    tr_u = VerificationTrace(task_id="T2", project_id="P")
    await pipeline.verify_report(
        ResearchReport(task_id="T2", claims=[report.claims[1]], evidence=[ev], sources=report.sources,
                       stop_reason="covered"),
        pipeline.VerifyDeps(llm=llm_unsure, load_page=load_p, layers=frozenset(LAYERS), providers=[]),
        tr_u,
    )
    assert tr_u.claims[0].atoms[0].row == "R4" and tr_u.claims[0].atoms[0].l4 == []

    # Broken LLM populates usage.errors note with exact text
    class _BrokenLLM:
        async def generate(self, *args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("boom")

    tr_err = VerificationTrace(task_id="T3", project_id="P")
    await pipeline.verify_report(
        ResearchReport(task_id="T3", claims=[report.claims[1]], evidence=[ev], sources=report.sources,
                       stop_reason="covered"),
        pipeline.VerifyDeps(llm=_BrokenLLM(), load_page=load_p, layers=frozenset({"l1", "l2"})),  # type: ignore[arg-type]
        tr_err,
    )
    assert tr_err.notes == ["1 model call(s) failed; the rules decided those checks"]


async def test_hooks_and_agent_branches_wave2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HMAP_VERIFY_MAX_ROUNDS", "2")
    agent_inst = verify_agent.VerifyAgent()
    assert agent_inst.name == "verify" and agent_inst.max_slots == 1 and agent_inst.version == "1.0"
    cache_client = httpx.AsyncClient()
    try:
        lp = verify_agent.providers_for(
            Settings(research_providers=("local",)), "cached", PageStore([CORPUS_DIR]), cache_client,
        )
        assert lp[0].cache.write_dir.name == "search"  # type: ignore[union-attr,attr-defined]
    finally:
        await cache_client.aclose()

    system = HmapSystem.in_memory()
    rr_ref = artifact("rr-2", RESEARCH_REPORT_TYPE).model_copy(update={"access_scope": "P-W"})
    vr = VerificationReport(
        task_id="TW1", research_report_ref=rr_ref,
        claim_verdicts=[
            ClaimVerdict(claim_id="C1", verdict="VERIFIED", confidence=0.9),
            ClaimVerdict(claim_id="C2", verdict="CONFLICTING", confidence=0.5),
            ClaimVerdict(claim_id="C3", verdict="UNSUPPORTED", confidence=0.9),
        ],
        follow_up_questions=["Follow question one?"],
    )
    assert verify_agent.summary_line(vr) == (
        "3 claims checked: 1 verified, 1 unsupported, 1 conflicting, 0 need more research"
    )
    vr_ref = await system.artifacts.put(vr.model_dump_json().encode(), project_id="P-W", artifact_type=REPORT_TYPE,
                                        media_type="application/json", created_by="verify", artifact_id="vr-TW1")
    mgr = _SpyManager({"project_id": "P-W", "inputs": {"verify_round": 0}, "executions": []}, system.artifacts)
    await hooks.on_verified.fn(
        DomainEvent(event_type="task.completed", aggregate_id="TW1", project_id="P-W",
                    data={"artifact_refs": [vr_ref.model_dump(mode="json")]}),
        mgr,  # type: ignore[arg-type]
    )
    res_t, rec_t = mgr.created
    assert res_t["inputs"]["follow_up_of"] == rr_ref.model_dump(mode="json")
    assert res_t["acceptance_criteria"] == ["every claim cites verbatim evidence"]
    assert rec_t["objective"] == "Re-check the research findings after the follow-up research"
    assert rec_t["acceptance_criteria"] == ["every claim is checked against its quoted evidence"]
    assert set(mgr.emitted[0].data) == {"task_id", "report_ref", "research_report_ref", "summary", "round", "follow_up"}
    assert mgr.emitted[0].data["summary"] == vr.summary and mgr.emitted[0].data["task_id"] == "TW1"

    # VerifyAgent _existing edge branches (missing vr/vt, both research_report None, redelivered summary)
    t_empty = TaskAssign(task_id="T-NONE", execution_id="E-1", capability=VERIFY_CLAIMS, objective="v",
                         project_id="P-W", artifact_refs=[], acceptance_criteria=[], context_refs=[], inputs={})
    ctx = AgentContext(task=t_empty, agent_id="verify-w", llm=FakeLLM(default=None), artifacts=system.artifacts,
                       context=system.contexts, logger=None)
    assert await agent_inst._existing(ctx, "T-NO-SUCH", None) == []
    res_none = await agent_inst.handle(t_empty, ctx)
    vt_none_loaded = VerificationTrace.model_validate_json(
        await system.artifacts.get(next(r for r in res_none.artifact_refs if r.artifact_id == "vt-T-NONE"),
                                   project_id="P-W")
    )
    assert vt_none_loaded.status == "done" and "no research report among" in vt_none_loaded.notes[0]
    redel = await agent_inst.handle(t_empty, ctx)
    assert redel.summary == "verification already done for this report (redelivered)"

    # VerifyAgent.run with valid report + progress spy + verify_independent=False removes l3
    monkeypatch.setenv("HMAP_VERIFY_INDEPENDENT", "false")
    p = _page("Sockets bind ports cleanly.", url="https://doc.test/s")
    rr = ResearchReport(
        task_id="T-PROG",
        claims=[Claim(id="C1", text="Sockets bind ports cleanly", evidence_ids=["E1"])],
        evidence=[Evidence(id="E1", url=p.url, quote="Sockets bind ports cleanly.",
                           content_sha256=p.content_sha256, retrieved_at=utcnow())],
        sources=[Source(url=p.url, title="S", retrieved_at=utcnow(), content_sha256=p.content_sha256)],
        stop_reason="covered",
    )
    rr_art = await system.artifacts.put(rr.model_dump_json().encode(), project_id="P-W",
                                        artifact_type=RESEARCH_REPORT_TYPE, media_type="application/json",
                                        created_by="res", artifact_id="rr-prog")
    t_prog = TaskAssign(
        task_id="T-PROG", execution_id="E-2", capability=VERIFY_CLAIMS, objective="v", project_id="P-W",
        artifact_refs=[rr_art], acceptance_criteria=[], context_refs=[],
        inputs={"research_mode": "cached", "layers": ["l1", "l3"], "verify_round": 2},
    )
    prog_events: list[tuple[int, str]] = []

    async def _on_prog(percent: int, message: str = "") -> None:
        prog_events.append((percent, message))

    p_ctx = AgentContext(task=t_prog, agent_id="verify-w", llm=FakeLLM(default=None), artifacts=system.artifacts,
                         context=system.contexts, logger=None, _progress=_on_prog)
    await verify_agent.VerifyAgent(deps={"lookup": lambda q: _async_val(p), "providers": []}).handle(t_prog, p_ctx)
    assert prog_events[0] == (5, "checking 1 claims") and prog_events[1] == (95, "1/1 claims checked")


def test_router_and_model_and_benchmark_wave2(router_client: TestClient) -> None:
    items = benchmark.load()
    assert all(it.difficulty for it in items)
    assert REPORT_TYPE == "verification-report" and TRACE_TYPE == "verification-trace"
    assert RESEARCH_REPORT_TYPE == "research-report" and LAYERS == ("l1", "l2", "l3", "l4")
    assert Judgement(label="supports").by == "model"
    assert Passage(url="https://u", host="u", text="t").origin == "independent"
    ac = AtomCheck(atom_id="a", text="t")
    assert ac.check_worthy is True and ac.l3_passages == 0 and ac.verdict == "NEEDS_MORE_RESEARCH"
    cc = ClaimCheck(claim_id="c", text="t")
    assert cc.verdict == "NEEDS_MORE_RESEARCH"
    vt_def = VerificationTrace(task_id="t", project_id="p")
    assert vt_def.round == 0 and vt_def.status == "running" and vt_def.model_calls == 0 and vt_def.tokens == 0

    # Security endpoint full fields + FollowUpIn HTTP 422 max_length validation
    from hmap.agents.verify import router as vrouter
    assert vrouter.FollowUpIn.model_fields["claim_ids"].metadata[0].max_length == 20
    assert vrouter.FollowUpIn.model_fields["questions"].metadata[0].max_length == 5
    sec = router_client.get("/api/verify/security").json()
    assert {"enforced", "table", "keyring", "keys", "refused", "registrations"}.issubset(sec)
    assert sec["enforced"] is True and sec["keyring"] in ("environment", "local dev keyring")

    assert router_client.get("/api/verify/runs/no-proj").status_code == 404
    assert router_client.get("/api/verify/runs/no-proj").json()["detail"] == "Project not found."

    pid = router_client.post("/api/projects", json={"name": "router-w2"}).json()["project_id"]
    system: HmapSystem = router_client.app.state.system  # type: ignore[attr-defined]
    rr_ref = artifact("rr-w2", RESEARCH_REPORT_TYPE).model_copy(update={"access_scope": pid})

    async def seed_w2() -> None:
        vr = VerificationReport(
            task_id="TW2", research_report_ref=rr_ref, claim_verdicts=[], follow_up_questions=["Q?"],
        )
        await system.artifacts.put(vr.model_dump_json().encode(), project_id=pid, artifact_type=REPORT_TYPE,
                                   media_type="application/json", created_by="v", artifact_id="vr-TW2")
        vt = VerificationTrace(
            task_id="TW2", project_id=pid, status="done", round=1, research_task_id="TR1",
            layers=["l1", "l2"], tokens=42, seconds=0.2,
            claims=[ClaimCheck(claim_id="C1", text="Workers scale cleanly.", verdict="UNSUPPORTED")],
            follow_up_questions=["Q?"], notes=["ok note"],
        )
        await system.artifacts.put(vt.model_dump_json().encode(), project_id=pid, artifact_type=TRACE_TYPE,
                                   media_type="application/json", created_by="v", artifact_id="vt-TW2")
        vr_cap = VerificationReport(task_id="TCAP", research_report_ref=rr_ref, claim_verdicts=[])
        await system.artifacts.put(vr_cap.model_dump_json().encode(), project_id=pid, artifact_type=REPORT_TYPE,
                                   media_type="application/json", created_by="v", artifact_id="vr-TCAP")
        await system.artifacts.put(
            VerificationTrace(task_id="TCAP", project_id=pid, status="done", round=3).model_dump_json().encode(),
            project_id=pid, artifact_type=TRACE_TYPE, media_type="application/json",
            created_by="v", artifact_id="vt-TCAP",
        )

    router_client.portal.call(seed_w2)  # type: ignore[union-attr]
    runs = router_client.get(f"/api/verify/runs/{pid}").json()
    tw2 = next(r for r in runs if r["task_id"] == "TW2")
    assert tw2["status"] == "done" and tw2["round"] == 1 and tw2["research_task_id"] == "TR1"
    assert tw2["layers"] == ["l1", "l2"] and tw2["tokens"] == 42 and tw2["seconds"] == 0.2
    assert tw2["unsupported"] == 1 and tw2["verified"] == 0 and tw2["notes"] == ["ok note"]
    detail = router_client.get(f"/api/verify/runs/{pid}/TW2").json()
    assert {"summary", "trace", "report", "report_artifact", "research_questions"}.issubset(detail)
    assert detail["report_artifact"]["artifact_id"] == "vr-TW2"
    fu = router_client.post(f"/api/verify/runs/{pid}/TW2/follow-up", json={"claim_ids": ["C1"]}).json()
    res_created = router_client.portal.call(system.manager.get_task, fu["research_task_id"])  # type: ignore[union-attr]
    assert res_created["inputs"]["research_questions"] == ["Is it true that Workers scale cleanly?"]
    assert router_client.get(f"/api/verify/runs/{pid}/NOPE").json()["detail"] == "Verification step not found."
    cap_resp = router_client.post(f"/api/verify/runs/{pid}/TCAP/follow-up", json={"questions": ["Q?"]})
    assert cap_resp.status_code == 409
    assert cap_resp.json()["detail"] == "Nothing to research, or the limit of 3 follow-up rounds is reached."


# ================================================================================================ Wave 3 Killers


async def test_entail_independent_compare_aggregate_pipeline_wave3() -> None:
    # entail: full SYSTEM start, exact swapped=False order (Claim before Source passages)
    assert entail.SYSTEM.startswith("You are a strict fact checker.")
    msgs = entail.messages("TheClaim", [("https://u", "TheBody")])
    assert msgs[1]["content"].startswith("Claim: TheClaim\n\nSource passages:\n<<<PAGE source=https://u")
    assert msgs[1]["content"].endswith("\n\nDo the passages support the claim?")

    # independent: Queries schema max_length=4, exact 29 vs 30 char boundary, dedup sees 2 distinct URLs
    assert independent.Queries.model_fields["queries"].metadata[0].max_length == 4
    assert independent.best_passages("alpha1 beta2 gamma3 abcd 1234", _page("Alpha1 beta2 gamma3 abcd 1234")) == []
    s30_txt = "Alpha1 beta2 gamma3 abcde 1234"
    assert len(independent.best_passages("alpha1 beta2 gamma3 abcde 1234", _page(s30_txt))) == 1
    p_a = _FixedProvider(["https://dup.test/"])
    p_b = _FixedProvider(["https://dup.test/X"])
    pages = {
        "https://dup.test/": _page("Alpha1 beta2 gamma3 shared one.", url="https://dup.test/"),
        "https://dup.test/X": _page("Alpha1 beta2 gamma3 shared two.", url="https://dup.test/X"),
    }
    ret = await independent.retrieve(
        "Alpha1 beta2 gamma3", providers=[p_a, p_b],
        lookup=lambda h: _async_val(pages.get(h.url)), exclude_urls=set(), llm=None, usage=Usage(),
    )
    assert ret.pages_seen == 2

    # compare: multiple signals joined with "; " in rule rationale
    p_both = Passage(url="https://b.test", host="b.test", text="not stateful since 2022", overlap=0.7)
    [c_both] = await compare.compare("stateful in 2020", [p_both], llm=None, usage=Usage())
    assert c_both.judgement is not None and "; " in c_both.judgement.rationale

    # aggregate: R3, R4, R6, R7, R8 decide explanations use Row.why + " — judge: why" prefix when by="model"
    ok_l1 = [L1Result(evidence_id="E1", ok=True, reason="ok")]
    for label, row_id, extras in (
        ("refutes", "R3", {}),
        ("not_enough", "R4", {"swapped_label": "supports"}),
        ("supports", "R6", {"l4": [Comparison(passage=Passage(url="https://x", host="x", text="conflict"),
                                             judgement=Judgement(label="refutes"))]}),
        ("supports", "R7", {"independent_hosts": ["x.test"]}),
        ("supports", "R8", {}),
    ):
        swapped = extras.get("swapped_label")
        ac = AtomCheck(atom_id="A", text="t", l1=ok_l1,
                       l2=Judgement(label=label, swapped_label=swapped, rationale="exact why"),  # type: ignore[arg-type]
                       l4=extras.get("l4", []),
                       independent_hosts=extras.get("independent_hosts", []))
        aggregate.decide(ac, frozenset(LAYERS))
        assert ac.row == row_id and " — " in ac.explanation and "judge: exact why" in ac.explanation

    # pipeline: unsure=True blocks L4 even with providers; lookup=None blocks L3 even with providers
    p_page = _page("Sockets bind ports cleanly.", url="https://doc.test/s")
    ev = Evidence(id="E1", url=p_page.url, quote="Sockets bind ports cleanly.",
                  content_sha256=p_page.content_sha256, retrieved_at=utcnow())
    rep = ResearchReport(
        task_id="TP3", claims=[Claim(id="C1", text="Sockets bind ports cleanly", evidence_ids=["E1"])],
        evidence=[ev], sources=[Source(url=p_page.url, title="S", retrieved_at=utcnow(),
                                       content_sha256=p_page.content_sha256)],
        stop_reason="covered",
    )
    prov_spy = _FixedProvider(["https://doc.test/other"])
    llm_u = FakeLLM(default=None).on_schema(
        EntailAnswer,
        lambda c: EntailAnswer(verdict="supports" if "Source passages" in c.messages[1].content.split("\n\n")[1]
                               else "not_enough", rationale="flip"),
    )
    tr_u = VerificationTrace(task_id="TU3", project_id="P")
    await pipeline.verify_report(
        rep, pipeline.VerifyDeps(llm=llm_u, load_page=lambda q: _async_val(p_page),
                                 providers=[prov_spy], lookup=lambda h: _async_val(p_page),
                                 layers=frozenset(LAYERS), concurrency=1),
        tr_u,
    )
    assert prov_spy.ks == [] and tr_u.claims[0].atoms[0].l4 == []

    tr_nolook = VerificationTrace(task_id="TN3", project_id="P")
    await pipeline.verify_report(
        rep, pipeline.VerifyDeps(llm=None, load_page=lambda q: _async_val(p_page),
                                 providers=[prov_spy], lookup=None, layers=frozenset(LAYERS)),
        tr_nolook,
    )
    assert prov_spy.ks == []

    # benchmark: verify_item(..., use_counter=False) skips counter passages
    ctr_item = next(it for it in benchmark.load() if it.kind == "contradiction" and it.counter)
    cc_no_ctr = await benchmark.verify_item(
        ctr_item, pipeline.VerifyDeps(llm=None, load_page=benchmark.load_page, layers=frozenset(LAYERS)),
        use_counter=False,
    )
    assert all(len(a.l4) == 0 for a in cc_no_ctr.atoms)


async def test_agent_and_hooks_wave3_default_deps_and_existing() -> None:
    system = HmapSystem.in_memory()
    agent_inst = verify_agent.VerifyAgent(
        settings=Settings(research_providers=("local",), research_mode="local", verify_independent=False),
    )
    # _existing when vr present but vt missing -> [] (kills or -> and)
    rr_ref = artifact("rr-3", RESEARCH_REPORT_TYPE).model_copy(update={"access_scope": "P3"})
    vr_only = VerificationReport(task_id="T-ONLY-VR", research_report_ref=rr_ref, claim_verdicts=[])
    await system.artifacts.put(
        vr_only.model_dump_json().encode(),
        project_id="P3", artifact_type=REPORT_TYPE, media_type="application/json",
        created_by="v", artifact_id="vr-T-ONLY-VR",
    )
    t_base = TaskAssign(task_id="T-ONLY-VR", execution_id="E1", capability=VERIFY_CLAIMS, objective="v",
                        project_id="P3", artifact_refs=[], acceptance_criteria=[], context_refs=[], inputs={})
    ctx0 = AgentContext(task=t_base, agent_id="v", llm=FakeLLM(default=None), artifacts=system.artifacts,
                        context=system.contexts, logger=None)
    assert await agent_inst._existing(ctx0, "T-ONLY-VR", rr_ref) == []

    # Full VerifyAgent().handle without self.deps: tests page_artifact lookup, local providers, layers, verify_round
    pg = _page("Verify agent default path works reliably.", url="https://local.test/pg")
    pg_art = await system.artifacts.put(
        pg.model_dump_json().encode(), project_id="P3", artifact_type="page",
        media_type="application/json", created_by="res", artifact_id="pg-1",
    )
    ev = Evidence(id="E1", url=pg.url, quote="Verify agent default path works reliably.",
                  content_sha256=pg.content_sha256, retrieved_at=utcnow(), page_artifact=pg_art)
    rr = ResearchReport(
        task_id="T-DEF",
        claims=[Claim(id="C1", text="Verify agent default path works reliably", evidence_ids=["E1"])],
        evidence=[ev],
        sources=[Source(url=pg.url, title="L", retrieved_at=utcnow(), content_sha256=pg.content_sha256)],
        stop_reason="covered",
    )
    rr_art = await system.artifacts.put(
        rr.model_dump_json().encode(), project_id="P3", artifact_type=RESEARCH_REPORT_TYPE,
        media_type="application/json", created_by="res", artifact_id="rr-def",
    )
    fu_ref = artifact("vr-prev", REPORT_TYPE).model_copy(update={"access_scope": "P3"})
    t_def = TaskAssign(
        task_id="T-DEF", execution_id="E2", capability=VERIFY_CLAIMS, objective="v", project_id="P3",
        artifact_refs=[rr_art], acceptance_criteria=[], context_refs=[],
        inputs={"research_mode": "local", "layers": ["l1", "l2", "l3"], "verify_round": 2,
                "follow_up_of_verification": fu_ref.model_dump(mode="json")},
    )
    ctx_def = AgentContext(task=t_def, agent_id="v", llm=FakeLLM(default=None), artifacts=system.artifacts,
                           context=system.contexts, logger=None)
    res_def = await agent_inst.handle(t_def, ctx_def)
    vt_art = next(r for r in res_def.artifact_refs if r.artifact_id == "vt-T-DEF")
    vt_loaded = VerificationTrace.model_validate_json(await system.artifacts.get(vt_art, project_id="P3"))
    assert vt_loaded.round == 2 and vt_loaded.follow_up_of == fu_ref
    assert set(vt_loaded.layers) == {"l1", "l2"} and vt_loaded.claims[0].atoms[0].l1[0].ok

    # Redelivered check on trace with non-None research_report -> returns existing (kills and/is not in _existing)
    res_again = await agent_inst.handle(t_def, ctx_def)
    assert res_again.summary == "verification already done for this report (redelivered)"


def test_router_wave3_security_audit_ordering_and_followup_edge(router_client: TestClient) -> None:
    system: HmapSystem = router_client.app.state.system  # type: ignore[attr-defined]
    from hmap.core import policy as core_policy

    async def seed_audit() -> None:
        sinks = list(getattr(system.manager.policy, "audit_sinks", [core_policy.AUDIT]))
        sink = sinks[-1]
        await sink.write(core_policy.AuditEntry(
            at="2026-01-01T00:00:00Z", decision="deny", rule="S1", reason="blocked",
            sender="bad-agent", message_type="tool.call", message_id="m1",
        ))
        await sink.write(core_policy.AuditEntry(
            at="2026-01-01T00:00:01Z", decision="allow", rule="OK", reason="registered",
            sender="verify-1", message_type="agent.register", message_id="m2",
        ))

    router_client.portal.call(seed_audit)  # type: ignore[union-attr]
    sec = router_client.get("/api/verify/security").json()
    assert len(sec["refused"]) >= 1 and sec["registrations"] >= 1
    assert any(e["decision"] == "deny" for e in sec["refused"])

    pid = router_client.post("/api/projects", json={"name": "router-w3"}).json()["project_id"]
    rr_ref = artifact("rr-w3", RESEARCH_REPORT_TYPE).model_copy(update={"access_scope": pid})

    async def seed_runs() -> None:
        vr = VerificationReport(task_id="TR3", research_report_ref=rr_ref, claim_verdicts=[])
        await system.artifacts.put(vr.model_dump_json().encode(), project_id=pid, artifact_type=REPORT_TYPE,
                                   media_type="application/json", created_by="v", artifact_id="vr-TR3")
        # Raw JSON trace with default missing verdict -> tests c.get("verdict", "NEEDS_MORE_RESEARCH")
        raw_vt = {
            "task_id": "TR3", "project_id": pid, "status": "done", "round": 1,
            "claims": [{"claim_id": "CX", "text": "No verdict field"}],
            "started_at": "2026-01-01T00:00:00Z", "finished_at": "2026-01-01T00:01:00Z",
            "follow_up_of": {"artifact_id": "vr-0", "artifact_type": REPORT_TYPE, "version": 1,
                             "media_type": "application/json", "sha256": "a" * 64, "bytes": 1, "access_scope": pid},
            "follow_up_questions": ["Explicit Q"],
        }
        import json
        await system.artifacts.put(json.dumps(raw_vt).encode(), project_id=pid, artifact_type=TRACE_TYPE,
                                   media_type="application/json", created_by="v", artifact_id="vt-TR3")
        raw_vt2 = {
            "task_id": "TR3-OLD", "project_id": pid, "status": "done", "round": 0,
            "claims": [], "started_at": "2025-01-01T00:00:00Z",
        }
        await system.artifacts.put(json.dumps(raw_vt2).encode(), project_id=pid, artifact_type=TRACE_TYPE,
                                   media_type="application/json", created_by="v", artifact_id="vt-TR3-OLD")

    router_client.portal.call(seed_runs)  # type: ignore[union-attr]
    runs = router_client.get(f"/api/verify/runs/{pid}").json()
    assert [r["task_id"] for r in runs] == ["TR3", "TR3-OLD"]
    tr3 = runs[0]
    assert tr3["needs_more"] == 1 and tr3["verified"] == 0 and tr3["unsupported"] == 0 and tr3["conflicting"] == 0
    assert tr3["finished_at"] == "2026-01-01T00:01:00Z" and tr3["follow_up_of"]["artifact_id"] == "vr-0"
    assert tr3["follow_up_questions"] == ["Explicit Q"]

    # Explicit questions > 300 chars caps at 300 and overrides claim_ids (and not questions)
    long_q = "Q" * 350
    fu = router_client.post(f"/api/verify/runs/{pid}/TR3/follow-up",
                            json={"claim_ids": ["CX"], "questions": [long_q]}).json()
    res_task = router_client.portal.call(system.manager.get_task, fu["research_task_id"])  # type: ignore[union-attr]
    assert res_task["inputs"]["research_questions"] == ["Q" * 300]

    detail_after = router_client.get(f"/api/verify/runs/{pid}/TR3").json()
    assert len(detail_after["follow_ups"]) == 2
    assert {"task_id", "capability", "state", "objective"}.issubset(detail_after["follow_ups"][0])
    assert router_client.post(f"/api/verify/runs/{pid}/NOPE/follow-up", json={}).json()["detail"] == (
        "Verification step not found."
    )
