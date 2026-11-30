"""White-box tests: the message contracts every agent shares (core/contracts).

Covers the validation branches a well-behaved agent never hits: malformed versions, broken task graphs, a payload
that is not a message, and the schema export entry point."""

import runpy
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from hmap.core.contracts import TaskGraph, make_envelope
from hmap.core.contracts.common import is_compatible, parse_version
from hmap.core.contracts.domain import PlanTask
from hmap.core.contracts.examples import all_examples
from hmap.core.contracts.export import all_schemas
from hmap.core.errors import InvalidMessage, SchemaUnsupported


def _t(tid: str, *deps: str) -> PlanTask:
    return PlanTask(id=tid, title=tid.upper(), agent_capability="x", depends_on=list(deps))


def test_parse_version() -> None:
    assert parse_version("1.0") == (1, 0)
    with pytest.raises(SchemaUnsupported):
        parse_version("one.zero")            # branch: not integers
    with pytest.raises(SchemaUnsupported):
        parse_version("1.0.0")               # branch: wrong number of parts
    assert is_compatible("1.7") and not is_compatible("2.0")


def test_task_graph_rejects_duplicate_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate task ids"):
        TaskGraph(project_id="p", tasks=[_t("a"), _t("a")])


def test_task_graph_rejects_unknown_dependency_and_coverage() -> None:
    with pytest.raises(ValidationError, match="depends on unknown"):
        TaskGraph(project_id="p", tasks=[_t("a", "zzz")])
    with pytest.raises(ValidationError, match="references unknown task"):
        TaskGraph(project_id="p", tasks=[_t("a")], coverage_matrix={"FR-1": ["nope"]})


def test_task_graph_rejects_a_cycle_and_accepts_a_dag() -> None:
    with pytest.raises(ValidationError, match="cycle"):
        TaskGraph(project_id="p", tasks=[_t("a", "b"), _t("b", "a")])
    # "a" is listed first and depends on "b", so "b" is already visited when the outer loop reaches it
    graph = TaskGraph(project_id="p", tasks=[_t("a", "b"), _t("b")], coverage_matrix={"FR-1": ["a"]})
    assert graph.edges == [{"from": "b", "to": "a"}]


def test_make_envelope_refuses_a_non_message_payload() -> None:
    with pytest.raises(InvalidMessage, match="not a message payload"):
        make_envelope(_t("a"), sender="tester", correlation_id="c-1")


def test_examples_and_schemas_cover_every_contract() -> None:
    examples = all_examples()
    assert any(k.startswith("message:") for k in examples) and "event:DomainEvent" in examples
    schemas = all_schemas()
    assert "Envelope.schema.json" in schemas and "DomainEvent.schema.json" in schemas


def test_export_script_writes_every_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    # the ``python -m hmap.core.contracts.export <dir>`` entry point
    monkeypatch.setattr(sys, "argv", ["export", str(tmp_path)])
    sys.modules.pop("hmap.core.contracts.export", None)
    runpy.run_module("hmap.core.contracts.export", run_name="__main__")
    assert f"schemas to {tmp_path}" in capsys.readouterr().out
    assert (tmp_path / "Envelope.schema.json").is_file()
    assert len(list(tmp_path.rglob("*.schema.json"))) == len(all_schemas())


def test_task_lookup_by_id() -> None:
    graph = TaskGraph(project_id="p", tasks=[_t("a"), _t("b", "a")])
    assert graph.task("b").depends_on == ["a"]


def test_requirement_set_marks_must_add_up() -> None:
    from hmap.core.contracts.domain import RequirementSet
    from hmap.core.contracts.examples import DOMAIN_EXAMPLES

    data = DOMAIN_EXAMPLES["RequirementSet"].model_dump()
    if not data.get("evaluation_criteria"):
        pytest.skip("example has no evaluation criteria")
    total = sum(c["max_marks"] for c in data["evaluation_criteria"])
    assert RequirementSet.model_validate({**data, "total_marks": total}).total_marks == total   # sum matches
    with pytest.raises(ValidationError, match="criteria marks sum"):
        RequirementSet.model_validate({**data, "total_marks": total + 5})
    assert RequirementSet.model_validate({**data, "total_marks": None}).total_marks is None   # no total to check
