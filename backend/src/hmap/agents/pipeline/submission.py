"""Downloads for people (owner: Member 1), mounted at ``/api/pipeline``. Every route checks project ownership (404
for anyone else's project).

- ``GET /submission/{project_id}``           what the zip would hold (file list; empty before any code or docs)
- ``GET /submission/{project_id}/download``  the zip: ``<project>/code/`` (the workspace head = every coding step
                                             together), ``<project>/docs/`` (the latest documentation bundle) and
                                             ``<project>/CHECKS.md`` (latest test run + review, if they ran)
- ``GET /plan/{project_id}/document.html``   the newest plan as a readable page (print -> "Save as PDF")
- ``GET /plan/{project_id}/document.docx``   the same as a Word document

Internal files (traces, prompts, research notes, per-step patches) are left out on purpose. Nothing here writes.
"""

import io
import zipfile
from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse, Response
from pydantic import ValidationError

from hmap.agents.coding.model import HEAD_TYPE as CODE_HEAD_TYPE
from hmap.agents.coding.model import head_id as code_head_id
from hmap.agents.coding.workspace import files_from_tar
from hmap.agents.docgen.model import BUNDLE_TYPE
from hmap.agents.docgen.model import head_id as docs_head_id
from hmap.agents.pipeline import plan_doc
from hmap.agents.review.model import REPORT_TYPE as REVIEW_TYPE
from hmap.agents.testing.model import REPORT_TYPE as TEST_TYPE
from hmap.api.deps import CurrentSession
from hmap.api.routers.projects import ManagerDep, owned_project
from hmap.core.contracts import ArtifactRef, DocBundle, ReviewReport, TestReport
from hmap.core.errors import HmapError
from hmap.core.tracing import get_logger
from hmap.manager.manager import ACTIVE_PROJECT_STATES

router = APIRouter()
log = get_logger("hmap.pipeline.submission")

# DocBundle field -> file name in docs/ (summaries are JSON for the agents, not for a reader)
DOCS = (("readme_ref", "README.md"), ("api_docs_ref", "API.md"), ("architecture_ref", "ARCHITECTURE.md"),
        ("report_sections_ref", "REPORT.md"))


def _newest(refs: list[ArtifactRef], artifact_type: str, artifact_id: str | None = None) -> ArtifactRef | None:
    """Latest version of one id, or (no id) the most recently written artifact of the type."""
    mine = [r for r in refs
            if r.artifact_type == artifact_type and (artifact_id is None or r.artifact_id == artifact_id)]
    return max(mine, key=lambda r: (r.created_at, r.version)) if mine else None


def _checks(test: TestReport | None, review: ReviewReport | None) -> str | None:
    if test is None and review is None:
        return None
    out = ["# Checks run by HMAP", "",
           "The platform's own checks of this work. Delete this file if the submission should hold only code and docs.",
           ""]
    if test is not None:
        out += ["## Tests (latest run)", "", f"Result: **{'passed' if test.passed else 'failed'}**"]
        if test.coverage is not None:
            out.append(f"Coverage: {test.coverage:.0f}%")
        out += ["", "| Stage | Status |", "|---|---|"]
        out += [f"| {name} | {stage.status} |" for name, stage in test.stages.items()]
        if test.failures:
            out += ["", "Failures:"]
            for f in test.failures[:20]:
                where = f" ({f.file}{f':{f.line}' if f.line else ''})" if f.file else ""
                out.append(f"- {f.category}{where}: {f.message.splitlines()[0][:200]}")
        out.append("")
    if review is not None:
        out += ["## Review (latest)", "", f"Recommendation: **{review.recommendation}** "
                f"({review.overall:.0%} of the must requirements met)", "",
                "| Requirement | Verdict | Why |", "|---|---|---|"]
        for r in review.requirement_results:
            why = (r.rationale or "; ".join(r.evidence[:2])).replace("|", "/").replace("\n", " ")[:200]
            out.append(f"| {r.req_id} | {r.verdict} | {why} |")
        if review.rubric_scores:
            out += ["", "| Rubric item | Score |", "|---|---|"]
            out += [f"| {s.criterion_id} | {s.score:g} / {s.max_marks:g} |" for s in review.rubric_scores]
        out.append("")
    return "\n".join(out)


async def collect(m: Any, project_id: str) -> dict[str, str]:
    """Path inside the submission -> text. Empty when the project has neither code nor docs yet. A part that cannot
    be read (wrong scope, failed integrity check, old format) is left out and logged, never a 500."""
    refs: list[ArtifactRef] = await m.artifacts.list(project_id)

    async def read(ref: ArtifactRef | None, model: type[Any] | None = None) -> Any:
        if ref is None:
            return None
        try:
            data: bytes = await m.artifacts.get(ref, project_id=project_id)
            return model.model_validate_json(data) if model else data
        except (HmapError, ValidationError) as exc:
            log.warning("submission part skipped", artifact_id=ref.artifact_id, error=type(exc).__name__)
            return None

    files: dict[str, str] = {}
    head = await read(_newest(refs, CODE_HEAD_TYPE, code_head_id(project_id)))
    if head is not None:
        files.update({f"code/{p}": t for p, t in files_from_tar(head).items()})
    bundle = await read(_newest(refs, BUNDLE_TYPE, docs_head_id(project_id)) or _newest(refs, BUNDLE_TYPE), DocBundle)
    if bundle is not None:
        for field, name in DOCS:
            text = await read(getattr(bundle, field))
            if text is not None:
                files[f"docs/{name}"] = text.decode("utf-8", errors="replace")
    if not files:
        return {}
    test = await read(_newest(refs, TEST_TYPE), TestReport)
    review = await read(_newest(refs, REVIEW_TYPE), ReviewReport)
    checks = _checks(test, review)
    if checks:
        files["CHECKS.md"] = checks
    return files


def folder_name(name: str, project_id: str) -> str:
    slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in name.strip()).strip("_")[:60]
    return slug or project_id


def to_zip(files: dict[str, str], folder: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, text in sorted(files.items()):
            info = zipfile.ZipInfo(f"{folder}/{rel}", date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, text)
    return buf.getvalue()


@router.get("/submission/{project_id}")
async def contents(project_id: str, info: CurrentSession, m: ManagerDep) -> dict[str, Any]:
    project = await owned_project(project_id, info, m)
    files = await collect(m, project_id)
    working = project.state in ACTIVE_PROJECT_STATES     # the zip is offered only once the whole run has finished
    return {"ready": bool(files) and not working, "working": working,
            "files": [{"path": p, "bytes": len(t.encode())} for p, t in sorted(files.items())],
            "plan": await _plan_loadable(m, project_id)}


@router.get("/submission/{project_id}/download")
async def download(project_id: str, info: CurrentSession, m: ManagerDep) -> Response:
    project = await owned_project(project_id, info, m)
    if project.state in ACTIVE_PROJECT_STATES:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail="The project is still working. You can download the submission once it has "
                                   "finished.")
    files = await collect(m, project_id)
    if not files:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Nothing to download yet: no code or documents.")
    folder = folder_name(project.name, project_id)
    return Response(to_zip(files, folder), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{folder}.zip"'})


async def _load_plan(m: Any, project_id: str) -> tuple[Any, Any] | None:
    try:
        return await plan_doc.load(m, project_id)
    except (HmapError, ValidationError) as exc:
        log.warning("plan document skipped", project_id=project_id, error=type(exc).__name__)
        return None


async def _plan_loadable(m: Any, project_id: str) -> bool:
    return await _load_plan(m, project_id) is not None


async def _plan(project_id: str, info: Any, m: Any) -> tuple[plan_doc.PlanDoc, str]:
    project = await owned_project(project_id, info, m)
    loaded = await _load_plan(m, project_id)
    if loaded is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No plan yet.")
    return plan_doc.build(project.name, *loaded), folder_name(project.name, project_id)


@router.get("/plan/{project_id}/document.html", response_class=HTMLResponse)
async def plan_html(project_id: str, info: CurrentSession, m: ManagerDep) -> HTMLResponse:
    doc, _ = await _plan(project_id, info, m)
    return HTMLResponse(plan_doc.to_html(doc), headers={"Cache-Control": "no-store"})


@router.get("/plan/{project_id}/document.docx")
async def plan_docx(project_id: str, info: CurrentSession, m: ManagerDep) -> Response:
    doc, folder = await _plan(project_id, info, m)
    return Response(plan_doc.to_docx(doc),
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{folder}-plan-v{doc.version}.docx"'})
