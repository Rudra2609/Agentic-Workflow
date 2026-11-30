"""First stage of the combined judge: ``screen`` (29 Nov)."""

from typing import Any

from hmap.core.judging import MISSING, Screen, rule, screen
from hmap.core.llm.base import ClassifyAnswer, ClassifyQuestion

PARTS = ["test test_ten_clients: failed", "README explains the design", "deliverable report.pdf: present"]


def answers(p: float, where: dict[str, float] | None = None) -> list[ClassifyAnswer]:
    out = [ClassifyAnswer(name="issue", answer="yes" if p >= 0.5 else "no",
                          probabilities={"yes": p, "no": round(1 - p, 4)})]
    if where is not None:
        out.append(ClassifyAnswer(name="where", answer=max(where, key=lambda k: where[k]), probabilities=where))
    return out


class Scripted:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.states: list[dict[str, str]] = []
        self.questions: list[list[ClassifyQuestion]] = []

    async def decide(self, state: dict[str, str], questions: list[ClassifyQuestion]) -> Any:
        self.states.append(state)
        self.questions.append(questions)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


async def test_clear_issue_and_unsure() -> None:
    clear = await screen(Scripted(answers(0.05, {"PART_1": 0.4, "PART_2": 0.3, MISSING: 0.3})), task="R1",
                         parts=PARTS, instructions="q")
    assert (clear.verdict, clear.parts, clear.calls) == ("clear", [], 2)
    issue = await screen(Scripted(answers(0.9, {"PART_1": 0.7, "PART_3": 0.2, MISSING: 0.1})), task="R1",
                         parts=PARTS, instructions="q")
    assert (issue.verdict, issue.parts, issue.missing) == ("issue", [0], False)
    assert issue.note() == "Decider: issue (p(issue)=0.90; part 1)"
    unsure = await screen(Scripted(answers(0.5, {"PART_1": 1.0})), task="R1", parts=PARTS, instructions="q")
    assert unsure.verdict == "unsure" and unsure.p_issue == 0.5


async def test_both_orders_are_averaged_and_the_second_part_is_added() -> None:
    llm = Scripted(answers(0.95, {"PART_2": 0.6, MISSING: 0.3, "PART_1": 0.1}),
                   answers(0.75, {"PART_2": 0.4, MISSING: 0.5, "PART_1": 0.1}))
    s = await screen(llm, task="R1: 10 clients", parts=PARTS, instructions="Is it unmet?")
    assert s.verdict == "issue" and abs((s.p_issue or 0) - 0.85) < 1e-9
    assert s.parts == [1] and s.missing                      # PART_2 0.5, MISSING 0.4 >= 0.25
    first, second = llm.states
    assert first["parts"].splitlines()[0].startswith("PART_1:")
    assert second["parts"].splitlines()[0].startswith("PART_3:")          # reversed, labels kept
    q_issue, q_where = llm.questions[0]
    assert q_issue.kind == "bool" and q_issue.instructions == "Is it unmet?"
    assert q_where.options == ["PART_1", "PART_2", "PART_3", MISSING]


async def test_no_decider_no_parts_or_no_answer_is_unsure() -> None:
    assert (await screen(object(), task="t", parts=PARTS, instructions="q")).verdict == "unsure"
    assert (await screen(Scripted(answers(0.9)), task="t", parts=["  "], instructions="q")).verdict == "unsure"
    none = await screen(Scripted(None), task="t", parts=PARTS, instructions="q")
    assert (none.verdict, none.calls, none.note()) == ("unsure", 1, "Decider: no answer")
    boom = await screen(Scripted(RuntimeError("down")), task="t", parts=PARTS, instructions="q")
    assert boom.verdict == "unsure"
    # the second order failing keeps the first answer
    half = await screen(Scripted(answers(0.1, {"PART_1": 1.0}), None), task="t", parts=PARTS, instructions="q")
    assert (half.verdict, half.calls) == ("clear", 2)
    single = await screen(Scripted(answers(0.9)), task="t", parts=["only part"], instructions="q")
    assert single.calls == 1 and single.verdict == "issue" and single.missing and single.parts == []


def test_screen_note_without_parts() -> None:
    assert Screen("clear", 0.1).note() == "Decider: clear (p(issue)=0.10)"


async def test_three_way_gives_a_severity() -> None:
    def verdict(met: float, partly: float, not_met: float) -> list[ClassifyAnswer]:
        return [ClassifyAnswer(name="verdict", answer="PARTLY_MET",
                               probabilities={"MET": met, "PARTLY_MET": partly, "NOT_MET": not_met}),
                ClassifyAnswer(name="where", answer="PART_2", probabilities={"PART_2": 0.9})]

    llm = Scripted(verdict(0.02, 0.70, 0.28))
    s = await screen(llm, task="t", parts=PARTS, instructions="q", style="three_way")
    assert (s.verdict, s.severity, s.parts) == ("issue", "PARTIAL", [1])
    assert [q.name for q in llm.questions[0]] == ["verdict", "where"] and llm.questions[0][0].kind == "choice"
    worse = await screen(Scripted(verdict(0.01, 0.2, 0.79)), task="t", parts=PARTS, instructions="q",
                         style="three_way")
    assert worse.severity == "FAIL" and "; FAIL" in worse.note()
    clear = await screen(Scripted(verdict(0.95, 0.04, 0.01)), task="t", parts=PARTS, instructions="q",
                         style="three_way")
    assert clear.verdict == "clear" and clear.severity is None
    assert (await screen(Scripted(answers(0.9)), task="t", parts=PARTS, instructions="q",
                         style="three_way")).verdict == "unsure"            # no verdict answer


async def test_score_gives_how_much_is_met() -> None:
    def met(probs: dict[str, float]) -> list[ClassifyAnswer]:
        return [ClassifyAnswer(name="met", answer=max(probs, key=lambda k: probs[k]), probabilities=probs),
                ClassifyAnswer(name="where", answer="PART_1", probabilities={"PART_1": 1.0})]

    llm = Scripted(met({"0": 0.02, "1": 0.23, "2": 0.66, "3": 0.09, "4": 0.0}))
    s = await screen(llm, task="t", parts=PARTS, instructions="q", style="score")
    assert s.verdict == "issue" and s.severity == "PARTIAL" and abs((s.met or 0) - 1.82 / 4) < 1e-9
    assert llm.questions[0][0].kind == "score" and llm.questions[0][0].options == ["0", "1", "2", "3", "4"]
    assert "46% met" in s.note()
    broken = await screen(Scripted(met({"0": 0.8, "1": 0.2})), task="t", parts=PARTS, instructions="q",
                          style="score")
    assert broken.severity == "FAIL" and broken.met == 0.05
    full = await screen(Scripted(met({"3": 0.1, "4": 0.9})), task="t", parts=PARTS, instructions="q",
                        style="score")
    assert full.verdict == "clear"
    assert (await screen(Scripted(answers(0.9)), task="t", parts=PARTS, instructions="q",
                         style="score")).verdict == "unsure"


async def test_rule_reads_the_judges_analysis_and_gives_the_final_verdict() -> None:
    def verdict(met: float, partly: float, not_met: float) -> list[ClassifyAnswer]:
        return [ClassifyAnswer(name="verdict", answer="x",
                               probabilities={"MET": met, "PARTLY_MET": partly, "NOT_MET": not_met})]

    llm = Scripted(verdict(0.1, 0.6, 0.3), verdict(0.1, 0.4, 0.5))
    assert await rule(llm, task="R1", parts=PARTS, analysis="verdict FAIL: the case test fails") == "PARTIAL"
    assert llm.states[0]["reviewer_analysis"] == "verdict FAIL: the case test fails"
    assert llm.questions[0][0].instructions.startswith("The reviewer's analysis below is a claim")
    assert await rule(Scripted(verdict(0.0, 0.1, 0.9)), task="R1", parts=["one"], analysis="a") == "FAIL"
    assert await rule(Scripted(verdict(0.9, 0.1, 0.0)), task="R1", parts=PARTS, analysis="a") == "PASS"
    assert await rule(Scripted(None), task="R1", parts=PARTS, analysis="a") is None
    assert await rule(Scripted(RuntimeError("down")), task="R1", parts=PARTS, analysis="a") is None
    assert await rule(object(), task="R1", parts=PARTS, analysis="a") is None
