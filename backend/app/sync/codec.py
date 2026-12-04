"""Values of shared records as JSON, and back."""

from datetime import date, datetime
from enum import Enum

from sqlalchemy import JSON, Boolean, Column, Date, DateTime, Integer, select
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Session

from ..models import Release, User
from .registry import BY_NAME, fk_target


class Missing(Exception):
    """A record this change refers to is not on this PC (yet)."""

    def __init__(self, model: str, uid: str):
        super().__init__(f"{model} {uid}")
        self.model = model
        self.uid = uid


def dump(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def load(column: Column, value):
    if value is None:
        return None
    t = column.type
    if isinstance(t, SAEnum) and t.enum_class is not None:
        return t.enum_class(value)
    if isinstance(t, DateTime):
        return datetime.fromisoformat(value)
    if isinstance(t, Date):
        return date.fromisoformat(value)
    if isinstance(t, Boolean):
        return bool(value)
    if isinstance(t, Integer):
        return int(value)
    if isinstance(t, JSON):
        return list(value) if isinstance(value, list) else value
    return value


# --- References -------------------------------------------------------------------------------


def dump_ref(session: Session, column: Column, local_id):
    """A foreign key as something every PC understands."""
    if local_id is None:
        return None
    target = fk_target(column)
    if target == "user":
        user = session.get(User, local_id)
        return {"username": user.username, "name": user.display_name} if user else None
    if target == "release":
        release = session.get(Release, local_id)
        return release.code if release else None
    if target in BY_NAME:
        obj = session.get(BY_NAME[target], local_id)
        return obj.uid if obj is not None else None
    return None


def placeholder_user(session: Session, ref: dict | None) -> User | None:
    """The local account for a colleague's username; created (no sign-in) if not known here."""
    if not ref or not ref.get("username"):
        return None
    user = session.scalar(select(User).where(User.username == ref["username"]))
    if user is None:
        user = User(username=ref["username"][:100], display_name=(ref.get("name") or ref["username"])[:200],
                    password_hash=None, is_active=False)
        session.add(user)
        session.flush()
    return user


def load_ref(session: Session, column: Column, ref, resolve_uid):
    """The local id for a reference. Raises Missing if the record hasn't arrived yet."""
    if ref is None:
        return None
    target = fk_target(column)
    if target == "user":
        user = placeholder_user(session, ref)
        return user.id if user else None
    if target == "release":
        return session.scalar(select(Release.id).where(Release.code == ref))
    if target in BY_NAME:
        obj = resolve_uid(BY_NAME[target], ref)
        if obj is None:
            raise Missing(target, ref)
        return obj.id
    return None
