"""The shared project brief (29 Nov, doc ``docs/members/1/brief-and-judge-plan.md``).

Before this, an agent only saw what planning wrote for its step plus its dependencies' results: coding got at most
8 requirements cut to 200 characters and only technology/format constraints; testing saw no requirement text at all.
The brief is the whole requirement set plus the submission guidelines. The Manager stores it as a versioned context
(``CTX-brief-<project>@n``) and pins it to every assignment; agents read their slice with ``ctx.brief_slice()``.

Pure functions only (no I/O): the Manager, the runtime and the tests all build the same brief from the same input.
"""

from dataclasses import dataclass, field
from typing import Any

from hmap.core.contracts import ArtifactRef, ContextRef, ProjectBrief, RequirementSet
from hmap.core.contracts.domain import Guideline

BRIEF_KIND = "project-brief"
REQUIREMENT_SET_TYPE = "requirement-set"
GUIDELINE_KINDS = ("format", "process", "resource", "other")   # technology constraints are build rules, not guidelines
DEFAULT_MAX_CHARS = 6000


def brief_context_id(project_id: str) -> str:
    """One brief per project; its versions follow the requirement set."""
    return f"CTX-brief-{project_id}"


def build_brief(rs: RequirementSet, source: ArtifactRef | None = None) -> ProjectBrief:
    guidelines = [Guideline(id=c.id, kind=c.kind, text=c.text) for c in rs.constraints if c.kind in GUIDELINE_KINDS]
    guidelines += [Guideline(id=d.id, kind="deliverable", text=f"Submit {d.name}" + (f" as {d.format}" if d.format
                                                                                      else ""))
                   for d in rs.deliverables]
    return ProjectBrief(project_id=rs.project_id, source=source, requirements=list(rs.requirements),
                        constraints=list(rs.constraints), deliverables=list(rs.deliverables),
                        evaluation_criteria=list(rs.evaluation_criteria), guidelines=guidelines,
                        open_questions=list(rs.open_questions), total_marks=rs.total_marks)


def brief_content(brief: ProjectBrief) -> dict[str, Any]:
    """What goes into the context store (the snapshot's ``content``)."""
    return {"kind": BRIEF_KIND, "brief": brief.model_dump(mode="json")}


def brief_from_content(content: dict[str, Any]) -> ProjectBrief | None:
    if content.get("kind") != BRIEF_KIND or not isinstance(content.get("brief"), dict):
        return None
    return ProjectBrief.model_validate(content["brief"])


def is_brief_ref(ref: ContextRef) -> bool:
    return ref.context_id.startswith("CTX-brief-")


def _requirement_line(r: Any) -> str:
    folder = f" [{r.source_ref.folder}]" if r.source_ref.folder else ""
    return f"{r.id} ({r.priority}, {r.type.replace('_', '-')}){folder}: {r.text}"


@dataclass
class BriefSlice:
    """The part of the brief one step needs: its requirements in full, and every rule that applies to all steps."""

    requirements: list[str]
    technology: list[str]
    guidelines: list[str]
    marking: list[str]
    other_requirements: int = 0
    version: str = ""
    notes: list[str] = field(default_factory=list)

    def lines(self, max_chars: int = DEFAULT_MAX_CHARS) -> list[str]:
        """Prompt lines in priority order, cut at ``max_chars`` (never in the middle of a line); what was cut is
        named so the agent can ask for it (``ctx.ask``)."""
        sections = [("Requirements for this step", self.requirements), ("Technology rules", self.technology),
                    ("Submission guidelines", self.guidelines), ("Marking", self.marking)]
        out: list[str] = []
        used = 0
        dropped = 0
        for title, items in sections:
            if not items:
                continue
            head = f"{title}:"
            if used + len(head) > max_chars:
                dropped += len(items)
                continue
            out.append(head)
            used += len(head) + 1
            for item in items:
                line = f"- {item}"
                if used + len(line) > max_chars:
                    dropped += 1
                    continue
                out.append(line)
                used += len(line) + 1
        if dropped:
            out.append(f"({dropped} more brief item(s) not shown; ask for them by id)")
        if self.other_requirements:
            out.append(f"({self.other_requirements} other requirement(s) belong to other steps)")
        return out

    def text(self, max_chars: int = DEFAULT_MAX_CHARS) -> str:
        return "\n".join(self.lines(max_chars))


def slice_brief(brief: ProjectBrief, requirement_ids: list[str] | None = None, *, version: str = "") -> BriefSlice:
    """``requirement_ids`` empty: every requirement (a step that covers the whole project, e.g. docs or review)."""
    wanted = {str(x) for x in requirement_ids or []}
    mine = [r for r in brief.requirements if not wanted or r.id in wanted]
    return BriefSlice(
        requirements=[_requirement_line(r) for r in mine],
        technology=[f"{c.id}: {c.text}" for c in brief.constraints if c.kind == "technology"],
        guidelines=[f"{g.id} ({g.kind}): {g.text}" for g in brief.guidelines],
        marking=[f"{e.id}: {e.criterion} ({e.max_marks:g} marks)" for e in brief.evaluation_criteria],
        other_requirements=len(brief.requirements) - len(mine), version=version)


def page_text(document_model: dict[str, Any], page: int, *, max_chars: int = 3000) -> str | None:
    """The text of page ``page`` of every uploaded document (``page:N`` selector), from the ``document-model``
    artifact; each document's part starts with its name. ``None`` when no document has that page."""
    parts: list[str] = []
    for doc in document_model.get("documents") or []:
        blocks = [str(b.get("text", "")) for b in doc.get("blocks") or [] if b.get("page") == page]
        if blocks:
            parts.append(f"[{doc.get('name', doc.get('doc_id', 'document'))}, page {page}]\n" + "\n".join(blocks))
    if not parts:
        return None
    text = "\n\n".join(parts)
    return text if len(text) <= max_chars else text[:max_chars] + " ..."


def lookup(brief: ProjectBrief, selector: str) -> str | None:
    """Answer one ``context.request`` selector from the brief: an id (``R7``, ``C2``, ``D1``, ``E1``) or a section
    (``requirements``, ``constraints``, ``guidelines``, ``deliverables``, ``marking``, ``questions``)."""
    key = selector.strip()
    low = key.lower()
    sections: dict[str, list[str]] = {
        "requirements": [_requirement_line(r) for r in brief.requirements],
        "constraints": [f"{c.id} ({c.kind}): {c.text}" for c in brief.constraints],
        "guidelines": [f"{g.id} ({g.kind}): {g.text}" for g in brief.guidelines],
        "deliverables": [f"{d.id}: {d.name}" + (f" ({d.format})" if d.format else "") for d in brief.deliverables],
        "marking": [f"{e.id}: {e.criterion} ({e.max_marks:g} marks)" for e in brief.evaluation_criteria],
        "questions": list(brief.open_questions),
    }
    if low in sections:
        return "\n".join(sections[low]) or None
    for r in brief.requirements:
        if r.id.lower() == low:
            quote = f'\nsource (page {r.source_ref.page}): "{r.source_ref.quote}"' if r.source_ref.quote else ""
            return _requirement_line(r) + quote
    for c in brief.constraints:
        if c.id.lower() == low:
            return f"{c.id} ({c.kind}): {c.text}"
    for d in brief.deliverables:
        if d.id.lower() == low:
            return f"{d.id}: {d.name}" + (f" ({d.format})" if d.format else "")
    for e in brief.evaluation_criteria:
        if e.id.lower() == low:
            levels = "; ".join(f"{lv.label}: {lv.description}".strip(": ") for lv in e.rubric_levels)
            return f"{e.id}: {e.criterion} ({e.max_marks:g} marks)" + (f" levels: {levels}" if levels else "")
    return None
