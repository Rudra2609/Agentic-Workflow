"""2026-11-20 (Member 1): the review passed a Lab 3 project whose code called itself a "stub implementation" /
"skeleton" / "placeholder", on trivial passing tests, with two deliverables nothing had checked and a "report (PDF)"
met by Markdown. These pin the three fixes: placeholder code is PARTIAL, unchecked must deliverables block, and a
format gap is PARTIAL for a person to fix."""

from hmap.agents.review import checks
from hmap.agents.review.aggregate import blocking, combine
from hmap.agents.review.evidence import _deliverable, placeholder_lines
from hmap.agents.review.model import Check, Decided, DeliverableEv, Evidence, Item, TestEv
from hmap.core.contracts.domain import AccuracyReport, DocBundle

LAB3_ANALYSIS = '''def analyze_package(package):
    """
    Analyze a proposed insurance package.

    This stub implementation returns a basic structure with no issues,
    a generic suggestion, and a placeholder competitive price.
    """
    price = 100.0  # placeholder competitive price
    return {"price": price}
'''

REAL = '''"""TODO-list app: a todo is one item of the list."""

class Store:
    def save(self, todo):  # keep it simple: one dict
        raise NotImplementedError   # abstract: subclasses choose the storage
'''


def test_placeholder_lines_reads_comments_and_docstrings_only() -> None:
    hits = placeholder_lines("app/analysis.py", LAB3_ANALYSIS)
    assert [h.split(":")[1] for h in hits] == ["5", "6", "8"]
    assert hits[0].startswith("app/analysis.py:5: This stub implementation")
    assert placeholder_lines("app/store.py", REAL) == []                    # lower-case "todo" is a feature word
    assert placeholder_lines("app/x.py", "x = 1  # TODO handle errors\n") == ["app/x.py:1: x = 1  # TODO handle errors"]
    assert placeholder_lines("tests/test_core.py", LAB3_ANALYSIS) == []      # tests may stub things
    assert placeholder_lines("README.md", "a placeholder\n") == []           # not source
    assert placeholder_lines("src/Form.tsx", '<input placeholder="Email" />\n') == []   # JSX attribute, not prose
    assert placeholder_lines("src/a.ts", "run(); // placeholder until the API exists\n") == \
        ["src/a.ts:1: run(); // placeholder until the API exists"]


def test_placeholder_code_beats_passing_tests() -> None:
    item = Item(id="R15", text="Analyse a proposed package and give a competing price", evidence=Evidence(
        tests=[TestEv(name="tests: Test insurance package analysis", status="passed", covers=["R15"])],
        placeholders=placeholder_lines("app/analysis.py", LAB3_ANALYSIS)))
    c = checks.run(item)
    assert (c.verdict, c.category, c.module, c.no_action) == ("PARTIAL", "INCORRECT", "app/analysis.py", False)
    assert "stub implementation" in c.reasons[0]
    item.evidence.placeholders = []
    assert checks.run(item).verdict == "PASS"                                 # unchanged without placeholder code


def _decided(item: Item, check: Check, judge: str | None = None) -> Decided:
    verdict, source = combine(check.verdict, judge)  # type: ignore[arg-type]
    return Decided(item=item, check=check, verdict=verdict, source=source)


def test_unchecked_must_deliverable_blocks_but_unchecked_constraint_does_not() -> None:
    prompts = Item(id="D2", kind="deliverable", text="Prompts developed at each stage of the pipeline",
                   evidence=Evidence(deliverables=[DeliverableEv(name="Prompts", present=None)]))
    rule = Item(id="C2", kind="constraint", text="Submit before Friday")
    ds = [_decided(prompts, checks.run(prompts)), _decided(rule, Check(verdict="UNDECIDED"))]
    assert [d.source for d in ds] == ["none", "none"]
    assert {d.item.id for d in blocking(ds)} == {"D2"}


def test_report_asked_as_pdf_but_made_as_markdown() -> None:
    bundle = DocBundle(task_id="T-1", readme_ref=None, accuracy_report=AccuracyReport(grounded_pct=100),
                       report_sections_ref={"artifact_id": "drp-T-1", "artifact_type": "doc-report", "version": 1,
                                            "uri": "file://x", "sha256": "0" * 64, "media_type": "text/markdown",
                                            "size_bytes": 1, "created_by": "docgen", "access_scope": "P",
                                            "created_at": "2026-11-20T00:00:00Z"})
    ev = _deliverable("A short report (2-3 pages) (PDF)", {"app/core.py": ""}, bundle)
    assert ev.present and ev.format_gap == "asked as PDF, made as Markdown"
    item = Item(id="D4", kind="deliverable", text="A short report (PDF)", evidence=Evidence(deliverables=[ev]))
    c = checks.run(item)
    assert (c.verdict, c.no_action) == ("PARTIAL", True) and "export it before handing in" in c.reasons[0]
    assert blocking([_decided(item, c)]) == []                    # a person's step: noted, never a revision loop
    plain = _deliverable("A short report", {"app/core.py": ""}, bundle)
    assert plain.present and plain.format_gap == ""


def test_coding_steps_that_wrote_nothing() -> None:
    passed = [TestEv(name="tests: Test pipeline stages", status="passed", covers=["R3", "R4"])]

    def item(rid: str, reason: str, steps: int = 1) -> Item:
        return Item(id=rid, text="x", evidence=Evidence(tests=passed, code_steps=steps, empty_steps=["the step"],
                                                        empty_reason=reason))

    c = checks.run(item("R3", "placeholder"))                       # Lab 3: "plan: Add placeholder stakeholder ..."
    assert (c.verdict, c.category, c.no_action) == ("PARTIAL", "INCORRECT", False)
    assert "only planned a placeholder" in c.reasons[0]
    for reason, words in (("no_model", "no model answered"), ("gave_up", "stalled")):
        c = checks.run(item("R4", reason))
        assert (c.verdict, c.no_action) == ("PARTIAL", True) and words in c.reasons[0]
    assert checks.run(item("R3", "")).verdict == "PASS"               # "already handled": the tests decide
    # deliverables are linked to a guessed owner step: their own presence check decides
    deliverable = Item(id="D1", kind="deliverable", text="Working code", evidence=Evidence(
        code_steps=1, empty_steps=["first code step"], empty_reason="placeholder",
        deliverables=[DeliverableEv(name="Working code", present=True, where="8 source file(s)")]))
    assert checks.run(deliverable).verdict == "PASS"
    # a constraint is about what the code uses, not whether it is finished
    constraint = Item(id="C1", kind="constraint", text="Use LangChain", evidence=Evidence(
        facts=["the code imports langchain"], placeholders=["app/pipeline.py:3: skeleton"]))
    assert checks.run(constraint).verdict == "PASS"


def test_real_scenario_and_hardcoded_example_flagged_as_placeholder() -> None:
    placeholder_mod = '''def identify_issues():
    """Return sample findings."""
    # In a real scenario, inspect AST or run tests instead of this hard-coded example.
    # Fallback returns a hard-coded response until grading runs.
    return ["example issue"]
'''
    hits = placeholder_lines("app/requirements.py", placeholder_mod)
    assert len(hits) == 2
    assert any("In a real scenario" in h for h in hits)
    assert any("hard-coded response" in h for h in hits)
    item = Item(id="R1", text="Implement quiz logic", evidence=Evidence(
        tests=[TestEv(name="tests: Test the work passed", status="passed", covers=["R1"])],
        placeholders=hits))
    c = checks.run(item)
    assert (c.verdict, c.category, c.module) == ("PARTIAL", "INCORRECT", "app/requirements.py")


def test_ordinary_static_comments_are_not_flagged_as_placeholders() -> None:
    normal_mod = '''# run static analysis with ruff before committing
# static data served by the web app (images, CSS)
# static list of quiz questions, loaded at start
ASSETS_DIR = "static"
'''
    assert placeholder_lines("app/quiz.py", normal_mod) == []
