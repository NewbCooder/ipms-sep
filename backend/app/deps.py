from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .db import get_db
from .enums import PERMISSION_LABELS, Permission
from .models import User
from .security import SESSION_COOKIE, user_for_token

# Reachable while a password change is still required.
PASSWORD_CHANGE_PATHS = {"/api/me", "/api/auth/change-password", "/api/auth/logout"}


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User:
    """The signed-in user. Every API call except sign-in needs one."""
    user = user_for_token(db, session_token)
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in.")
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(status_code=403, detail="Please change your password first.")
    db.info["user_id"] = user.id  # read by the audit log
    return user


def audited_db(
    db: Annotated[Session, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
) -> Session:
    return db


DB = Annotated[Session, Depends(audited_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def require(permission: Permission):
    """Dependency: the signed-in user must hold this permission."""

    def check(user: CurrentUser) -> User:
        if not user.can(permission):
            label = PERMISSION_LABELS[permission].lower()
            raise HTTPException(status_code=403, detail=f"You don't have permission to: {label}. Ask the admin.")
        return user

    return Depends(check)


def _checked_per_record(user: CurrentUser) -> User:
    return user


# For write routes whose permission depends on the record itself (e.g. an inventor closing
# their own action item). The handler MUST do the check; this marks the route as reviewed.
CHECKED_PER_RECORD = Depends(_checked_per_record)


def _any_signed_in_user(user: CurrentUser) -> User:
    return user


# For write routes every signed-in user may use and that change no data themselves
# (e.g. "sync now"). Marks the route as reviewed.
ANY_SIGNED_IN_USER = Depends(_any_signed_in_user)


def require_admin(user: CurrentUser) -> User:
    if not (user.is_active and user.is_admin):
        raise HTTPException(status_code=403, detail="Only the admin can do this.")
    return user


Admin = Annotated[User, Depends(require_admin)]


def get_or_404(db: Session, model, obj_id: int):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status_code=404, detail=f"{model.__name__} {obj_id} not found")
    return obj


def apply_update(obj, body: BaseModel) -> dict:
    """Copy only the fields the client actually sent. Returns them."""
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(obj, key, value)
    return changes
