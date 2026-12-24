import logging
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from .db import engine
from .incidents import create_incident
from .projects import Rules
from .repository import execute, many, one

logger = logging.getLogger("loglens.worker")


def evaluate(db, project, now):
    rules = Rules(**project["rules"])
    if not rules.enabled:
        return 0
    window = timedelta(minutes=rules.window_minutes)
    cutoff = now - window
    baseline = cutoff - window * rules.historical_windows
    params = {"project": project["id"], "end": now, "cutoff": cutoff, "baseline": baseline}
    counts = one(
        db,
        """
        SELECT count(*) FILTER (WHERE timestamp>=:cutoff) AS recent,
            count(*) FILTER (WHERE timestamp>=:cutoff AND severity IN ('ERROR','CRITICAL')) AS errors,
            count(*) FILTER (WHERE timestamp>=:cutoff AND severity='CRITICAL') AS critical,
            max(ingested_at) FILTER (WHERE timestamp>=:cutoff AND severity IN ('ERROR','CRITICAL')) AS error_evidence,
            max(ingested_at) FILTER (WHERE timestamp>=:cutoff AND severity='CRITICAL') AS critical_evidence,
            count(*) FILTER (WHERE timestamp<:cutoff) AS previous,
            count(*) FILTER (WHERE timestamp<:cutoff AND severity IN ('ERROR','CRITICAL')) AS previous_errors
        FROM logs WHERE project_id=:project AND timestamp>=:baseline AND timestamp<:end
    """,
        **params,
    )
    candidates = []
    if min(counts["recent"], counts["previous"]) >= rules.minimum_samples:
        rate = counts["errors"] / counts["recent"]
        base = counts["previous_errors"] / counts["previous"]
        if rate >= max(base * rules.error_rate_ratio, rules.rate_floor):
            candidates.append(
                (
                    "error_rate",
                    "project",
                    "ERROR",
                    None,
                    counts["error_evidence"],
                    f"Error rate reached {rate:.1%} ({counts['errors']}/{counts['recent']}); historical rate was {base:.1%}.",
                )
            )
    if counts["critical"] >= rules.critical_count:
        candidates.append(
            (
                "critical",
                "project",
                "CRITICAL",
                None,
                counts["critical_evidence"],
                f"{counts['critical']} critical logs in {rules.window_minutes} minutes (threshold {rules.critical_count}).",
            )
        )
    service_counts = many(
        db,
        """
        SELECT service,count(*) FILTER (WHERE timestamp>=:cutoff) AS recent,
            max(ingested_at) FILTER (WHERE timestamp>=:cutoff) AS evidence,
            count(*) FILTER (WHERE timestamp<:cutoff) AS previous
        FROM logs WHERE project_id=:project AND timestamp>=:baseline AND timestamp<:end
            AND severity IN ('ERROR','CRITICAL') AND service IS NOT NULL
        GROUP BY service HAVING count(*) FILTER (WHERE timestamp>=:cutoff)>=:threshold
    """,
        **params,
        threshold=rules.service_count,
    )
    for row in service_counts:
        average = row["previous"] / rules.historical_windows
        if row["recent"] >= max(rules.service_count, average * rules.error_rate_ratio):
            candidates.append(
                (
                    "service",
                    row["service"],
                    "ERROR",
                    None,
                    row["evidence"],
                    f"{row['service']} produced {row['recent']} errors in {rules.window_minutes} minutes; historical average was {average:.1f} per window.",
                )
            )
    groups = many(
        db,
        """
        WITH recent AS (
            SELECT fingerprint, count(*) AS count, max(timestamp) AS last_seen, max(ingested_at) AS evidence,
                min(left(message,140)) AS message, bool_or(severity='CRITICAL') AS critical
            FROM logs WHERE project_id=:project AND fingerprint IS NOT NULL
                AND timestamp>=:cutoff AND timestamp<:end GROUP BY fingerprint
        )
        SELECT recent.*, NOT EXISTS (
            SELECT 1 FROM logs old WHERE old.project_id=:project
                AND old.fingerprint=recent.fingerprint AND old.timestamp<:cutoff
        ) AS is_new, resolved.resolved_at
        FROM recent LEFT JOIN LATERAL (
            SELECT max(i.resolved_at) AS resolved_at FROM incidents i
            WHERE i.project_id=:project AND i.fingerprint=recent.fingerprint AND i.status='Resolved'
        ) resolved ON true
        WHERE NOT EXISTS (
            SELECT 1 FROM incidents i WHERE i.project_id=:project
                AND i.fingerprint=recent.fingerprint AND i.status<>'Resolved'
        )
    """,
        **params,
    )
    for group in groups:
        severity = "CRITICAL" if group["critical"] else "ERROR"
        fingerprint = group["fingerprint"]
        if group["resolved_at"] and group["last_seen"] > group["resolved_at"]:
            candidates.append(
                (
                    "recurrence",
                    fingerprint,
                    severity,
                    fingerprint,
                    group["evidence"],
                    f"{group['message']} returned after resolution at {group['resolved_at'].isoformat()}.",
                )
            )
        elif group["is_new"] and not group["resolved_at"]:
            candidates.append(
                (
                    "new_group",
                    fingerprint,
                    severity,
                    fingerprint,
                    group["evidence"],
                    f"New error fingerprint with {group['count']} occurrences: {group['message']}",
                )
            )
    created = 0
    for rule, subject, severity, fingerprint, evidence, explanation in candidates:
        inserted = one(
            db,
            """
            INSERT INTO alerts(project_id,rule,subject,explanation,created_at,evidence_at)
            SELECT :project,:rule,:subject,:reason,:now,:evidence
            WHERE NOT EXISTS (
                SELECT 1 FROM alerts WHERE project_id=:project AND rule=:rule AND subject=:subject
                    AND (created_at>=:cooldown OR evidence_at>=:evidence)
            ) RETURNING id
        """,
            project=project["id"],
            rule=rule,
            subject=subject,
            reason=explanation,
            now=now,
            evidence=evidence,
            cooldown=now - timedelta(minutes=rules.cooldown_minutes),
        )
        if not inserted:
            continue
        created += 1
        if rules.auto_incidents:
            active = one(
                db,
                """
                SELECT i.id FROM alerts a JOIN incidents i ON i.id=a.incident_id
                WHERE a.project_id=:project AND a.rule=:rule AND a.subject=:subject
                    AND i.status<>'Resolved' LIMIT 1
            """,
                project=project["id"],
                rule=rule,
                subject=subject,
            )
            if active:
                execute(
                    db,
                    "UPDATE alerts SET incident_id=:incident WHERE id=:alert",
                    incident=active["id"],
                    alert=inserted["id"],
                )
                continue
            title = {
                "error_rate": "Elevated error rate",
                "critical": "Repeated critical logs",
                "service": f"Elevated errors in {subject}",
                "new_group": "New error group",
                "recurrence": "Resolved error recurred",
            }[rule]
            row = create_incident(
                db,
                project["id"],
                title=title[:160],
                description=explanation,
                severity=severity,
                fingerprint=fingerprint,
                actor="LogLens worker",
            )
            execute(
                db,
                "UPDATE alerts SET incident_id=:incident WHERE id=:alert",
                incident=row["id"],
                alert=inserted["id"],
            )
            constraint = {
                "critical": "severity='CRITICAL'",
                "service": "service=:subject AND severity IN ('ERROR','CRITICAL')",
                "new_group": "fingerprint=:subject",
                "recurrence": "fingerprint=:subject",
                "error_rate": "severity IN ('ERROR','CRITICAL')",
            }[rule]
            execute(
                db,
                f"""
                INSERT INTO incident_logs(project_id,incident_id,log_id)
                SELECT project_id,:incident,id FROM logs WHERE project_id=:project
                    AND timestamp>=:cutoff AND timestamp<:end AND {constraint}
                ORDER BY timestamp DESC,id DESC LIMIT 20 FOR KEY SHARE
            """,
                **params,
                incident=row["id"],
                subject=subject,
            )
    return created


def process_project(project_id, now):
    with Session(engine) as db, db.begin():
        project = one(
            db,
            """
            SELECT id,retention_days,rules FROM projects WHERE id=:id FOR NO KEY UPDATE SKIP LOCKED
            """,
            id=project_id,
        )
        if not project:
            return
        deleted = 0
        if retention := project["retention_days"]:
            deleted = execute(
                db,
                """
                DELETE FROM logs WHERE id IN (
                    SELECT id FROM logs WHERE project_id=:project AND timestamp<:cutoff
                    ORDER BY timestamp,id LIMIT 10000
                )
                """,
                project=project_id,
                cutoff=now - timedelta(days=retention),
            ).rowcount
        alerts = evaluate(db, project, now)
    if alerts or deleted:
        logger.info(
            '{"event":"project_evaluated","project":"%s","alerts":%d,"expired_logs":%d}',
            project_id,
            alerts,
            deleted,
        )


def run_once():
    now = datetime.now(UTC)
    with Session(engine) as db, db.begin():
        projects = execute(db, "SELECT id FROM projects ORDER BY id").scalars().all()
        execute(db, "DELETE FROM sessions WHERE expires_at<=now()")
    failed = 0
    for project_id in projects:
        try:
            process_project(project_id, now)
        except Exception as exc:
            failed += 1
            logger.error(
                '{"event":"project_failed","project":"%s","class":"%s"}',
                project_id,
                type(exc).__name__,
            )
    if failed:
        raise RuntimeError(f"{failed} project evaluations failed")


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    interval = max(5, int(os.environ.get("WORKER_INTERVAL", "60")))
    while True:
        try:
            run_once()
            if health_file := os.environ.get("WORKER_HEALTH_FILE"):
                Path(health_file).touch()
        except Exception as exc:
            logger.error('{"event":"worker_failed","class":"%s"}', type(exc).__name__)
        time.sleep(interval)


if __name__ == "__main__":
    main()
