"""Regression tests for Member 8 (testing) improvements: uncovered-criteria testgen, integration test
generation, auto-detected execution/app-smoke stage, undeclared-import detection, and lint surfacing."""

import asyncio
import json
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

from hmap.agents.testing import deps, testgen
from hmap.agents.testing.agent import TestingAgent
from hmap.agents.testing.model import FailureRecord, TestingTrace
from hmap.agents.testing.pipeline import run_pipeline
from hmap.agents.testing.refine_loop import decide
from hmap.agents.testing.sandbox import RunResult, Step, StepResult
from hmap.agents.testing.sandbox.stages import APP_SMOKE
from hmap.agents.testing.stages.execution import detect_entrypoint
from hmap.core.config import Settings
from hmap.core.contracts import TaskAssign
from hmap.core.contracts.capabilities import TEST_RUN
from hmap.core.llm import FakeLLM
from hmap.core.runtime.base import AgentContext
from hmap.services.artifact.memory import InMemoryArtifactStore
from hmap.services.context.memory import InMemoryContextStore
from tests.testing.conftest import seeded_files, view_of

FASTAPI_APP = '''from fastapi import FastAPI


def create_app():
    app = FastAPI()

    @app.get("/")
    def index():
        return {"status": "ok"}

    return app
'''

FASTAPI_CRASH_APP = '''from fastapi import FastAPI


def create_app():
    app = FastAPI()

    @app.get("/")
    def index():
        raise RuntimeError("boom")

    return app
'''

TEST_CLIENT_APP = '''class _Resp:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


class _Client:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, path: str) -> _Resp:
        return _Resp(200 if path == "/" else 404)


class _App:
    def test_client(self) -> _Client:
        return _Client()


def create_app():
    return _App()
'''


class InProcessPytestBackend:
    """Cross-platform test backend running py_compile/pytest/app_smoke in a temp dir without POSIX-only os.killpg."""

    name = "local"
    isolation = "in-process subprocess runner"

    async def run(self, files: dict[str, str], steps: list[Step], *, cancelled: object = None,
                  image: str | None = None) -> RunResult:
        res = RunResult(backend=self.name)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel, text in files.items():
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
            passed: set[str] = set()
            for step in steps:
                if any(n not in passed for n in step.needs):
                    res.steps.append(StepResult(name=step.name, stage=step.stage, skipped=True))
                    continue
                if step.kind == "ruff":
                    out = StepResult(name=step.name, stage=step.stage, exit_code=0)
                elif step.kind == "compile":
                    p = subprocess.run([sys.executable, "-m", "py_compile", *step.args], cwd=root,
                                       capture_output=True, text=True, timeout=step.timeout)
                    out = StepResult(name=step.name, stage=step.stage, exit_code=p.returncode,
                                     output=p.stdout + p.stderr)
                elif step.kind == "imports":
                    mods = "; ".join(f"__import__({m!r})" for m in step.args)
                    p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, '.'); {mods}"],
                                       cwd=root, capture_output=True, text=True, timeout=step.timeout)
                    out = StepResult(name=step.name, stage=step.stage, exit_code=p.returncode,
                                     output=p.stdout + p.stderr)
                elif step.kind == "pytest":
                    xml = root / f"{step.name}.xml"
                    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short",
                                        f"--junitxml={xml}", *step.args],
                                       cwd=root, capture_output=True, text=True, timeout=step.timeout)
                    out = StepResult(
                        name=step.name, stage=step.stage, exit_code=p.returncode, output=p.stdout + p.stderr,
                        files={".xml": xml.read_text(encoding="utf-8")} if xml.is_file() else {},
                    )
                elif step.kind == "app_smoke":
                    smoke = root / "_hmap_smoke.py"
                    smoke.write_text(APP_SMOKE, encoding="utf-8")
                    p = subprocess.run([sys.executable, str(smoke), *step.args], cwd=root,
                                       capture_output=True, text=True, timeout=step.timeout)
                    out = StepResult(name=step.name, stage=step.stage, exit_code=p.returncode,
                                     output=p.stdout + p.stderr)
                else:
                    out = StepResult(name=step.name, stage=step.stage, exit_code=0)
                if out.ok:
                    passed.add(step.name)
                res.steps.append(out)
        return res


def test_testgen_wanted_when_existing_tests_leave_criteria_uncovered() -> None:
    partial_files = {
        "app/__init__.py": "def add_item(name: str) -> str:\n    return name\n",
        "tests/test_core.py": "def test_smoke():\n    assert True\n",
    }
    criteria = [
        "Reject empty names and duplicate roll numbers during registration",
        "Display summary percentages and persist records across application restarts",
    ]
    view = view_of(partial_files)
    assert testgen.uncovered_criteria(view, criteria) == criteria
    assert testgen.wanted(view, criteria, asked=False, enabled=True)
    assert not testgen.wanted(view_of(seeded_files("good")), ["x"], asked=False, enabled=True)


def test_integration_wanted_and_outline_includes_templates_and_existing_tests() -> None:
    files = {
        "app/__init__.py": FASTAPI_APP,
        "templates/index.html": "<html><body>Hi</body></html>",
        "tests/test_unit.py": "def test_create_app_exists():\n    assert True\n",
    }
    view = view_of(files)
    assert testgen.integration_wanted(view, ["Render home page"], asked=False, enabled=True)
    outline = testgen.outline(view)
    assert "templates/index.html" in outline
    assert "test_create_app_exists" in outline

    with_integ = view_of({**files, "tests/integration/test_routes.py": "def test_home():\n    assert True\n"})
    assert not testgen.integration_wanted(with_integ, ["Render home page"], asked=False, enabled=True)


async def test_generate_integration_and_gate_filters_trivial_tests() -> None:
    files = {"app/__init__.py": FASTAPI_APP}
    view = view_of(files)
    gen_code = '''```python
from fastapi.testclient import TestClient
from app import create_app


def test_home_route_returns_ok():
    with TestClient(create_app()) as client:
        resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_tautology():
    assert 1 + 1 == 2
```'''
    llm = FakeLLM(default=None).on_role("coder", gen_code)
    gen = await testgen.generate_integration(llm, view, ["Home endpoint returns ok"], "Web app")
    assert gen.model_calls == 1
    await testgen.gate(gen, view, InProcessPytestBackend(), filename=testgen.INTEGRATION_FILE)
    assert gen.kept == [f"{testgen.INTEGRATION_FILE}::test_home_route_returns_ok"]
    assert f"{testgen.INTEGRATION_FILE}::test_tautology" in gen.dropped


def test_detect_entrypoint_covers_scripts_cli_and_web_factories() -> None:
    assert detect_entrypoint({"app/__init__.py": FASTAPI_APP}) == ([], False, "app:create_app()")
    assert detect_entrypoint({"app.py": 'if __name__ == "__main__":\n    app.run()\n'}) == (["app.py"], True, None)
    assert detect_entrypoint({"app.py": 'from flask import Flask\napp = Flask(__name__)\n'
                                        'if __name__ == "__main__":\n    app.run()\n'}) == ([], False, "app:app")
    cli_src = (
        "import argparse\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--input', required=True)\n"
        'if __name__ == "__main__":\n    p.parse_args()\n'
    )
    assert detect_entrypoint({"cli.py": cli_src}) == (["cli.py", "--help"], False, None)
    srv_cli = (
        "import argparse\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--port', type=int, default=5000)\n"
        'if __name__ == "__main__":\n    srv.serve_forever()\n'
    )
    assert detect_entrypoint({"server.py": srv_cli}) == (["server.py", "--help"], False, None)
    assert detect_entrypoint({"lib.py": "def helper():\n    return 1\n"}) == ([], False, None)


async def test_execution_stage_runs_app_smoke_for_fastapi_and_test_client() -> None:
    backend = InProcessPytestBackend()
    ok = await run_pipeline(view_of({"app/__init__.py": FASTAPI_APP}, app_smoke="app:create_app()"),
                            backend, flaky_check=False)
    assert ok.stages["execution"].status == "passed"

    ok_tc = await run_pipeline(view_of({"app/__init__.py": TEST_CLIENT_APP}, app_smoke="app:create_app()"),
                               backend, flaky_check=False)
    assert ok_tc.stages["execution"].status == "passed"

    bad = await run_pipeline(view_of({"app/__init__.py": FASTAPI_CRASH_APP}, app_smoke="app:create_app()"),
                             backend, flaky_check=False)
    assert bad.stages["execution"].status == "failed"


def test_refine_loop_includes_lint_when_actionable_failures_exist() -> None:
    from hmap.core.contracts import ArtifactRef

    ref = ArtifactRef(
        artifact_id="ccs-C", version=1, artifact_type="code-change-set", uri="mem://x",
        sha256="0" * 64, media_type="application/json", size_bytes=1, created_by="t",
        created_at="2026-10-30T00:00:00Z", access_scope="project",
    )
    bug = FailureRecord(stage="unit", category="ASSERTION", file="m.py", line=2, message="assert 1 == 2", hint="fix")
    lint = FailureRecord(stage="static", category="LINT", file="routes.py", line=10, message="E731 lambda", hint="def")

    lint_only = TestingTrace(task_id="T", project_id="P", execution_id="E", failures=[lint], passed=True,
                             pass_ratio=1.0, coding_task_id="C", changeset_ref=ref)
    assert not decide(lint_only, enabled=True, max_rounds=2).revise

    both = TestingTrace(task_id="T", project_id="P", execution_id="E", failures=[bug, lint], passed=False,
                        pass_ratio=0.5, coding_task_id="C", changeset_ref=ref)
    d = decide(both, enabled=True, max_rounds=2)
    assert d.revise and len(d.required_changes) == 2
    assert d.required_changes[0].startswith("fix the ASSERTION")
    assert "LINT" in d.required_changes[1] and "E731" in d.required_changes[1]


def test_undeclared_imports_flags_missing_manifest_packages() -> None:
    files = {"app/__init__.py": "import sqlite3\nfrom flask import Flask\n"}
    assert deps.undeclared_imports(files) == ["flask"]
    assert deps.undeclared_imports({**files, "requirements.txt": "flask>=3.0\n"}) == []


async def test_testing_agent_auto_detects_app_smoke_and_undeclared_deps(tmp_path: Path) -> None:
    from hmap.agents.coding.workspace import Workspace, pack

    ws_dir = tmp_path / "ws"
    ws_dir.mkdir()
    (ws_dir / "app").mkdir()
    (ws_dir / "app" / "__init__.py").write_text(FASTAPI_APP, encoding="utf-8")
    (ws_dir / "tests").mkdir()
    (ws_dir / "tests" / "test_app.py").write_text(
        "from fastapi.testclient import TestClient\n"
        "from app import create_app\n"
        "def test_root():\n    assert TestClient(create_app()).get('/').status_code == 200\n",
        encoding="utf-8",
    )
    tar = pack(Workspace(ws_dir))
    store = InMemoryArtifactStore()
    ws_ref = await store.put(tar, project_id="P", artifact_type="workspace", media_type="application/gzip",
                             created_by="test")
    task = TaskAssign(task_id="T1", execution_id="E1", capability=TEST_RUN, objective="Test web app",
                      acceptance_criteria=["GET / returns 200"], context_refs=[], project_id="P",
                      artifact_refs=[ws_ref])
    settings = Settings.from_env({"HMAP_CODING_WORK_DIR": str(tmp_path / "work"), "HMAP_TESTING_SANDBOX": "local",
                                  "HMAP_LLM_MODE": "fake"})
    ctx = AgentContext(task=task, agent_id="testing-1", llm=FakeLLM(default=None), artifacts=store,
                       context=InMemoryContextStore(), logger=logging.getLogger("t"))
    res = await TestingAgent(settings, backend=InProcessPytestBackend()).handle(task, ctx)
    trace = TestingTrace.model_validate_json(await store.get(res.artifact_refs[-1], project_id="P"))
    stages = {s.name: s.status for s in trace.stages}
    assert stages["execution"] == "passed"
    assert trace.dependencies and trace.dependencies.get("undeclared") == ["fastapi"]
    assert any("undeclared third-party imports" in n for n in trace.notes)
    assert "skipped: integration" in (res.summary or "")
    assert json.loads(res.evidence[0])["stages"]["execution"] == "passed"
    assert asyncio.iscoroutinefunction(TestingAgent.handle)
