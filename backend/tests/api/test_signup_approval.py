"""Sign-up approval (deployment, 2026-12-01): with HMAP_SIGNUP_APPROVER set, a new account waits until the team lead
approves it from an emailed link; only then can the person sign in."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from hmap.api.app import create_app
from hmap.core.config import Settings
from hmap.system import HmapSystem
from tests.api.helpers import PASSWORD, CapturingMailer, second_client

LEAD = "xxxxxxxxx@dau.ac.in"   # placeholder: the real lead address is kept out of the repo


@pytest.fixture
def mailer() -> CapturingMailer:
    return CapturingMailer()


@pytest.fixture
def client(tmp_path: Path, mailer: CapturingMailer, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("HMAP_SIGNUP_APPROVER", LEAD.upper())
    monkeypatch.setenv("HMAP_PUBLIC_URL", "https://hmap.example.test")
    system = HmapSystem.in_memory(artifact_root=tmp_path / "artifacts")
    with TestClient(create_app(system, run_agents=False, mailer=mailer)) as c:
        yield c


def register(c: TestClient, email: str, name: str = "Mem Ber") -> Any:
    return c.post("/api/auth/register", json={"name": name, "email": email, "password": PASSWORD})


def login(c: TestClient, email: str, password: str = PASSWORD) -> Any:
    return c.post("/api/auth/login", json={"email": email, "password": password})


def approval_link(mailer: CapturingMailer) -> str:
    to, subject, body = mailer.sent[-1]
    assert to == LEAD and "approve" in subject
    match = re.search(r"https://hmap\.example\.test(/api/auth/approvals/[A-Za-z0-9_-]+)", body)
    assert match, body
    return match.group(1)


def test_setting_from_environment() -> None:
    assert Settings.from_env({}).signup_approver is None
    assert Settings.from_env({"HMAP_SIGNUP_APPROVER": LEAD}).signup_approver == LEAD


def test_new_account_waits_until_the_lead_approves(client: TestClient, mailer: CapturingMailer) -> None:
    r = register(client, "member@example.test")
    assert r.status_code == 202 and r.json()["pending"] is True
    assert "hmap_session" not in client.cookies and client.get("/api/auth/me").status_code == 401
    path = approval_link(mailer)
    # waiting: the right password says so; a wrong one says nothing about the account
    waiting = login(client, "member@example.test")
    assert waiting.status_code == 403 and "waiting for the team lead's approval" in waiting.json()["detail"]
    assert login(client, "member@example.test", "wrong password here").status_code == 401
    # opening the link (a mail scanner may) changes nothing
    page = client.get(path)
    assert page.status_code == 200 and "Mem Ber" in page.text and "member@example.test" in page.text
    assert page.headers["cache-control"] == "no-store" and page.headers["referrer-policy"] == "no-referrer"
    assert login(client, "member@example.test").status_code == 403
    # the lead approves: the person is told and can sign in; the link is spent
    done = client.post(path, data={"decision": "approve"})
    assert done.status_code == 200 and "can sign in now" in done.text
    assert mailer.sent[-1][0] == "member@example.test" and "approved" in mailer.sent[-1][1]
    assert "https://hmap.example.test/login" in mailer.sent[-1][2]
    assert login(client, "member@example.test").status_code == 200
    assert client.get(path).status_code == 404 and client.post(path, data={"decision": "reject"}).status_code == 404


def test_refused_account_is_removed_and_the_email_can_ask_again(client: TestClient, mailer: CapturingMailer) -> None:
    assert register(client, "stranger@example.test").status_code == 202
    path = approval_link(mailer)
    refused = client.post(path, data={"decision": "reject"})
    assert refused.status_code == 200 and "refused" in refused.text
    assert mailer.sent[-1][0] == "stranger@example.test" and "did not approve" in mailer.sent[-1][2]
    assert login(client, "stranger@example.test").status_code == 401           # gone
    assert register(second_client(client), "stranger@example.test").status_code == 202


def test_the_lead_signs_up_without_waiting(client: TestClient, mailer: CapturingMailer) -> None:
    r = register(client, LEAD, name="Team Lead")
    assert r.status_code == 201 and r.json()["user"]["email"] == LEAD and mailer.sent == []


def test_bad_links_and_decisions(client: TestClient, mailer: CapturingMailer) -> None:
    assert client.get("/api/auth/approvals/not-a-real-token").status_code == 404
    assert client.get("/api/auth/approvals/" + "x" * 300).status_code == 404
    register(client, "member@example.test")
    path = approval_link(mailer)
    assert client.post(path, data={"decision": "delete-everything"}).status_code == 422
    assert client.post(path).status_code == 422
    assert login(client, "member@example.test").status_code == 403                 # still waiting


def test_names_are_escaped_on_the_approval_page(client: TestClient, mailer: CapturingMailer) -> None:
    register(client, "member@example.test", name="<script>alert(1)</script>")
    page = client.get(approval_link(mailer))
    assert "<script>alert" not in page.text and "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text
    assert "default-src 'none'" in page.headers["content-security-policy"]


def test_a_failing_mail_server_keeps_the_account_waiting(client: TestClient, mailer: CapturingMailer) -> None:
    async def broken(to: str, subject: str, body: str) -> None:
        raise OSError("smtp down")

    mailer.send = broken  # type: ignore[method-assign]
    assert register(client, "member@example.test").status_code == 202
    assert login(client, "member@example.test").status_code == 403


def test_without_an_approver_sign_up_is_unchanged(tmp_path: Path, mailer: CapturingMailer) -> None:
    system = HmapSystem.in_memory(artifact_root=tmp_path / "artifacts")
    with TestClient(create_app(system, run_agents=False, mailer=mailer)) as c:
        assert register(c, "member@example.test").status_code == 201 and mailer.sent == []
