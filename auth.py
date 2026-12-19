"""Email/password authentication for the same-origin web application."""

import hashlib
import secrets
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from threading import Lock
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator, model_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from domain.nutrition import bmr, targets
from models import LoginSession, Profile, User

router = APIRouter(prefix="/api/auth", tags=["Account"])
COOKIE = "fyp_session"
SESSION_SECONDS = 12 * 60 * 60
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
# Keep the password verification work comparable for unknown accounts.
_DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalise_email(cls, value):
        return value.casefold()


class Registration(Credentials):
    password: SecretStr = Field(min_length=15, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password(cls, value):
        if not value.get_secret_value().strip():
            raise ValueError("Choose a passphrase containing more than spaces.")
        return value


class InitialProfile(BaseModel):
    """Minimum inputs needed by the existing target calculator."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    weight_kg: float = Field(gt=0, le=700)
    height_cm: float = Field(gt=0, le=300)
    age: int = Field(ge=1, le=120)
    sex: Literal["male", "female"]
    activity_factor: float = Field(ge=1, le=3)

    @model_validator(mode="after")
    def check_targets(self):
        # Even the lowest band must produce positive denominators for deviation().
        resting = bmr(self.weight_kg, self.height_cm, self.age, self.sex)
        lowest = targets(self.weight_kg, resting, self.activity_factor, 0)
        if min(lowest.values()) <= 0:
            raise ValueError("These inputs cannot produce positive nutrition targets.")
        return self


@dataclass(frozen=True)
class Account:
    id: int
    email: str
    profile_ready: bool


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _cookie_hash(request):
    return _digest(request.cookies.get(COOKIE, ""))


def lookup_account(request: Request) -> Account | None:
    if not request.cookies.get(COOKIE):
        return None
    with SessionLocal() as db:
        row = db.execute(
            select(User.id, User.email, Profile.user_id)
            .join(LoginSession, LoginSession.user_id == User.id)
            .outerjoin(Profile, Profile.user_id == User.id)
            .where(LoginSession.token_hash == _cookie_hash(request),
                   LoginSession.expires_at > int(time.time()))
        ).one_or_none()
        return Account(row.id, row.email, row.user_id is not None) if row else None


def require_account(request: Request) -> Account:
    account = lookup_account(request)
    if not account:
        raise HTTPException(401, "Please sign in.")
    # A stale tab must not submit data after another tab switches accounts.
    expected = request.headers.get("X-Account-ID")
    if expected is not None and expected != str(account.id):
        raise HTTPException(401, "Account changed. Reload this page.")
    return account


CurrentAccount = Annotated[Account, Depends(require_account)]


def _start_session(db, user, request, response):
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    db.execute(delete(LoginSession).where(LoginSession.token_hash == _cookie_hash(request)))
    db.add(LoginSession(token_hash=_digest(token), user_id=user.id, expires_at=now + SESSION_SECONDS))
    local_http = request.url.scheme == "http" and request.url.hostname in {
        "localhost", "127.0.0.1", "::1"
    }
    response.set_cookie(
        COOKIE, token, max_age=SESSION_SECONDS, path="/", httponly=True,
        secure=not local_http, samesite="lax",
    )


# A bounded, process-local throttle for the single-worker prototype.
_attempts = OrderedDict()
_lock = Lock()


def limit_attempts(request: Request):
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _lock:
        hits = _attempts.setdefault(key, deque())
        _attempts.move_to_end(key)
        if len(_attempts) > 1024:
            _attempts.popitem(last=False)
        while hits and hits[0] <= now - 60:
            hits.popleft()
        if len(hits) >= 15:
            raise HTTPException(429, "Too many attempts. Try again in a minute.", headers={"Retry-After": "60"})
        hits.append(now)


@router.post("/register", status_code=201, dependencies=[Depends(limit_attempts)])
def register(payload: Registration, request: Request, response: Response) -> Account:
    digest = hasher.hash(payload.password.get_secret_value())
    with SessionLocal.begin() as db:
        user = User(email=payload.email, password_hash=digest)
        db.add(user)
        try:
            db.flush()
        except IntegrityError as exc:
            raise HTTPException(409, "Unable to register this email. Try signing in.") from exc
        _start_session(db, user, request, response)
        return Account(user.id, user.email, False)


@router.post("/login", dependencies=[Depends(limit_attempts)])
def login(payload: Credentials, request: Request, response: Response) -> Account:
    password = payload.password.get_secret_value()
    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == payload.email))
        enabled = user is not None and user.password_hash.startswith("$argon2id$")
        try:
            valid = hasher.verify(user.password_hash if enabled else _DUMMY_HASH, password)
        except (InvalidHashError, VerificationError):
            valid = False
        if not enabled or not valid:
            raise HTTPException(401, "Incorrect email or password.")
        if hasher.check_needs_rehash(user.password_hash):
            user.password_hash = hasher.hash(password)
        _start_session(db, user, request, response)
        return Account(user.id, user.email, db.get(Profile, user.id) is not None)


@router.get("/me")
def me(account: CurrentAccount) -> Account:
    return account


@router.post("/logout")
def logout(request: Request, response: Response):
    with SessionLocal.begin() as db:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == _cookie_hash(request)))
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax")
    return {"signed_out": True}


@router.post("/setup", status_code=201)
def setup(payload: InitialProfile, account: CurrentAccount) -> Account:
    """Create the initial profile once. Editing existing profiles is a later feature."""
    with SessionLocal.begin() as db:
        db.add(Profile(user_id=account.id, **payload.model_dump()))
        try:
            db.flush()
        except IntegrityError as exc:
            raise HTTPException(409, "Profile already exists.") from exc
    return Account(account.id, account.email, True)
