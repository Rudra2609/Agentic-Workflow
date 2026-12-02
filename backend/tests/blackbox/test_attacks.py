"""Attack tests: an outsider and a signed-in stranger try to read, change or break what is not theirs.

Black box, through the HTTP API only (docs/testing/system-testing.md §6). Two accounts share one running platform:
**A** (the victim) owns a project with a document, tasks and events; **B** (the attacker) is a normal signed-in
user. Every route of the API is attacked, not a chosen few: the route list is read from the app's own OpenAPI
schema, so a route added later is attacked too. A test here that fails means the platform can be exploited.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from hmap.agents.models.model import ModelRow
from hmap.agents.models.router import MEMORY_STORE
from hmap.api.app import create_app
from hmap.core.contracts.domain import ModelSpec
from hmap.system import HmapSystem, SystemConfig
from tests.api.helpers import PASSWORD, signed_in, use_csrf


SECRET_NAME = "TOPSECRET-alpha-7f3k"

PUBLIC = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/forgot"),
    ("POST", "/api/auth/reset"),
    ("POST", "/api/auth/logout"),
}

PLATFORM_WRITES = {
    "/api/models/pull",
    "/api/models/registry/sync",
    "/api/models/registry/{model_id}/disable",
    "/api/models/registry/{model_id}/enable",
    "/api/models/registry/{model_id}/pin",
}

LEAKS = re.compile(
    r"Traceback|File \"/|/Users/|/home/|site-packages|psycopg|sqlalchemy|root:x:0:0|hmap_test|"
    r"HMAP_[A-Z_]*KEY|gsk_|AIza",
    re.IGNORECASE,
)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[dict[str, Any]]:
    """A owns a project with a document, a task and events; B is a stranger on the same platform."""
    system = HmapSystem.in_memory(
        artifact_root=tmp_path / "artifacts",
        config=SystemConfig(heartbeat_s=0.2, watchdog_interval_s=0.05),
    )
    app = create_app(system, run_agents=False)

    # The models API uses the process-wide MEMORY_STORE in an in-memory app.
    # Seed the model targeted by AT-09 so the admin operations test real updates.
    # Save and restore the complete store to avoid leaking state between tests.
    previous_models = MEMORY_STORE.models.copy()
    MEMORY_STORE.models.clear()
    MEMORY_STORE.models["qwen3.5:9b"] = ModelRow(
        spec=ModelSpec(
            id="qwen3.5:9b",
            backend="ollama",
            status="installed",
            mem_gb=5.8,
        ),
        source="snapshot",
    )

    app.state.write_limiter.burst = 100_000

    try:
        with TestClient(app, raise_server_exceptions=False) as a:
            signed_in(a, email="victim@example.test")

            pid = a.post(
                "/api/projects",
                json={"name": SECRET_NAME},
            ).json()["project_id"]

            up = a.post(
                f"/api/projects/{pid}/documents",
                files=[
                    (
                        "files",
                        (
                            "brief.md",
                            b"# Brief\nThe secret requirement R1.",
                            "text/markdown",
                        ),
                    )
                ],
            )
            assert up.status_code == 201, up.text

            task = a.post(
                f"/api/projects/{pid}/tasks",
                json={
                    "capability": "echo",
                    "objective": "secret objective",
                },
            )
            assert task.status_code == 201, task.text

            artifacts = a.get(f"/api/projects/{pid}/artifacts").json()
            artifact_id = (
                artifacts[0]
                if isinstance(artifacts, list)
                else artifacts["artifacts"][0]
            )["artifact_id"]

            b = browser(a)
            signed_in(b, email="attacker@example.test")

            b_pid = b.post(
                "/api/projects",
                json={"name": "attacker's own project"},
            ).json()["project_id"]

            anon = browser(a)

            yield {
                "a": a,
                "b": b,
                "anon": anon,
                "app": app,
                "pid": pid,
                "task_id": task.json()["task_id"],
                "artifact_id": artifact_id,
                "b_pid": b_pid,
            }

    finally:
        MEMORY_STORE.models.clear()
        MEMORY_STORE.models.update(previous_models)


def browser(first: TestClient) -> TestClient:
    """Another browser on the same running app that reports a crash as a 500."""
    other = TestClient(first.app, raise_server_exceptions=False)
    other.portal = first.portal
    return other


def routes(app: Any) -> list[tuple[str, str]]:
    return sorted(
        (method.upper(), path)
        for path, ops in app.openapi()["paths"].items()
        for method in ops
    )


def fill(path: str, values: dict[str, str]) -> str:
    return re.sub(
        r"\{(\w+)\}",
        lambda m: values.get(m.group(1), "x"),
        path,
    )


BODY = {
    "reason": "attack",
    "comment": "attack",
    "approved": True,
    "goal": "attack",
    "name": "attack",
    "capability": "echo",
    "objective": "attack",
    "model": "qwen3.5:9b",
    "feedback": "attack",
    "required_changes": ["attack"],
    "question": "attack",
    "questions": ["attack"],
    "accept": True,
}


def call(c: TestClient, method: str, url: str) -> Any:
    if method in ("POST", "PUT", "PATCH"):
        return c.request(method, url, json=BODY)
    return c.request(method, url)


def victim_ids(w: dict[str, Any], **extra: str) -> dict[str, str]:
    return {
        "project_id": w["pid"],
        "task_id": w["task_id"],
        "artifact_id": w["artifact_id"],
        "run_id": "R-1",
        "name": "README.md",
        "page": "1",
        "index": "0",
        "set_name": "default",
        "model_id": "qwen3.5:9b",
        **extra,
    }


def assert_no_leak(r: Any, where: str) -> None:
    assert not LEAKS.search(r.text), (
        f"{where}: server internals in the response: {r.text[:300]}"
    )


# ------------------------------------------------------------------
# AT-01..03: nobody signed in
# ------------------------------------------------------------------


def test_at01_every_route_refuses_a_visitor_who_is_not_signed_in(
    world: dict[str, Any],
) -> None:
    """All non-public routes refuse a visitor without a session."""
    open_routes = []

    for method, path in routes(world["app"]):
        if (method, path) in PUBLIC:
            continue

        r = call(world["anon"], method, fill(path, victim_ids(world)))

        if r.status_code not in (401, 403):
            open_routes.append(f"{method} {path} -> {r.status_code}")

    assert open_routes == []


def test_at02_a_forged_or_edited_session_cookie_is_refused(
    world: dict[str, Any],
) -> None:
    c = browser(world["a"])

    for value in (
        "x" * 43,
        world["a"].cookies.get("hmap_session", "")[:-2] + "AA",
        "' OR '1'='1",
        "../../etc/passwd",
    ):
        c.cookies.set("hmap_session", value)
        assert c.get("/api/projects").status_code == 401, value


def test_at03_the_websocket_ticket_cannot_be_guessed(
    world: dict[str, Any],
) -> None:
    from starlette.websockets import WebSocketDisconnect

    for ticket in ("", "0", "x" * 64, "' OR 1=1 --"):
        with pytest.raises(WebSocketDisconnect):
            with world["anon"].websocket_connect(
                f"/api/ws/events?ticket={ticket}",
                headers={"Origin": "http://127.0.0.1:3000"},
            ) as ws:
                ws.receive_json()


# ------------------------------------------------------------------
# AT-04..08: a signed-in stranger (B)
# ------------------------------------------------------------------


def test_at04_b_gets_nothing_from_any_route_of_a_project(
    world: dict[str, Any],
) -> None:
    """B cannot access A's project through any project route."""
    got_in = []

    for method, path in routes(world["app"]):
        if "{project_id}" not in path:
            continue

        r = call(world["b"], method, fill(path, victim_ids(world)))

        if (
            r.status_code < 400
            or SECRET_NAME in r.text
            or "secret objective" in r.text
        ):
            got_in.append(f"{method} {path} -> {r.status_code}")

        assert r.status_code < 500, f"{method} {path} -> {r.status_code}"

    assert not got_in, "\n".join(got_in)


def test_at05_b_cannot_reach_a_data_through_b_own_project(
    world: dict[str, Any],
) -> None:
    """B cannot access A's task or artifact using B's own project ID."""
    got_in = []

    for method, path in routes(world["app"]):
        if "{project_id}" not in path:
            continue

        if not re.search(r"\{(task_id|artifact_id)\}", path):
            continue

        r = call(
            world["b"],
            method,
            fill(path, victim_ids(world, project_id=world["b_pid"])),
        )

        if (
            r.status_code < 400
            or r.status_code >= 500
            or "secret" in r.text
        ):
            got_in.append(f"{method} {path} -> {r.status_code}")

    assert not got_in, "\n".join(got_in)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/tasks/{task_id}"),
        ("POST", "/api/tasks/{task_id}/cancel"),
        ("GET", "/api/ops/explain/{task_id}"),
        ("POST", "/api/ops/replay/{task_id}"),
    ],
)
def test_at06_b_cannot_read_or_control_a_task_by_its_id(
    world: dict[str, Any],
    method: str,
    path: str,
) -> None:
    r = call(world["b"], method, fill(path, victim_ids(world)))

    assert r.status_code in (403, 404), r.text
    assert "secret objective" not in r.text

    assert (
        world["a"].get(f"/api/tasks/{world['task_id']}").json()["state"]
        != "CANCELLED"
    )


def test_at07_platform_wide_lists_show_b_nothing_of_a(
    world: dict[str, Any],
) -> None:
    """Platform-wide lists must not expose A's project or task."""
    leaked = []

    for method, path in routes(world["app"]):
        if method != "GET" or "{" in path:
            continue

        r = world["b"].get(path)

        if any(
            s in r.text
            for s in (
                SECRET_NAME,
                world["pid"],
                world["task_id"],
                "secret objective",
            )
        ):
            leaked.append(path)

    assert leaked == []


def test_at08_b_cannot_make_a_task_that_depends_on_a_task(
    world: dict[str, Any],
) -> None:
    r = world["b"].post(
        f"/api/projects/{world['b_pid']}/tasks",
        json={
            "capability": "echo",
            "objective": "spy",
            "depends_on": [world["task_id"]],
        },
    )

    assert r.status_code in (400, 403, 404, 422), r.text


# ------------------------------------------------------------------
# AT-09: a normal user and platform settings
# ------------------------------------------------------------------


def admins(
    world: dict[str, Any],
    *emails: str,
    public_url: str = "http://localhost:3000",
) -> None:
    app = world["app"]
    app.state.settings = app.state.settings.model_copy(
        update={
            "admin_emails": frozenset(emails),
            "public_url": public_url,
        }
    )


@pytest.mark.parametrize(
    "path",
    [
        *sorted(PLATFORM_WRITES),
        "/api/models/registry?sync=true",
    ],
)
def test_at09_a_normal_user_cannot_change_platform_wide_model_settings(
    world: dict[str, Any],
    path: str,
) -> None:
    """Only an administrator may change platform-wide model settings."""
    admins(world, "victim@example.test")

    method = "GET" if "?" in path else "POST"

    r = world["b"].request(
        method,
        fill(path, victim_ids(world)),
        json=BODY if method == "POST" else None,
    )

    assert r.status_code == 403, (
        f"{path} -> {r.status_code}: {r.text[:200]}"
    )

    r = world["a"].request(
        method,
        fill(path, victim_ids(world)),
        json=BODY if method == "POST" else None,
    )

    assert r.status_code < 400, (
        f"the administrator: {path} -> {r.status_code}: {r.text[:200]}"
    )


def test_at09b_once_deployed_nobody_is_an_administrator_unless_listed(
    world: dict[str, Any],
) -> None:
    admins(world, public_url="https://hmap.example.org")

    for c in (world["a"], world["b"]):
        assert (
            c.post(
                "/api/models/registry/qwen3.5:9b/disable",
                json={},
            ).status_code
            == 403
        )

    admins(world)

    assert (
        world["b"].post(
            "/api/models/registry/sync",
            json={},
        ).status_code
        == 200
    )


# ------------------------------------------------------------------
# AT-10..13: hostile input in every parameter
# ------------------------------------------------------------------


HOSTILE = [
    "../../../../etc/passwd",
    "..%2F..%2F..%2Fetc%2Fpasswd",
    "....//....//etc/passwd",
    "%00",
    "' OR '1'='1",
    "1; DROP TABLE projects; --",
    "<script>alert(1)</script>",
    "${7*7}{{7*7}}",
    "A" * 3000,
    "-1",
    "99999999999",
    "%E2%80%AE",
    "C:\\Windows\\win.ini",
]


def test_at10_hostile_values_in_every_path_parameter_never_crash_the_server(
    world: dict[str, Any],
) -> None:
    """Hostile path values must not crash the server or expose internals."""
    crashes = []

    for method, path in routes(world["app"]):
        params = re.findall(r"\{(\w+)\}", path)

        if method != "GET" or not params:
            continue

        for param in params:
            for payload in HOSTILE:
                r = world["a"].get(
                    fill(path, victim_ids(world, **{param: payload}))
                )

                if r.status_code >= 500 or LEAKS.search(r.text):
                    crashes.append(
                        f"GET {path} [{param}={payload[:20]}] -> {r.status_code}"
                    )

    assert not crashes, "\n".join(crashes)


@pytest.mark.parametrize(
    "query",
    [
        "project_id=' OR '1'='1",
        "limit=-1",
        "limit=99999999",
        "after_seq=-5",
        "project_id=../../etc",
        "limit=abc",
    ],
)
def test_at11_hostile_query_strings_are_refused_cleanly(
    world: dict[str, Any],
    query: str,
) -> None:
    r = world["b"].get(f"/api/events?{query}")

    assert r.status_code in (200, 422), r.status_code
    assert SECRET_NAME not in r.text
    assert_no_leak(r, query)


@pytest.mark.parametrize(
    "body",
    [
        '{"name": ',
        '{"name": "x"' + "}" * 5,
        "[" * 5000 + "]" * 5000,
        "\x00\x01",
        '{"name": "' + "A" * 2_000_000 + '"}',
    ],
)
def test_at12_broken_or_huge_json_is_refused_without_a_crash(
    world: dict[str, Any],
    body: str,
) -> None:
    r = world["b"].post(
        "/api/projects",
        content=body,
        headers={"Content-Type": "application/json"},
    )

    assert 400 <= r.status_code < 500, r.status_code
    assert_no_leak(r, body[:20])


def test_at13_error_answers_show_no_server_internals(
    world: dict[str, Any],
) -> None:
    responses = (
        world["b"].get("/api/nowhere"),
        world["b"].get("/api/projects/P-doesnotexist"),
        world["b"].post("/api/projects", json={"name": 123}),
        world["b"].post(
            f"/api/projects/{world['b_pid']}/tasks",
            json={"capability": "x" * 10_000},
        ),
    )

    for r in responses:
        assert r.status_code < 500
        assert_no_leak(r, r.url.path)


# ------------------------------------------------------------------
# AT-14..15: fields a user must not set
# ------------------------------------------------------------------


def test_at14_a_user_cannot_set_owner_state_or_id_when_creating_a_project(
    world: dict[str, Any],
) -> None:
    r = world["b"].post(
        "/api/projects",
        json={
            "name": "sneaky",
            "owner_id": "U-someone-else",
            "state": "COMPLETED",
            "project_id": world["pid"],
            "created_by": "admin",
        },
    )

    assert r.status_code in (201, 422)

    if r.status_code == 201:
        p = r.json()

        assert p["project_id"] != world["pid"]
        assert p["state"] != "COMPLETED"

        assert (
            world["a"].get(f"/api/projects/{world['pid']}").json()["name"]
            == SECRET_NAME
        )


def test_at15_a_user_cannot_hand_a_project_to_someone_else_or_rename_a_project(
    world: dict[str, Any],
) -> None:
    b = world["b"]

    b.patch(
        f"/api/projects/{world['b_pid']}",
        json={"owner_id": "victim", "state": "COMPLETED"},
    )

    assert b.get(f"/api/projects/{world['b_pid']}").status_code == 200

    assert (
        b.patch(
            f"/api/projects/{world['pid']}",
            json={"name": "pwned"},
        ).status_code
        in (403, 404)
    )

    assert (
        world["a"].get(f"/api/projects/{world['pid']}").json()["name"]
        == SECRET_NAME
    )


# ------------------------------------------------------------------
# AT-16..18: brute force and browsers
# ------------------------------------------------------------------


@pytest.mark.parametrize(
    "variant",
    [
        "VICTIM@example.test",
        " victim@example.test ",
        "Victim@Example.Test",
    ],
)
def test_at16_the_login_limit_cannot_be_dodged_by_changing_the_email_spelling(
    world: dict[str, Any],
    variant: str,
) -> None:
    c = browser(world["a"])

    for _ in range(10):
        c.post(
            "/api/auth/login",
            json={
                "email": "victim@example.test",
                "password": "wrong-password-1",
            },
        )

    r = c.post(
        "/api/auth/login",
        json={
            "email": variant,
            "password": "wrong-password-1",
        },
    )

    assert r.status_code == 429, f"{variant!r} -> {r.status_code}"

    r = c.post(
        "/api/auth/login",
        json={
            "email": variant,
            "password": PASSWORD,
        },
    )

    assert r.status_code == 429, (
        "the right password must also wait (or the limit leaks which guess was right)"
    )


def test_at17_another_website_cannot_use_the_session(
    world: dict[str, Any],
) -> None:
    """A page on another origin gets no permission to read answers with the user's cookies."""
    for origin in (
        "https://evil.example",
        "http://127.0.0.1:3000.evil.example",
        "null",
    ):
        r = world["a"].get(
            "/api/projects",
            headers={"Origin": origin},
        )

        assert r.headers.get("access-control-allow-origin") in (None, ""), origin

        pre = world["a"].options(
            "/api/projects",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
            },
        )

        assert pre.headers.get("access-control-allow-origin") in (None, ""), origin


def test_at18_writes_with_a_stolen_cookie_but_no_csrf_token_are_refused(
    world: dict[str, Any],
) -> None:
    c = browser(world["a"])
    c.cookies.update(world["a"].cookies)

    for value in (None, "", "forged-token"):
        c.headers.pop("X-CSRF-Token", None)

        if value is not None:
            c.headers["X-CSRF-Token"] = value

        assert (
            c.post(
                f"/api/projects/{world['pid']}/stop",
                json={},
            ).status_code
            == 403
        ), value

    use_csrf(c)

    assert (
        world["a"].get(f"/api/projects/{world['pid']}").json()["state"]
        != "STOPPED"
    )


# ------------------------------------------------------------------
# AT-19..21: uploads and what is served back
# ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "data", "media"),
    [
        (
            "page.html",
            b"<html><script>alert(document.cookie)</script></html>",
            "text/html",
        ),
        (
            "evil.svg",
            b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>',
            "image/svg+xml",
        ),
        (
            "note.md",
            b"<script>alert(document.cookie)</script>",
            "text/html",
        ),
        (
            "photo.png",
            b"<script>alert(1)</script>",
            "image/png",
        ),
    ],
)
def test_at19_uploaded_files_can_never_run_as_a_web_page(
    world: dict[str, Any],
    name: str,
    data: bytes,
    media: str,
) -> None:
    """Stored XSS: an uploaded file must not execute as a web page."""
    a, pid = world["a"], world["pid"]

    r = a.post(
        f"/api/projects/{pid}/documents",
        files=[("files", (name, data, media))],
    )

    if r.status_code != 201:
        assert 400 <= r.status_code < 500
        return

    for art in a.get(f"/api/projects/{pid}/artifacts").json():
        got = a.get(
            f"/api/projects/{pid}/artifacts/{art['artifact_id']}"
        )

        if b"<script" not in got.content and b"onload" not in got.content:
            continue

        ctype = got.headers.get("content-type", "")

        assert not ctype.startswith(("text/html", "image/svg")), ctype
        assert got.headers.get("x-content-type-options") == "nosniff"
        assert "sandbox" in got.headers.get("content-security-policy", "")


@pytest.mark.parametrize(
    "name",
    [
        "../../../escape.md",
        "/etc/passwd.md",
        "..\\..\\win.md",
        "a\x00b.md",
        "CON.md",
        "." * 300 + ".md",
    ],
)
def test_at20_upload_file_names_cannot_escape_or_break_storage(
    world: dict[str, Any],
    name: str,
) -> None:
    a, pid = world["a"], world["pid"]

    r = a.post(
        f"/api/projects/{pid}/documents",
        files=[("files", (name, b"# hello", "text/markdown"))],
    )

    assert r.status_code < 500, r.text
    assert_no_leak(r, name)

    root = (
        Path(world["app"].state.system.artifacts.root)
        if hasattr(world["app"].state.system.artifacts, "root")
        else None
    )

    if root is not None:
        assert not (root.parent / "escape.md").exists()
        assert not Path("/etc/passwd.md").exists()


def test_at21_html_the_api_builds_from_user_text_is_escaped(
    world: dict[str, Any],
) -> None:
    """A project name full of markup must come back as text in every answer."""
    b = world["b"]

    evil = '"><script>alert(1)</script><img src=x onerror=alert(2)>'

    pid = b.post(
        "/api/projects",
        json={"name": evil},
    ).json()["project_id"]

    assert (
        b.get(f"/api/projects/{pid}").headers["content-type"]
        .startswith("application/json")
    )

    r = b.get(f"/api/pipeline/plan/{pid}/document.html")

    if r.status_code == 200:
        assert "<script>alert(1)" not in r.text
        assert "onerror=alert" not in r.text


# ------------------------------------------------------------------
# AT-22: the answer to a wrong guess
# ------------------------------------------------------------------


def test_at22_a_wrong_project_id_and_another_users_project_look_the_same(
    world: dict[str, Any],
) -> None:
    """Enumeration: B cannot tell 'exists but not yours' from 'does not exist'."""
    theirs = world["b"].get(f"/api/projects/{world['pid']}")
    nothing = world["b"].get(
        "/api/projects/P-01ZZZZZZZZZZZZZZZZZZZZZZZZ"
    )

    assert theirs.status_code == nothing.status_code

    assert (
        json.loads(theirs.text).get("detail")
        == json.loads(nothing.text).get("detail")
    )