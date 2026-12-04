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
from .models import (
    AuditLog, Invention, PatentFamily, SyncAlias, SyncApplied, SyncOutbox, SyncState, SyncTombstone, UserSession, utcnow,
)

NOT_AUDITED = (AuditLog, UserSession, SyncState, SyncOutbox, SyncApplied, SyncAlias, SyncTombstone)

SKIP_FIELDS = {"id", "uid", "created_at", "updated_at"}
# Never written to the audit log: secrets, and sign-in bookkeeping that would only add noise.
SECRET_OR_NOISY_FIELDS = {"password_hash", "failed_logins", "locked_until", "last_login_at"}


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


def _invention_id(session: Session, obj) -> int | None:
    """Which invention a record belongs to (None for shared records like TDocs and CRs)."""
    if isinstance(obj, Invention):
        return obj.id
    if hasattr(obj, "invention_id"):
        return obj.invention_id
    family_id = getattr(obj, "family_id", None)  # Patent, FamilyNumber
    if family_id is not None:
        family = session.identity_map.get(inspect(PatentFamily).identity_key_from_primary_key((family_id,)))
        if family is None:
            family = session.get(PatentFamily, family_id)
        return family.invention_id if family is not None else None
    return None


@event.listens_for(Session, "after_flush")
def _write_audit_rows(session: Session, _flush_context) -> None:
    user_id = session.info.get("user_id")
    now = utcnow()
    rows: list[dict] = []

    def add(obj, action, field=None, old=None, new=None, invention_id=None):
        rows.append(
            {
                "timestamp": now,
                "user_id": user_id,
                "entity_type": type(obj).__name__,
                "entity_id": obj.id,
                "invention_id": invention_id if invention_id is not None else _invention_id(session, obj),
                "action": action,
                "field": field,
                "old_value": _fmt(old),
                "new_value": _fmt(new),
            }
        )

    for obj in session.new:
        if not isinstance(obj, NOT_AUDITED):
            add(obj, AuditAction.CREATE)

    for obj in session.dirty:
        if isinstance(obj, NOT_AUDITED) or not session.is_modified(obj):
            continue
        state = inspect(obj)
        for attr in state.mapper.column_attrs:
            if attr.key in SKIP_FIELDS or attr.key in SECRET_OR_NOISY_FIELDS:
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
                inv_id = other.id if isinstance(other, Invention) else None
                add(obj, AuditAction.LINK, rel.key, None, _label(other), invention_id=inv_id)
            for other in hist.deleted:
                inv_id = other.id if isinstance(other, Invention) else None
                add(obj, AuditAction.UNLINK, rel.key, _label(other), None, invention_id=inv_id)

    for obj in session.deleted:
        if not isinstance(obj, NOT_AUDITED):
            add(obj, AuditAction.DELETE)

    if rows:
        # Written straight to the table, so this hook never triggers itself.
        session.connection().execute(insert(AuditLog.__table__), rows)
