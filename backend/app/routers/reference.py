"""Releases, users, audit log, corporate IPMS lookup and mismatch review."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from .. import schemas as s
from ..corpip import get_corp_ip_link
from ..deps import DB, CurrentUser, get_or_404
from ..models import AuditLog, CorpMismatch, Release, User, utcnow

router = APIRouter(prefix="/api", tags=["reference"])


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/releases", response_model=list[s.ReleaseOut])
def list_releases(db: DB):
    return db.scalars(select(Release).where(Release.is_active).order_by(Release.sort_order)).all()


@router.get("/users", response_model=list[s.UserOut])
def list_users(db: DB):
    return db.scalars(select(User).order_by(User.username)).all()


@router.get("/me", response_model=s.UserOut)
def me(user: CurrentUser):
    return user


@router.get("/audit", response_model=list[s.AuditOut])
def list_audit(
    db: DB,
    entity_type: str | None = None,
    entity_id: int | None = None,
    limit: int = Query(200, ge=1, le=1000),
):
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    return db.scalars(stmt).all()


@router.get("/corp-ip/{irn}", response_model=s.CorpRecordOut)
def corp_lookup(irn: str):
    record = get_corp_ip_link().lookup(irn)
    if record is None:
        raise HTTPException(status_code=404, detail=f"{irn} not found in corporate IPMS")
    return s.CorpRecordOut(
        irn=record.irn,
        title=record.title,
        application_numbers=list(record.application_numbers),
        decision_status=record.decision_status,
    )


@router.post("/mismatches/{mismatch_id}/resolve", response_model=s.MismatchOut)
def resolve_mismatch(mismatch_id: int, db: DB, user: CurrentUser):
    """A person has reviewed this difference. Does not change the invention's data."""
    mismatch = get_or_404(db, CorpMismatch, mismatch_id)
    if not mismatch.resolved:
        mismatch.resolved = True
        mismatch.resolved_by_id = user.id
        mismatch.resolved_at = utcnow()
        db.commit()
    return mismatch
