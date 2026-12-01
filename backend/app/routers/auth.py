"""Sign-in, sign-out, password change, and the one-time admin setup on a fresh copy."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import schemas as s
from ..config import get_settings
from ..db import get_db
from ..deps import CurrentUser
from ..models import User
from ..security import (
    SESSION_COOKIE,
    create_session,
    default_role,
    end_all_sessions,
    end_session,
    is_locked,
    record_failed_login,
    set_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["sign-in"])

WRONG = "Wrong username or password."  # same message whatever was wrong, so nothing leaks
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,  # page scripts can't read it
        samesite="strict",  # never sent by other websites' requests
        secure=get_settings().cookie_secure,
        path="/",
    )


def _admin_exists(db: Session) -> bool:
    return db.scalar(select(User.id).where(User.is_admin, User.is_active).limit(1)) is not None


def _setup_allowed(request: Request, db: Session) -> bool:
    client = request.client.host if request.client else ""
    return get_settings().allow_setup_screen and client in LOCAL_HOSTS and not _admin_exists(db)


@router.get("/status", response_model=s.AuthStatusOut)
def status(request: Request, db: Annotated[Session, Depends(get_db)]):
    return s.AuthStatusOut(needs_setup=not _admin_exists(db), setup_allowed=_setup_allowed(request, db))


@router.post("/setup", response_model=s.MeOut)
def setup(body: s.SetupIn, request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    """Create the first admin. Only while no admin exists, and only from this PC."""
    if not _setup_allowed(request, db):
        raise HTTPException(status_code=403, detail="Setup is not available. Ask the admin for an account.")
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None:
        user = User(username=body.username, display_name=body.display_name.strip())
        db.add(user)
    set_password(user, body.password, must_change=False)
    user.is_admin = True
    user.is_active = True
    if user.role is None:
        user.role = default_role(db)
    db.flush()
    db.info["user_id"] = user.id
    _set_cookie(response, create_session(db, user))
    db.commit()
    return user


@router.post("/login", response_model=s.MeOut)
def login(body: s.LoginIn, response: Response, db: Annotated[Session, Depends(get_db)]):
    user = db.scalar(select(User).where(User.username == body.username.strip()))
    if user is not None and is_locked(user):
        raise HTTPException(status_code=429, detail="Too many wrong passwords. Try again in 15 minutes.")
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        if user is not None:
            record_failed_login(user)
            db.commit()
        raise HTTPException(status_code=401, detail=WRONG)
    _set_cookie(response, create_session(db, user))
    db.commit()
    return user


@router.post("/logout", status_code=204)
def logout(
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
):
    end_session(db, session_token)
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.post("/change-password", response_model=s.MeOut)
def change_password(
    body: s.ChangePasswordIn,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="The current password is wrong.")
    if body.new_password == body.current_password:
        raise HTTPException(status_code=422, detail="Choose a different password from the current one.")
    set_password(user, body.new_password, must_change=False)
    end_all_sessions(db, user, keep_token=session_token)  # sign out everywhere else
    db.commit()
    return user
