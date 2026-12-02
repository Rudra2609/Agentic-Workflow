from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from hmap.agents.planning.decompose import IdAllocator, ensure_part_coverage
from hmap.agents.planning.templates import PHASE_CAPABILITY, PLAN_CAPABILITIES
from hmap.core.contracts import Priority
from hmap.core.contracts.domain import PlanTask


@pytest.mark.parametrize("count", [7, 8])
def test_missing_requirement_preserves_acceptance_criteria(count):
    missing = SimpleNamespace(
        id="FR-11",
        text="Export diary backup including owned entries.",
        type="functional",
        priority="must",
    )
    build = PlanTask(
        id="T1",
        title="Export diary backup",
        description="Export diary backup",
        phase="implement",
        agent_capability=PHASE_CAPABILITY["software"]["implement"],
        requirement_ids=["FR-01"],
        acceptance_criteria=[f"Existing criterion {i}" for i in range(count)],
        priority=Priority.NORMAL,
        est_effort=1.5,
    )
    test = PlanTask(
        id="T2",
        title="Test backup",
        phase="test",
        agent_capability=PHASE_CAPABILITY["software"]["test"],
        requirement_ids=["FR-01"],
        acceptance_criteria=["Backup works"],
        priority=Priority.NORMAL,
        est_effort=1.0,
    )
    plan = SimpleNamespace(tasks=[build, test], flagged=set(), repairs=[], replace=Mock())
    part = SimpleNamespace(requirements=[missing], sections={}, label="Diary")
    rs = SimpleNamespace(requirements=[missing])

    with patch(
        "hmap.agents.planning.decompose.add_part", return_value=["T3", "T4"]
    ) as add_part:
        ensure_part_coverage(
            plan, part, ["T1", "T2"], rs, "software", IdAllocator(),
            multi_part=False, allowed=frozenset(PLAN_CAPABILITIES),
        )
        criterion = f"{missing.id}: {missing.text}"
        if count == 8:
            add_part.assert_called_once()
            draft = add_part.call_args.args[2]
            assert missing.id in draft.steps[0].requirement_ids
            assert criterion in draft.steps[0].acceptance_criteria
            plan.replace.assert_not_called()
        else:
            add_part.assert_not_called()
            updated = plan.replace.call_args.args[0]
            assert missing.id in updated.requirement_ids
            assert criterion in updated.acceptance_criteria
