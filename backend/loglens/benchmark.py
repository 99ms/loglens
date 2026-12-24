"""Single-client measurements against a disposable project."""

import argparse
import json
import platform
import statistics
from datetime import UTC, datetime, timedelta
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from .db import engine
from .demo import generate
from .ingestion import ingest
from .main import app
from .repository import execute, one


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100000)
    parser.add_argument("--runs", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.count <= 1_000_000 or args.runs < 1:
        parser.error("Use a positive record count of up to 1 million and at least one run")
    now = datetime.now(UTC)
    email = f"benchmark-{uuid4()}@example.test"
    report = {"records": args.count, "runs": args.runs, "platform": platform.platform()}
    with TestClient(app) as client:
        identity = client.post(
            "/api/auth/register",
            json={
                "name": "LogLens Benchmark",
                "email": email,
                "password": uuid4().hex,
            },
        )
        identity.raise_for_status()
        try:
            with Session(engine) as db, db.begin():
                report["database"] = one(db, "SELECT version() AS version")["version"]
                project = one(
                    db,
                    """
                    INSERT INTO projects(owner_id,name,demo,rules)
                    VALUES (CAST(:owner AS uuid),'Benchmark (synthetic)',true,jsonb_build_object('enabled',false)) RETURNING id
                """,
                    owner=identity.json()["id"],
                )
                start = perf_counter()
                summary = ingest(db, project["id"], generate(args.count, now))
            assert summary["accepted"] == args.count, summary
            report["seed_seconds"] = round(perf_counter() - start, 3)
            base = "/api/projects/" + str(project["id"])
            ranges = {"start": (now - timedelta(days=7)).isoformat(), "end": now.isoformat()}
            cases = {
                "newest_page": ("/logs", {}),
                "filtered_search": (
                    "/logs",
                    {"q": "timed out", "severity": "errors", "service": "payments"},
                ),
                "deep_page": ("/logs", {"page": min(2000, max(1, args.count // 25))}),
                "weekly_analytics": ("/analytics", ranges),
                "error_groups": ("/groups", {}),
            }
            for case, (route, params) in cases.items():
                client.get(base + route, params=params).raise_for_status()
                times = []
                for _ in range(args.runs):
                    start = perf_counter()
                    response = client.get(base + route, params=params)
                    response.raise_for_status()
                    times.append((perf_counter() - start) * 1000)
                index = min(len(times) - 1, (len(times) * 95 + 99) // 100 - 1)
                report[case] = {
                    "p50_ms": round(statistics.median(times), 2),
                    "p95_ms": round(sorted(times)[index], 2),
                }
        finally:
            with Session(engine) as db, db.begin():
                execute(db, "DELETE FROM accounts WHERE email=:email", email=email)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
