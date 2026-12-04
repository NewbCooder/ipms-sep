"""Applies changes made on other PCs.

Rules (as for imports, nothing is silently overwritten):
- A changed value is applied when this PC still has the value the change started from.
  If this PC changed it differently in the meantime, both values are flagged for review
  (a "sync" difference); the reviewer's choice is then shared too.
- A new record that already exists here (same global id or same business key, e.g. created
  on two PCs) is merged: empty fields are filled, different values flagged.
- A change to a record that hasn't arrived yet waits until it has.
"""

import json
import shutil
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import MismatchSource
from ..models import (
    Attachment,
    CorpMismatch,
    Invention,
    SyncAlias,
    SyncApplied,
    SyncTombstone,
    utcnow,
)
from ..storage import attachments_dir
from .codec import Missing, dump, load, load_ref, placeholder_user
from .registry import BY_NAME, LINK_TABLES, LINKS, NATURAL_KEYS, columns, fk_target, invention_id_of


LABELS = {"Invention": "Invention", "PatentFamily": "Family", "Patent": "Filing", "FamilyNumber": "Number",
          "ReleaseMapping": "Release mapping", "ETSIDeclaration": "ETSI declaration", "Attachment": "Document",
          "FilingNote": "Note"}


class Wait(Exception):
    """Apply later: something this change needs is not here yet."""


def _empty(value) -> bool:
    return value is None or value == "" or value == []


def _text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


class Applier:
    def __init__(self, db: Session, files_dir: Path | None):
        self.db = db
        self.files_dir = files_dir
        self.aliases = dict(db.execute(select(SyncAlias.uid, SyncAlias.target_uid)).all())
        self.tombstones = set(db.scalars(select(SyncTombstone.uid)))
        self.conflicts = 0

    # --- lookups ---------------------------------------------------------------------------

    def resolve(self, model, uid: str | None):
        if uid is None:
            return None
        uid = self.aliases.get(uid, uid)
        return self.db.scalar(select(model).where(model.uid == uid))

    def find_by_key(self, model, values: dict):
        keys = NATURAL_KEYS.get(model)
        if not keys or any(values.get(k) in (None, "") for k in keys):
            return None
        stmt = select(model)
        for k in keys:
            stmt = stmt.where(getattr(model, k) == values[k])
        return self.db.scalar(stmt)

    def gone(self, uid: str | None) -> bool:
        return uid is not None and self.aliases.get(uid, uid) in self.tombstones

    def ref(self, column, value):
        try:
            return load_ref(self.db, column, value, self.resolve)
        except Missing as exc:
            if self.gone(exc.uid):
                return None  # refers to a deleted record
            raise Wait(str(exc)) from exc

    # --- review flags ----------------------------------------------------------------------

    def flag(self, obj, column, incoming, author: dict | None) -> None:
        inv_id = invention_id_of(obj)
        if inv_id is None:  # TDocs and CRs have no invention to show a flag on: newest wins
            setattr(obj, column.key, incoming)
            return
        open_flag = self.db.scalar(select(CorpMismatch).where(
            CorpMismatch.source == MismatchSource.SYNC, CorpMismatch.entity_type == type(obj).__name__,
            CorpMismatch.entity_id == obj.id, CorpMismatch.attribute == column.key,
            CorpMismatch.resolved.is_(False)))
        who = (author or {}).get("name") or "another PC"
        label = f"{LABELS.get(type(obj).__name__, type(obj).__name__)} · {column.key.replace('_', ' ')}"
        if open_flag is None:
            self.db.add(CorpMismatch(
                invention_id=inv_id, source=MismatchSource.SYNC, entity_type=type(obj).__name__,
                entity_id=obj.id, attribute=column.key, field=f"{label} (changed by {who})"[:200],
                local_value=_text(dump(getattr(obj, column.key))), corporate_value=_text(dump(incoming)),
            ))
        else:
            open_flag.corporate_value = _text(dump(incoming))
            open_flag.field = f"{label} (changed by {who})"[:200]
        self.conflicts += 1

    def close_flags(self, obj, attribute: str, author_id: int | None) -> None:
        for m in self.db.scalars(select(CorpMismatch).where(
                CorpMismatch.source == MismatchSource.SYNC, CorpMismatch.entity_type == type(obj).__name__,
                CorpMismatch.entity_id == obj.id, CorpMismatch.attribute == attribute,
                CorpMismatch.resolved.is_(False))):
            m.resolved, m.resolved_at, m.resolved_by_id = True, utcnow(), author_id

    # --- one change ------------------------------------------------------------------------

    def apply(self, op: dict) -> None:
        """Raises Wait if it can't be applied yet."""
        author = placeholder_user(self.db, op.get("author"))
        self.db.info["user_id"] = author.id if author else None
        handler = getattr(self, f"op_{op['op']}", None)
        if handler is None:
            return  # from a newer version of the tool: ignored
        handler(op, author.id if author else None, op.get("author"))
        self.db.flush()

    def op_create(self, op, author_id, author):
        model = BY_NAME.get(op["type"])
        if model is None or self.gone(op["uid"]):
            return
        values = op["values"]
        obj = self.resolve(model, op["uid"])
        if obj is not None:
            self.merge(obj, values, author)
            return
        obj = self.find_by_key(model, values)
        if obj is not None:  # created on two PCs before they synced: one record, two ids
            self.merge(obj, values, author)
            self.db.add(SyncAlias(uid=op["uid"], target_uid=obj.uid))
            self.aliases[op["uid"]] = obj.uid
            return
        fields = {}
        for column in columns(model):
            if column.key not in values:
                continue
            raw = values[column.key]
            fields[column.key] = self.ref(column, raw) if fk_target(column) else load(column, raw)
        if model is Attachment:
            self.fetch_file(fields["stored_name"])
        self.db.add(model(uid=op["uid"], **fields))

    def merge(self, obj, values: dict, author) -> None:
        for column in columns(type(obj)):
            if column.key not in values or values[column.key] is None:
                continue
            raw = values[column.key]
            incoming = self.ref(column, raw) if fk_target(column) else load(column, raw)
            current = getattr(obj, column.key)
            if _empty(current):
                setattr(obj, column.key, incoming)
            elif fk_target(column) or dump(current) == dump(incoming):
                continue
            else:
                self.flag(obj, column, incoming, author)

    def op_update(self, op, author_id, author):
        model = BY_NAME.get(op["type"])
        if model is None:
            return
        obj = self.resolve(model, op["uid"])
        if obj is None:
            if self.gone(op["uid"]):
                return
            raise Wait(f"{op['type']} {op['uid']}")
        force = bool(op.get("force"))
        table = model.__table__.columns
        for key, (old, new) in op["changes"].items():
            column = table.get(key)
            if column is None:
                continue
            if fk_target(column):
                setattr(obj, key, self.ref(column, new))  # links: the newest choice wins
                continue
            current = dump(getattr(obj, key))
            if force or current == old:
                setattr(obj, key, load(column, new))
                self.close_flags(obj, key, author_id)
            elif current == new:
                self.close_flags(obj, key, author_id)
            else:
                self.flag(obj, column, load(column, new), author)

    def op_delete(self, op, author_id, author):
        model = BY_NAME.get(op["type"])
        uid = self.aliases.get(op["uid"], op["uid"])
        obj = self.resolve(model, uid) if model else None
        if obj is not None:
            if isinstance(obj, Attachment):
                (attachments_dir() / obj.stored_name).unlink(missing_ok=True)
            self.db.delete(obj)
        if uid not in self.tombstones:
            self.db.add(SyncTombstone(uid=uid))
            self.tombstones.add(uid)

    def _link_ends(self, op):
        a_model, _, b_model, _ = LINKS[op["table"]]
        a, b = self.resolve(a_model, op["a"]), self.resolve(b_model, op["b"])
        if a is None or b is None:
            if self.gone(op["a"]) or self.gone(op["b"]):
                return None, None
            raise Wait(f"link {op['table']}")
        return a, b

    def _collection(self, a, table_name):
        for rel in type(a).__mapper__.relationships:
            if rel.secondary is not None and rel.secondary is LINK_TABLES[table_name]:
                return getattr(a, rel.key)
        raise KeyError(table_name)

    def op_link(self, op, author_id, author):
        if op.get("table") not in LINKS:
            return
        a, b = self._link_ends(op)
        if a is not None:
            items = self._collection(a, op["table"])
            if b not in items:
                items.append(b)

    def op_unlink(self, op, author_id, author):
        if op.get("table") not in LINKS:
            return
        a, b = self._link_ends(op)
        if a is not None:
            items = self._collection(a, op["table"])
            if b in items:
                items.remove(b)

    def op_resolve(self, op, author_id, author):
        """A difference was reviewed on another PC: close the same flag here."""
        inv = self.resolve(Invention, op.get("invention"))
        if inv is None:
            if self.gone(op.get("invention")):
                return
            raise Wait("invention for review")
        entity = None
        if op.get("type") in BY_NAME and op.get("uid"):
            entity = self.resolve(BY_NAME[op["type"]], op["uid"])
        stmt = select(CorpMismatch).where(CorpMismatch.invention_id == inv.id, CorpMismatch.resolved.is_(False),
                                          CorpMismatch.source == op["source"])
        if entity is not None:
            stmt = stmt.where(CorpMismatch.entity_type == op["type"], CorpMismatch.entity_id == entity.id)
        if op["source"] == MismatchSource.SYNC:
            # Each PC flagged the same clash with the values the other way round.
            stmt = stmt.where(CorpMismatch.attribute == op.get("attribute"))
        else:
            # Imports and corporate checks flag the same difference on every PC.
            stmt = stmt.where(CorpMismatch.field == op.get("field"),
                              CorpMismatch.corporate_value == op.get("corporate_value"))
        for m in self.db.scalars(stmt):
            m.resolved, m.resolved_at, m.resolved_by_id = True, utcnow(), author_id

    # --- documents -------------------------------------------------------------------------

    def fetch_file(self, stored_name: str) -> None:
        target = attachments_dir() / stored_name
        if target.exists():
            return
        source = self.files_dir / stored_name if self.files_dir else None
        if source is None or not source.exists():
            raise Wait(f"document {stored_name} not synced yet")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def apply_all(db: Session, ops: list[dict], files_dir: Path | None) -> tuple[int, int, int]:
    """Applies what it can, in time order; returns (applied, waiting, conflicts)."""
    db.info["sync_applying"] = True
    applier = Applier(db, files_dir)
    pending = sorted(ops, key=lambda o: (o.get("ts") or "", o.get("device") or "", o.get("seq") or 0))
    applied = 0
    try:
        progress = True
        while pending and progress:
            progress = False
            waiting = []
            for op in pending:
                try:
                    with db.begin_nested():
                        applier.apply(op)
                        db.add(SyncApplied(op_id=op["id"]))
                    applied += 1
                    progress = True
                except Wait:
                    waiting.append(op)
                if applied and applied % 200 == 0:
                    db.commit()
            pending = waiting
        db.commit()
    finally:
        db.info.pop("sync_applying", None)
        db.info.pop("user_id", None)
    return applied, len(pending), applier.conflicts


def parse_ts(op: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(op["ts"])
    except (KeyError, TypeError, ValueError):
        return None
