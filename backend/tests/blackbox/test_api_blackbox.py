"""Black-box system tests through the public HTTP API only (docs/testing/system-testing.md).

The tests know nothing about the code inside: each one sends a request a user's browser could send and checks the
answer against the requirement. Inputs are chosen by equivalence partitioning (one valid and one invalid value per
class) and boundary value analysis (just below, on and just above each limit). Test ids (ST-xx) match the test case
table in the system-testing document."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hmap.api.app import create_app
from hmap.system import HmapSystem, SystemConfig
from tests.api.helpers import PASSWORD, second_client, signed_in, use_csrf

MB = 1024 * 1024


@pytest.fixture
def app_client(tmp_path: Path) -> Iterator[TestClient]:
    system = HmapSystem.in_memory(artifact_root=tmp_path / "artifacts",
                                  config=SystemConfig(heartbeat_s=0.2, watchdog_interval_s=0.05))
    with TestClient(create_app(system, run_agents=False)) as c:
        yield c


@pytest.fixture
def client(app_client: TestClient) -> TestClient:
    signed_in(app_client)
    return app_client


def register(c: TestClient, email: str, password: str, name: str = "Test User") -> int:
    return c.post("/api/auth/register", json={"name": name, "email": email, "password": password}).status_code


def new_project(c: TestClient, name: str = "Black-box project") -> str:
    r = c.post("/api/projects", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["project_id"]


# ------------------------------------------------------------------ accounts (FR: sign up, sign in)


@pytest.mark.parametrize(("case", "password", "expected"), [
    ("ST-01 9 characters (below minimum)", "Abcdefg9!", 400),
    ("ST-02 10 characters (on minimum)", "Abcdefg10!", 201),
    ("ST-03 256 characters (on maximum)", "Ab1!" * 64, 201),
    ("ST-04 257 characters (above maximum)", "Ab1!" * 64 + "e", 422),
    ("ST-05 contains the email name", "Newbie-lantern-1", 400),
    ("ST-06 a common password", "Password123!", 400),
    ("ST-32 no number", "Abcdefghij!", 400),
    ("ST-33 no uppercase letter", "abcdefgh1!", 400),
    ("ST-34 no lowercase letter", "ABCDEFGH1!", 400),
    ("ST-35 no special character", "Abcdefgh12", 400),
])
def test_register_password_rules(app_client: TestClient, case: str, password: str, expected: int) -> None:
    assert register(app_client, "newbie@example.test", password) == expected, case


@pytest.mark.parametrize(("case", "email", "expected"), [
    ("ST-07 valid email", "valid.user@example.test", 201),
    ("ST-08 no @", "not-an-email", 400),
    ("ST-09 no domain dot", "user@localhost", 400),
    ("ST-10 255 characters (above maximum)", "a@" + "b" * 248 + ".test", 422),
])
def test_register_email_rules(app_client: TestClient, case: str, email: str, expected: int) -> None:
    assert register(app_client, email, PASSWORD) == expected, case


def test_st11_the_same_email_cannot_register_twice(app_client: TestClient) -> None:
    assert register(app_client, "twice@example.test", PASSWORD) == 201
    app_client.cookies.clear()
    assert register(app_client, "TWICE@example.test", PASSWORD) in {400, 409}


def test_st12_login_with_a_wrong_password_is_refused_without_saying_why(app_client: TestClient) -> None:
    register(app_client, "who@example.test", PASSWORD)
    app_client.cookies.clear()
    wrong = app_client.post("/api/auth/login", json={"email": "who@example.test", "password": "not the password!"})
    unknown = app_client.post("/api/auth/login", json={"email": "nobody@example.test", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()          # no hint whether the account exists


def test_st13_eleventh_login_attempt_in_five_minutes_is_rate_limited(app_client: TestClient) -> None:
    register(app_client, "brute@example.test", PASSWORD)
    app_client.cookies.clear()
    codes = [app_client.post("/api/auth/login", json={"email": "brute@example.test", "password": "wrong-guess-123"})
             .status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429


def test_st14_every_project_endpoint_needs_a_session(app_client: TestClient) -> None:
    for method, path in [("GET", "/api/projects"), ("POST", "/api/projects"), ("GET", "/api/projects/P-1")]:
        assert app_client.request(method, path, json={}).status_code == 401, path


def test_st15_a_user_cannot_see_another_users_project(client: TestClient) -> None:
    pid = new_project(client)
    other = second_client(client)
    signed_in(other, email="intruder@example.test")
    assert other.get(f"/api/projects/{pid}").status_code == 404
    assert other.post(f"/api/projects/{pid}/stop").status_code == 404


def test_st16_logout_ends_the_session(client: TestClient) -> None:
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/projects").status_code == 401


def test_st17_writes_without_the_csrf_header_are_refused(client: TestClient) -> None:
    client.headers.pop("X-CSRF-Token", None)
    assert client.post("/api/projects", json={"name": "x"}).status_code == 403
    use_csrf(client)
    assert client.post("/api/projects", json={"name": "x"}).status_code == 201


# ------------------------------------------------------------------ projects


@pytest.mark.parametrize(("case", "name", "expected"), [
    ("ST-18 empty name", "", 422),
    ("ST-19 1 character", "A", 201),
    ("ST-20 200 characters (maximum)", "N" * 200, 201),
    ("ST-21 201 characters", "N" * 201, 422),
])
def test_project_name_rules(client: TestClient, case: str, name: str, expected: int) -> None:
    assert client.post("/api/projects", json={"name": name}).status_code == expected, case


def test_st22_a_new_project_is_listed_and_can_be_stopped(client: TestClient) -> None:
    pid = new_project(client, "Listed project")
    assert pid in [p["project_id"] for p in client.get("/api/projects").json()]
    assert client.get(f"/api/projects/{pid}").json()["state"] == "CREATED"
    assert client.post(f"/api/projects/{pid}/stop").status_code in {200, 409}


# ------------------------------------------------------------------ document upload


def upload(c: TestClient, pid: str, name: str, data: bytes, media_type: str) -> int:
    return c.post(f"/api/projects/{pid}/documents", files={"file": (name, data, media_type)}).status_code


@pytest.mark.parametrize(("case", "name", "data", "media_type", "expected"), [
    ("ST-23 plain-text brief", "brief.txt", b"Build a TCP chat server.", "text/plain", 201),
    ("ST-24 Markdown brief", "brief.md", b"# Task\nBuild a CLI.", "text/markdown", 201),
    ("ST-25 PDF brief", "brief.pdf", b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF", "application/pdf", 201),
    ("ST-26 unsupported type (.exe)", "setup.exe", b"MZ\x90\x00", "application/x-msdownload", 415),
    ("ST-27 empty file", "empty.txt", b"", "text/plain", 400),
    ("ST-28 name says PDF, bytes are not", "fake.pdf", b"just text", "application/pdf", 415),
])
def test_upload_partitions(client: TestClient, case: str, name: str, data: bytes, media_type: str,
                           expected: int) -> None:
    assert upload(client, new_project(client), name, data, media_type) == expected, case


def test_st29_upload_size_boundary_25_mb(client: TestClient) -> None:
    assert upload(client, new_project(client), "on-limit.txt", b"a" * (25 * MB), "text/plain") == 201
    assert upload(client, new_project(client), "over-limit.txt", b"a" * (25 * MB + 1), "text/plain") == 413


def test_st30_upload_count_boundary_20_files(client: TestClient) -> None:
    def many(n: int) -> int:
        files = [("files", (f"part{i}.txt", b"requirement text", "text/plain")) for i in range(n)]
        return client.post(f"/api/projects/{new_project(client)}/documents", files=files).status_code

    assert many(20) == 201
    assert many(21) == 400


def test_st31_folder_paths_cannot_escape(client: TestClient) -> None:
    pid = new_project(client)
    r = client.post(f"/api/projects/{pid}/documents",
                    files=[("files", ("x.txt", b"text", "text/plain"))], data={"paths": ["../../etc/passwd.txt"]})
    assert r.status_code == 201
    assert ".." not in str(r.json())
