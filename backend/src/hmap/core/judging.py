"""First stage of the combined judge (29 Nov, docs/members/1/brief-and-judge-plan.md): the Perplexity Decider finds
WHETHER there is a problem and WHERE, so the written judge (Qwen on Groq) is only asked to explain that part.

``screen`` asks two typed questions about numbered parts (``PART_1..n`` plus ``MISSING``). The first one depends on the
``style`` (``HMAP_DECIDER_STYLE``):

- ``binary``: ``issue`` (yes/no): is there a problem? It cannot say HOW MUCH is missing (a requirement with one test
  passing and one failing scores 100 %, like a broken one), so ...
- ``three_way``: ``verdict`` (choice MET / PARTLY_MET / NOT_MET), and
- ``score``: ``met`` (rubric 0-4, "not met at all" .. "fully met"; the expected level is "how much is met")

also give a ``severity`` (PARTIAL or FAIL) for the judge to compare with. ``where`` (choice) is always asked: which
part has the problem, or is something missing from every part?

The parts go in both orders (the same order-bias control as the review judge) and the probabilities are averaged.
p(issue) >= ``confidence`` -> ``issue`` (with the top part, plus a second part when its probability reaches
``second_part``); p(issue) <= 1 - ``confidence`` -> ``clear``; otherwise, or without a Decider -> ``unsure``.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

from hmap.core.llm.base import ClassifyAnswer, ClassifyQuestion

MISSING = "MISSING"
MAX_PARTS = 40
PART_PREVIEW = 300


Style = Literal["binary", "three_way", "score"]
LEVELS = ("0", "1", "2", "3", "4")
LEVEL_TEXT = {"0": "Not met at all: nothing in the evidence shows it",
              "1": "Mostly not met: only a small part is shown", "2": "About half met",
              "3": "Mostly met: a small part is missing or failing",
              "4": "Fully met: the evidence shows every part of it"}
VERDICT_TEXT = {"MET": "Fully met: the evidence shows every part of it.",
                "PARTLY_MET": "Partly met: some parts are shown, others fail or have no evidence.",
                "NOT_MET": "Not met: the evidence shows it does not work, or shows nothing of it."}
FAIL_BELOW = 1.0      # expected score (0-4) under this = not met; chosen before the evaluation, not tuned on it


@dataclass
class Screen:
    verdict: Literal["clear", "issue", "unsure"]
    p_issue: float | None = None
    parts: list[int] = field(default_factory=list)          # 0-based indexes of the parts to check
    missing: bool = False                                   # the problem is something absent from every part
    where: dict[str, float] = field(default_factory=dict)   # averaged part probabilities
    calls: int = 0
    severity: Literal["PARTIAL", "FAIL"] | None = None      # three_way / score only: how bad the issue is
    met: float | None = None                                # score only: expected level / 4 ("how much is met")

    def note(self) -> str:
        if self.p_issue is None:
            return "Decider: no answer"
        where = (", ".join(f"part {i + 1}" for i in self.parts) or "") + (" / missing" if self.missing else "")
        extra = (f"; {where}" if where.strip() else "") + (f"; {self.severity}" if self.severity else "") + \
            (f"; {self.met:.0%} met" if self.met is not None else "")
        return f"Decider: {self.verdict} (p(issue)={self.p_issue:.2f}{extra})"


def _questions(parts: list[str], instructions: str, style: Style) -> list[ClassifyQuestion]:
    crit = {f"PART_{i + 1}": f"The problem is in this part: {p[:PART_PREVIEW]}" for i, p in enumerate(parts)}
    crit[MISSING] = "Something required is missing entirely (it is in none of the parts)."
    where = ClassifyQuestion(name="where", kind="choice", options=[*crit], criteria=crit,
                             instructions="Which part contains the problem?")
    if style == "three_way":
        return [ClassifyQuestion(name="verdict", kind="choice", options=[*VERDICT_TEXT], criteria=dict(VERDICT_TEXT),
                                 instructions="How far does the evidence show the requirement is met?"), where]
    if style == "score":
        return [ClassifyQuestion(name="met", kind="score", options=list(LEVELS), criteria=dict(LEVEL_TEXT),
                                 instructions="How fully does the evidence show the requirement is met?"), where]
    return [ClassifyQuestion(name="issue", kind="bool", instructions=instructions,
                             criteria={"yes": "There is at least one real problem.",
                                       "no": "Everything required is there and correct."}), where]


def _state(task: str, parts: list[str], order: list[int]) -> dict[str, str]:
    return {"task": task, "parts": "\n".join(f"PART_{i + 1}: {parts[i]}" for i in order)}


@dataclass
class _Read:
    p_issue: float
    where: dict[str, float]
    partial: float | None = None       # share of the issue that is "partly" (three_way) or the expected level (score)


def _read(answers: list[ClassifyAnswer], style: Style) -> _Read | None:
    by = {a.name: a for a in answers}
    where = dict(by["where"].probabilities) if "where" in by else {}
    if "where" in by and not where:
        where = {by["where"].answer: 1.0}
    if style == "three_way":
        if "verdict" not in by:
            return None
        pr = by["verdict"].probabilities or {by["verdict"].answer: 1.0}
        met, partly, not_met = (float(pr.get(k, 0.0)) for k in VERDICT_TEXT)
        return _Read(1.0 - met, where, partly / (partly + not_met) if partly + not_met > 0 else None)
    if style == "score":
        if "met" not in by:
            return None
        pr = by["met"].probabilities or {by["met"].answer: 1.0}
        total = sum(pr.values()) or 1.0
        expected = sum(int(k) * v for k, v in pr.items() if k in LEVELS) / total
        return _Read(1.0 - pr.get("4", 0.0) / total, where, expected)
    if "issue" not in by:
        return None
    p = by["issue"].probabilities.get("yes")
    if p is None:
        p = 1.0 if by["issue"].answer == "yes" else 0.0
    return _Read(float(p), where)


async def screen(llm: Any, *, task: str, parts: list[str], instructions: str, confidence: float = 0.7,
                 second_part: float = 0.25, both_orders: bool = True, style: Style = "binary") -> Screen:
    decide = getattr(llm, "decide", None)
    parts = [p for p in parts if p.strip()][:MAX_PARTS]
    if decide is None or not parts:
        return Screen("unsure")
    questions = _questions(parts, instructions, style)
    orders = [list(range(len(parts)))]
    if both_orders and len(parts) > 1:
        orders.append(list(reversed(orders[0])))
    results: list[_Read] = []
    calls = 0
    for order in orders:
        try:
            answers = await decide(_state(task, parts, order), questions)
        except Exception:
            answers = None
        calls += 1
        got = _read(answers, style) if answers else None
        if got is None:
            if not results:
                return Screen("unsure", calls=calls)
            break
        results.append(got)
    p = sum(r.p_issue for r in results) / len(results)
    labels = {label for r in results for label in r.where}
    where = {label: sum(r.where.get(label, 0.0) for r in results) / len(results) for label in labels}
    severity: Literal["PARTIAL", "FAIL"] | None = None
    met: float | None = None
    shares = [r.partial for r in results if r.partial is not None]
    if shares:
        share = sum(shares) / len(shares)
        if style == "score":
            met = share / 4
            severity = "FAIL" if share < FAIL_BELOW else "PARTIAL"
        else:
            severity = "PARTIAL" if share >= 0.5 else "FAIL"
    if p >= confidence:
        ranked = sorted(where.items(), key=lambda kv: -kv[1])
        picked = [ranked[0][0]] if ranked else [MISSING]
        if len(ranked) > 1 and ranked[1][1] >= second_part:
            picked.append(ranked[1][0])
        idx = sorted(int(x.split("_")[1]) - 1 for x in picked if x.startswith("PART_"))
        return Screen("issue", p, idx, MISSING in picked, where, calls, severity, met)
    if p <= 1.0 - confidence:
        return Screen("clear", p, [], False, where, calls, None, met)
    return Screen("unsure", p, [], False, where, calls, severity, met)


RULE_TEXT = ("The reviewer's analysis below is a claim by another model, not evidence: check it against the parts. "
             "How far does the evidence show the requirement is met?")


async def rule(llm: Any, *, task: str, parts: list[str], analysis: str,
               both_orders: bool = True) -> Literal["PASS", "PARTIAL", "FAIL"] | None:
    """Second Decider stage (29 Nov, "the judge explains, the Decider rules"): the judge model's written analysis
    goes into the state next to the evidence, and the Decider gives the final met / partly / not-met verdict (both
    orders, probabilities averaged). ``None`` when it cannot answer; the caller keeps the judge's own verdict then."""
    decide = getattr(llm, "decide", None)
    parts = [p for p in parts if p.strip()][:MAX_PARTS]
    if decide is None or not parts:
        return None
    question = ClassifyQuestion(name="verdict", kind="choice", options=[*VERDICT_TEXT], criteria=dict(VERDICT_TEXT),
                                instructions=RULE_TEXT)
    orders = [list(range(len(parts)))]
    if both_orders and len(parts) > 1:
        orders.append(list(reversed(orders[0])))
    totals = dict.fromkeys(VERDICT_TEXT, 0.0)
    answered = 0
    for order in orders:
        state = {**_state(task, parts, order), "reviewer_analysis": analysis[:1500]}
        try:
            answers = await decide(state, [question])
        except Exception:
            answers = None
        if not answers:
            continue
        pr = answers[0].probabilities or {answers[0].answer: 1.0}
        for k in totals:
            totals[k] += float(pr.get(k, 0.0))
        answered += 1
    if not answered:
        return None
    best = max(totals, key=lambda k: totals[k])
    return {"MET": "PASS", "PARTLY_MET": "PARTIAL", "NOT_MET": "FAIL"}[best]  # type: ignore[return-value]

