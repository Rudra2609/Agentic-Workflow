"""Download submission (Member 1, 2026-11-20): one zip with the final code, the docs and a checks summary."""

import io
import tarfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hmap.api.app import create_app
from hmap.core.contracts import ArtifactRef
from hmap.core.contracts.domain import (
    AccuracyReport,
    DocBundle,
    RequirementResult,
    ReviewReport,
    StageResult,
    TestFailure,
    TestReport,
)
from hmap.system import HmapSystem, SystemConfig
from tests.api.helpers import second_client, signed_in


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    system = HmapSystem.in_memory(artifact_root=tmp_path / "artifacts",
                                  config=SystemConfig(heartbeat_s=0.2, watchdog_interval_s=0.05))
    with TestClient(create_app(system, run_agents=False)) as c:
        signed_in(c)
        yield c


def tar_of(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def put(client: TestClient, pid: str, data: bytes, artifact_type: str, artifact_id: str,
        media_type: str = "application/json") -> ArtifactRef:
    store = client.app.state.system.artifacts  # type: ignore[attr-defined]

    async def go() -> ArtifactRef:
        ref: ArtifactRef = await store.put(data, project_id=pid, artifact_type=artifact_type, media_type=media_type,
                                           created_by="test", artifact_id=artifact_id)
        return ref
    return client.portal.call(go)  # type: ignore[union-attr]


def test_submission_zip_holds_final_code_docs_and_checks(client: TestClient) -> None:
    pid = client.post("/api/projects", json={"name": "Lab 3: TCP chat"}).json()["project_id"]
    assert client.get(f"/api/pipeline/submission/{pid}").json() == {"ready": False, "working": False, "files": [],
                                                                       "plan": False}
    assert client.get(f"/api/pipeline/submission/{pid}/download").status_code == 404

    # two coding steps: the head's latest version is the whole project; an older version must not win
    put(client, pid, tar_of({"server.py": "old\n"}), "workspace-head", f"wsh-{pid}", "application/gzip")
    put(client, pid, tar_of({"server.py": "print('server')\n", "./client.py": "print('client')\n"}),
        "workspace-head", f"wsh-{pid}", "application/gzip")
    put(client, pid, tar_of({"scratch.py": "x\n"}), "workspace", "ws-T-1", "application/gzip")   # one step only
    readme = put(client, pid, b"# TCP chat\n", "doc-readme", "drd-T-9", "text/markdown")
    report = put(client, pid, b"# Short report\n", "doc-report", "drp-T-9", "text/markdown")
    bundle = DocBundle(task_id="T-9", readme_ref=readme, report_sections_ref=report,
                       accuracy_report=AccuracyReport(grounded_pct=100))
    put(client, pid, bundle.model_dump_json().encode(), "doc-bundle", f"dh-{pid}")
    test = TestReport(task_id="T-2", passed=False, stages={"unit": StageResult(status="failed")},
                      failures=[TestFailure(category="ASSERTION", file="test_server.py", line=3, message="boom\nmore")])
    put(client, pid, test.model_dump_json().encode(), "test-report", "tr-T-2")
    review = ReviewReport(project_id=pid, overall=0.8, recommendation="PASS",
                          requirement_results=[RequirementResult(req_id="R1", verdict="PASS", rationale="a | b")])
    put(client, pid, review.model_dump_json().encode(), "review-report", "rr-T-3")

    listing = client.get(f"/api/pipeline/submission/{pid}").json()
    assert listing["ready"] is True
    assert [f["path"] for f in listing["files"]] == ["CHECKS.md", "code/client.py", "code/server.py",
                                                     "docs/README.md", "docs/REPORT.md"]

    r = client.get(f"/api/pipeline/submission/{pid}/download")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="Lab_3__TCP_chat.zip"' in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert sorted(z.namelist()) == [f"Lab_3__TCP_chat/{p}" for p in
                                    ["CHECKS.md", "code/client.py", "code/server.py", "docs/README.md",
                                     "docs/REPORT.md"]]
    assert z.read("Lab_3__TCP_chat/code/server.py") == b"print('server')\n"
    assert z.read("Lab_3__TCP_chat/docs/README.md") == b"# TCP chat\n"
    checks = z.read("Lab_3__TCP_chat/CHECKS.md").decode()
    assert "Result: **failed**" in checks and "| unit | failed |" in checks
    assert "ASSERTION (test_server.py:3): boom" in checks and "more" not in checks
    assert "Recommendation: **PASS**" in checks and "| R1 | PASS | a / b |" in checks

    other = second_client(client)
    signed_in(other)
    assert other.get(f"/api/pipeline/submission/{pid}").status_code == 404
    assert other.get(f"/api/pipeline/submission/{pid}/download").status_code == 404


def test_docs_only_project_has_no_checks_file_without_checks(client: TestClient) -> None:
    pid = client.post("/api/projects", json={"name": "!!!"}).json()["project_id"]
    readme = put(client, pid, b"# Notes\n", "doc-readme", "drd-T-1", "text/markdown")
    bundle = DocBundle(task_id="T-1", readme_ref=readme, accuracy_report=AccuracyReport(grounded_pct=90))
    put(client, pid, bundle.model_dump_json().encode(), "doc-bundle", "db-T-1")   # no head: the newest bundle
    r = client.get(f"/api/pipeline/submission/{pid}/download")
    assert r.status_code == 200 and f'filename="{pid}.zip"' in r.headers["content-disposition"]
    assert zipfile.ZipFile(io.BytesIO(r.content)).namelist() == [f"{pid}/docs/README.md"]


def test_plan_document_html_and_docx(client: TestClient) -> None:
    from docx import Document

    from hmap.core.contracts.domain import (
        Deliverable,
        Phase,
        PlanTask,
        Requirement,
        RequirementSet,
        Roadmap,
        SourceRef,
        TaskGraph,
    )

    pid = client.post("/api/projects", json={"name": "TCP <chat>"}).json()["project_id"]
    assert client.get(f"/api/pipeline/plan/{pid}/document.html").status_code == 404
    src = SourceRef(doc_id="ART-1")
    rs = RequirementSet(project_id=pid, requirements=[
        Requirement(id="R1", text="Server accepts many clients", source_ref=src),
        Requirement(id="R2", text="Nobody does this", priority="should", source_ref=src)],
        deliverables=[Deliverable(id="D1", name="Source code", format="zip")])
    put(client, pid, rs.model_dump_json().encode(), "requirement-set", "rs-1")
    tasks = [PlanTask(id="design", title="Design the protocol", agent_capability="docs.generate", phase="design"),
             PlanTask(id="T1", title="Write the server", description="Threads <and> sockets",
                      agent_capability="code.implement", requirement_ids=["R1"], depends_on=["design"],
                      acceptance_criteria=["10 clients at once"], est_effort=2),
             PlanTask(id="T2", title="Test it", agent_capability="test.run", depends_on=["T1"], phase="test")]
    roadmap = Roadmap(phases=[Phase(id="g-design", name="Design", task_ids=["design"]),
                              Phase(id="g-build", name="Build", task_ids=[]),
                              Phase(id="g-test", name="Test", task_ids=["T2"]),
                              Phase(id="g-build-server", name="Server", task_ids=["T1"], parent_id="g-build")])
    old = TaskGraph(project_id=pid, tasks=tasks[:1])
    put(client, pid, old.model_dump_json().encode(), "task-graph", "tg-1")
    put(client, pid, TaskGraph(project_id=pid, version=2, tasks=tasks, roadmap=roadmap).model_dump_json().encode(),
        "task-graph", "tg-1")                                        # the edited plan: version 2 wins

    assert client.get(f"/api/pipeline/submission/{pid}").json()["plan"] is True
    r = client.get(f"/api/pipeline/plan/{pid}/document.html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert "Plan: TCP &lt;chat&gt;" in page and "Version 2 · 3 steps" in page
    assert "Threads &lt;and&gt; sockets" in page and "<script" not in page
    # nested group right after its parent, before Test; steps numbered in that order
    assert page.index("<h2>Design</h2>") < page.index("<h2>Build / Server</h2>") < page.index("<h2>Test</h2>")
    assert "1. Design the protocol" in page and "2. Write the server" in page and "3. Test it" in page
    assert "Who: Developer · After: step 1 · Covers: R1 · Effort: about 2 h" in page
    assert "<td>R1</td><td>Server accepts many clients</td><td>must</td><td>step 2</td>" in page
    assert "<td>R2</td><td>Nobody does this</td><td>should</td><td>—</td>" in page

    r = client.get(f"/api/pipeline/plan/{pid}/document.docx")
    assert r.status_code == 200 and "-plan-v2.docx" in r.headers["content-disposition"]
    text = "\n".join(p.text for p in Document(io.BytesIO(r.content)).paragraphs)
    assert "Plan: TCP <chat>" in text and "2. Write the server" in text and "10 clients at once" in text

    other = second_client(client)
    signed_in(other)
    assert other.get(f"/api/pipeline/plan/{pid}/document.html").status_code == 404
    assert other.get(f"/api/pipeline/plan/{pid}/document.docx").status_code == 404


def test_unreadable_part_is_skipped_not_a_500(client: TestClient) -> None:
    """Old demo bundles can point at another project's file: that document is left out, the rest still downloads."""
    other_pid = client.post("/api/projects", json={"name": "other"}).json()["project_id"]
    foreign = put(client, other_pid, b"# not yours\n", "doc-readme", "drd-T-1", "text/markdown")
    pid = client.post("/api/projects", json={"name": "mine"}).json()["project_id"]
    report = put(client, pid, b"# Report\n", "doc-report", "drp-T-1", "text/markdown")
    bundle = DocBundle(task_id="T-1", readme_ref=foreign, report_sections_ref=report,
                       accuracy_report=AccuracyReport(grounded_pct=100))
    put(client, pid, bundle.model_dump_json().encode(), "doc-bundle", f"dh-{pid}")
    put(client, pid, b"{not json", "test-report", "tr-T-2")
    listing = client.get(f"/api/pipeline/submission/{pid}")
    assert listing.status_code == 200 and [f["path"] for f in listing.json()["files"]] == ["docs/REPORT.md"]
    assert client.get(f"/api/pipeline/submission/{pid}/download").status_code == 200


def test_no_submission_download_while_the_project_is_still_working(client: TestClient) -> None:
    """The zip waits for the whole run (2026-12-01): half-finished code must not be handed in."""
    pid = client.post("/api/projects", json={"name": "busy", "goal": "Build a chat app"}).json()["project_id"]
    put(client, pid, tar_of({"server.py": "print('half done')\n"}), "workspace-head", f"wsh-{pid}", "application/gzip")
    busy = client.get(f"/api/pipeline/submission/{pid}").json()
    assert busy["ready"] is False and busy["working"] is True and busy["files"]       # files exist, not offered yet
    refused = client.get(f"/api/pipeline/submission/{pid}/download")
    assert refused.status_code == 409 and "still working" in refused.json()["detail"]
    assert client.post(f"/api/projects/{pid}/stop", json={}).status_code == 200     # the run ends (stopped)
    done = client.get(f"/api/pipeline/submission/{pid}").json()
    assert done["ready"] is True and done["working"] is False
    assert client.get(f"/api/pipeline/submission/{pid}/download").status_code == 200
