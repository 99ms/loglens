import csv
import io
import json
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime, BaseModel, Field

from .auth import DB
from .db import engine
from .projects import Project
from .repository import execute, many, one

router = APIRouter(prefix="/projects/{project_id}")
Level = Literal["TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "UNKNOWN"]
LOG_FIELDS = """
    id, timestamp, ingested_at, severity, message, service, environment, exception_type,
    stack_trace, request_id, metadata, original, inferred, fingerprint
"""
LIST_FIELDS = "id,timestamp,severity,left(message,600) AS message,service,environment,exception_type,fingerprint"


class Filters(BaseModel):
    q: str = Field("", max_length=300)
    severity: Level | Literal["errors"] | None = None
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    service: str | None = Field(None, max_length=256)
    environment: str | None = Field(None, max_length=256)
    exception_type: str | None = Field(None, max_length=256)
    fingerprint: str | None = Field(None, pattern=r"^[a-f0-9]{64}$")
    sort: Literal["newest", "oldest"] = "newest"


def criteria(project, filters):
    params = {"project": project["id"]}
    clauses = ["project_id=:project"]
    if filters.start and filters.end and filters.start >= filters.end:
        raise HTTPException(422, "Start time must precede end time")
    for field in ("severity", "service", "environment", "exception_type", "fingerprint"):
        value = getattr(filters, field)
        if field == "severity" and value == "errors":
            clauses.append("severity IN ('ERROR','CRITICAL')")
        elif value:
            clauses.append(f"{field}=:{field}")
            params[field] = value
    for key, operator in (("start", ">="), ("end", "<")):
        if value := getattr(filters, key):
            clauses.append(f"timestamp{operator}:{key}")
            params[key] = value
    if filters.q.strip():
        clauses.append("search @@ websearch_to_tsquery('simple', :q)")
        params["q"] = filters.q.strip()
    direction = "ASC" if filters.sort == "oldest" else "DESC"
    return " AND ".join(clauses), params, f"timestamp {direction}, id {direction}"


LogFilters = Annotated[Filters, Query()]


class PageFilters(Filters):
    page: int = Field(1, ge=1, le=10000)
    limit: int = Field(25, ge=1, le=100)


class DeleteFilters(Filters):
    confirm: str = ""


def log_by_id(db, project, log_id):
    entry = one(
        db,
        f"SELECT {LOG_FIELDS} FROM logs WHERE project_id=:project AND id=:id",
        project=project["id"],
        id=log_id,
    )
    if entry is None:
        raise HTTPException(404, "Log not found")
    return entry


@router.get("/logs")
def list_logs(
    project: Project,
    db: DB,
    filters: Annotated[PageFilters, Query()],
):
    page, limit = filters.page, filters.limit
    where, params, order = criteria(project, filters)
    rows = many(
        db,
        f"""
        SELECT {LIST_FIELDS} FROM logs WHERE {where} ORDER BY {order} LIMIT :limit OFFSET :offset
    """,
        **params,
        limit=limit + 1,
        offset=(page - 1) * limit,
    )
    return {"items": rows[:limit], "has_next": len(rows) > limit, "page": page}


@router.get("/log-options")
def options(project: Project, db: DB):
    return {
        key: [
            item[key]
            for item in many(
                db,
                f"""
            SELECT DISTINCT {key} FROM logs WHERE project_id=:project AND {key} IS NOT NULL
            ORDER BY {key} LIMIT 200
        """,
                project=project["id"],
            )
        ]
        for key in ("service", "environment", "exception_type")
    }


def csv_value(value):
    if isinstance(value, (list, dict)):
        value = json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\r", "\n", "\t"))
    ):
        return "'" + value
    return value


@router.get("/export/{format}")
def export(format: Literal["json", "csv"], project: Project, filters: LogFilters):
    where, params, order = criteria(project, filters)

    def stream():
        with engine.connect().execution_options(yield_per=500) as connection:
            result = execute(
                connection,
                f"SELECT {LOG_FIELDS} FROM logs WHERE {where} ORDER BY {order}",
                **params,
            )
            if format == "json":
                yield "["
                separator = ""
                for row in result.mappings():
                    yield separator + json.dumps(jsonable_encoder(dict(row)), ensure_ascii=False)
                    separator = ",\n"
                yield "]"
            else:
                buffer = io.StringIO()
                writer = csv.writer(buffer)
                writer.writerow(result.keys())
                yield buffer.getvalue()
                for batch in result.partitions(500):
                    buffer.seek(0)
                    buffer.truncate()
                    writer.writerows([csv_value(value) for value in row] for row in batch)
                    yield buffer.getvalue()

    return StreamingResponse(
        stream(),
        media_type={"json": "application/json", "csv": "text/csv"}[format],
        headers={"Content-Disposition": f'attachment; filename="loglens.{format}"'},
    )


@router.delete("/logs")
def delete_logs(project: Project, db: DB, filters: Annotated[DeleteFilters, Query()]):
    if filters.confirm != "DELETE":
        raise HTTPException(422, "Type DELETE to confirm permanent log deletion")
    where, params, _ = criteria(project, filters)
    result = execute(db, f"DELETE FROM logs WHERE {where}", **params)
    db.commit()
    return {"deleted": result.rowcount}


@router.get("/logs/{log_id}")
def log_detail(log_id: UUID, project: Project, db: DB):
    return log_by_id(db, project, log_id)


def date_range(start: datetime, end: datetime):
    duration = end - start
    if not 0 < duration.total_seconds() <= 366 * 86400:
        raise HTTPException(422, "Choose a positive range of up to 366 days")
    return duration


@router.get("/analytics")
def analytics(start: AwareDatetime, end: AwareDatetime, project: Project, db: DB):
    duration = date_range(start, end)
    params = {"project": project["id"], "start": start, "end": end}
    condition = "project_id=:project AND timestamp>=:start AND timestamp<:end"
    errors = "severity IN ('ERROR','CRITICAL')"

    def totals(start_at, end_at):
        row = one(
            db,
            f"""
            SELECT count(*) AS total, count(*) FILTER (WHERE {errors}) AS errors,
                count(*) FILTER (WHERE severity='CRITICAL') AS critical
            FROM logs WHERE {condition}
        """,
            **{**params, "start": start_at, "end": end_at},
        )
        row["rate"] = row["errors"] / row["total"] if row["total"] else 0
        return row

    step = max(60, int(duration.total_seconds() / 36))
    series = many(
        db,
        f"""
        WITH counts AS (
            SELECT date_bin(:step * interval '1 second',timestamp,:start) AS time,
                count(*) AS total, count(*) FILTER (WHERE {errors}) AS errors
            FROM logs WHERE {condition} GROUP BY 1
        )
        SELECT time,coalesce(total,0) AS total,coalesce(errors,0) AS errors
        FROM generate_series(CAST(:start AS timestamptz), CAST(:end AS timestamptz),
                             :step * interval '1 second') AS bins(time)
        LEFT JOIN counts USING (time) WHERE time<:end ORDER BY time
    """,
        **params,
        step=step,
    )
    return {
        "current": totals(start, end),
        "previous": totals(start - duration, start),
        "series": series,
        "severity": many(
            db,
            f"SELECT severity,count(*) AS count FROM logs WHERE {condition} GROUP BY severity ORDER BY count DESC",
            **params,
        ),
        "services": many(
            db,
            f"""
            SELECT service,count(*) AS count FROM logs WHERE {condition} AND {errors} AND service IS NOT NULL
            GROUP BY service ORDER BY count DESC,service LIMIT 6
        """,
            **params,
        ),
        "groups": many(
            db,
            f"""
            SELECT fingerprint,min(left(message,180)) AS message,count(*) AS count
            FROM logs WHERE {condition} AND fingerprint IS NOT NULL
            GROUP BY fingerprint ORDER BY count DESC,fingerprint LIMIT 6
        """,
            **params,
        ),
        "critical": many(
            db,
            f"""
            SELECT {LIST_FIELDS} FROM logs WHERE {condition} AND severity='CRITICAL'
            ORDER BY timestamp DESC,id DESC LIMIT 5
        """,
            **params,
        ),
        "incidents": many(
            db,
            """
            SELECT id,title,severity,status,updated_at FROM incidents WHERE project_id=:project
            ORDER BY updated_at DESC LIMIT 5
        """,
            **params,
        ),
        "open_incidents": one(
            db,
            """
            SELECT count(*) AS count FROM incidents WHERE project_id=:project AND status<>'Resolved'
        """,
            **params,
        )["count"],
    }


GROUP = """
    fingerprint, count(*) AS count, min(timestamp) AS first_seen,max(timestamp) AS last_seen,
    CASE WHEN bool_or(severity='CRITICAL') THEN 'CRITICAL' ELSE 'ERROR' END AS severity,
    array_remove(array_agg(DISTINCT service),NULL) AS services,
    array_remove(array_agg(DISTINCT environment),NULL) AS environments,
    min(exception_type) AS exception_type, min(left(message,200)) AS message
"""


@router.get("/groups")
def groups(project: Project, db: DB, page: Annotated[int, Query(ge=1, le=10000)] = 1):
    items = many(
        db,
        f"""
        SELECT {GROUP} FROM logs WHERE project_id=:project AND fingerprint IS NOT NULL
        GROUP BY fingerprint ORDER BY last_seen DESC,fingerprint LIMIT 26 OFFSET :offset
    """,
        project=project["id"],
        offset=(page - 1) * 25,
    )
    return {"items": items[:25], "has_next": len(items) > 25, "page": page}


@router.get("/groups/{fingerprint}")
def group(fingerprint: str, project: Project, db: DB):
    params = {"project": project["id"], "fingerprint": fingerprint}
    where = "project_id=:project AND fingerprint=:fingerprint"
    item = one(db, f"SELECT {GROUP} FROM logs WHERE {where} GROUP BY fingerprint", **params)
    if not item:
        raise HTTPException(404, "Error group not found")
    return {
        **item,
        "logs": many(
            db,
            f"""
        SELECT {LIST_FIELDS} FROM logs WHERE {where} ORDER BY timestamp DESC,id DESC LIMIT 20
    """,
            **params,
        ),
    }
