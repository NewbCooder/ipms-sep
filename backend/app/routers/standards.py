"""Contributions (TDocs) and change requests, and the links between them."""

from fastapi import APIRouter, Response
from sqlalchemy import or_, select

from .. import schemas as s
from ..deps import apply_update, CurrentUser, DB, get_or_404, require
from ..enums import Permission as P
from ..models import ChangeRequest, Contribution, Release

router = APIRouter(prefix="/api", tags=["standardization"])


# --- Contributions --------------------------------------------------------------


@router.get("/contributions", response_model=list[s.ContributionOut])
def list_contributions(db: DB, q: str | None = None):
    stmt = select(Contribution).order_by(Contribution.id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Contribution.tdoc_number.ilike(like), Contribution.title.ilike(like)))
    return db.scalars(stmt).all()


@router.post("/contributions", dependencies=[require(P.CONTRIBUTIONS_EDIT)], response_model=s.ContributionOut, status_code=201)
def create_contribution(body: s.ContributionIn, db: DB, user: CurrentUser):
    contribution = Contribution(**body.model_dump())
    if contribution.owner_id is None:
        contribution.owner_id = user.id
    db.add(contribution)
    db.commit()
    return contribution


@router.get("/contributions/{contribution_id}", response_model=s.ContributionOut)
def get_contribution(contribution_id: int, db: DB):
    return get_or_404(db, Contribution, contribution_id)


@router.patch("/contributions/{contribution_id}", dependencies=[require(P.CONTRIBUTIONS_EDIT)], response_model=s.ContributionOut)
def update_contribution(contribution_id: int, body: s.ContributionUpdate, db: DB):
    contribution = get_or_404(db, Contribution, contribution_id)
    apply_update(contribution, body)
    db.commit()
    return contribution


@router.delete("/contributions/{contribution_id}", dependencies=[require(P.CONTRIBUTIONS_EDIT)], status_code=204)
def delete_contribution(contribution_id: int, db: DB):
    db.delete(get_or_404(db, Contribution, contribution_id))
    db.commit()
    return Response(status_code=204)


# --- Change requests ------------------------------------------------------------


@router.get("/change-requests", response_model=list[s.ChangeRequestOut])
def list_change_requests(db: DB, spec_number: str | None = None):
    stmt = select(ChangeRequest).order_by(ChangeRequest.id)
    if spec_number:
        stmt = stmt.where(ChangeRequest.spec_number == spec_number.strip())
    return db.scalars(stmt).all()


@router.post("/change-requests", dependencies=[require(P.CONTRIBUTIONS_EDIT)], response_model=s.ChangeRequestOut, status_code=201)
def create_change_request(body: s.ChangeRequestIn, db: DB, user: CurrentUser):
    if body.release_id is not None:
        get_or_404(db, Release, body.release_id)
    cr = ChangeRequest(**body.model_dump())
    if cr.owner_id is None:
        cr.owner_id = user.id
    db.add(cr)
    db.commit()
    return cr


@router.patch("/change-requests/{cr_id}", dependencies=[require(P.CONTRIBUTIONS_EDIT)], response_model=s.ChangeRequestOut)
def update_change_request(cr_id: int, body: s.ChangeRequestUpdate, db: DB):
    cr = get_or_404(db, ChangeRequest, cr_id)
    if body.release_id is not None:
        get_or_404(db, Release, body.release_id)
    apply_update(cr, body)
    db.commit()
    return cr


@router.delete("/change-requests/{cr_id}", dependencies=[require(P.CONTRIBUTIONS_EDIT)], status_code=204)
def delete_change_request(cr_id: int, db: DB):
    db.delete(get_or_404(db, ChangeRequest, cr_id))
    db.commit()
    return Response(status_code=204)


# --- Contribution <-> CR links --------------------------------------------------


@router.put("/contributions/{contribution_id}/change-requests/{cr_id}", dependencies=[require(P.CONTRIBUTIONS_EDIT)], status_code=204)
def link_change_request(contribution_id: int, cr_id: int, db: DB):
    contribution = get_or_404(db, Contribution, contribution_id)
    cr = get_or_404(db, ChangeRequest, cr_id)
    if cr not in contribution.change_requests:
        contribution.change_requests.append(cr)
        db.commit()
    return Response(status_code=204)


@router.delete("/contributions/{contribution_id}/change-requests/{cr_id}", dependencies=[require(P.CONTRIBUTIONS_EDIT)], status_code=204)
def unlink_change_request(contribution_id: int, cr_id: int, db: DB):
    contribution = get_or_404(db, Contribution, contribution_id)
    cr = get_or_404(db, ChangeRequest, cr_id)
    if cr in contribution.change_requests:
        contribution.change_requests.remove(cr)
        db.commit()
    return Response(status_code=204)
