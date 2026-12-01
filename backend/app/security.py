"""Passwords, sessions and built-in roles.

Passwords are hashed with scrypt from Python's standard library (no native add-ons,
so nothing for Windows Smart App Control to block). Sessions are random tokens in an
HttpOnly cookie; the database stores only their SHA-256 hash.
"""

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .enums import Permission
from .models import Role, User, UserSession, utcnow

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256
MAX_FAILED_LOGINS = 5
LOCKOUT = timedelta(minutes=15)
IDLE_TIMEOUT = timedelta(hours=12)
SESSION_COOKIE = "ipms_session"

_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}

BUILTIN_ROLES = {
    "Editor": (
        "Can view, export and change everything except deleting inventions.",
        [p.value for p in Permission if p != Permission.INVENTIONS_DELETE],
    ),
    "Viewer": ("Can view and export, but not change anything.", [Permission.EXPORT.value]),
}


# --- Passwords --------------------------------------------------------------------


def check_password_rules(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(status_code=422, detail=f"Passwords need at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise HTTPException(status_code=422, detail="That password is too long.")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        # Still do the work, so a missing account takes as long as a wrong password.
        hashlib.scrypt(password.encode(), salt=b"0" * 16, **_SCRYPT)
        return False
    try:
        _, n, r, p, salt, digest = stored.split("$")
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def set_password(user: User, password: str, *, must_change: bool) -> None:
    check_password_rules(password)
    user.password_hash = hash_password(password)
    user.must_change_password = must_change
    user.failed_logins = 0
    user.locked_until = None


# --- Lockout ------------------------------------------------------------------------


def _aware(value: datetime | None) -> datetime | None:
    # SQLite returns times without a zone; they are stored in UTC.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def is_locked(user: User) -> bool:
    locked_until = _aware(user.locked_until)
    return locked_until is not None and locked_until > utcnow()


def record_failed_login(user: User) -> None:
    user.failed_logins = (user.failed_logins or 0) + 1
    if user.failed_logins >= MAX_FAILED_LOGINS:
        user.locked_until = utcnow() + LOCKOUT
        user.failed_logins = 0


# --- Sessions -------------------------------------------------------------------------


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_hash=_token_hash(token), user_id=user.id))
    user.last_login_at = utcnow()
    user.failed_logins = 0
    user.locked_until = None
    return token


def user_for_token(db: Session, token: str | None) -> User | None:
    """The signed-in user, or None if the session is unknown, idle too long, or the account is off."""
    if not token:
        return None
    session = db.get(UserSession, _token_hash(token))
    if session is None:
        return None
    now = utcnow()
    if _aware(session.last_seen_at) + IDLE_TIMEOUT < now or not session.user.is_active:
        db.delete(session)
        db.commit()
        return None
    if now - _aware(session.last_seen_at) > timedelta(minutes=5):  # don't write on every request
        session.last_seen_at = now
        db.commit()
    return session.user


def end_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == _token_hash(token)))
        db.commit()


def end_all_sessions(db: Session, user: User, keep_token: str | None = None) -> None:
    stmt = delete(UserSession).where(UserSession.user_id == user.id)
    if keep_token:
        stmt = stmt.where(UserSession.token_hash != _token_hash(keep_token))
    db.execute(stmt)


# --- Roles ------------------------------------------------------------------------------


def sync_roles(db: Session) -> None:
    """Make sure the built-in roles exist. Never overwrites permissions the admin has changed."""
    existing = {r.name for r in db.scalars(select(Role))}
    for name, (description, permissions) in BUILTIN_ROLES.items():
        if name not in existing:
            db.add(Role(name=name, description=description, permissions=permissions, is_builtin=True))
    db.commit()


def default_role(db: Session) -> Role | None:
    return db.scalar(select(Role).where(Role.name == "Editor"))
