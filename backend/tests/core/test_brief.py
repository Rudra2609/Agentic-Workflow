"""The shared project brief: built from a requirement set, sliced per step, looked up by id."""

from hmap.core.brief import (
    brief_content,
    brief_context_id,
    brief_from_content,
    build_brief,
    is_brief_ref,
    lookup,
    slice_brief,
)
from hmap.core.contracts import ContextRef, RequirementSet
from hmap.core.contracts.domain import Constraint, Deliverable, Requirement, SourceRef
from hmap.core.contracts.examples import REQUIREMENT_SET

SRC = SourceRef(doc_id="ART-DOC-1", page=2, quote="Use a REST API", folder="Part A")


def rich_set() -> RequirementSet:
    return REQUIREMENT_SET.model_copy(update={
        "requirements": [*REQUIREMENT_SET.requirements,
                         Requirement(id="R3", text="Expose a REST API " + "with detail " * 40, source_ref=SRC)],
        "constraints": [*REQUIREMENT_SET.constraints,
                        Constraint(id="C2", text="Report at most 10 pages, PDF", kind="format"),
                        Constraint(id="C3", text="Submit through the course portal by Friday", kind="process"),
                        Constraint(id="C4", text="Name the zip <roll>_lab3.zip", kind="other")],
        "deliverables": [*REQUIREMENT_SET.deliverables, Deliverable(id="D2", name="report")]})


def test_brief_keeps_every_item_and_builds_guidelines() -> None:
    rs = rich_set()
    brief = build_brief(rs)
    assert [r.id for r in brief.requirements] == ["R1", "R2", "R3"]
    assert brief.requirements[2].text == rs.requirements[2].text          # never cut
    kinds = {g.id: g.kind for g in brief.guidelines}
    # technology is a build rule, not a submission guideline; every other kind and every deliverable is
    assert kinds == {"C2": "format", "C3": "process", "C4": "other", "D1": "deliverable", "D2": "deliverable"}
    assert next(g.text for g in brief.guidelines if g.id == "D1") == "Submit server.py and client.py as zip"
    assert next(g.text for g in brief.guidelines if g.id == "D2") == "Submit report"
    assert brief.total_marks == 100 and brief.open_questions == rs.open_questions


def test_content_round_trip_and_ids() -> None:
    brief = build_brief(rich_set())
    assert brief_from_content(brief_content(brief)) == brief
    assert brief_from_content({"kind": "something-else", "brief": {}}) is None
    assert brief_from_content({"kind": "project-brief"}) is None
    assert brief_context_id("P1") == "CTX-brief-P1"
    assert is_brief_ref(ContextRef(context_id="CTX-brief-P1", version=2))
    assert not is_brief_ref(ContextRef(context_id="CTX-123", version=1))


def test_slice_gives_the_steps_requirements_in_full_and_all_rules() -> None:
    brief = build_brief(rich_set())
    s = slice_brief(brief, ["R3"])
    assert len(s.requirements) == 1 and s.requirements[0].startswith("R3 (must, functional) [Part A]: Expose")
    assert s.requirements[0].endswith(rich_set().requirements[2].text)
    assert s.technology == ["C1: Python 3 standard library only"]
    assert len(s.guidelines) == 5 and s.other_requirements == 2
    assert s.marking == ["E1: Correct broadcast (60 marks)", "E2: Report (40 marks)"]
    text = s.text()
    for part in ("Requirements for this step:", "Technology rules:", "Submission guidelines:", "Marking:",
                 "C3 (process): Submit through the course portal by Friday", "2 other requirement(s)"):
        assert part in text


def test_slice_without_ids_covers_everything() -> None:
    s = slice_brief(build_brief(rich_set()), [])
    assert len(s.requirements) == 3 and s.other_requirements == 0


def test_lines_respect_the_budget_and_say_what_was_cut() -> None:
    s = slice_brief(build_brief(rich_set()), [])
    lines = s.lines(max_chars=200)
    assert sum(len(x) + 1 for x in lines[:-1]) <= 200
    assert lines[-1].endswith("not shown; ask for them by id)")
    assert "Requirements for this step:" in lines            # highest priority section first


def test_lookup_by_id_and_section() -> None:
    brief = build_brief(rich_set())
    assert lookup(brief, "r3").startswith("R3 (must, functional) [Part A]")
    assert 'source (page 2): "Use a REST API"' in lookup(brief, "R3")
    assert lookup(brief, "C2") == "C2 (format): Report at most 10 pages, PDF"
    assert lookup(brief, "D1") == "D1: server.py and client.py (zip)"
    assert lookup(brief, "E1") == "E1: Correct broadcast (60 marks)"
    assert "C4 (other)" in lookup(brief, "guidelines")
    assert lookup(brief, "deliverables").splitlines() == ["D1: server.py and client.py (zip)", "D2: report"]
    assert lookup(brief, "questions") == "Is IPv6 support required?"
    assert lookup(brief, "R99") is None
    assert lookup(build_brief(REQUIREMENT_SET.model_copy(update={"open_questions": []})), "questions") is None
