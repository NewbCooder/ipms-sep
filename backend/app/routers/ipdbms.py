"""IP DBMS import, notes and action items, and reviewing import differences."""

import json
import unicodedata
from datetime import date, datetime

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.types import JSON, Boolean, Date, DateTime, Integer
from sqlalchemy.types import Enum as SAEnum

from .. import schemas as s
from ..deps import CHECKED_PER_RECORD, CurrentUser, DB, get_or_404, require
from ..enums import ActionOwner, ActionStatus, AuditAction, MismatchSource, NoteSource
from ..enums import Permission as P
from ..ipdbms import ImportFileError, import_export, read_export
from ..ipdbms.portfolio import import_portfolio
from ..ipdbms.specs import build_template, import_specs
from ..rules import ensure_declarations_stay_valid
from ..sync.capture import share_review
from ..sync.registry import BY_NAME
from ..sync.service import publish_import_file
from ..models import (
    AuditLog,
    CorpMismatch,
    FamilyNumber,
    FilingNote,
    Invention,
    Patent,
    PatentFamily,
    ReleaseMapping,
    User,
    utcnow,
)

router = APIRouter(prefix="/api", tags=["ip-dbms"])

MAX_IMPORT_BYTES = 50 * 1024 * 1024


# --- Import -----------------------------------------------------------------------------


@router.post("/import/ipdbms", dependencies=[require(P.IPDBMS_IMPORT)], response_model=s.ImportReportOut)
async def import_ipdbms(db: DB, user: CurrentUser, file: UploadFile = File(...), commit: bool = Form(False)):
    """Upload the IP DBMS export. commit=false: preview what would change; commit=true: import.

    Only adds what is new and fills empty fields; differing values are flagged for review.
    """
    content = await file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="The file is larger than 50 MB.")
    try:
        parsed = read_export(content)
    except ImportFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    report = import_export(db, parsed, user_id=user.id, commit=commit)
    if commit:
        db.add(AuditLog(timestamp=utcnow(), user_id=user.id, entity_type="Import", entity_id=0,
                        action=AuditAction.CREATE, field="ip_dbms",
                        new_value=json.dumps({"file": file.filename, "sha256": publish_import_file(content, file.filename),
                                               **report.as_dict()})))
        db.commit()
    return report.as_dict()


@router.get("/import/specs/template.xlsx", dependencies=[require(P.STANDARDIZATION_EDIT)])
def specs_template(db: DB):
    """Every IP in the tool with its current release mappings, ready to fill in specs and clauses."""
    content = build_template(db)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="IPMS-SEP_specs_and_clauses_{utcnow():%Y-%m-%d}.xlsx"'},
    )


@router.post("/import/specs", dependencies=[require(P.STANDARDIZATION_EDIT)], response_model=s.SpecsReportOut)
async def import_specs_sheet(db: DB, user: CurrentUser, file: UploadFile = File(...), commit: bool = Form(False)):
    """Specs and clauses for IPs already in the tool. Never creates inventions; never overwrites."""
    content = await file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="The file is larger than 50 MB.")
    try:
        report = import_specs(db, content, commit=commit)
    except ImportFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if commit:
        db.add(AuditLog(timestamp=utcnow(), user_id=user.id, entity_type="Import", entity_id=0,
                        action=AuditAction.CREATE, field="specs_and_clauses",
                        new_value=json.dumps({"file": file.filename, "sha256": publish_import_file(content, file.filename),
                                               **report.as_dict()})))
        db.commit()
    return report.as_dict()


@router.post("/import/portfolio", dependencies=[require(P.IPDBMS_IMPORT)], response_model=s.PortfolioReportOut)
async def import_portfolio_sheet(db: DB, user: CurrentUser, file: UploadFile = File(...),
                                 commit: bool = Form(False)):
    """WCT portfolio workbook: essentiality mapping and portfolio category of IPs already in the tool."""
    content = await file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="The file is larger than 50 MB.")
    try:
        report = import_portfolio(db, content, commit=commit)
    except ImportFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if commit:
        db.add(AuditLog(timestamp=utcnow(), user_id=user.id, entity_type="Import", entity_id=0,
                        action=AuditAction.CREATE, field="wct_portfolio",
                        new_value=json.dumps({"file": file.filename, "sha256": publish_import_file(content, file.filename),
                                               **report.as_dict()})))
        db.commit()
    return report.as_dict()


# --- Action items -----------------------------------------------------------------------


def name_key(name: str | None) -> frozenset[str]:
    """'Pushkarna, Rajat' and 'Rajat Pushkarna' give the same key (case and accents ignored)."""
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold().replace(",", " ")
    return frozenset(text.split())


def is_inventor(user: User, inv: Invention) -> bool:
    key = name_key(user.display_name)
    return bool(key) and any(name_key(n) == key for n in (inv.inventors or []))


def _item(note: FilingNote) -> s.ActionItemOut:
    data = s.NoteOut.model_validate(note).model_dump()
    return s.ActionItemOut(
        **data,
        invention=s.InventionRef.model_validate(note.invention),
        internal_file_number=note.patent.internal_file_number if note.patent else None,
    )


@router.get("/action-items/mine", response_model=s.MyActionItemsOut)
def my_action_items(db: DB, user: CurrentUser):
    """Open action items for the signed-in user: as an inventor, and (IP team members) the IP team's."""
    notes = db.scalars(
        select(FilingNote)
        .where(FilingNote.is_action, FilingNote.action_status == ActionStatus.OPEN)
        .options(selectinload(FilingNote.invention), selectinload(FilingNote.patent))
        .order_by(FilingNote.note_date.desc(), FilingNote.id.desc())
    ).all()
    ip_team = user.can(P.IP_TEAM)
    return s.MyActionItemsOut(
        is_ip_team=ip_team,
        inventor=[_item(n) for n in notes if n.action_owner == ActionOwner.INVENTOR and is_inventor(user, n.invention)],
        ip_team=[_item(n) for n in notes if n.action_owner == ActionOwner.IP_TEAM] if ip_team else [],
    )


# --- Notes ------------------------------------------------------------------------------


@router.post("/inventions/{invention_id}/notes", dependencies=[require(P.IDEA_EDIT)], response_model=s.NoteOut,
             status_code=201)
def create_note(invention_id: int, body: s.NoteIn, db: DB):
    inv = get_or_404(db, Invention, invention_id)
    if body.patent_id is not None:
        patent = db.get(Patent, body.patent_id)
        if patent is None or patent.family.invention_id != inv.id:
            raise HTTPException(status_code=422, detail="The filing must belong to this invention.")
    if body.is_action and body.action_owner is None:
        raise HTTPException(status_code=422, detail="Choose who has to act: IP team or inventor.")
    note = FilingNote(
        **body.model_dump(exclude={"action_owner"}),
        action_owner=body.action_owner if body.is_action else None,
        action_status=ActionStatus.OPEN if body.is_action else None,
        source=NoteSource.MANUAL,
    )
    inv.notes.append(note)
    db.commit()
    return note


@router.patch("/notes/{note_id}", dependencies=[CHECKED_PER_RECORD], response_model=s.NoteOut)
def update_note(note_id: int, body: s.NoteUpdate, db: DB, user: CurrentUser):
    """Close/reopen an action item, or hand it to the other owner.

    IP team items: IP team members. Inventor items: the inventors and IP team members.
    Changing the owner: IP team members, or anyone who may edit the idea.
    """
    note = get_or_404(db, FilingNote, note_id)
    if not note.is_action:
        raise HTTPException(status_code=422, detail="This note is not an action item.")
    ip_team = user.can(P.IP_TEAM)
    if body.action_owner is not None and body.action_owner != note.action_owner:
        if not (ip_team or user.can(P.IDEA_EDIT)):
            raise HTTPException(status_code=403, detail="You don't have permission to change who has to act.")
        note.action_owner = body.action_owner
    if body.action_status is not None and body.action_status != note.action_status:
        allowed = ip_team or (note.action_owner == ActionOwner.INVENTOR and is_inventor(user, note.invention))
        if not allowed:
            raise HTTPException(status_code=403, detail="Only the owner of this action item can close or reopen it.")
        note.action_status = body.action_status
        done = body.action_status == ActionStatus.DONE
        note.done_by_id = user.id if done else None
        note.done_at = utcnow() if done else None
    db.commit()
    return note


@router.delete("/notes/{note_id}", dependencies=[require(P.IDEA_EDIT)], status_code=204)
def delete_note(note_id: int, db: DB):
    note = get_or_404(db, FilingNote, note_id)
    if note.source != NoteSource.MANUAL:
        raise HTTPException(status_code=409, detail="Notes from the IP DBMS can't be deleted (close the action instead).")
    db.delete(note)
    db.commit()
    return Response(status_code=204)


# --- Reviewing import differences -------------------------------------------------------

ACCEPTABLE = {
    "Invention": Invention,
    "PatentFamily": PatentFamily,
    "Patent": Patent,
    "FamilyNumber": FamilyNumber,
    "ReleaseMapping": ReleaseMapping,
}
# Clashes between PCs can be on any shared record.
ACCEPTABLE_SYNC = BY_NAME


def _parse_value(column, text: str | None):
    if text is None:
        return None
    col_type = column.type
    if isinstance(col_type, SAEnum):
        return col_type.enum_class(text)
    if isinstance(col_type, DateTime):
        return datetime.fromisoformat(text)
    if isinstance(col_type, Date):
        return date.fromisoformat(text)
    if isinstance(col_type, JSON):
        try:
            value = json.loads(text)
            if isinstance(value, list):
                return value
        except ValueError:
            pass
        return [p.strip() for p in text.split(";") if p.strip()]
    if isinstance(col_type, Boolean):
        return text.strip().lower() in ("true", "1", "yes")
    if isinstance(col_type, Integer):
        return int(text)
    return text


@router.post("/mismatches/{mismatch_id}/accept", dependencies=[require(P.CORP_CHECK), require(P.IDEA_EDIT)],
             response_model=s.MismatchOut)
def accept_mismatch(mismatch_id: int, db: DB, user: CurrentUser):
    """Take the other value into the tool: the IP DBMS value, or the value from another PC."""
    mismatch = get_or_404(db, CorpMismatch, mismatch_id)
    allowed = ACCEPTABLE_SYNC if mismatch.source == MismatchSource.SYNC else (
        ACCEPTABLE if mismatch.source == MismatchSource.IP_DBMS_IMPORT else {})
    if mismatch.entity_type not in allowed:
        raise HTTPException(status_code=409, detail="Only IP DBMS import differences can be accepted here.")
    if mismatch.resolved:
        raise HTTPException(status_code=409, detail="This difference has already been reviewed.")
    model = allowed[mismatch.entity_type]
    target = db.get(model, mismatch.entity_id)
    if target is None:
        raise HTTPException(status_code=409, detail="The record has been deleted since; mark it reviewed instead.")
    column = model.__table__.columns.get(mismatch.attribute)
    if column is None:
        raise HTTPException(status_code=409, detail="This value can't be applied automatically.")
    try:
        setattr(target, mismatch.attribute, _parse_value(column, mismatch.corporate_value))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="This value can't be applied automatically.") from exc
    if isinstance(target, ReleaseMapping):
        ensure_declarations_stay_valid(target.invention)
    mismatch.resolved = True
    mismatch.resolved_by_id = user.id
    mismatch.resolved_at = utcnow()
    share_review(db, mismatch, keep_local=False)
    db.commit()
    return mismatch
