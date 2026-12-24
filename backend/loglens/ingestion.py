import os
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, Header, HTTPException, UploadFile
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import MetaData, Table, Column, Text, DateTime, Uuid
from sqlalchemy.dialects.postgresql import JSONB
import json

from .auth import DB, digest
from .normalize import normalize
from .parsers import records
from .projects import Project
from .repository import execute, one

router = APIRouter()
MAX_UPLOAD = int(os.environ.get("MAX_UPLOAD_BYTES", 10 * 1024 * 1024))
MAX_BATCH = int(os.environ.get("MAX_BATCH", 1000))
RATE_LIMIT = int(os.environ.get("INGEST_PER_MINUTE", 120))
logs = Table(
    "logs",
    MetaData(),
    Column("project_id", Uuid),
    Column("timestamp", DateTime(timezone=True)),
    *(
        Column(key, Text)
        for key in (
            "severity",
            "message",
            "service",
            "environment",
            "exception_type",
            "stack_trace",
            "request_id",
            "original",
            "fingerprint",
            "dedupe",
        )
    ),
    *(Column(key, JSONB) for key in ("metadata", "inferred")),
)


def ingest(db, project_id, entries, *, redact=True):
    summary = {"accepted": 0, "duplicates": 0, "rejected": 0, "errors": []}
    now = datetime.now(UTC)
    pending = []

    def flush():
        if not pending:
            return
        stmt = (
            insert(logs)
            .values(pending)
            .on_conflict_do_nothing(index_elements=["project_id", "dedupe"])
            .returning(logs.c.project_id)
        )
        count = len(db.execute(stmt).all())
        summary["accepted"] += count
        summary["duplicates"] += len(pending) - count
        pending.clear()

    for index, entry, error in entries:
        try:
            if error:
                raise ValueError(error)
            row = normalize(entry, now=now, redact=redact)
            for key in ("metadata", "inferred"):
                row[key] = json.loads(row[key])
            pending.append({"project_id": project_id, **row})
            if len(pending) == 500:
                flush()
        except (ValueError, OverflowError, OSError, RecursionError) as exc:
            summary["rejected"] += 1
            if len(summary["errors"]) < 25:
                reason = (
                    str(exc) if type(exc) is ValueError else "Invalid timestamp or record structure"
                )
                summary["errors"].append({"record": index, "reason": error or reason})
    flush()
    return summary


@router.post("/projects/{project_id}/upload")
def upload(file: UploadFile, project: Project, db: DB):
    if file.size is None or file.size > MAX_UPLOAD:
        raise HTTPException(413, f"File exceeds {MAX_UPLOAD} bytes")
    try:
        summary = ingest(
            db, project["id"], records(file.file, file.filename), redact=project["redact"]
        )
    except ValueError as exc:
        raise HTTPException(
            422, "File could not be parsed. Check its format, headers and UTF-8 encoding."
        ) from exc
    db.commit()
    return summary


@router.post("/ingest/{project_id}")
def receive(
    project_id: UUID,
    db: DB,
    payload: Annotated[Any, Body()],
    authorization: Annotated[str, Header()] = "",
):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 128:
        raise HTTPException(401, "Provide a project ingestion key as a Bearer token")
    state = one(
        db,
        """
        SELECT k.id,p.redact FROM ingestion_keys k JOIN projects p ON p.id=k.project_id
        WHERE k.digest=:digest AND k.project_id=:project
        FOR UPDATE OF k
    """,
        digest=digest(token),
        project=project_id,
    )
    if state is None:
        raise HTTPException(401, "Invalid project ingestion key")
    rate = execute(
        db,
        """
        UPDATE ingestion_keys SET minute=date_trunc('minute',now()),
          requests=CASE WHEN minute=date_trunc('minute',now()) THEN requests+1 ELSE 1 END
        WHERE id=:id AND (minute IS DISTINCT FROM date_trunc('minute',now()) OR requests<:limit)
    """,
        id=state["id"],
        limit=RATE_LIMIT,
    )
    if rate.rowcount == 0:
        raise HTTPException(429, "Ingestion rate limit reached", headers={"Retry-After": "60"})
    db.commit()
    batch = payload if isinstance(payload, list) else [payload]
    if not 1 <= len(batch) <= MAX_BATCH:
        raise HTTPException(422, f"Send between 1 and {MAX_BATCH} records")
    summary = ingest(
        db, project_id, ((i, row, None) for i, row in enumerate(batch, 1)), redact=state["redact"]
    )
    db.commit()
    return summary
