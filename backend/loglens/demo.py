import argparse
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from .db import engine
from .ingestion import ingest
from .repository import execute, one
from .worker import evaluate

SCENARIOS = (
    ("WARNING", "identity", "Authentication failed for user id {id}", "AuthenticationFailure"),
    ("ERROR", "database", "Database connection refused at 10.20.0.5", "ConnectionError"),
    ("ERROR", "gateway", "Upstream returned HTTP 502 for request {id}", "UpstreamError"),
    ("CRITICAL", "payments", "Payment API timed out for request {id}", "TimeoutError"),
    ("INFO", "deploy", "Deployment completed", None),
    ("INFO", "gateway", "Request completed HTTP 200", None),
    ("ERROR", "jobs", "Background job {id} failed while processing invoice", "JobFailure"),
    ("WARNING", "jobs", "Worker memory exceeded 80 percent", None),
)


def generate(count, end, seed=42):
    rng = random.Random(seed)
    spike_count = max(1, count // 12)
    for index in range(count):
        spike = index >= count - spike_count
        if spike:
            ago = rng.uniform(3, 13)
        elif index < count // 4:
            ago = rng.uniform(16, 120)
        else:
            ago = rng.uniform(121, 7 * 24 * 60)
        scenario = rng.choices(
            SCENARIOS,
            weights=([8, 15, 15, 26, 2, 20, 12, 2] if spike else [4, 1, 1, 0.3, 2, 84, 2, 6]),
        )[0]
        level, service, message, exception = scenario
        if index == count - 1:
            level, service, message, exception = (
                "ERROR",
                "gateway",
                "Webhook TLS certificate expired",
                "CertificateExpired",
            )
        yield (
            index + 1,
            {
                "timestamp": (end - timedelta(minutes=ago)).isoformat(),
                "severity": level,
                "service": service,
                "environment": rng.choices(["production", "staging", "development"], [82, 13, 5])[
                    0
                ],
                "message": message.format(id=100000 + index),
                "exception_type": exception,
                "stack_trace": f'  File "/srv/{service}/handler.py", line 42, in handle\n{exception}'
                if exception and level in {"ERROR", "CRITICAL"}
                else None,
                "request_id": f"demo-{index + 1:07}",
                "metadata": {"synthetic": True, "duration_ms": rng.randint(5, 800)},
            },
            None,
        )


def main():
    parser = argparse.ArgumentParser(
        description="Create a separate synthetic demonstration project"
    )
    parser.add_argument("email", help="Email of an existing LogLens account")
    parser.add_argument("--count", type=int, default=2400)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end", type=datetime.fromisoformat, default=datetime.now(UTC))
    args = parser.parse_args()
    if not 1 <= args.count <= 1_000_000 or args.end.tzinfo is None:
        parser.error("count must be 1–1,000,000 and --end must include a timezone")
    with Session(engine) as db, db.begin():
        account = one(db, "SELECT id FROM accounts WHERE email=:email", email=args.email.lower())
        if not account:
            parser.error("Register the account in LogLens first")
        project = one(
            db,
            """
            INSERT INTO projects(owner_id,name,demo,rules)
            VALUES (:owner,'LogLens demonstration',true,jsonb_build_object('auto_incidents',true))
            RETURNING id,rules
        """,
            owner=account["id"],
        )
        result = ingest(db, project["id"], generate(args.count, args.end, args.seed))
        recurring = one(
            db,
            """
            SELECT fingerprint FROM logs WHERE project_id=:id AND service='payments'
                AND timestamp>=:cutoff AND fingerprint IS NOT NULL LIMIT 1
        """,
            id=project["id"],
            cutoff=args.end - timedelta(minutes=15),
        )
        if recurring:
            resolved = args.end - timedelta(minutes=15)
            historical = one(
                db,
                """
                INSERT INTO incidents(project_id,title,description,severity,status,fingerprint,
                    created_at,updated_at,resolved_at,resolution_notes)
                VALUES (:project,'Payment timeout','Synthetic historical incident','CRITICAL',
                    'Resolved',:fingerprint,:created,:resolved,:resolved,'Restored sandbox upstream.')
                RETURNING id
            """,
                project=project["id"],
                fingerprint=recurring["fingerprint"],
                created=resolved - timedelta(hours=1),
                resolved=resolved,
            )
            execute(
                db,
                """
                INSERT INTO activity(incident_id,actor,kind,body,created_at) VALUES
                    (:id,'Demo generator','created','Opened synthetic incident',:created),
                    (:id,'Demo generator','status','Open → Resolved',:resolved),
                    (:id,'Demo generator','resolution','Restored sandbox upstream.',:resolved)
            """,
                id=historical["id"],
                created=resolved - timedelta(hours=1),
                resolved=resolved,
            )
        evaluate(db, project, args.end)
    print(f"Demonstration project {project['id']}: {result['accepted']} synthetic logs")


if __name__ == "__main__":
    main()
