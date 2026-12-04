"""Sharing with the other PCs: status, and "sync now"."""

from fastapi import APIRouter

from .. import schemas as s
from .. import sync
from ..db import SessionLocal
from ..sync.service import configured_folder
from ..deps import ANY_SIGNED_IN_USER, CurrentUser

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.get("/status", response_model=s.SyncStatusOut)
def sync_status(_user: CurrentUser):
    return sync.status().as_dict()


@router.post("/now", dependencies=[ANY_SIGNED_IN_USER], response_model=s.SyncStatusOut)
def sync_now():
    """Exchange changes with the shared folder right away (it also happens every minute)."""
    return sync.run_pass(SessionLocal, configured_folder()).as_dict()
