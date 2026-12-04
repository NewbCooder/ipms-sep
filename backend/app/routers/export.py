"""Excel downloads: the (filtered) portfolio, or one invention. Every export is audited."""

import json
import re
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..deps import CurrentUser, DB, get_or_404, require
from ..enums import Permission as P
from ..enums import AuditAction
from ..export import build_workbook
from ..models import AuditLog, FilingNote, Invention, Patent, PatentFamily, User, utcnow
from ..queries import PortfolioFilters, portfolio_query

router = APIRouter(prefix="/api", tags=["export"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text)


def _xlsx_response(content: bytes, filename: str) -> Response:
    return Response(
        content=content,
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _audit_export(db: DB, user: User, invention_id: int | None, details: dict) -> None:
    db.add(
        AuditLog(
            timestamp=utcnow(),
            user_id=user.id,
            entity_type="Export",
            entity_id=invention_id or 0,
            invention_id=invention_id,
            action=AuditAction.EXPORT,
            field="excel",
            new_value=json.dumps(details),
        )
    )
    db.commit()


def _users(db: DB) -> dict[int, str]:
    return {u.id: u.display_name for u in db.scalars(select(User))}


@router.get("/export.xlsx", dependencies=[require(P.EXPORT)])
def export_portfolio(db: DB, user: CurrentUser, filters: Annotated[PortfolioFilters, Depends()]):
    """The portfolio as Excel, with exactly the same filters as the list view."""
    # Loaded in a few queries rather than one per record: a full export touches everything.
    stmt = portfolio_query(filters).options(
        selectinload(Invention.notes).selectinload(FilingNote.patent),
        selectinload(Invention.families).selectinload(PatentFamily.patents).selectinload(Patent.family),
        selectinload(Invention.families).selectinload(PatentFamily.numbers),
        selectinload(Invention.attachments),
        selectinload(Invention.contributions),
    )
    inventions = list(db.scalars(stmt).all())
    active = filters.active()
    content = build_workbook(
        inventions,
        _users(db),
        exported_by=user.display_name,
        scope="Filtered portfolio" if active else "All inventions",
        filters=active,
    )
    _audit_export(db, user, None, {"filters": active, "inventions": len(inventions)})
    return _xlsx_response(content, f"IPMS-SEP_export_{utcnow():%Y-%m-%d}.xlsx")


@router.get("/inventions/{invention_id}/export.xlsx", dependencies=[require(P.EXPORT)])
def export_invention(invention_id: int, db: DB, user: CurrentUser):
    inv = get_or_404(db, Invention, invention_id)
    content = build_workbook(
        [inv],
        _users(db),
        exported_by=user.display_name,
        scope=f"Single record: {inv.irn_display}",
        filters={},
    )
    _audit_export(db, user, inv.id, {"record": inv.irn_display})
    return _xlsx_response(content, f"IPMS-SEP_{_safe(inv.irn_display)}_{utcnow():%Y-%m-%d}.xlsx")
