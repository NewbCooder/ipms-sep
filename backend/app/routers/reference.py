"""Releases, users, the signed-in user, corporate IPMS lookup and mismatch review.
(The full audit log is in the admin area.)"""

import os

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from .. import schemas as s
from ..corpip import get_corp_ip_link
from ..deps import CurrentUser, DB, get_or_404, require
from ..enums import Permission as P
from ..models import CorpMismatch, Release, User, utcnow
from ..sync.capture import share_review

router = APIRouter(prefix="/api", tags=["reference"])


@router.get("/health")
def health():
    # The process id lets the desktop launcher restart a server started before an update.
    return {"status": "ok", "pid": os.getpid()}


@router.get("/releases", response_model=list[s.ReleaseOut])
def list_releases(db: DB):
    return db.scalars(select(Release).where(Release.is_active).order_by(Release.sort_order)).all()


@router.get("/users", response_model=list[s.UserOut])
def list_users(db: DB):
    return db.scalars(select(User).order_by(User.username)).all()


@router.get("/me", response_model=s.MeOut)
def me(user: CurrentUser):
    """Who is signed in, and what they may do (the screens use this to hide what they can't)."""
    return user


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


@router.post("/mismatches/{mismatch_id}/resolve", dependencies=[require(P.CORP_CHECK)], response_model=s.MismatchOut)
def resolve_mismatch(mismatch_id: int, db: DB, user: CurrentUser):
    """A person has reviewed this difference. Does not change the invention's data."""
    mismatch = get_or_404(db, CorpMismatch, mismatch_id)
    if not mismatch.resolved:
        mismatch.resolved = True
        mismatch.resolved_by_id = user.id
        mismatch.resolved_at = utcnow()
        share_review(db, mismatch, keep_local=True)
        db.commit()
    return mismatch
