"""Execution (item 8.2, plan D5): run the program's entry point with a sample input (``inputs.entrypoint`` =
``"main.py --flag"``, ``inputs.sample_input`` = stdin text), or an auto-detected runnable script / web app smoke
target when none is named. Exit code 0 passes; for a server (``inputs.long_running``) still running at the time
limit also passes (it started and did not crash)."""

import ast
import shlex

from hmap.agents.coding.tools.checks import module_name
from hmap.agents.testing import analyze
from hmap.agents.testing.model import FailureRecord, StageRecord
from hmap.agents.testing.sandbox import RunResult, Step
from hmap.agents.testing.stages import View, is_test_file

TIMEOUT_S = 10.0
_PREFERRED_SCRIPTS = ("app.py", "run.py", "main.py", "server.py", "wsgi.py", "asgi.py", "manage.py")
_SERVER_ATTRS = frozenset({"run", "serve_forever", "listen"})


def parse_entrypoint(raw: object) -> list[str]:
    if not raw:
        return []
    try:
        argv = [str(a) for a in raw] if isinstance(raw, list | tuple) else shlex.split(str(raw))
    except ValueError:
        return []
    if argv and argv[0] in ("python", "python3"):
        argv = argv[1:]
    return argv if argv and argv[0].endswith(".py") and not argv[0].startswith(("/", "..")) else []


def _has_main_guard(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            left = node.test.left
            comps = node.test.comparators
            if isinstance(left, ast.Name) and left.id == "__name__" and len(comps) == 1 \
                    and isinstance(comps[0], ast.Constant) and comps[0].value == "__main__":
                return True
    return False


def _cli_info(tree: ast.AST) -> tuple[bool, bool, bool]:
    """(uses_argparse, has_required_cli_arg, is_server) from AST."""
    uses_argparse = False
    required_cli = False
    is_server = False
    for node in ast.walk(tree):
        if (isinstance(node, ast.Import) and any(a.name == "argparse" for a in node.names)) or (
                isinstance(node, ast.ImportFrom) and node.module == "argparse"):
            uses_argparse = True
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Attribute) and fn.attr in _SERVER_ATTRS:
                is_server = True
            if isinstance(fn, ast.Attribute) and fn.attr == "add_argument":
                uses_argparse = True
                has_req = any(k.arg == "required" and isinstance(k.value, ast.Constant) and k.value.value is True
                              for k in node.keywords)
                has_pos = bool(node.args and isinstance(node.args[0], ast.Constant)
                               and isinstance(node.args[0].value, str) and not node.args[0].value.startswith("-"))
                if has_req or has_pos:
                    required_cli = True
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) \
                and isinstance(node.value.value, ast.Name) and node.value.value.id == "sys" \
                and node.value.attr == "argv":
            required_cli = True
    return uses_argparse, required_cli, is_server


def _web_app_target(rel: str, tree: ast.Module) -> str | None:
    """Return ``mod:create_app()`` or ``mod:app`` if ``rel`` defines a Flask/FastAPI app."""
    mod = module_name(rel)
    if not mod:
        return None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "create_app" and not node.args.args:
            return f"{mod}:create_app()"
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            fn = node.value.func
            name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
            if name in ("Flask", "FastAPI"):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        return f"{mod}:{tgt.id}"
    return None


def detect_entrypoint(files: dict[str, str]) -> tuple[list[str], bool, str | None]:
    """Auto-detect ``(entrypoint_argv, long_running, app_smoke)`` when ``inputs.entrypoint`` is omitted."""
    py_files = [f for f in sorted(files) if f.endswith(".py") and not is_test_file(f)
                and f.rsplit("/", 1)[-1] != "conftest.py"]
    ordered = [f for f in _PREFERRED_SCRIPTS if f in py_files]
    ordered += [f for f in py_files if f not in ordered and f.endswith("/__main__.py")]
    ordered += [f for f in py_files if f not in ordered and f.rsplit("/", 1)[-1] in _PREFERRED_SCRIPTS]
    ordered += [f for f in py_files if f not in ordered]

    parsed: dict[str, ast.Module] = {}
    for rel in ordered:
        try:
            tree = ast.parse(files[rel])
        except SyntaxError:
            continue
        parsed[rel] = tree

    # Prefer fast HTTP smoke checks for Flask/FastAPI apps over blocking app.run() calls.
    for rel in ordered:
        if rel in parsed and (target := _web_app_target(rel, parsed[rel])):
            return [], False, target

    for rel in ordered:
        mod_tree = parsed.get(rel)
        if mod_tree is not None and _has_main_guard(mod_tree):
            uses_argparse, required_cli, is_server = _cli_info(mod_tree)
            if uses_argparse and (required_cli or is_server):
                return [rel, "--help"], False, None
            if not required_cli:
                return [rel], is_server, None

    return [], False, None


def steps(view: View) -> list[Step]:
    if view.entrypoint and view.entrypoint[0] in view.files:
        return [Step(stage="execution", name="execution", kind="script", args=view.entrypoint, timeout=TIMEOUT_S,
                     needs=["compile"], stdin=view.sample_input)]
    if view.app_smoke:
        needs = ["compile", "imports"] if view.modules else ["compile"]
        return [Step(stage="execution", name="execution", kind="app_smoke", args=[view.app_smoke], timeout=TIMEOUT_S,
                     needs=needs)]
    return []


def evaluate(view: View, run: RunResult) -> tuple[StageRecord, list[FailureRecord]]:
    res = run.get("execution")
    if res is None:
        detail = "no entry point given" if not (view.entrypoint or view.app_smoke) else (
            f"{view.entrypoint[0]} is not in the workspace")
        return StageRecord(name="execution", status="skipped", detail=detail), []
    if res.skipped:
        return StageRecord(name="execution", status="skipped", detail="the code does not compile or import"), []
    if res.ok or (res.timed_out and view.long_running):
        detail = ("started and kept running" if res.timed_out
                  else "app initialized and responded cleanly" if view.app_smoke and not view.entrypoint
                  else "exit code 0")
        return StageRecord(name="execution", status="passed", duration_s=res.seconds, detail=detail), []
    if res.unavailable:
        f = FailureRecord(stage="execution", category="ENV", message=res.unavailable[:300])
        f.hint = analyze.rule_hint(f)
        return StageRecord(name="execution", status="error", detail=res.unavailable[:300]), [f]
    f = analyze.parse_traceback_output(res.output, "execution", view.names, timed_out=res.timed_out,
                                       timeout_s=TIMEOUT_S)
    return StageRecord(name="execution", status="failed", duration_s=res.seconds,
                       detail=f"exit code {res.exit_code}" if not res.timed_out else "timed out"), [f]
