"""Deployment safeguards (2026-12-01): invite-only sign-up and the load limits of a laptop serving a team.

No agents run (``run_agents=False``), so a project that started a run stays working (INGESTING) for the whole test.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from hmap.api.app import create_app
from hmap.core.config import Settings
from hmap.system import HmapSystem, SystemConfig
from tests.api.helpers import PASSWORD, second_client, signed_in


def _app(tmp_path: Path) -> Any:
    system = HmapSystem.in_memory(artifact_root=tmp_path / "artifacts",
                                  config=SystemConfig(heartbeat_s=0.2, watchdog_interval_s=0.05))
    return create_app(system, run_agents=False)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(_app(tmp_path)) as c:
        signed_in(c, email="lead@example.test")
        yield c


def limit(client: TestClient, **values: int) -> None:
    app: Any = client.app
    app.state.settings = app.state.settings.model_copy(update=values)


def register(client: TestClient, email: str) -> Any:
    return client.post("/api/auth/register", json={"name": "Teammate", "email": email, "password": PASSWORD})


# ------------------------------------------------------------------ invite-only sign-up


def test_signup_list_lets_only_listed_emails_and_domains_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HMAP_SIGNUP_EMAILS", " Member2@Example.test ,@team.test")
    with TestClient(_app(tmp_path)) as c:
        refused = register(c, "stranger@example.test")
        assert refused.status_code == 403
        assert refused.json()["detail"] == {"message": "This server is invite-only. Ask the team lead to add your "
                                                       "email.", "field": "email"}
        assert register(second_client(c), "member2@example.test").status_code == 201   # case and spaces ignored
        assert register(second_client(c), "anyone@team.test").status_code == 201        # '@domain' entry
        assert register(second_client(c), "x@evilteam.test").status_code == 403        # not a suffix match
        assert register(second_client(c), "x@team.test.evil").status_code == 403


def test_no_signup_list_keeps_open_sign_up_and_parsing_is_tolerant() -> None:
    assert Settings.from_env({}).may_sign_up("anyone@example.test")
    s = Settings.from_env({"HMAP_SIGNUP_EMAILS": "a@x.test,, @y.test "})
    assert s.signup_emails == frozenset({"a@x.test", "@y.test"})
    assert s.may_sign_up("A@X.test") and s.may_sign_up("b@y.test")
    assert not s.may_sign_up("b@x.test") and not s.may_sign_up("not-an-email")


def test_load_limit_settings_come_from_the_environment() -> None:
    s = Settings.from_env({"HMAP_MAX_ACTIVE_PROJECTS": "3", "HMAP_MAX_ACTIVE_PROJECTS_PER_USER": "1",
                           "HMAP_MAX_RUNS_PER_DAY": "5", "HMAP_MAX_PROJECTS_PER_USER": "10"})
    assert (s.max_active_projects, s.max_active_projects_per_user, s.max_runs_per_day,
            s.max_projects_per_user) == (3, 1, 5, 10)
    d = Settings.from_env({})
    assert (d.max_active_projects, d.max_active_projects_per_user, d.max_runs_per_day, d.max_projects_per_user) == (
        0, 0, 0, 0)                                                     # laptop default: no limits


# ------------------------------------------------------------------ load limits


def test_no_limits_by_default(client: TestClient) -> None:
    for i in range(4):
        assert client.post("/api/projects", json={"name": f"p{i}", "goal": "Build a todo app"}).status_code == 201


def test_one_working_project_per_account(client: TestClient) -> None:
    limit(client, max_active_projects_per_user=1)
    first = client.post("/api/projects", json={"name": "first", "goal": "Build a todo app"})
    assert first.status_code == 201 and first.json()["state"] == "INGESTING"
    busy = client.post("/api/projects", json={"name": "second", "goal": "Build a chat app"})
    assert busy.status_code == 429 and busy.headers["Retry-After"] == "60"
    assert "already have 1 project(s) working" in busy.json()["detail"]
    # a project without a request starts no work, so it is allowed; uploading into it is not (yet)
    idle = client.post("/api/projects", json={"name": "idle"})
    assert idle.status_code == 201
    pid = idle.json()["project_id"]
    up = client.post(f"/api/projects/{pid}/documents", files=[("files", ("a.md", b"# A", "text/markdown"))])
    assert up.status_code == 429
    assert client.post(f"/api/projects/{pid}/runs", json={"goal": "x"}).status_code == 429
    task = client.post(f"/api/projects/{pid}/tasks", json={"capability": "echo", "objective": "hi"})
    assert task.status_code == 429
    # stopping the working project frees the slot
    client.post(f"/api/projects/{first.json()['project_id']}/stop", json={})
    assert client.post(f"/api/projects/{pid}/runs", json={"goal": "Build a chat app"}).status_code == 201


def test_server_wide_limit_counts_everyone(client: TestClient) -> None:
    limit(client, max_active_projects=1)
    assert client.post("/api/projects", json={"name": "lead's", "goal": "Build a todo app"}).status_code == 201
    other = second_client(client)
    signed_in(other, email="member@example.test")
    busy = other.post("/api/projects", json={"name": "member's", "goal": "Build a chat app"})
    assert busy.status_code == 429 and "server is busy" in busy.json()["detail"]


def test_daily_run_quota(client: TestClient) -> None:
    limit(client, max_runs_per_day=2)
    assert client.post("/api/projects", json={"name": "a", "goal": "Build a todo app"}).status_code == 201
    assert client.post("/api/projects", json={"name": "b", "goal": "Build a chat app"}).status_code == 201
    third = client.post("/api/projects", json={"name": "c", "goal": "Build a blog"})
    assert third.status_code == 429 and "2 runs in the last 24 hours" in third.json()["detail"]
    assert int(third.headers["Retry-After"]) > 3600 * 23
    other = second_client(client)                                    # the quota is per account
    signed_in(other, email="member@example.test")
    assert other.post("/api/projects", json={"name": "d", "goal": "Build a blog"}).status_code == 201


def test_project_count_per_account(client: TestClient) -> None:
    limit(client, max_projects_per_user=2)
    ids = [client.post("/api/projects", json={"name": f"p{i}"}).json()["project_id"] for i in range(2)]
    full = client.post("/api/projects", json={"name": "p3"})
    assert full.status_code == 429 and "already have 2 projects" in full.json()["detail"]
    assert client.delete(f"/api/projects/{ids[0]}").status_code == 200   # deleting one makes room
    assert client.post("/api/projects", json={"name": "p3"}).status_code == 201


def test_local_only_projects_are_refused_when_local_models_are_off(client: TestClient) -> None:
    limit(client)                                               # no load limits
    app: Any = client.app
    app.state.settings = app.state.settings.model_copy(update={"local_models": False})
    refused = client.post("/api/projects", json={"name": "private", "cloud_ok": False})
    assert refused.status_code == 400 and "no local models" in refused.json()["detail"]
    pid = client.post("/api/projects", json={"name": "normal"}).json()["project_id"]
    assert client.patch(f"/api/projects/{pid}", json={"cloud_ok": False}).status_code == 400
    assert client.patch(f"/api/projects/{pid}", json={"name": "renamed"}).status_code == 200
