from typing import Annotated

from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import User


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    x_user: Annotated[str | None, Header()] = None,
) -> User:
    """Stand-in until real login: the X-User header names the user (created on first use)."""
    username = (x_user or get_settings().dev_default_user).strip()
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        user = User(username=username, display_name=username)
        db.add(user)
        db.commit()
    db.info["user_id"] = user.id  # read by the audit log
    return user


def audited_db(
    db: Annotated[Session, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
) -> Session:
    return db


DB = Annotated[Session, Depends(audited_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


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
