"""Inventions and everything that hangs off them: families, patents, numbers,
release mappings, ETSI declarations, contribution links and the corporate check."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select

from .. import schemas as s
from ..corpip import get_corp_ip_link
from ..corpip.sync import check_invention
from ..deps import apply_update, CurrentUser, DB, get_or_404, require
from ..enums import Permission as P
from ..enums import IRNSource
from ..queries import PortfolioFilters, portfolio_query
from ..models import (
    Attachment,
    AuditLog,
    Contribution,
    ETSIDeclaration,
    FamilyNumber,
    Invention,
    Patent,
    PatentFamily,
    Release,
    ReleaseMapping,
)
from ..related import apply_related_disclosure, relink_to
from ..rules import ensure_can_declare, ensure_declarations_stay_valid
from ..storage import delete_stored

router = APIRouter(prefix="/api", tags=["inventions"])


# --- Inventions -------------------------------------------------------------


@router.get("/inventions", response_model=list[s.InventionSummary])
def list_inventions(db: DB, filters: Annotated[PortfolioFilters, Depends()]):
    """Portfolio view."""
    return db.scalars(portfolio_query(filters)).all()


def _clean_names(names: list[str] | None) -> list[str] | None:
    if names is None:
        return None
    return list(dict.fromkeys(" ".join(n.split()) for n in names if n and n.strip()))


@router.post("/inventions", dependencies=[require(P.INVENTIONS_CREATE)], response_model=s.InventionDetail, status_code=201)
def create_invention(body: s.InventionCreate, db: DB, user: CurrentUser):
    body.inventors = _clean_names(body.inventors)
    inv = Invention(**body.model_dump(), irn_source=IRNSource.MANUAL, irn_verified=False)
    if inv.owner_id is None:
        inv.owner_id = user.id
    db.add(inv)
    db.flush()
    apply_related_disclosure(db, inv)
    relink_to(db, inv)
    db.commit()
    db.refresh(inv)
    return inv


@router.get("/inventions/{invention_id}", response_model=s.InventionDetail)
def get_invention(invention_id: int, db: DB):
    return get_or_404(db, Invention, invention_id)


@router.get("/inventions/{invention_id}/history", response_model=list[s.AuditOut])
def invention_history(invention_id: int, db: DB, limit: int = Query(500, ge=1, le=2000)):
    """Every audited change to this invention and its records, newest first (deleted records included)."""
    get_or_404(db, Invention, invention_id)
    stmt = (
        select(AuditLog)
        .where(AuditLog.invention_id == invention_id)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    return db.scalars(stmt).all()


@router.patch("/inventions/{invention_id}", dependencies=[require(P.IDEA_EDIT)], response_model=s.InventionDetail)
def update_invention(invention_id: int, body: s.InventionUpdate, db: DB):
    inv = get_or_404(db, Invention, invention_id)
    old_irn = inv.irn_value
    if "inventors" in body.model_fields_set:
        body.inventors = _clean_names(body.inventors) or []
    apply_update(inv, body)
    if inv.irn_value != old_irn:
        # A typed IRN is unverified until the next corporate check.
        inv.irn_source = IRNSource.MANUAL
        inv.irn_verified = False
    apply_related_disclosure(db, inv)
    if inv.irn_value != old_irn:
        relink_to(db, inv)
    db.commit()
    db.refresh(inv)
    return inv


@router.delete("/inventions/{invention_id}", dependencies=[require(P.INVENTIONS_DELETE)], status_code=204)
def delete_invention(invention_id: int, db: DB):
    inv = get_or_404(db, Invention, invention_id)
    files = [a.stored_name for a in inv.attachments]
    db.delete(inv)
    db.commit()
    delete_stored(files)  # only after the database change succeeded
    return Response(status_code=204)


# --- Patent families, patents, numbers --------------------------------------------


@router.post("/inventions/{invention_id}/families", dependencies=[require(P.IDEA_EDIT)], response_model=s.FamilyOut, status_code=201)
def create_family(invention_id: int, body: s.FamilyIn, db: DB):
    inv = get_or_404(db, Invention, invention_id)
    family = PatentFamily(**body.model_dump())
    inv.families.append(family)
    db.commit()
    return family


@router.patch("/families/{family_id}", dependencies=[require(P.IDEA_EDIT)], response_model=s.FamilyOut)
def update_family(family_id: int, body: s.FamilyUpdate, db: DB):
    family = get_or_404(db, PatentFamily, family_id)
    apply_update(family, body)
    db.commit()
    return family


@router.delete("/families/{family_id}", dependencies=[require(P.IDEA_EDIT)], status_code=204)
def delete_family(family_id: int, db: DB):
    db.delete(get_or_404(db, PatentFamily, family_id))
    db.commit()
    return Response(status_code=204)


@router.post("/families/{family_id}/patents", dependencies=[require(P.IDEA_EDIT)], response_model=s.PatentOut, status_code=201)
def create_patent(family_id: int, body: s.PatentIn, db: DB):
    family = get_or_404(db, PatentFamily, family_id)
    patent = Patent(**body.model_dump())
    family.patents.append(patent)
    db.commit()
    return patent


@router.patch("/patents/{patent_id}", dependencies=[require(P.IDEA_EDIT)], response_model=s.PatentOut)
def update_patent(patent_id: int, body: s.PatentUpdate, db: DB):
    patent = get_or_404(db, Patent, patent_id)
    apply_update(patent, body)
    db.commit()
    return patent


@router.delete("/patents/{patent_id}", dependencies=[require(P.IDEA_EDIT)], status_code=204)
def delete_patent(patent_id: int, db: DB):
    db.delete(get_or_404(db, Patent, patent_id))
    db.commit()
    return Response(status_code=204)


def _check_patent_in_family(db: DB, patent_id: int | None, family_id: int) -> None:
    if patent_id is None:
        return
    patent = db.get(Patent, patent_id)
    if patent is None or patent.family_id != family_id:
        raise HTTPException(status_code=422, detail="patent_id must be a patent in the same family")


@router.post("/families/{family_id}/numbers", dependencies=[require(P.IDEA_EDIT)], response_model=s.FamilyNumberOut, status_code=201)
def create_family_number(family_id: int, body: s.FamilyNumberIn, db: DB):
    family = get_or_404(db, PatentFamily, family_id)
    _check_patent_in_family(db, body.patent_id, family_id)
    number = FamilyNumber(**body.model_dump())
    family.numbers.append(number)
    db.commit()
    return number


@router.patch("/family-numbers/{number_id}", dependencies=[require(P.IDEA_EDIT)], response_model=s.FamilyNumberOut)
def update_family_number(number_id: int, body: s.FamilyNumberUpdate, db: DB):
    number = get_or_404(db, FamilyNumber, number_id)
    if "patent_id" in body.model_fields_set:
        _check_patent_in_family(db, body.patent_id, number.family_id)
    apply_update(number, body)
    db.commit()
    return number


@router.delete("/family-numbers/{number_id}", dependencies=[require(P.IDEA_EDIT)], status_code=204)
def delete_family_number(number_id: int, db: DB):
    db.delete(get_or_404(db, FamilyNumber, number_id))
    db.commit()
    return Response(status_code=204)


# --- Contribution links -------------------------------------------------------


@router.post("/inventions/{invention_id}/contributions", dependencies=[require(P.CONTRIBUTIONS_EDIT)], response_model=s.ContributionOut)
def add_contribution_by_number(invention_id: int, body: s.AddContributionByNumber, db: DB, user: CurrentUser):
    """Type a TDoc number: links the TDoc if it exists (any letter case), otherwise creates it."""
    inv = get_or_404(db, Invention, invention_id)
    number = body.tdoc_number.strip()
    if not number:
        raise HTTPException(status_code=422, detail="Enter a TDoc number.")
    contribution = db.scalar(select(Contribution).where(func.upper(Contribution.tdoc_number) == number.upper()))
    if contribution is None:
        contribution = Contribution(tdoc_number=number, owner_id=user.id)
        db.add(contribution)
    if contribution not in inv.contributions:
        inv.contributions.append(contribution)
    db.commit()
    return contribution


@router.put("/inventions/{invention_id}/contributions/{contribution_id}", dependencies=[require(P.CONTRIBUTIONS_EDIT)], status_code=204)
def link_contribution(invention_id: int, contribution_id: int, db: DB):
    inv = get_or_404(db, Invention, invention_id)
    contribution = get_or_404(db, Contribution, contribution_id)
    if contribution not in inv.contributions:
        inv.contributions.append(contribution)
        db.commit()
    return Response(status_code=204)


@router.delete("/inventions/{invention_id}/contributions/{contribution_id}", dependencies=[require(P.CONTRIBUTIONS_EDIT)], status_code=204)
def unlink_contribution(invention_id: int, contribution_id: int, db: DB):
    inv = get_or_404(db, Invention, invention_id)
    contribution = get_or_404(db, Contribution, contribution_id)
    if contribution in inv.contributions:
        inv.contributions.remove(contribution)
        db.commit()
    return Response(status_code=204)


# --- Release mappings (SEP assessment) -----------------------------------------


def _attachments_of(db: DB, ids: list[int], invention_id: int) -> list[Attachment]:
    """Look up attachments, insisting they belong to this invention."""
    found = []
    for attachment_id in dict.fromkeys(ids):
        attachment = db.get(Attachment, attachment_id)
        if attachment is None or attachment.invention_id != invention_id:
            raise HTTPException(status_code=422, detail="Attached files must belong to this invention.")
        found.append(attachment)
    return found


@router.post("/inventions/{invention_id}/release-mappings", dependencies=[require(P.STANDARDIZATION_EDIT)], response_model=s.ReleaseMappingOut, status_code=201)
def create_release_mapping(invention_id: int, body: s.ReleaseMappingIn, db: DB):
    inv = get_or_404(db, Invention, invention_id)
    get_or_404(db, Release, body.release_id)
    if body.claim_chart_attachment_id is not None:
        _attachments_of(db, [body.claim_chart_attachment_id], inv.id)
    mapping = ReleaseMapping(**body.model_dump())
    inv.release_mappings.append(mapping)
    db.commit()
    return mapping


@router.patch("/release-mappings/{mapping_id}", dependencies=[require(P.STANDARDIZATION_EDIT)], response_model=s.ReleaseMappingOut)
def update_release_mapping(mapping_id: int, body: s.ReleaseMappingUpdate, db: DB):
    mapping = get_or_404(db, ReleaseMapping, mapping_id)
    if body.release_id is not None:
        get_or_404(db, Release, body.release_id)
    if body.claim_chart_attachment_id is not None:
        _attachments_of(db, [body.claim_chart_attachment_id], mapping.invention_id)
    apply_update(mapping, body)
    ensure_declarations_stay_valid(mapping.invention)
    db.commit()
    return mapping


@router.delete("/release-mappings/{mapping_id}", dependencies=[require(P.STANDARDIZATION_EDIT)], status_code=204)
def delete_release_mapping(mapping_id: int, db: DB):
    mapping = get_or_404(db, ReleaseMapping, mapping_id)
    ensure_declarations_stay_valid(mapping.invention, removed_mapping_id=mapping.id)
    db.delete(mapping)
    db.commit()
    return Response(status_code=204)


# --- ETSI declarations --------------------------------------------------------


@router.post(
    "/inventions/{invention_id}/etsi-declarations",
    dependencies=[require(P.ETSI_EDIT)],
    response_model=s.ETSIDeclarationOut,
    status_code=201,
)
def create_etsi_declaration(invention_id: int, body: s.ETSIDeclarationIn, db: DB):
    inv = get_or_404(db, Invention, invention_id)
    ensure_can_declare(inv)
    declaration = ETSIDeclaration(**body.model_dump(exclude={"attachment_ids"}))
    declaration.attachments = _attachments_of(db, body.attachment_ids, inv.id)
    inv.etsi_declarations.append(declaration)
    db.commit()
    return declaration


@router.patch("/etsi-declarations/{declaration_id}", dependencies=[require(P.ETSI_EDIT)], response_model=s.ETSIDeclarationOut)
def update_etsi_declaration(declaration_id: int, body: s.ETSIDeclarationUpdate, db: DB):
    declaration = get_or_404(db, ETSIDeclaration, declaration_id)
    changes = body.model_dump(exclude_unset=True)
    attachment_ids = changes.pop("attachment_ids", None)
    for key, value in changes.items():
        setattr(declaration, key, value)
    if "attachment_ids" in body.model_fields_set:
        declaration.attachments = _attachments_of(db, attachment_ids or [], declaration.invention_id)
    db.commit()
    return declaration


@router.delete("/etsi-declarations/{declaration_id}", dependencies=[require(P.ETSI_EDIT)], status_code=204)
def delete_etsi_declaration(declaration_id: int, db: DB):
    db.delete(get_or_404(db, ETSIDeclaration, declaration_id))
    db.commit()
    return Response(status_code=204)


# --- Corporate IPMS check -------------------------------------------------------


@router.post("/inventions/{invention_id}/corp-check", dependencies=[require(P.CORP_CHECK)], response_model=s.CorpCheckOut)
def corp_check(invention_id: int, db: DB):
    """Compare with corporate IPMS and flag differences. Never overwrites local data."""
    inv = get_or_404(db, Invention, invention_id)
    if not inv.irn_value:
        raise HTTPException(status_code=400, detail="No Internal Reference Number yet (IRN pending).")
    result = check_invention(inv, get_corp_ip_link())
    db.commit()
    return s.CorpCheckOut(found=result.found, verified=inv.irn_verified, open_mismatches=inv.open_mismatches)
