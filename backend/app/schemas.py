"""Request and response shapes for the API."""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from .enums import (
    AttachmentKind,
    AuditAction,
    CandidateSEP,
    DeclarationScope,
    DecisionStatus,
    FamilyNumberKind,
    IRNSource,
    MappingType,
    PatentStatus,
)


def _blank_to_none(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


OptStr = Annotated[str | None, BeforeValidator(_blank_to_none)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Reference --------------------------------------------------------------


class UserOut(ORM):
    id: int
    username: str
    display_name: str


class ReleaseOut(ORM):
    id: int
    code: str
    name: str
    sort_order: int


# --- Patents ------------------------------------------------------------------


class PatentIn(BaseModel):
    office: str = Field(min_length=2, max_length=10)
    kind: OptStr = None
    filing_date: date | None = None
    status: PatentStatus = PatentStatus.PENDING


class PatentUpdate(BaseModel):
    office: str | None = Field(None, min_length=2, max_length=10)
    kind: OptStr = None
    filing_date: date | None = None
    status: PatentStatus | None = None


class PatentOut(ORM):
    id: int
    office: str
    kind: str | None
    filing_date: date | None
    status: PatentStatus


class FamilyNumberIn(BaseModel):
    kind: FamilyNumberKind
    number: str = Field(min_length=1, max_length=50)
    office: OptStr = None
    number_date: date | None = None
    patent_id: int | None = None


class FamilyNumberUpdate(BaseModel):
    kind: FamilyNumberKind | None = None
    number: str | None = Field(None, min_length=1, max_length=50)
    office: OptStr = None
    number_date: date | None = None
    patent_id: int | None = None


class FamilyNumberOut(ORM):
    id: int
    kind: FamilyNumberKind
    number: str
    office: str | None
    number_date: date | None
    patent_id: int | None


class FamilyIn(BaseModel):
    application_number: OptStr = None
    filing_date: date | None = None
    notes: OptStr = None


class FamilyUpdate(FamilyIn):
    pass


class FamilyOut(ORM):
    id: int
    application_number: str | None
    filing_date: date | None
    notes: str | None
    patents: list[PatentOut]
    numbers: list[FamilyNumberOut]


# --- Standardization ----------------------------------------------------------


class ContributionIn(BaseModel):
    tdoc_number: str = Field(min_length=1, max_length=30)
    title: OptStr = None
    working_group: OptStr = None
    meeting: OptStr = None
    status: OptStr = None
    owner_id: int | None = None
    assignee_id: int | None = None


class ContributionUpdate(BaseModel):
    tdoc_number: str | None = Field(None, min_length=1, max_length=30)
    title: OptStr = None
    working_group: OptStr = None
    meeting: OptStr = None
    status: OptStr = None
    owner_id: int | None = None
    assignee_id: int | None = None


class ChangeRequestBrief(ORM):
    id: int
    cr_number: str
    spec_number: str


class AddContributionByNumber(BaseModel):
    tdoc_number: str = Field(min_length=1, max_length=30)


class ContributionOut(ORM):
    id: int
    tdoc_number: str
    title: str | None
    working_group: str | None
    meeting: str | None
    status: str | None
    owner_id: int | None
    assignee_id: int | None
    change_request_ids: list[int]
    change_requests: list[ChangeRequestBrief]


class ChangeRequestIn(BaseModel):
    cr_number: str = Field(min_length=1, max_length=20)
    spec_number: str = Field(min_length=1, max_length=20)
    release_id: int | None = None
    title: OptStr = None
    status: OptStr = None
    owner_id: int | None = None
    assignee_id: int | None = None


class ChangeRequestUpdate(BaseModel):
    cr_number: str | None = Field(None, min_length=1, max_length=20)
    spec_number: str | None = Field(None, min_length=1, max_length=20)
    release_id: int | None = None
    title: OptStr = None
    status: OptStr = None
    owner_id: int | None = None
    assignee_id: int | None = None


class ChangeRequestOut(ORM):
    id: int
    cr_number: str
    spec_number: str
    release: ReleaseOut | None
    title: str | None
    status: str | None
    owner_id: int | None
    assignee_id: int | None
    contribution_ids: list[int]


# --- SEP assessment and ETSI ------------------------------------------------


class ReleaseMappingIn(BaseModel):
    release_id: int
    candidate_sep: CandidateSEP = CandidateSEP.NOT_YET_EVALUATED
    mapping_type: MappingType | None = None
    ts_number: OptStr = None
    ts_version: OptStr = None
    clause: OptStr = None
    claim_chart_ref: OptStr = None
    claim_chart_attachment_id: int | None = None
    assessment_notes: OptStr = None
    change_request_id: int | None = None


class ReleaseMappingUpdate(BaseModel):
    release_id: int | None = None
    candidate_sep: CandidateSEP | None = None
    mapping_type: MappingType | None = None
    ts_number: OptStr = None
    ts_version: OptStr = None
    clause: OptStr = None
    claim_chart_ref: OptStr = None
    claim_chart_attachment_id: int | None = None
    assessment_notes: OptStr = None
    change_request_id: int | None = None


class ReleaseMappingOut(ORM):
    id: int
    release: ReleaseOut
    candidate_sep: CandidateSEP
    mapping_type: MappingType | None
    ts_number: str | None
    ts_version: str | None
    clause: str | None
    claim_chart_ref: str | None
    claim_chart_attachment_id: int | None
    assessment_notes: str | None
    change_request_id: int | None
    change_request: ChangeRequestBrief | None


class ETSIDeclarationIn(BaseModel):
    declaration_number: OptStr = None
    declaration_date: date | None = None
    frand_commitment: bool = False
    scope: DeclarationScope = DeclarationScope.NOT_REPORTED
    relevant_specs: list[str] = []
    documents: list[str] = []
    attachment_ids: list[int] = []


class ETSIDeclarationUpdate(BaseModel):
    declaration_number: OptStr = None
    declaration_date: date | None = None
    frand_commitment: bool | None = None
    scope: DeclarationScope | None = None
    relevant_specs: list[str] | None = None
    documents: list[str] | None = None
    attachment_ids: list[int] | None = None


class ETSIDeclarationOut(ORM):
    id: int
    declaration_number: str | None
    declaration_date: date | None
    frand_commitment: bool
    scope: DeclarationScope
    relevant_specs: list[str]
    documents: list[str]
    attachment_ids: list[int]


# --- Attachments ----------------------------------------------------------------


class AttachmentOut(ORM):
    id: int
    kind: AttachmentKind
    filename: str
    content_type: str
    size_bytes: int
    note: str | None
    uploaded_by_id: int | None
    created_at: datetime


class AttachmentUpdate(BaseModel):
    kind: AttachmentKind | None = None
    note: OptStr = None


# --- Inventions -------------------------------------------------------------


class InventionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: OptStr = None
    decision_status: DecisionStatus = DecisionStatus.UNDER_REVIEW
    irn_value: OptStr = None
    owner_id: int | None = None
    assignee_id: int | None = None
    related_to_existing: bool = False
    related_disclosure_number: OptStr = None
    what_is_new: OptStr = None


class InventionUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    description: OptStr = None
    decision_status: DecisionStatus | None = None
    irn_value: OptStr = None
    owner_id: int | None = None
    assignee_id: int | None = None
    related_to_existing: bool | None = None
    related_disclosure_number: OptStr = None
    what_is_new: OptStr = None


class InventionRef(ORM):
    id: int
    irn_display: str
    title: str


class MismatchOut(ORM):
    id: int
    field: str
    local_value: str | None
    corporate_value: str | None
    detected_at: datetime
    resolved: bool
    resolved_at: datetime | None


class InventionSummary(ORM):
    """One row of the portfolio view."""

    id: int
    irn_display: str
    irn_value: str | None
    irn_source: IRNSource
    irn_verified: bool
    title: str
    decision_status: DecisionStatus
    owner_id: int | None
    assignee_id: int | None
    release_codes: list[str]
    has_candidate_sep: bool
    is_declared: bool
    open_mismatch_count: int
    updated_at: datetime


class InventionDetail(InventionSummary):
    description: str | None
    related_to_existing: bool
    related_disclosure_number: str | None
    what_is_new: str | None
    related_invention: InventionRef | None
    later_disclosures: list[InventionRef]
    attachments: list[AttachmentOut]
    families: list[FamilyOut]
    contributions: list[ContributionOut]
    release_mappings: list[ReleaseMappingOut]
    etsi_declarations: list[ETSIDeclarationOut]
    open_mismatches: list[MismatchOut]


# --- Audit and corporate IPMS ---------------------------------------------------


class AuditOut(ORM):
    id: int
    timestamp: datetime
    user_id: int | None
    entity_type: str
    entity_id: int
    invention_id: int | None
    action: AuditAction
    field: str | None
    old_value: str | None
    new_value: str | None


class CorpCheckOut(BaseModel):
    found: bool
    verified: bool
    open_mismatches: list[MismatchOut]


class CorpRecordOut(BaseModel):
    irn: str
    title: str
    application_numbers: list[str]
    decision_status: str | None
