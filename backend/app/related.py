"""'Related to an existing disclosure' — validation and automatic linking."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Invention


def apply_related_disclosure(db: Session, inv: Invention) -> None:
    """Validate the related-disclosure answer and link to a matching invention if there is one."""
    if not inv.related_to_existing:
        inv.related_disclosure_number = None
        inv.what_is_new = None
        inv.related_invention_id = None
        return

    missing = [
        label
        for label, value in (
            ("the existing disclosure number", inv.related_disclosure_number),
            ("what is new", inv.what_is_new),
        )
        if not value
    ]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Related to an existing disclosure: please fill in {' and '.join(missing)}.",
        )
    if inv.irn_value and inv.related_disclosure_number == inv.irn_value:
        raise HTTPException(status_code=422, detail="An invention can't build on its own reference number.")

    match = db.scalar(
        select(Invention).where(
            Invention.irn_value == inv.related_disclosure_number,
            Invention.id != inv.id,
        )
    )
    inv.related_invention_id = match.id if match else None


def relink_to(db: Session, inv: Invention) -> None:
    """After inv's reference number changes, update which inventions point at it."""
    for other in db.scalars(select(Invention).where(Invention.related_invention_id == inv.id)):
        if other.related_disclosure_number != inv.irn_value:
            other.related_invention_id = None
    if inv.irn_value:
        for other in db.scalars(
            select(Invention).where(
                Invention.related_to_existing,
                Invention.related_disclosure_number == inv.irn_value,
                Invention.id != inv.id,
            )
        ):
            other.related_invention_id = inv.id
