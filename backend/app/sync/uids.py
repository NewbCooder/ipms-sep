"""Global ids of shared records.

Records that come from the Excel files get an id derived from their business key (IRN,
family number, internal file number, ...), so every PC that imports the same file gives
the record the same id. Records entered by hand get a random id.
"""

import uuid
from collections.abc import Iterator

from sqlalchemy import bindparam, select, update
from sqlalchemy.orm import Session

from ..models import (
    ChangeRequest,
    Contribution,
    ETSIDeclaration,
    FamilyNumber,
    FilingNote,
    Invention,
    Patent,
    PatentFamily,
    Release,
    ReleaseMapping,
)
from .registry import SYNCED

NAMESPACE = uuid.UUID("6f6c2a3e-9d1b-4a57-8f0e-2c1d5b7a9e10")


def derived(*parts) -> str:
    return str(uuid.uuid5(NAMESPACE, "|".join("" if p is None else str(p) for p in parts)))


def random_uid() -> str:
    return str(uuid.uuid4())


# Business keys, from plain values (shared by new records and the one-time backfill).
# Each gives the ids to try in order: the key itself, then numbered variants for a second
# record with the same key. All PCs try them in the same order, so they choose the same id.
MAX_ORDINAL = 100


def keys(*parts) -> Iterator[str]:
    """Made one at a time: the first is almost always free."""
    if any(p in (None, "") for p in parts):
        return
    yield derived(*parts)
    for n in range(1, MAX_ORDINAL):
        yield derived(*parts, n)


def keys_invention(irn, first_family_number):
    # Imported inventions without a disclosure number are known by their first family.
    return keys("inv", irn) if irn else keys("inv-fam", first_family_number)


def keys_family(number):
    return keys("fam", number)


def keys_patent(file_number):
    return keys("pat", file_number)


def keys_number(family_uid, patent_uid, kind, number):
    return keys("num", family_uid, patent_uid or "-", getattr(kind, "value", kind), number)


def keys_note(parent_uid, fingerprint):
    return keys("note", parent_uid, fingerprint)


# Mappings and declarations have no fixed business key (the TS number or declaration number
# may be filled in later): numbered per invention (and release) in the order they were made.
def keys_mapping(invention_uid, release_code):
    return keys("map", invention_uid, release_code)


def keys_declaration(invention_uid):
    return keys("decl", invention_uid)


def keys_contribution(tdoc):
    return keys("tdoc", tdoc)


def keys_change_request(spec, cr):
    return keys("cr", spec, cr)


# --- New records (assigned just before they are written) -------------------------------------


def _parent(session: Session, obj, rel: str, fk: str, model):
    parent = getattr(obj, rel, None)
    if parent is None and getattr(obj, fk, None) is not None:
        parent = session.get(model, getattr(obj, fk))
    return parent


def _release_code(session: Session, mapping: ReleaseMapping) -> str | None:
    release = mapping.release or (session.get(Release, mapping.release_id) if mapping.release_id else None)
    return release.code if release else None


def _first_family_number(session: Session, inv: Invention) -> str | None:
    with session.no_autoflush:
        numbers = [f.family_number for f in inv.families if f.family_number]
    return numbers[0] if numbers else None


def candidates(session: Session, obj) -> Iterator[str]:
    """Ids to try in order; the first one not yet used is taken (random if none)."""
    if isinstance(obj, Invention):
        return keys_invention(obj.irn_value, None if obj.irn_value else _first_family_number(session, obj))
    if isinstance(obj, PatentFamily):
        return keys_family(obj.family_number)
    if isinstance(obj, Patent):
        return keys_patent(obj.internal_file_number)
    if isinstance(obj, FamilyNumber):
        family = _parent(session, obj, "family", "family_id", PatentFamily)
        patent = _parent(session, obj, "patent", "patent_id", Patent)
        return keys_number(uid_of(session, family), uid_of(session, patent), obj.kind, obj.number)
    if isinstance(obj, FilingNote):
        parent = (_parent(session, obj, "patent", "patent_id", Patent)
                  or _parent(session, obj, "invention", "invention_id", Invention))
        return keys_note(uid_of(session, parent), obj.fingerprint)
    if isinstance(obj, ReleaseMapping):
        inv = _parent(session, obj, "invention", "invention_id", Invention)
        return keys_mapping(uid_of(session, inv), _release_code(session, obj))
    if isinstance(obj, ETSIDeclaration):
        inv = _parent(session, obj, "invention", "invention_id", Invention)
        return keys_declaration(uid_of(session, inv))
    if isinstance(obj, Contribution):
        return keys_contribution(obj.tdoc_number)
    if isinstance(obj, ChangeRequest):
        return keys_change_request(obj.spec_number, obj.cr_number)
    return iter(())  # documents: random


def _taken(session: Session, model, uid: str) -> bool:
    # Ids given out in this save (a set: a big import gives thousands of records their id).
    pending = session.info.setdefault("sync_new_uids", set())
    if (model.__name__, uid) in pending:
        return True
    preloaded = session.info.get("sync_existing_uids")
    if preloaded is not None and model.__name__ in preloaded:
        return uid in preloaded[model.__name__]
    with session.no_autoflush:
        return session.scalar(select(model.id).where(model.uid == uid).limit(1)) is not None


def preload_existing(session: Session, models: set) -> None:
    """For a big save (an import): read the ids in use once instead of once per record."""
    with session.no_autoflush:
        session.info["sync_existing_uids"] = {
            m.__name__: set(session.scalars(select(m.uid).where(m.uid.is_not(None)))) for m in models
        }


def uid_of(session: Session, obj) -> str | None:
    """The record's global id, giving it one if it has none yet."""
    if obj is None:
        return None
    if obj.uid is None:
        obj.uid = next((c for c in candidates(session, obj) if not _taken(session, type(obj), c)), None)             or random_uid()
        session.info.setdefault("sync_new_uids", set()).add((type(obj).__name__, obj.uid))
    return obj.uid


# --- Existing records without a global id (once, after the update that added them) -----------


def backfill(session: Session) -> int:
    """Give every shared record a global id. Bulk statements: not audited, not shared."""
    total = 0
    uids: dict[type, dict[int, str]] = {}
    release_codes = dict(session.execute(select(Release.id, Release.code)).all())
    first_family: dict[int, str] = {}
    for inv_id, number in session.execute(select(PatentFamily.invention_id, PatentFamily.family_number)
                                          .where(PatentFamily.family_number.is_not(None)).order_by(PatentFamily.id)):
        first_family.setdefault(inv_id, number)

    for model in SYNCED:
        existing = dict(session.execute(select(model.id, model.uid).where(model.uid.is_not(None))).all())
        used = set(existing.values())
        missing = session.scalars(select(model).where(model.uid.is_(None)).order_by(model.id)).all()
        mapped = dict(existing)
        updates = []
        for row in missing:
            inv = uids.get(Invention, {})
            if model is Invention:
                options = keys_invention(row.irn_value, None if row.irn_value else first_family.get(row.id))
            elif model is PatentFamily:
                options = keys_family(row.family_number)
            elif model is Patent:
                options = keys_patent(row.internal_file_number)
            elif model is FamilyNumber:
                options = keys_number(uids[PatentFamily].get(row.family_id), uids[Patent].get(row.patent_id),
                                      row.kind, row.number)
            elif model is FilingNote:
                parent = uids[Patent].get(row.patent_id) if row.patent_id else inv.get(row.invention_id)
                options = keys_note(parent, row.fingerprint)
            elif model is ReleaseMapping:
                options = keys_mapping(inv.get(row.invention_id), release_codes.get(row.release_id))
            elif model is ETSIDeclaration:
                options = keys_declaration(inv.get(row.invention_id))
            elif model is Contribution:
                options = keys_contribution(row.tdoc_number)
            elif model is ChangeRequest:
                options = keys_change_request(row.spec_number, row.cr_number)
            else:
                options = []
            key = next((k for k in options if k not in used), None) or random_uid()
            used.add(key)
            mapped[row.id] = key
            updates.append({"row_id": row.id, "new_uid": key})
        if updates:
            stmt = update(model.__table__).where(model.__table__.c.id == bindparam("row_id")).values(
                uid=bindparam("new_uid"))
            session.connection().execute(stmt, updates)
            total += len(updates)
        uids[model] = mapped
    session.expire_all()
    return total

