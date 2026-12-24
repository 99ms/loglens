import logging
import time

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from . import explore, incidents, ingestion, projects
from .auth import (
    COOKIE,
    CSRF,
    SECURE,
    DB,
    Account,
    Credentials,
    Registration,
    digest,
    dummy_hash,
    hasher,
    issue,
    verify,
)
from .repository import execute, one
from pydantic import BaseModel, Field

app = FastAPI(
    title="LogLens",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
logger = logging.getLogger("uvicorn.error")


class RequestLimit:
    def __init__(self, app, limit):
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        upload = scope["path"].endswith("/upload")
        limit = self.limit + 65536 if upload else self.limit
        count = 0
        size = dict(scope["headers"]).get(b"content-length")
        if size is not None and (not size.isdigit() or int(size) > limit):
            await JSONResponse({"detail": "Request body exceeds the allowed size"}, 413)(
                scope, receive, send
            )
            return

        async def limited_receive():
            nonlocal count
            message = await receive()
            count += len(message.get("body", b""))
            if count > limit:
                raise HTTPException(413, "Request body exceeds the allowed size")
            return message

        await self.app(scope, limited_receive, send)


app.add_middleware(RequestLimit, limit=ingestion.MAX_UPLOAD)


@app.middleware("http")
async def request_metadata(request, call_next):
    started = time.monotonic()
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    route = request.scope.get("route")
    logger.info(
        '{"method":"%s","route":"%s","status":%d,"duration_ms":%.1f}',
        request.method,
        getattr(route, "path", "unmatched"),
        response.status_code,
        (time.monotonic() - started) * 1000,
    )
    return response


@app.exception_handler(RequestValidationError)
def invalid_request(request, exc):
    errors = [
        {"field": ".".join(map(str, item["loc"])), "message": item["msg"]} for item in exc.errors()
    ]
    return JSONResponse({"detail": errors}, status_code=422)


@app.exception_handler(SQLAlchemyError)
def database_error(request, exc):
    logger.error('{"event":"database_error","class":"%s"}', type(exc).__name__)
    return JSONResponse({"detail": "Database operation failed. Try again."}, status_code=503)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/ready")
def ready(db: DB):
    execute(db, "SELECT 1 FROM projects LIMIT 1")
    return {"status": "ready"}


def require_json(request):
    if request.headers.get("content-type", "").partition(";")[0].lower() != "application/json":
        raise HTTPException(415, "Use application/json")
    if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
        raise HTTPException(403, "Sign in from the LogLens site")


@app.post("/api/auth/register", status_code=201)
def register(data: Registration, request: Request, response: Response, db: DB):
    require_json(request)
    if not data.name.strip():
        raise HTTPException(422, "Name is required")
    account = one(
        db,
        """
        INSERT INTO accounts(email,name,password_hash) VALUES (:email,:name,:password)
        ON CONFLICT (email) DO NOTHING RETURNING id,email,name
    """,
        email=data.email.lower(),
        name=data.name.strip(),
        password=hasher.hash(data.password),
    )
    if not account:
        raise HTTPException(409, "An account already exists for this email")
    issue(db, request, response, account["id"])
    return account


@app.post("/api/auth/login")
def login(data: Credentials, request: Request, response: Response, db: DB):
    require_json(request)
    account = one(
        db,
        "SELECT id,email,name,password_hash FROM accounts WHERE email=:email FOR SHARE",
        email=data.email.lower(),
    )
    if (
        not verify(account["password_hash"] if account else dummy_hash, data.password)
        or not account
    ):
        raise HTTPException(401, "Email or password is incorrect")
    issue(db, request, response, account["id"])
    account.pop("password_hash")
    return account


@app.get("/api/auth/me")
def me(account: Account):
    return account


@app.put("/api/auth/me")
def update_account(data: projects.Named, account: Account, db: DB):
    row = one(
        db,
        "UPDATE accounts SET name=:name WHERE id=:id RETURNING id,email,name",
        name=data.name,
        id=account["id"],
    )
    db.commit()
    return row


class PasswordChange(BaseModel):
    current: str = Field(min_length=1, max_length=256)
    replacement: str = Field(min_length=12, max_length=256)


@app.put("/api/auth/password")
def update_password(
    data: PasswordChange, request: Request, response: Response, account: Account, db: DB
):
    row = one(db, "SELECT password_hash FROM accounts WHERE id=:id FOR UPDATE", id=account["id"])
    if not row or not verify(row["password_hash"], data.current):
        raise HTTPException(403, "Current password is incorrect")
    execute(
        db,
        "UPDATE accounts SET password_hash=:password WHERE id=:id",
        password=hasher.hash(data.replacement),
        id=account["id"],
    )
    execute(db, "DELETE FROM sessions WHERE account_id=:id", id=account["id"])
    issue(db, request, response, account["id"])
    return {"updated": True}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, account: Account, db: DB):
    execute(db, "DELETE FROM sessions WHERE digest=:digest", digest=digest(request.cookies[COOKIE]))
    db.commit()
    response.delete_cookie(COOKIE, secure=SECURE, httponly=True)
    response.delete_cookie(CSRF, secure=SECURE)
    return {"signed_out": True}


for router in (projects.router, ingestion.router, explore.router, incidents.router):
    app.include_router(router, prefix="/api")
