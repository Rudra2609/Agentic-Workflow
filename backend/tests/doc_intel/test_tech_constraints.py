from hmap.agents.doc_intel.merge import Candidate, assemble, tech_constraints
from hmap.agents.doc_intel.model import Block, SourceDocument


def make_candidate(kind: str, text: str, start: int = 0) -> Candidate:
    block = Block(
        id="b1",
        type="paragraph",
        text=text,
        section_path=["Brief", "Requirements"],
        char_start=start,
        char_end=start + len(text),
        page=1,
    )
    document = SourceDocument(
        doc_id="d1",
        name="brief.txt",
        blocks=[block],
        text=text,
    )
    return Candidate(
        kind=kind,
        text=text,
        doc_index=0,
        document=document,
        block=block,
        quote=text,
        char_span=(start, start + len(text)),
        origin="rules",
        priority="must",
    )


def test_extracts_frontend_backend_and_database_technologies() -> None:
    sentence = (
        "Develop an online exam portal using React.js for the frontend, "
        "Django REST Framework for the backend and PostgreSQL for the database."
    )
    requirement = make_candidate("R", sentence)

    constraints = tech_constraints([requirement])

    assert [c.kind for c in constraints] == ["C", "C", "C"]
    assert [c.ckind for c in constraints] == [
        "technology", "technology", "technology"
    ]
    assert [c.text for c in constraints] == [
        "Use React.js for the frontend.",
        "Use Django REST Framework for the backend.",
        "Use PostgreSQL for the database.",
    ]

    for constraint in constraints:
        assert constraint.quote == sentence
        assert constraint.block is requirement.block
        assert constraint.char_span == requirement.char_span
        assert constraint.doc_index == requirement.doc_index
        assert constraint.document is requirement.document
        assert constraint.priority == requirement.priority
        assert constraint.origin == "rules"

    assembled = assemble([requirement, *constraints])
    assert len(assembled.requirements) == 1
    assert [c.text for c in assembled.constraints] == [
        "Use React.js for the frontend.",
        "Use Django REST Framework for the backend.",
        "Use PostgreSQL for the database.",
    ]


def test_requirement_without_technology_choice_adds_no_constraints() -> None:
    requirement = make_candidate(
        "R", "Develop a portal that lets students take exams."
    )

    assert tech_constraints([requirement]) == []


def test_existing_technology_constraint_is_not_duplicated() -> None:
    requirement = make_candidate(
        "R", "Develop a portal using Python 3.11 for the backend."
    )
    existing = make_candidate("C", "Use Python 3.11 only.", start=100)
    existing.ckind = "technology"

    constraints = tech_constraints([requirement, existing])

    assert len(constraints) == 0


def test_dijkstra_node_word_does_not_create_nodejs_constraint() -> None:
    requirement = make_candidate(
        "R",
        "Implement Dijkstra's algorithm using a priority queue, "
        "where each node stores its distance.",
    )

    assert tech_constraints([requirement]) == []


def test_express_verb_does_not_create_expressjs_constraint() -> None:
    requirement = make_candidate(
        "R",
        "Users must be able to express their answers using free text.",
    )

    assert tech_constraints([requirement]) == []


def test_rest_word_does_not_create_rest_constraint() -> None:
    requirement = make_candidate(
        "R",
        "Using the first file, compute the average and print the rest "
        "of the rows.",
    )

    assert tech_constraints([requirement]) == []


def test_role_is_assigned_only_to_the_following_technology() -> None:
    requirement = make_candidate(
        "R",
        "Develop a portal using Django and React for the frontend.",
    )

    constraints = tech_constraints([requirement])

    assert [constraint.text for constraint in constraints] == [
        "Use Django.",
        "Use React.js for the frontend.",
    ]
