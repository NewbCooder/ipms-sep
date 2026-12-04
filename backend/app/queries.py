"""The portfolio filters, shared by the list view and the Excel export so they always agree."""

from dataclasses import asdict, dataclass

from fastapi import Query
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.orm import selectinload

from .enums import CandidateSEP, DecisionStatus
from .models import Invention, Patent, PatentFamily, Release, ReleaseMapping


@dataclass
class PortfolioFilters:
    decision_status: DecisionStatus | None = Query(None)
    release: str | None = Query(None)
    candidate_sep: CandidateSEP | None = Query(None)
    declared: bool | None = Query(None)
    owner_id: int | None = Query(None)
    assignee_id: int | None = Query(None)
    q: str | None = Query(None)

    def active(self) -> dict:
        """Only the filters that were actually set (for the export's About sheet and audit log)."""
        return {k: (v.value if hasattr(v, "value") else v) for k, v in asdict(self).items() if v not in (None, "")}


def portfolio_query(f: PortfolioFilters) -> Select:
    """`release` and `candidate_sep` together must match the same release mapping."""
    stmt = (
        select(Invention)
        .options(
            selectinload(Invention.release_mappings).selectinload(ReleaseMapping.release),
            selectinload(Invention.etsi_declarations),
            selectinload(Invention.mismatches),
            selectinload(Invention.open_action_items),
        )
        .order_by(Invention.id)
    )
    if f.decision_status:
        stmt = stmt.where(Invention.decision_status == f.decision_status)
    if f.owner_id is not None:
        stmt = stmt.where(Invention.owner_id == f.owner_id)
    if f.assignee_id is not None:
        stmt = stmt.where(Invention.assignee_id == f.assignee_id)

    mapping_conds = []
    if f.release:
        mapping_conds.append(ReleaseMapping.release.has(Release.code == f.release))
    if f.candidate_sep:
        mapping_conds.append(ReleaseMapping.candidate_sep == f.candidate_sep)
    if mapping_conds:
        stmt = stmt.where(Invention.release_mappings.any(and_(*mapping_conds)))

    if f.declared is not None:
        has_decl = Invention.etsi_declarations.any()
        stmt = stmt.where(has_decl if f.declared else ~has_decl)
    if f.q and f.q.strip():
        like = f"%{f.q.strip()}%"
        stmt = stmt.where(or_(
            Invention.title.ilike(like),
            Invention.irn_value.ilike(like),
            Invention.additional_reference.ilike(like),
            Invention.lead_inventor.ilike(like),
            Invention.families.any(PatentFamily.family_number.ilike(like)),
            Invention.families.any(PatentFamily.patents.any(or_(
                Patent.internal_file_number.ilike(like), Patent.application_number.ilike(like),
            ))),
        ))
    return stmt
