"""Records every change to shared records as a change for the other PCs.

Registered on import of app.sync. Runs at each flush, in the same transaction as the change
itself (like the audit log): a change is either saved together with its change record or
not at all. Changes are kept in sync_outbox until written to the shared folder.

Not recorded: changes made by Excel imports (every PC imports the same files itself) and
changes that came from another PC. Set session.info["sync_skip"] / ["sync_applying"].
"""

import json
import uuid
from contextlib import contextmanager

from sqlalchemy import event, insert, inspect
from sqlalchemy.orm import Session

from ..models import SyncOutbox, User, utcnow
from .codec import dump, dump_ref
from .registry import BY_NAME, LINKS, columns, fk_target
from .uids import preload_existing, uid_of


def recording(session: Session) -> bool:
    return not (session.info.get("sync_skip") or session.info.get("sync_applying"))


@contextmanager
def not_shared(session: Session):
    """Changes made inside are not sent to the other PCs (Excel imports: each PC imports
    the same files itself)."""
    before = session.info.get("sync_skip")
    session.info["sync_skip"] = True
    try:
        yield
    finally:
        if before is None:
            session.info.pop("sync_skip", None)
        else:
            session.info["sync_skip"] = before


def emit(session: Session, op: dict) -> None:
    """Record an extra change (e.g. a review decision) with the next flush."""
    session.info.setdefault("sync_extra", []).append(op)


def value_of(session: Session, obj, column):
    value = getattr(obj, column.key)
    return dump_ref(session, column, value) if fk_target(column) else dump(value)


@event.listens_for(Session, "before_flush")
def _assign_uids(session: Session, _ctx, _instances) -> None:
    session.info["sync_new_uids"] = set()
    new = [obj for obj in session.new if isinstance(obj, tuple(BY_NAME.values()))]
    if len(new) > 200:
        preload_existing(session, set(BY_NAME.values()))
    try:
        for obj in new:
            uid_of(session, obj)
    finally:
        session.info.pop("sync_existing_uids", None)


def _author(session: Session) -> dict | None:
    user_id = session.info.get("user_id")
    user = session.get(User, user_id) if user_id else None
    return {"username": user.username, "name": user.display_name} if user else None


@event.listens_for(Session, "after_flush")
def _record_changes(session: Session, _ctx) -> None:
    extra = session.info.pop("sync_extra", [])
    if not recording(session):
        return
    ops: list[dict] = list(extra)
    links: dict[tuple, dict] = {}

    def shared(obj) -> bool:
        return isinstance(obj, tuple(BY_NAME.values()))

    for obj in session.new:
        if shared(obj):
            ops.append({"op": "create", "type": type(obj).__name__, "uid": obj.uid,
                        "values": {c.key: value_of(session, obj, c) for c in columns(type(obj))}})

    for obj in session.dirty:
        if not shared(obj) or not session.is_modified(obj):
            continue
        state = inspect(obj)
        changes = {}
        for column in columns(type(obj)):
            hist = state.attrs[column.key].history
            if not hist.has_changes():
                continue
            old = hist.deleted[0] if hist.deleted else None
            new = hist.added[0] if hist.added else None
            if fk_target(column):
                old, new = dump_ref(session, column, old), dump_ref(session, column, new)
            else:
                old, new = dump(old), dump(new)
            if old != new:
                changes[column.key] = [old, new]
        if changes:
            ops.append({"op": "update", "type": type(obj).__name__, "uid": obj.uid, "changes": changes})

    for obj in list(session.new) + list(session.dirty):
        if not shared(obj):
            continue
        state = inspect(obj)
        for rel in state.mapper.relationships:
            if rel.secondary is None or rel.secondary.name not in LINKS:
                continue
            a_model = LINKS[rel.secondary.name][0]
            hist = state.attrs[rel.key].history
            for kind, others in (("link", hist.added), ("unlink", hist.deleted)):
                for other in others:
                    a, b = (obj, other) if isinstance(obj, a_model) else (other, obj)
                    key = (rel.secondary.name, a.uid, b.uid)
                    links[key] = {"op": kind, "table": rel.secondary.name, "a": a.uid, "b": b.uid}

    ops.extend(links.values())

    for obj in session.deleted:
        if shared(obj) and obj.uid:
            ops.append({"op": "delete", "type": type(obj).__name__, "uid": obj.uid})

    if not ops:
        return
    author = _author(session)
    now = utcnow().isoformat()
    rows = []
    for op in ops:
        op.setdefault("id", str(uuid.uuid4()))
        op["ts"] = now
        op["author"] = author
        rows.append({"op": json.dumps(op, ensure_ascii=False), "written": False})
    session.connection().execute(insert(SyncOutbox.__table__), rows)


def share_review(session: Session, mismatch, keep_local: bool) -> None:
    """A reviewed difference: close the same flag on the other PCs. For a clash between PCs
    where this PC's value is kept, also send that value so every PC ends up the same."""
    from ..enums import MismatchSource  # here: avoids an import cycle at start-up
    from ..models import Invention

    inv = session.get(Invention, mismatch.invention_id)
    if inv is None:
        return
    model = BY_NAME.get(mismatch.entity_type or "")
    entity = session.get(model, mismatch.entity_id) if model and mismatch.entity_id else None
    emit(session, {"op": "resolve", "invention": uid_of(session, inv), "type": mismatch.entity_type,
                   "uid": entity.uid if entity is not None else None, "attribute": mismatch.attribute,
                   "field": mismatch.field, "source": str(getattr(mismatch.source, "value", mismatch.source)),
                   "corporate_value": mismatch.corporate_value})
    if keep_local and mismatch.source == MismatchSource.SYNC and entity is not None and mismatch.attribute:
        column = type(entity).__table__.columns.get(mismatch.attribute)
        if column is not None and not fk_target(column):
            emit(session, {"op": "update", "type": type(entity).__name__, "uid": entity.uid, "force": True,
                           "changes": {column.key: [None, value_of(session, entity, column)]}})
