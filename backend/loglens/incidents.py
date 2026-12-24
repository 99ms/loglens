from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints

from .auth import DB, Account
from .projects import Project
from .repository import execute, many, one

router = APIRouter(prefix="/projects/{project_id}")
Status = Literal["Open", "Investigating", "Resolved"]
IncidentSeverity = Literal["WARNING", "ERROR", "CRITICAL"]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]


class IncidentInput(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    description: str = Field("", max_length=10000)
    severity: IncidentSeverity = "ERROR"
    fingerprint: str | None = Field(None, pattern=r"^[a-f0-9]{64}$")
    log_ids: list[UUID] = Field(default_factory=list, max_length=50)


class Transition(BaseModel):
    status: Status
    resolution: Note | None = None


class NoteInput(BaseModel):
    body: Note


class LinkInput(BaseModel):
    log_id: UUID


def activity(db, incident, actor, kind, body):
    execute(
        db,
        "INSERT INTO activity(incident_id,actor,kind,body) VALUES (:id,:actor,:kind,:body)",
        id=incident,
        actor=actor,
        kind=kind,
        body=body,
    )


def create_incident(db, project_id, *, title, description, severity, fingerprint, actor):
    row = one(
        db,
        """
        INSERT INTO incidents(project_id,title,description,severity,fingerprint)
        VALUES (:project,:title,:description,:severity,:fingerprint) RETURNING *
    """,
        project=project_id,
        title=title,
        description=description,
        severity=severity,
        fingerprint=fingerprint,
    )
    activity(db, row["id"], actor, "created", "Opened incident")
    return row


def find(db, project, incident_id, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    incident = one(
        db,
        f"SELECT * FROM incidents WHERE id=:id AND project_id=:project{suffix}",
        id=incident_id,
        project=project["id"],
    )
    if incident is None:
        raise HTTPException(404, "Incident not found")
    return incident


def link_logs(db, project_id, incident_id, log_ids):
    ids = list(set(log_ids))
    if not ids:
        return False
    existing = (
        execute(
            db,
            """
        SELECT id FROM logs WHERE project_id=:project AND id=ANY(CAST(:ids AS uuid[])) FOR KEY SHARE
    """,
            project=project_id,
            ids=ids,
        )
        .scalars()
        .all()
    )
    if len(existing) != len(ids):
        raise HTTPException(422, "At least one log was not found in the project")
    return (
        one(
            db,
            """
        INSERT INTO incident_logs(project_id,incident_id,log_id)
        SELECT :project,:incident,id FROM unnest(CAST(:ids AS uuid[])) AS links(id)
        ON CONFLICT DO NOTHING
        RETURNING log_id
    """,
            project=project_id,
            incident=incident_id,
            ids=ids,
        )
        is not None
    )


@router.get("/incidents")
def incidents(
    project: Project,
    db: DB,
    status: Status | None = None,
    active: bool = False,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
):
    where = "AND status=:status" if status else "AND status<>'Resolved'" if active else ""
    rows = many(
        db,
        f"""
        SELECT * FROM incidents WHERE project_id=:project {where}
        ORDER BY updated_at DESC,id DESC LIMIT 26 OFFSET :offset
    """,
        project=project["id"],
        status=status,
        offset=(page - 1) * 25,
    )
    return {"items": rows[:25], "has_next": len(rows) > 25, "page": page}


@router.get("/alerts")
def alerts(project: Project, db: DB):
    return many(
        db,
        """
        SELECT * FROM alerts WHERE project_id=:project ORDER BY created_at DESC LIMIT 30
    """,
        project=project["id"],
    )


@router.post("/incidents", status_code=201)
def create(data: IncidentInput, project: Project, account: Account, db: DB):
    if data.fingerprint and not one(
        db,
        """
        SELECT id FROM logs WHERE project_id=:project AND fingerprint=:fingerprint LIMIT 1
    """,
        project=project["id"],
        fingerprint=data.fingerprint,
    ):
        raise HTTPException(422, "Error group was not found in the project")
    row = create_incident(
        db, project["id"], actor=account["name"], **data.model_dump(exclude={"log_ids"})
    )
    link_logs(db, project["id"], row["id"], data.log_ids)
    db.commit()
    return row


@router.get("/incidents/{incident_id}")
def detail(incident_id: UUID, project: Project, db: DB):
    return {
        **find(db, project, incident_id),
        "activity": many(
            db, "SELECT * FROM activity WHERE incident_id=:id ORDER BY id", id=incident_id
        ),
        "logs": many(
            db,
            """
            SELECT l.id,l.timestamp,l.severity,left(l.message,600) AS message,l.service,l.environment
            FROM incident_logs il JOIN logs l ON l.id=il.log_id
            WHERE incident_id=:id ORDER BY l.timestamp DESC,l.id
        """,
            id=incident_id,
        ),
    }


@router.patch("/incidents/{incident_id}")
def transition(data: Transition, incident_id: UUID, project: Project, account: Account, db: DB):
    incident = find(db, project, incident_id, lock=True)
    if incident["status"] == data.status:
        return incident
    if incident["status"] == "Resolved" and data.status != "Open":
        raise HTTPException(409, "Reopen the incident before investigating")
    if data.status == "Resolved" and not data.resolution:
        raise HTTPException(422, "Resolution notes are required")
    row = one(
        db,
        """
        UPDATE incidents SET status=:status, updated_at=now(),
            resolved_at=CASE WHEN :status='Resolved' THEN now() ELSE NULL END,
            resolution_notes=:resolution WHERE id=:id RETURNING *
    """,
        status=data.status,
        resolution=data.resolution if data.status == "Resolved" else None,
        id=incident_id,
    )
    activity(db, incident_id, account["name"], "status", f"{incident['status']} → {data.status}")
    if data.status == "Resolved":
        activity(db, incident_id, account["name"], "resolution", data.resolution)
    db.commit()
    return row


@router.post("/incidents/{incident_id}/notes", status_code=201)
def note(data: NoteInput, incident_id: UUID, project: Project, account: Account, db: DB):
    find(db, project, incident_id, lock=True)
    activity(db, incident_id, account["name"], "note", data.body)
    execute(db, "UPDATE incidents SET updated_at=now() WHERE id=:id", id=incident_id)
    db.commit()
    return {"saved": True}


@router.post("/incidents/{incident_id}/logs", status_code=201)
def attach(data: LinkInput, incident_id: UUID, project: Project, account: Account, db: DB):
    find(db, project, incident_id, lock=True)
    inserted = link_logs(db, project["id"], incident_id, [data.log_id])
    if inserted:
        activity(db, incident_id, account["name"], "log", f"Linked log {data.log_id}")
        execute(db, "UPDATE incidents SET updated_at=now() WHERE id=:id", id=incident_id)
    db.commit()
    return {"saved": True}
