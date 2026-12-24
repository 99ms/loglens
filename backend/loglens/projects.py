import json
import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from .auth import DB, Account, digest
from .repository import execute, many, one

router = APIRouter(prefix="/projects")
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PUBLIC = "id, name, retention_days, rules, redact, demo, created_at"


class Named(BaseModel):
    name: Name


class Rules(BaseModel):
    enabled: bool = True
    auto_incidents: bool = False
    window_minutes: int = Field(15, ge=5, le=120)
    historical_windows: int = Field(8, ge=2, le=48)
    minimum_samples: int = Field(30, ge=5, le=100000)
    error_rate_ratio: float = Field(2, ge=1.1, le=100)
    rate_floor: float = Field(0.05, ge=0.001, le=1)
    critical_count: int = Field(3, ge=2, le=10000)
    service_count: int = Field(10, ge=2, le=100000)
    cooldown_minutes: int = Field(60, ge=5, le=1440)


class Settings(Named):
    retention_days: Literal[7, 30, 90] | None = None
    confirm_retention: bool = False
    redact: bool = True
    rules: Rules = Field(default_factory=Rules)


def owned(project_id: UUID, db: DB, account: Account):
    project = one(
        db,
        f"SELECT {PUBLIC} FROM projects WHERE id=:id AND owner_id=:owner",
        id=project_id,
        owner=account["id"],
    )
    if project is None:
        raise HTTPException(404, "Project not found")
    project["rules"] = Rules(**project["rules"]).model_dump()
    return project


Project = Annotated[dict, Depends(owned)]


@router.get("")
def list_projects(db: DB, account: Account):
    return many(
        db,
        f"SELECT {PUBLIC} FROM projects WHERE owner_id=:owner ORDER BY created_at",
        owner=account["id"],
    )


@router.post("", status_code=201)
def create(data: Named, db: DB, account: Account):
    project = one(
        db,
        f"INSERT INTO projects(owner_id,name) VALUES (:owner,:name) RETURNING {PUBLIC}",
        owner=account["id"],
        name=data.name,
    )
    db.commit()
    return project


@router.get("/{project_id}")
def get(project: Project):
    return project


@router.put("/{project_id}")
def update(data: Settings, project: Project, db: DB):
    current = one(
        db,
        "SELECT retention_days FROM projects WHERE id=:id FOR NO KEY UPDATE",
        id=project["id"],
    )
    if current is None:
        raise HTTPException(404, "Project not found")
    if (
        data.retention_days is not None
        and data.retention_days != current["retention_days"]
        and not data.confirm_retention
    ):
        raise HTTPException(422, "Confirm that expired logs will be deleted")
    result = one(
        db,
        f"""
        UPDATE projects SET name=:name,retention_days=:retention,redact=:redact,
            rules=CAST(:rules AS jsonb) WHERE id=:id RETURNING {PUBLIC}
    """,
        name=data.name,
        retention=data.retention_days,
        redact=data.redact,
        rules=json.dumps(data.rules.model_dump()),
        id=project["id"],
    )
    db.commit()
    return result


@router.delete("/{project_id}")
def delete(project: Project, db: DB, confirm: str = ""):
    if confirm != project["name"]:
        raise HTTPException(422, "Enter the project name to confirm deletion")
    execute(db, "DELETE FROM projects WHERE id=:id", id=project["id"])
    db.commit()
    return {"deleted": True}


@router.get("/{project_id}/keys")
def keys(project: Project, db: DB):
    return many(
        db,
        """
        SELECT id,name,prefix,created_at FROM ingestion_keys
        WHERE project_id=:id ORDER BY created_at DESC
    """,
        id=project["id"],
    )


@router.post("/{project_id}/keys", status_code=201)
def create_key(data: Named, project: Project, db: DB):
    key = "ll_" + secrets.token_urlsafe(32)
    result = one(
        db,
        """
        INSERT INTO ingestion_keys(project_id,digest,name,prefix) VALUES (:id,:digest,:name,:prefix)
        RETURNING id,name,prefix,created_at
    """,
        id=project["id"],
        digest=digest(key),
        name=data.name,
        prefix=key[:11],
    )
    db.commit()
    return {**result, "key": key}


@router.delete("/{project_id}/keys/{key_id}")
def revoke(key_id: UUID, project: Project, db: DB):
    execute(
        db,
        "DELETE FROM ingestion_keys WHERE project_id=:id AND id=:key",
        id=project["id"],
        key=key_id,
    )
    db.commit()
    return {"revoked": True}
