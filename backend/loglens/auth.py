import hashlib
import hmac
import os
import secrets
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .db import session
from .repository import execute, one

DB = Annotated[Session, Depends(session)]
COOKIE = "loglens_session"
CSRF = "loglens_csrf"
MAX_AGE = 7 * 86400
SECURE = os.environ.get("SECURE_COOKIES", "false").lower() == "true"
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(24))


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=1, max_length=256)


class Registration(Credentials):
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=12, max_length=256)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(token):
    return hmac.new(token.encode(), b"loglens/csrf/v1", "sha256").hexdigest()


def issue(db, request, response, account_id):
    previous = request.cookies.get(COOKIE)
    if previous:
        execute(db, "DELETE FROM sessions WHERE digest=:digest", digest=digest(previous))
    token = secrets.token_urlsafe(32)
    execute(
        db,
        """
        INSERT INTO sessions(digest,account_id,expires_at)
        VALUES (:digest,:account, now() + :seconds * interval '1 second')
    """,
        digest=digest(token),
        account=account_id,
        seconds=MAX_AGE,
    )
    db.commit()
    options = dict(max_age=MAX_AGE, secure=SECURE, samesite="lax", path="/")
    response.set_cookie(COOKIE, token, httponly=True, **options)
    response.set_cookie(CSRF, csrf_token(token), **options)


def verify(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False


def current(request: Request, db: DB):
    token = request.cookies.get(COOKIE, "")
    account = one(
        db,
        """
        SELECT a.id, a.email, a.name FROM sessions s JOIN accounts a ON a.id=s.account_id
        WHERE s.digest=:digest AND s.expires_at>now()
    """,
        digest=digest(token),
    )
    if account is None:
        raise HTTPException(401, "Sign in to continue")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        supplied = request.headers.get("x-csrf-token", "")
        if not supplied.isascii() or not hmac.compare_digest(csrf_token(token), supplied):
            raise HTTPException(403, "Invalid CSRF token")
    return account


Account = Annotated[dict, Depends(current)]
