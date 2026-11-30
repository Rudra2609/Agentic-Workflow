"""The covering code is not real (2026-11-20, Member 1: passing trivial tests used to PASS such code).

When EVERY covering coding step changed no file (one empty step next to one that wrote code is fine):

- it planned only a placeholder ("Add placeholder stakeholder functions") -> PARTIAL, INCORRECT: a revision;
- no model answered, or its own loop stalled (plateau) -> PARTIAL without a revision (like stub output: another round
  would stall the same way; a person looks);
- otherwise it decided nothing had to change ("already handled"): this check says nothing, the tests decide.

And a comment or docstring in a file a covering coding step wrote calls it a stub, placeholder, skeleton or TODO ->
PARTIAL, INCORRECT (constraints excepted: they are about what the code uses). The reasons say which step / lines.
"""

from hmap.agents.review.model import Check, Item

WHY = {"no_model": "no model answered, so nothing was implemented (run it again once a model is available)",
       "gave_up": "the coding agent's own loop stalled without a change (a person should look)"}


def check(item: Item) -> Check | None:
    ev = item.evidence
    # deliverables are linked to a guessed owner step: their own check looks for the file instead
    if item.kind in ("requirement", "change") and ev.empty_reason:
        names = ", ".join(f"'{n[:60]}'" for n in ev.empty_steps[:3])
        if ev.empty_reason in WHY:
            return Check(verdict="PARTIAL", no_action=True,
                         reasons=[f"the coding step {names} changed no file: {WHY[ev.empty_reason]}"])
        return Check(verdict="PARTIAL", category="INCORRECT",
                     reasons=[f"the coding step {names} changed no file and only planned a placeholder"])
    found = ev.placeholders if item.kind != "constraint" else []     # a constraint is about what the code uses
    if not found:
        return None
    return Check(verdict="PARTIAL", category="INCORRECT",
                 reasons=["the code it relies on is marked as placeholder: " + "; ".join(found[:3])],
                 module=found[0].split(":", 1)[0])
