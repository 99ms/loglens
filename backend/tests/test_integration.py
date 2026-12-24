from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from loglens.db import engine
from loglens.ingestion import ingest
from loglens.main import app
from loglens.repository import execute, one
from loglens.worker import process_project

PASSWORD = "long demonstration password"


def auth_headers(client):
    return {"X-CSRF-Token": client.cookies["loglens_csrf"]}


@pytest.fixture
def account():
    client = TestClient(app)
    email = f"{uuid4()}@example.test"
    response = client.post(
        "/api/auth/register", json={"name": "Test Analyst", "email": email, "password": PASSWORD}
    )
    assert response.status_code == 201, response.text
    try:
        yield client, email
    finally:
        with Session(engine) as db, db.begin():
            execute(db, "DELETE FROM accounts WHERE email=:email", email=email)
        client.close()


@pytest.fixture
def project(account):
    client, _ = account
    response = client.post(
        "/api/projects", json={"name": "Integration project"}, headers=auth_headers(client)
    )
    assert response.status_code == 201, response.text
    return client, "/api/projects/" + response.json()["id"], response.json()["id"]


def test_registration_session_csrf_and_login(account):
    client, email = account
    assert client.get("/api/auth/me").status_code == 200
    with Session(engine) as db:
        stored = one(db, "SELECT password_hash FROM accounts WHERE email=:email", email=email)
        assert stored["password_hash"].startswith("$argon2id$")
    assert client.put("/api/auth/me", json={"name": "Changed"}).status_code == 403
    assert (
        client.put(
            "/api/auth/me", json={"name": "Changed"}, headers=auth_headers(client)
        ).status_code
        == 200
    )
    assert client.post("/api/auth/logout", headers=auth_headers(client)).status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.post("/api/auth/login", json={"email": email, "password": "wrong"}).status_code
        == 401
    )
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200
    assert "HttpOnly" in response.headers["set-cookie"]
    with Session(engine) as db, db.begin():
        execute(
            db,
            """
            UPDATE sessions SET expires_at=now()-interval '1 second'
            WHERE account_id=(SELECT id FROM accounts WHERE email=:email)
        """,
            email=email,
        )
    assert client.get("/api/auth/me").status_code == 401


def test_project_ownership_and_scope(project):
    client, path, project_id = project
    stranger = TestClient(app)
    assert stranger.get(path).status_code == 401
    email = f"{uuid4()}@example.test"
    try:
        assert (
            stranger.post(
                "/api/auth/register", json={"email": email, "name": "Other", "password": PASSWORD}
            ).status_code
            == 201
        )
        assert stranger.get("/api/projects").json() == []
        assert stranger.get(path + "/logs").status_code == 404
        assert (
            stranger.post(
                path + "/keys", json={"name": "stolen"}, headers=auth_headers(stranger)
            ).status_code
            == 404
        )
        assert (
            stranger.delete(
                path, params={"confirm": "Integration project"}, headers=auth_headers(stranger)
            ).status_code
            == 404
        )
        assert (
            stranger.post("/api/ingest/" + project_id, json={"message": "test"}).status_code == 401
        )
        assert client.get(path).status_code == 200
    finally:
        with Session(engine) as db, db.begin():
            execute(db, "DELETE FROM accounts WHERE email=:email", email=email)
        stranger.close()


def test_password_change_revokes_other_sessions(account):
    client, email = account
    replacement = "new long secure passphrase"
    with TestClient(app) as other:
        assert (
            other.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code
            == 200
        )
        change = client.put(
            "/api/auth/password",
            json={"current": PASSWORD, "replacement": replacement},
            headers=auth_headers(client),
        )
        assert change.status_code == 200
        assert client.get("/api/auth/me").status_code == 200
        assert other.get("/api/auth/me").status_code == 401
        assert (
            other.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code
            == 401
        )
        assert (
            other.post(
                "/api/auth/login", json={"email": email, "password": replacement}
            ).status_code
            == 200
        )


def test_key_revocation_batch_duplicate_and_malformed_upload(project):
    client, path, project_id = project
    response = client.post(path + "/keys", json={"name": "Collector"}, headers=auth_headers(client))
    key = response.json()
    bearer = {"Authorization": "Bearer " + key["key"]}
    endpoint = "/api/ingest/" + project_id
    row = {"message": "Database offline", "level": "ERROR", "service": "database"}
    summary = client.post(endpoint, headers=bearer, json=[row, row, {"level": "ERROR"}]).json()
    assert {name: summary[name] for name in ("accepted", "duplicates", "rejected")} == {
        "accepted": 1,
        "duplicates": 1,
        "rejected": 1,
    }
    assert "key" not in client.get(path + "/keys").json()[0]
    assert (
        client.delete(path + "/keys/" + key["id"], headers=auth_headers(client)).status_code == 200
    )
    assert client.post(endpoint, headers=bearer, json=row).status_code == 401
    malformed = client.post(
        path + "/upload",
        headers=auth_headers(client),
        files={
            "file": ("events.jsonl", b'bad\n{"message":"ok"}\n'),
        },
    )
    assert malformed.status_code == 200 and malformed.json()["rejected"] == 1
    assert (
        client.post(
            path + "/upload",
            headers=auth_headers(client),
            files={
                "file": ("events.json", b'{"message":'),
            },
        ).status_code
        == 422
    )


def test_search_pagination_metrics_and_exports(project):
    client, path, _ = project
    now = datetime.now(UTC)
    start = now - timedelta(hours=1)
    rows = [
        {
            "timestamp": (now - timedelta(minutes=4)).isoformat(),
            "message": "Payment timed out",
            "level": "ERROR",
            "service": "checkout",
        },
        {
            "timestamp": (now - timedelta(minutes=3)).isoformat(),
            "message": "Payment retry exhausted",
            "level": "CRITICAL",
            "service": "checkout",
        },
        {
            "timestamp": (now - timedelta(minutes=2)).isoformat(),
            "message": "=Ready",
            "level": "INFO",
            "service": "gateway",
        },
        {
            "timestamp": (now - timedelta(minutes=90)).isoformat(),
            "message": "Old error",
            "level": "ERROR",
        },
    ]
    import json

    assert (
        client.post(
            path + "/upload",
            headers=auth_headers(client),
            files={
                "file": ("sample.json", json.dumps(rows)),
            },
        ).json()["accepted"]
        == 4
    )
    filters = {"q": "payment", "service": "checkout", "severity": "errors", "limit": 1}
    result = client.get(path + "/logs", params=filters)
    assert result.status_code == 200, result.text
    assert result.json()["has_next"] is True
    first = result.json()["items"][0]
    assert first["severity"] == "CRITICAL"
    assert (
        client.get(path + "/logs", params={**filters, "page": 2}).json()["items"][0]["severity"]
        == "ERROR"
    )
    assert client.get(path + "/logs/" + first["id"]).json()["original"]
    assert len(client.get(path + "/export/json", params={"q": "payment"}).json()) == 2
    assert "'=Ready" in client.get(path + "/export/csv").text
    result = client.get(
        path + "/analytics", params={"start": start.isoformat(), "end": now.isoformat()}
    )
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["current"] == {"total": 3, "errors": 2, "critical": 1, "rate": 2 / 3}
    assert data["previous"]["total"] == 1
    assert sum(row["total"] for row in data["series"]) == 3
    assert client.get(path + "/groups/" + first["fingerprint"]).json()["count"] == 1
    removed = client.delete(
        path + "/logs", params={"q": "payment", "confirm": "DELETE"}, headers=auth_headers(client)
    )
    assert removed.json()["deleted"] == 2


def test_worker_anomaly_idempotency_and_retention(project):
    client, path, project_id = project
    headers = auth_headers(client)
    rules = {
        "auto_incidents": True,
        "minimum_samples": 5,
        "critical_count": 3,
        "service_count": 3,
        "cooldown_minutes": 5,
    }
    settings = {"name": "Renamed", "retention_days": 7, "rules": rules}
    assert client.put(path, json=settings, headers=headers).status_code == 422
    assert (
        client.put(path, json={**settings, "confirm_retention": True}, headers=headers).status_code
        == 200
    )
    now = datetime.now(UTC)

    def log(ago, severity, message, index):
        return (
            index,
            {
                "timestamp": (now - ago).isoformat(),
                "severity": severity,
                "message": message,
                "service": "gateway",
                "request_id": str(index),
            },
            None,
        )

    rows = [log(timedelta(minutes=25), "INFO", "Background activity", index) for index in range(10)]
    rows += [
        log(timedelta(minutes=2), "CRITICAL", "Gateway request timed out", index)
        for index in range(10, 20)
    ]
    rows.append(log(timedelta(days=8), "INFO", "Expired log", 30))
    from uuid import UUID

    with Session(engine) as db, db.begin():
        ingest(db, UUID(project_id), iter(rows))
    process_project(UUID(project_id), now)
    alerts = client.get(path + "/alerts").json()
    assert {row["rule"] for row in alerts} == {"error_rate", "critical", "service", "new_group"}
    process_project(UUID(project_id), now)
    assert len(client.get(path + "/alerts").json()) == len(alerts)
    process_project(UUID(project_id), now + timedelta(minutes=6))
    assert len(client.get(path + "/alerts").json()) == len(alerts)
    assert client.get(path + "/logs", params={"q": "expired"}).json()["items"] == []
    incidents = client.get(path + "/incidents").json()["items"]
    assert len(incidents) == 4
    incident = next(item for item in incidents if item["fingerprint"])
    url = path + "/incidents/" + incident["id"]
    assert client.get(url).json()["logs"]
    assert client.patch(url, json={"status": "Investigating"}, headers=headers).status_code == 200
    assert (
        client.post(
            url + "/notes", json={"body": "Checked the gateway"}, headers=headers
        ).status_code
        == 201
    )
    assert client.patch(url, json={"status": "Resolved"}, headers=headers).status_code == 422
    result = client.patch(
        url,
        json={"status": "Resolved", "resolution": "Corrected the upstream timeout"},
        headers=headers,
    )
    assert result.status_code == 200 and result.json()["resolved_at"]
    with Session(engine) as db, db.begin():
        ingest(
            db,
            UUID(project_id),
            iter([log(timedelta(seconds=-2), "CRITICAL", "Gateway request timed out", 99)]),
        )
    process_project(UUID(project_id), now + timedelta(seconds=4))
    assert "recurrence" in {row["rule"] for row in client.get(path + "/alerts").json()}
    process_project(UUID(project_id), now + timedelta(days=9))
    detail = client.get(url).json()
    assert not detail["logs"]
    assert detail["resolution_notes"] == "Corrected the upstream timeout"
    assert client.patch(url, json={"status": "Open"}, headers=headers).status_code == 200
    assert [row["kind"] for row in client.get(url).json()["activity"]] == [
        "created",
        "status",
        "note",
        "status",
        "resolution",
        "status",
    ]
