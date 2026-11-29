"""Combined review judge (29 Nov): the Decider finds, the judge model explains only that part."""

from typing import Any

from hmap.agents.review.judge import FOCUS_NOTE, Judge, JudgeAnswer
from hmap.agents.review.model import Evidence, Item, TestEv
from hmap.core.llm import FakeLLM
from hmap.core.llm.base import ClassifyAnswer, ClassifyQuestion


def item() -> Item:
    return Item(id="R1", text="Accept at least 10 concurrent clients", acceptance="10 clients connect",
                evidence=Evidence(tests=[TestEv(name="test_ten_clients", status="failed", module="server.py")],
                                  facts=["server.py uses asyncio", "README mentions 10 clients"]))


def screen_answers(p: float, where: str = "PART_1") -> list[ClassifyAnswer]:
    return [ClassifyAnswer(name="issue", answer="yes" if p >= 0.5 else "no", probabilities={"yes": p, "no": 1 - p}),
            ClassifyAnswer(name="where", answer=where, probabilities={where: 0.9})]


class Combined:
    """A FakeLLM for the judge model plus a scripted Decider."""

    def __init__(self, p: float | None, *judge: JudgeAnswer, where: str = "PART_1") -> None:
        self.fake = FakeLLM(default=None)
        if judge:
            self.fake.on_schema(JudgeAnswer, *judge)
        self.p = p
        self.where = where
        self.decides = 0

    async def generate(self, *a: Any, **kw: Any) -> Any:
        return await self.fake.generate(*a, **kw)

    async def decide(self, state: dict[str, str], questions: list[ClassifyQuestion]) -> list[ClassifyAnswer] | None:
        self.decides += 1
        return None if self.p is None else screen_answers(self.p, self.where)


async def test_clear_item_passes_without_any_judge_model_call() -> None:
    llm = Combined(0.05)
    j = Judge(llm, mode="combined")
    verdict, votes, sensitive = await j.verdict(item())
    assert (verdict, sensitive) == ("PASS", False)
    assert [v.by for v in votes] == ["decider"] and votes[0].cited == ["E1", "E2", "E3"]
    assert llm.fake.calls == [] and j.calls == 0 and j.decider_calls == 2 and j.decider_decided == 1


async def test_issue_gets_one_focused_judge_call_that_explains_it() -> None:
    llm = Combined(0.92, JudgeAnswer(verdict="FAIL", rationale="test_ten_clients fails", cited=["E1"]))
    j = Judge(llm, mode="combined")
    verdict, votes, _ = await j.verdict(item())
    assert verdict == "FAIL" and [v.by for v in votes] == ["judge", "decider"]
    assert votes[0].rationale == "test_ten_clients fails"           # the item's rationale is the judge's
    assert j.calls == 1 and len(llm.fake.calls) == 1
    user = llm.fake.calls[0].messages[1].content
    assert FOCUS_NOTE in user and "E1 [CHECK]: test test_ten_clients: failed" in user
    # every other line is still shown, unmarked: the judge sees what is met next to what may not be
    assert "E2: code fact: server.py uses asyncio" in user and "E3: code fact: README mentions 10 clients" in user


async def test_missing_marks_nothing_and_shows_every_line() -> None:
    llm = Combined(0.92, JudgeAnswer(verdict="PARTIAL", cited=[]), where="MISSING")
    verdict, votes, _ = await Judge(llm, mode="combined").verdict(item())
    assert verdict == "PARTIAL" and votes[1].cited == []
    user = llm.fake.calls[0].messages[1].content
    assert all(f"E{i}:" in user for i in (1, 2, 3)) and "E1 [CHECK]" not in user   # missing: no line marked


async def test_disagreement_runs_the_votes_and_ends_partial_when_it_persists() -> None:
    passing = JudgeAnswer(verdict="PASS", cited=["E2"])
    llm = Combined(0.92, passing, passing, passing, passing)
    j = Judge(llm, mode="combined", samples=3)
    verdict, votes, _ = await j.verdict(item())
    assert verdict == "PARTIAL" and votes[0].rationale.startswith("judges disagree: Decider: issue")
    assert votes[-1].by == "decider" and votes[-1].verdict == "FAIL"
    assert j.calls == 4                                              # 1 focused + 3 normal votes

    failing_votes = Combined(0.92, passing, JudgeAnswer(verdict="FAIL", cited=["E1"]),
                             JudgeAnswer(verdict="FAIL", cited=["E1"]), JudgeAnswer(verdict="FAIL", cited=["E1"]))
    verdict, _, _ = await Judge(failing_votes, mode="combined", samples=3).verdict(item())
    assert verdict == "FAIL"                                         # the normal votes agree with the Decider


async def test_unsure_or_no_decider_uses_the_normal_votes() -> None:
    ok = JudgeAnswer(verdict="PASS", cited=["E2"])
    unsure = Combined(0.5, ok, ok, ok)
    verdict, votes, _ = await Judge(unsure, mode="combined", samples=3).verdict(item())
    assert verdict == "PASS" and len(votes) == 3 and all(v.by == "judge" for v in votes)
    none = Combined(None, ok, ok, ok)
    assert (await Judge(none, mode="combined", samples=3).verdict(item()))[0] == "PASS"


async def test_failed_focused_call_falls_back_and_single_mode_never_asks_the_decider() -> None:
    broken = Combined(0.92)                                          # every judge call fails (replay miss)
    j = Judge(broken, mode="combined")
    assert (await j.verdict(item()))[0] is None and j.failed == 2
    ok = JudgeAnswer(verdict="PASS", cited=["E2"])
    single = Combined(0.05, ok, ok, ok)
    assert (await Judge(single, samples=3).verdict(item()))[0] == "PASS" and single.decides == 0


class Styled(Combined):
    """The Decider answers the three-way question (PARTLY_MET with ``partly`` share)."""

    def __init__(self, partly: float, *judge: JudgeAnswer) -> None:
        super().__init__(0.95, *judge)
        self.partly = partly

    async def decide(self, state: dict[str, str], questions: list[ClassifyQuestion]) -> list[ClassifyAnswer] | None:
        self.decides += 1
        return [ClassifyAnswer(name="verdict", answer="PARTLY_MET", probabilities={
                    "MET": 0.02, "PARTLY_MET": 0.98 * self.partly, "NOT_MET": 0.98 * (1 - self.partly)}),
                ClassifyAnswer(name="where", answer="PART_1", probabilities={"PART_1": 0.9})]


async def test_severity_disagreement_ends_partial_and_agreement_keeps_the_verdict() -> None:
    fail = JudgeAnswer(verdict="FAIL", rationale="case-insensitive test fails", cited=["E1"])
    j = Judge(Styled(0.8, fail), mode="combined", style="three_way")
    verdict, votes, _ = await j.verdict(item())                       # Decider: partly; the judge: FAIL
    assert verdict == "PARTIAL" and j.calls == 1 and votes[0].rationale == fail.rationale
    assert votes[-1].by == "decider" and votes[-1].verdict == "PARTIAL"
    j = Judge(Styled(0.1, fail), mode="combined", style="three_way")
    assert (await j.verdict(item()))[0] == "FAIL" and j.calls == 1    # both say not met


class Ruling(Styled):
    """Screen: issue (three-way); then the Decider's ruling after reading the judge's explanation."""

    def __init__(self, ruling: str | None, *judge: JudgeAnswer) -> None:
        super().__init__(0.8, *judge)
        self.ruling = ruling
        self.states: list[dict[str, str]] = []

    async def decide(self, state: dict[str, str], questions: list[ClassifyQuestion]) -> list[ClassifyAnswer] | None:
        self.states.append(state)
        if "reviewer_analysis" not in state:
            return await super().decide(state, questions)
        if self.ruling is None:
            return None
        return [ClassifyAnswer(name="verdict", answer=self.ruling, probabilities={self.ruling: 0.9})]


async def test_judge_explains_and_the_decider_rules() -> None:
    fail = JudgeAnswer(verdict="FAIL", rationale="the case-insensitive test fails", cited=["E1"])
    llm = Ruling("NOT_MET", fail)
    j = Judge(llm, mode="combined", style="three_way", final="decider")
    verdict, votes, _ = await j.verdict(item())
    assert verdict == "FAIL" and j.calls == 1 and votes[0].rationale == fail.rationale   # Qwen's text is kept
    ruled = [s for s in llm.states if "reviewer_analysis" in s]
    assert ruled and ruled[0]["reviewer_analysis"] == "verdict FAIL: the case-insensitive test fails"
    assert j.decider_calls == 4                                       # 2 screen + 2 ruling (both orders)
    assert (await Judge(Ruling("PARTLY_MET", fail), mode="combined", style="three_way",
                        final="decider").verdict(item()))[0] == "PARTIAL"
    # an issue both found is never ruled a PASS; no ruling -> the judge rule (partly vs FAIL -> PARTIAL)
    assert (await Judge(Ruling("MET", fail), mode="combined", style="three_way",
                        final="decider").verdict(item()))[0] == "PARTIAL"
    assert (await Judge(Ruling(None, fail), mode="combined", style="three_way",
                        final="decider").verdict(item()))[0] == "PARTIAL"
