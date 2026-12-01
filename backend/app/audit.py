"""Automatic audit log: who changed what, and when.

Importing this module registers a hook that runs after every database flush and
records creates, field-level updates, deletes and many-to-many link changes.
The acting user is read from session.info["user_id"] (set per request in deps.py).
"""

import json
from datetime import date, datetime
from enum import Enum

from sqlalchemy import event, insert, inspect
from sqlalchemy.orm import Session

from .enums import AuditAction
from .models import AuditLog, utcnow

SKIP_FIELDS = {"id", "created_at", "updated_at"}


def _fmt(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (list, dict)):
        return json.dumps(value)
    return str(value)


def _label(obj) -> str:
    return f"{type(obj).__name__}#{obj.id}"


@event.listens_for(Session, "after_flush")
def _write_audit_rows(session: Session, _flush_context) -> None:
    user_id = session.info.get("user_id")
    now = utcnow()
    rows: list[dict] = []

    def add(obj, action, field=None, old=None, new=None):
        rows.append(
            {
                "timestamp": now,
                "user_id": user_id,
                "entity_type": type(obj).__name__,
                "entity_id": obj.id,
                "action": action,
                "field": field,
                "old_value": _fmt(old),
                "new_value": _fmt(new),
            }
        )

    for obj in session.new:
        if not isinstance(obj, AuditLog):
            add(obj, AuditAction.CREATE)

    for obj in session.dirty:
        if isinstance(obj, AuditLog) or not session.is_modified(obj):
            continue
        state = inspect(obj)
        for attr in state.mapper.column_attrs:
            if attr.key in SKIP_FIELDS:
                continue
            hist = state.attrs[attr.key].history
            if hist.has_changes():
                old = hist.deleted[0] if hist.deleted else None
                new = hist.added[0] if hist.added else None
                if _fmt(old) != _fmt(new):
                    add(obj, AuditAction.UPDATE, attr.key, old, new)
        for rel in state.mapper.relationships:
            if rel.secondary is None:
                continue
            hist = state.attrs[rel.key].history
            for other in hist.added:
                add(obj, AuditAction.LINK, rel.key, None, _label(other))
            for other in hist.deleted:
                add(obj, AuditAction.UNLINK, rel.key, _label(other), None)

    for obj in session.deleted:
        if not isinstance(obj, AuditLog):
            add(obj, AuditAction.DELETE)

    if rows:
        # Written straight to the table, so this hook never triggers itself.
        session.connection().execute(insert(AuditLog.__table__), rows)
