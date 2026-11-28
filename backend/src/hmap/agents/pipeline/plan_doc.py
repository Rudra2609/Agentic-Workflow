"""The plan as a document people read (owner: Member 1): the newest TaskGraph + the requirements it was made from,
rendered as a printable HTML page ("Save as PDF" from the browser) and as a Word ``.docx``. Read-only; the plan
itself stays Member 3's (``/api/planning``)."""

import html
import io
from dataclasses import dataclass, field
from typing import Any

from docx import Document
from docx.shared import Pt

from hmap.agents.planning.agent import GRAPH_TYPE
from hmap.core.contracts import ArtifactRef
from hmap.core.contracts.domain import PlanTask, RequirementSet, TaskGraph

ROLES = {   # the dashboard's role names (frontend/src/lib/plain.ts ROLES)
    "document.extract": "Analyst", "plan.generate": "Planner", "research.run": "Researcher",
    "verify.claims": "Fact-checker", "code.implement": "Developer", "code.revise": "Developer",
    "test.run": "Tester", "docs.generate": "Writer", "docs.update": "Writer", "review.final": "Reviewer",
}
PHASES = {"research": "Research", "design": "Design", "implement": "Build", "test": "Test",
          "document": "Document", "review": "Review"}


def role(capability: str) -> str:
    return ROLES.get(capability) or capability.replace(".", " ").replace("_", " ").capitalize()


@dataclass
class Step:
    number: int
    task: PlanTask
    after: list[int]                     # step numbers it waits for


@dataclass
class PlanDoc:
    project: str
    version: int
    sections: list[tuple[str, list[Step]]]
    requirements: RequirementSet | None
    coverage: dict[str, list[int]] = field(default_factory=dict)      # requirement id -> step numbers

    @property
    def steps(self) -> list[Step]:
        return [s for _, steps in self.sections for s in steps]


async def load(m: Any, project_id: str) -> tuple[TaskGraph, RequirementSet | None] | None:
    """The newest plan (newest run's graph, its latest version) and the newest requirement set; None before a plan."""
    refs: list[ArtifactRef] = await m.artifacts.list(project_id)
    graphs = [r for r in refs if r.artifact_type == GRAPH_TYPE]
    if not graphs:
        return None
    firsts = [r for r in graphs if r.version == 1] or graphs
    newest_id = max(firsts, key=lambda r: r.created_at).artifact_id
    ref = max((r for r in graphs if r.artifact_id == newest_id), key=lambda r: r.version)
    graph = TaskGraph.model_validate_json(await m.artifacts.get(ref, project_id=project_id))
    rs_refs = [r for r in refs if r.artifact_type == "requirement-set"]
    rs = None
    if rs_refs:
        rs_ref = max(rs_refs, key=lambda r: (r.created_at, r.version))
        rs = RequirementSet.model_validate_json(await m.artifacts.get(rs_ref, project_id=project_id))
    return graph, rs


def build(project: str, graph: TaskGraph, rs: RequirementSet | None) -> PlanDoc:
    """Steps numbered in reading order: by roadmap phase when the plan has phases, else by plan phase."""
    by_id = {t.id: t for t in graph.tasks}
    groups: list[tuple[str, list[str]]] = []
    seen: set[str] = set()
    phases = graph.roadmap.phases
    known = {ph.id for ph in phases}

    def add(ph: Any, label: str) -> None:
        ids = [i for i in ph.task_ids if i in by_id and i not in seen]
        if ids:
            groups.append((label, ids))
            seen.update(ids)
        for child in (c for c in phases if c.parent_id == ph.id):     # nested groups right after their parent
            add(child, f"{label} / {child.name}")

    for ph in phases:
        if ph.parent_id is None or ph.parent_id not in known:
            add(ph, ph.name)
    rest = [t for t in graph.tasks if t.id not in seen]
    if groups:
        if rest:
            groups.append(("Other steps", [t.id for t in rest]))
    else:
        for key, name in PHASES.items():
            ids = [t.id for t in rest if t.phase == key]
            if ids:
                groups.append((name, ids))
    number = {tid: n for n, tid in enumerate((tid for _, ids in groups for tid in ids), start=1)}
    sections = [(name, [Step(number[tid], by_id[tid], sorted(number[d] for d in by_id[tid].depends_on if d in number))
                        for tid in ids]) for name, ids in groups]
    coverage: dict[str, list[int]] = {}
    for t in graph.tasks:
        for rid in t.requirement_ids:
            coverage.setdefault(rid, []).append(number[t.id])
    for rid, tids in graph.coverage_matrix.items():
        coverage.setdefault(rid, []).extend(number[t] for t in tids if t in number)
    return PlanDoc(project, graph.version, sections, rs, {k: sorted(set(v)) for k, v in coverage.items()})


def _steps_text(numbers: list[int]) -> str:
    return ", ".join(f"step {n}" for n in numbers) if numbers else "—"


# ------------------------------------------------------------------------------------------------------- HTML

STYLE = """
:root{color-scheme:light}
body{font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:#1d1d1f;background:#fff;max-width:52rem;
margin:0 auto;padding:2rem 1.25rem 3rem}
h1{font-size:1.7rem;margin:0 0 .25rem}h2{font-size:1.2rem;margin:2rem 0 .6rem;border-bottom:1px solid #ddd;
padding-bottom:.25rem}h3{font-size:1rem;margin:1.2rem 0 .3rem}
.meta{color:#666;font-size:.85rem;margin:0}.hint{background:#f4f4f5;border-radius:6px;padding:.5rem .75rem;
font-size:.85rem;color:#444;margin:1rem 0}
table{border-collapse:collapse;width:100%;font-size:.88rem;margin:.4rem 0}th,td{border:1px solid #ddd;
padding:.35rem .5rem;text-align:left;vertical-align:top}th{background:#f6f6f6}
.step{border:1px solid #e3e3e3;border-radius:8px;padding:.6rem .85rem;margin:.6rem 0;break-inside:avoid}
.step h3{margin:0 0 .2rem}.step p{margin:.25rem 0}.facts{color:#555;font-size:.85rem}ul{margin:.25rem 0 .25rem 1.2rem;
padding:0}
@media (max-width:600px){body{padding:1.25rem 1rem}table{font-size:.8rem}}
@media print{.hint{display:none}body{padding:0;max-width:none}a{color:inherit;text-decoration:none}}
"""


def to_html(doc: PlanDoc) -> str:
    e = html.escape
    out = [f"<h1>Plan: {e(doc.project)}</h1>",
           f'<p class="meta">Version {doc.version} · {len(doc.steps)} steps</p>',
           '<p class="hint">To get a PDF: print this page (Ctrl+P or ⌘P) and choose “Save as PDF”.</p>',
           "<h2>Overview</h2><table><tr><th>#</th><th>Step</th><th>Who</th><th>After</th></tr>"]
    out += [f"<tr><td>{s.number}</td><td>{e(s.task.title)}</td><td>{e(role(s.task.agent_capability))}</td>"
            f"<td>{e(', '.join(map(str, s.after)) or '—')}</td></tr>" for s in doc.steps]
    out.append("</table>")
    for name, steps in doc.sections:
        out.append(f"<h2>{e(name)}</h2>")
        for s in steps:
            t = s.task
            facts = [f"Who: {role(t.agent_capability)}", f"After: {_steps_text(s.after)}"]
            if t.requirement_ids:
                facts.append("Covers: " + ", ".join(t.requirement_ids))
            if t.est_effort is not None:
                facts.append(f"Effort: about {t.est_effort:g} h")
            out.append(f'<div class="step"><h3>{s.number}. {e(t.title)}</h3>')
            if t.description:
                out.append(f"<p>{e(t.description)}</p>")
            out.append(f'<p class="facts">{e(" · ".join(facts))}</p>')
            if t.acceptance_criteria:
                out.append("<p><strong>Done when:</strong></p><ul>"
                           + "".join(f"<li>{e(c)}</li>" for c in t.acceptance_criteria) + "</ul>")
            if t.research_questions:
                out.append("<p><strong>Questions to research:</strong></p><ul>"
                           + "".join(f"<li>{e(q)}</li>" for q in t.research_questions) + "</ul>")
            out.append("</div>")
    rs = doc.requirements
    if rs is not None and rs.requirements:
        out.append("<h2>Requirements</h2><table><tr><th>ID</th><th>Requirement</th><th>Priority</th>"
                   "<th>Done in</th></tr>")
        out += [f"<tr><td>{e(r.id)}</td><td>{e(r.text)}</td><td>{e(r.priority)}</td>"
                f"<td>{e(_steps_text(doc.coverage.get(r.id, [])))}</td></tr>" for r in rs.requirements]
        out.append("</table>")
        if rs.deliverables:
            out.append("<h3>Deliverables</h3><ul>" + "".join(
                f"<li>{e(d.name)}{' (' + e(d.format) + ')' if d.format else ''}</li>" for d in rs.deliverables)
                + "</ul>")
        if rs.constraints:
            out.append("<h3>Constraints</h3><ul>" + "".join(f"<li>{e(c.text)}</li>" for c in rs.constraints)
                       + "</ul>")
        if rs.evaluation_criteria:
            out.append("<h3>How it is marked</h3><table><tr><th>Criterion</th><th>Marks</th></tr>" + "".join(
                f"<tr><td>{e(c.criterion)}</td><td>{c.max_marks:g}</td></tr>" for c in rs.evaluation_criteria)
                + "</table>")
        if rs.open_questions:
            out.append("<h3>Open questions</h3><ul>" + "".join(f"<li>{e(q)}</li>" for q in rs.open_questions)
                       + "</ul>")
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Plan: {e(doc.project)}</title><style>{STYLE}</style></head><body>{''.join(out)}</body></html>\n")


# ------------------------------------------------------------------------------------------------------- DOCX


def _table(d: Any, header: list[str], rows: list[list[str]]) -> None:
    table = d.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, header, strict=True):
        cell.text = text
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for row in rows:
        for cell, text in zip(table.add_row().cells, row, strict=True):
            cell.text = text


def to_docx(doc: PlanDoc) -> bytes:
    d = Document()
    d.styles["Normal"].font.size = Pt(11)
    d.add_heading(f"Plan: {doc.project}", level=0)
    d.add_paragraph(f"Version {doc.version} · {len(doc.steps)} steps")
    d.add_heading("Overview", level=1)
    _table(d, ["#", "Step", "Who", "After"], [[str(s.number), s.task.title, role(s.task.agent_capability),
                                             ", ".join(map(str, s.after)) or "—"] for s in doc.steps])
    for name, steps in doc.sections:
        d.add_heading(name, level=1)
        for s in steps:
            t = s.task
            d.add_heading(f"{s.number}. {t.title}", level=2)
            if t.description:
                d.add_paragraph(t.description)
            facts = [f"Who: {role(t.agent_capability)}", f"After: {_steps_text(s.after)}"]
            if t.requirement_ids:
                facts.append("Covers: " + ", ".join(t.requirement_ids))
            if t.est_effort is not None:
                facts.append(f"Effort: about {t.est_effort:g} h")
            d.add_paragraph().add_run(" · ".join(facts)).italic = True
            if t.acceptance_criteria:
                d.add_paragraph().add_run("Done when:").bold = True
                for c in t.acceptance_criteria:
                    d.add_paragraph(c, style="List Bullet")
            if t.research_questions:
                d.add_paragraph().add_run("Questions to research:").bold = True
                for q in t.research_questions:
                    d.add_paragraph(q, style="List Bullet")
    rs = doc.requirements
    if rs is not None and rs.requirements:
        d.add_heading("Requirements", level=1)
        _table(d, ["ID", "Requirement", "Priority", "Done in"],
               [[r.id, r.text, r.priority, _steps_text(doc.coverage.get(r.id, []))] for r in rs.requirements])
        for title, items in (("Deliverables", [x.name + (f" ({x.format})" if x.format else "")
                                               for x in rs.deliverables]),
                             ("Constraints", [c.text for c in rs.constraints]),
                             ("Open questions", list(rs.open_questions))):
            if items:
                d.add_heading(title, level=2)
                for item in items:
                    d.add_paragraph(item, style="List Bullet")
        if rs.evaluation_criteria:
            d.add_heading("How it is marked", level=2)
            _table(d, ["Criterion", "Marks"], [[c.criterion, f"{c.max_marks:g}"] for c in rs.evaluation_criteria])
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
