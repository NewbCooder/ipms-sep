"""Database tables for the full traceability chain.

Invention -> PatentFamily -> Patent (one per jurisdiction)
Invention <-> Contribution (TDoc) <-> ChangeRequest     (both many-to-many)
Invention -> ReleaseMapping (optionally pointing at a CR) and ETSIDeclaration
"""

from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Column, Date, DateTime, ForeignKey, Index, String, Table, Text, UniqueConstraint
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .enums import (
    ActionOwner,
    ActionStatus,
    AttachmentKind,
    AuditAction,
    CandidateSEP,
    DeclarationScope,
    DecisionStatus,
    FamilyNumberKind,
    IRNSource,
    MappingType,
    MismatchSource,
    NoteSource,
    PatentStatus,
    Permission,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enum_type(enum_cls) -> SAEnum:
    """Store enums as their plain string values (portable across SQLite and Postgres)."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=32,
        validate_strings=True,
        values_callable=lambda e: [m.value for m in e],
    )


class SyncMixin:
    """Records shared between PCs (app/sync): a global id, the same on every copy."""

    uid: Mapped[str | None] = mapped_column(String(36), unique=True, index=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OwnershipMixin:
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


# --- Reference data -------------------------------------------------------


class Role(TimestampMixin, Base):
    """A set of permissions (see enums.Permission). Admin is not a role: it is a flag on the user."""

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    description: Mapped[str | None] = mapped_column(String(300))
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False)


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))

    # Sign-in. No password = cannot sign in until the admin sets one.
    password_hash: Mapped[str | None] = mapped_column(String(300))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Only set from the server command line (python -m app.admin), never from the API.
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    role_id: Mapped[int | None] = mapped_column(ForeignKey("roles.id"))
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    role: Mapped[Role | None] = relationship()

    @property
    def permissions(self) -> list[str]:
        if not self.is_active:
            return []
        if self.is_admin:
            return [p.value for p in Permission]
        return list(self.role.permissions) if self.role else []

    def can(self, permission: str) -> bool:
        return permission in self.permissions

    @property
    def has_password(self) -> bool:
        return bool(self.password_hash)

    @property
    def locked(self) -> bool:
        if self.locked_until is None:
            return False
        until = self.locked_until if self.locked_until.tzinfo else self.locked_until.replace(tzinfo=timezone.utc)
        return until > utcnow()


class UserSession(Base):
    """A signed-in browser. Only a hash of the cookie value is stored."""

    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship()


class Release(Base):
    """3GPP releases. Filled only from app/reference/releases.py."""

    __tablename__ = "releases"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


# --- Many-to-many link tables ---------------------------------------------

invention_contributions = Table(
    "invention_contributions",
    Base.metadata,
    Column("invention_id", ForeignKey("inventions.id", ondelete="CASCADE"), primary_key=True),
    Column("contribution_id", ForeignKey("contributions.id", ondelete="CASCADE"), primary_key=True),
)

declaration_attachments = Table(
    "declaration_attachments",
    Base.metadata,
    Column("declaration_id", ForeignKey("etsi_declarations.id", ondelete="CASCADE"), primary_key=True),
    Column("attachment_id", ForeignKey("attachments.id", ondelete="CASCADE"), primary_key=True),
)

contribution_change_requests = Table(
    "contribution_change_requests",
    Base.metadata,
    Column("contribution_id", ForeignKey("contributions.id", ondelete="CASCADE"), primary_key=True),
    Column("change_request_id", ForeignKey("change_requests.id", ondelete="CASCADE"), primary_key=True),
)


# --- Invention and patents --------------------------------------------------


class Invention(SyncMixin, TimestampMixin, OwnershipMixin, Base):
    __tablename__ = "inventions"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    decision_status: Mapped[DecisionStatus] = mapped_column(
        enum_type(DecisionStatus), default=DecisionStatus.UNDER_REVIEW
    )

    # Internal Reference Number, issued by corporate IPMS. Blank until issued.
    irn_value: Mapped[str | None] = mapped_column(String(50), unique=True)
    irn_source: Mapped[IRNSource] = mapped_column(enum_type(IRNSource), default=IRNSource.MANUAL)
    irn_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    # Any further reference, e.g. a partner's file reference ("PARTNER REF: 2030-001").
    additional_reference: Mapped[str | None] = mapped_column(String(200))

    # From the invention disclosure (IP DBMS). Names as "Last, First".
    inventors: Mapped[list[str]] = mapped_column(JSON, default=list)
    lead_inventor: Mapped[str | None] = mapped_column(String(200))
    # IP DBMS classification labels, kept as exported ("; "-separated).
    csi_labels: Mapped[str | None] = mapped_column(Text)
    tech_cluster_1: Mapped[str | None] = mapped_column(Text)
    tech_cluster_2: Mapped[str | None] = mapped_column(Text)
    tech_cluster_3: Mapped[str | None] = mapped_column(Text)

    # Related to an existing disclosure? If yes: its number (free text) and what is new.
    # related_invention_id is filled automatically when the number matches an IRN in this tool.
    related_to_existing: Mapped[bool] = mapped_column(Boolean, default=False)
    related_disclosure_number: Mapped[str | None] = mapped_column(String(50))
    what_is_new: Mapped[str | None] = mapped_column(Text)
    related_invention_id: Mapped[int | None] = mapped_column(ForeignKey("inventions.id", ondelete="SET NULL"))

    related_invention: Mapped["Invention | None"] = relationship(
        remote_side="Invention.id", back_populates="later_disclosures"
    )
    later_disclosures: Mapped[list["Invention"]] = relationship(
        back_populates="related_invention", order_by="Invention.id"
    )
    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="invention", cascade="all, delete-orphan", order_by="Attachment.id"
    )
    families: Mapped[list["PatentFamily"]] = relationship(
        back_populates="invention", cascade="all, delete-orphan", order_by="PatentFamily.id"
    )
    contributions: Mapped[list["Contribution"]] = relationship(
        secondary=invention_contributions, back_populates="inventions", order_by="Contribution.id"
    )
    release_mappings: Mapped[list["ReleaseMapping"]] = relationship(
        back_populates="invention", cascade="all, delete-orphan", order_by="ReleaseMapping.id"
    )
    etsi_declarations: Mapped[list["ETSIDeclaration"]] = relationship(
        back_populates="invention", cascade="all, delete-orphan", order_by="ETSIDeclaration.id"
    )
    mismatches: Mapped[list["CorpMismatch"]] = relationship(
        back_populates="invention", cascade="all, delete-orphan", order_by="CorpMismatch.id"
    )
    notes: Mapped[list["FilingNote"]] = relationship(
        back_populates="invention", cascade="all, delete-orphan", order_by="FilingNote.id"
    )
    open_action_items: Mapped[list["FilingNote"]] = relationship(
        primaryjoin="and_(FilingNote.invention_id == Invention.id, FilingNote.is_action, "
        "FilingNote.action_status == 'open')",
        viewonly=True,
        order_by="FilingNote.id",
    )

    @property
    def irn_display(self) -> str:
        """The IRN, or the tool's own placeholder for ideas not yet disclosed."""
        if self.irn_value:
            return self.irn_value
        return f"IRN-PENDING-{self.id:05d}" if self.id is not None else "IRN-PENDING"

    @property
    def release_codes(self) -> list[str]:
        orders = {m.release.code: m.release.sort_order for m in self.release_mappings}
        return sorted(orders, key=orders.__getitem__)

    @property
    def has_candidate_sep(self) -> bool:
        return any(m.candidate_sep == CandidateSEP.YES for m in self.release_mappings)

    @property
    def is_declared(self) -> bool:
        return bool(self.etsi_declarations)

    @property
    def open_mismatches(self) -> list["CorpMismatch"]:
        return [m for m in self.mismatches if not m.resolved]

    @property
    def open_mismatch_count(self) -> int:
        return len(self.open_mismatches)

    @property
    def open_ip_team_actions(self) -> int:
        return sum(1 for n in self.open_action_items if n.action_owner == ActionOwner.IP_TEAM)

    @property
    def open_inventor_actions(self) -> int:
        return sum(1 for n in self.open_action_items if n.action_owner == ActionOwner.INVENTOR)


class PatentFamily(SyncMixin, TimestampMixin, Base):
    __tablename__ = "patent_families"

    id: Mapped[int] = mapped_column(primary_key=True)
    invention_id: Mapped[int] = mapped_column(ForeignKey("inventions.id", ondelete="CASCADE"))
    # IP DBMS "Family / Internal file number", e.g. 203000001.
    family_number: Mapped[str | None] = mapped_column(String(30), unique=True)
    # Allocated by the patent office at filing; blank until then.
    application_number: Mapped[str | None] = mapped_column(String(50))
    filing_date: Mapped[date | None] = mapped_column(Date)
    priority_date: Mapped[date | None] = mapped_column(Date)
    # All disclosure numbers the family covers, as exported (usually one).
    disclosure_numbers: Mapped[str | None] = mapped_column(String(300))
    claim_1: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    invention: Mapped[Invention] = relationship(back_populates="families")
    patents: Mapped[list["Patent"]] = relationship(
        back_populates="family", cascade="all, delete-orphan", order_by="Patent.id"
    )
    numbers: Mapped[list["FamilyNumber"]] = relationship(
        back_populates="family", cascade="all, delete-orphan", order_by="FamilyNumber.id"
    )


class Patent(SyncMixin, TimestampMixin, Base):
    """One filing (family member per jurisdiction), with its own status.

    The first filing is the one filed on the family's priority date; every other
    filing in the family is a subsequent filing (PCT, EP, national phases ...).
    """

    __tablename__ = "patents"

    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("patent_families.id", ondelete="CASCADE"))
    # IP DBMS "Internal file number", e.g. 2030P00001 DE. Key for imports.
    internal_file_number: Mapped[str | None] = mapped_column(String(40), unique=True)
    office: Mapped[str] = mapped_column(String(10))  # e.g. EP, US, CN, WO
    kind: Mapped[str | None] = mapped_column(String(30))  # e.g. national, regional, PCT
    title: Mapped[str | None] = mapped_column(String(500))  # title as filed
    application_number: Mapped[str | None] = mapped_column(String(50))
    filing_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[PatentStatus] = mapped_column(enum_type(PatentStatus), default=PatentStatus.PENDING)
    workflow_status: Mapped[str | None] = mapped_column(String(120))  # IP DBMS wording
    additional_reference: Mapped[str | None] = mapped_column(String(200))
    next_annuity: Mapped[str | None] = mapped_column(String(30))
    next_annuity_due: Mapped[date | None] = mapped_column(Date)
    # WCT portfolio sheet: Granted / Priorities / Nationalization / Rest, and its national phase entry date.
    portfolio_category: Mapped[str | None] = mapped_column(String(40))
    national_phase_due: Mapped[date | None] = mapped_column(Date)

    family: Mapped[PatentFamily] = relationship(back_populates="patents")
    notes: Mapped[list["FilingNote"]] = relationship(
        back_populates="patent",
        cascade="all, delete-orphan",
        order_by=lambda: [FilingNote.note_date, FilingNote.id],
    )

    @property
    def filing_role(self) -> str | None:
        """'first' or 'subsequent' (None while the family has no priority date)."""
        priority = self.family.priority_date if self.family else None
        if priority is None:
            return None
        return "first" if self.filing_date == priority else "subsequent"


class FamilyNumber(SyncMixin, TimestampMixin, Base):
    """Publication, grant and national-phase numbers. Many per family."""

    __tablename__ = "family_numbers"

    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("patent_families.id", ondelete="CASCADE"))
    patent_id: Mapped[int | None] = mapped_column(ForeignKey("patents.id", ondelete="SET NULL"))
    kind: Mapped[FamilyNumberKind] = mapped_column(enum_type(FamilyNumberKind))
    number: Mapped[str] = mapped_column(String(50))
    office: Mapped[str | None] = mapped_column(String(10))
    number_date: Mapped[date | None] = mapped_column(Date)

    family: Mapped[PatentFamily] = relationship(back_populates="numbers")
    patent: Mapped["Patent | None"] = relationship()


# --- Standardization --------------------------------------------------------


class Contribution(SyncMixin, TimestampMixin, OwnershipMixin, Base):
    """A 3GPP contribution (TDoc)."""

    __tablename__ = "contributions"

    id: Mapped[int] = mapped_column(primary_key=True)
    tdoc_number: Mapped[str] = mapped_column(String(30), unique=True)
    title: Mapped[str | None] = mapped_column(String(300))  # optional: the number alone is enough
    working_group: Mapped[str | None] = mapped_column(String(20))
    meeting: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str | None] = mapped_column(String(30))

    inventions: Mapped[list[Invention]] = relationship(
        secondary=invention_contributions, back_populates="contributions"
    )
    change_requests: Mapped[list["ChangeRequest"]] = relationship(
        secondary=contribution_change_requests, back_populates="contributions", order_by="ChangeRequest.id"
    )

    @property
    def change_request_ids(self) -> list[int]:
        return [cr.id for cr in self.change_requests]


class ChangeRequest(SyncMixin, TimestampMixin, OwnershipMixin, Base):
    __tablename__ = "change_requests"
    __table_args__ = (UniqueConstraint("spec_number", "cr_number", name="uq_change_requests_spec_cr"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    cr_number: Mapped[str] = mapped_column(String(20))
    spec_number: Mapped[str] = mapped_column(String(20))  # e.g. 38.331
    release_id: Mapped[int | None] = mapped_column(ForeignKey("releases.id"))
    title: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str | None] = mapped_column(String(30))

    release: Mapped[Release | None] = relationship()
    contributions: Mapped[list[Contribution]] = relationship(
        secondary=contribution_change_requests, back_populates="change_requests", order_by="Contribution.id"
    )

    @property
    def contribution_ids(self) -> list[int]:
        return [c.id for c in self.contributions]


# --- SEP assessment and ETSI reporting -------------------------------------


class ReleaseMapping(SyncMixin, TimestampMixin, Base):
    __tablename__ = "release_mappings"

    id: Mapped[int] = mapped_column(primary_key=True)
    invention_id: Mapped[int] = mapped_column(ForeignKey("inventions.id", ondelete="CASCADE"))
    release_id: Mapped[int] = mapped_column(ForeignKey("releases.id"))
    change_request_id: Mapped[int | None] = mapped_column(ForeignKey("change_requests.id", ondelete="SET NULL"))
    candidate_sep: Mapped[CandidateSEP] = mapped_column(
        enum_type(CandidateSEP), default=CandidateSEP.NOT_YET_EVALUATED
    )
    sdo_group: Mapped[str | None] = mapped_column(String(60))  # e.g. 3GPP/RAN2
    work_item: Mapped[str | None] = mapped_column(String(200))  # study/work item, e.g. NR_AIML_air
    mapping_type: Mapped[MappingType | None] = mapped_column(enum_type(MappingType))
    ts_number: Mapped[str | None] = mapped_column(String(20))
    ts_version: Mapped[str | None] = mapped_column(String(20))
    clause: Mapped[str | None] = mapped_column(String(300))
    claim_chart_ref: Mapped[str | None] = mapped_column(String(500))  # file name or link, never the file
    claim_chart_attachment_id: Mapped[int | None] = mapped_column(ForeignKey("attachments.id", ondelete="SET NULL"))
    assessment_notes: Mapped[str | None] = mapped_column(Text)

    invention: Mapped[Invention] = relationship(back_populates="release_mappings")
    release: Mapped[Release] = relationship()
    change_request: Mapped[ChangeRequest | None] = relationship()
    claim_chart_attachment: Mapped["Attachment | None"] = relationship()


class ETSIDeclaration(SyncMixin, TimestampMixin, Base):
    __tablename__ = "etsi_declarations"

    id: Mapped[int] = mapped_column(primary_key=True)
    invention_id: Mapped[int] = mapped_column(ForeignKey("inventions.id", ondelete="CASCADE"))
    declaration_number: Mapped[str | None] = mapped_column(String(50))
    declaration_date: Mapped[date | None] = mapped_column(Date)
    frand_commitment: Mapped[bool] = mapped_column(Boolean, default=False)
    scope: Mapped[DeclarationScope] = mapped_column(
        enum_type(DeclarationScope), default=DeclarationScope.NOT_REPORTED
    )
    relevant_specs: Mapped[list[str]] = mapped_column(JSON, default=list)
    documents: Mapped[list[str]] = mapped_column(JSON, default=list)  # file names or links

    invention: Mapped[Invention] = relationship(back_populates="etsi_declarations")
    attachments: Mapped[list["Attachment"]] = relationship(secondary=declaration_attachments, order_by="Attachment.id")

    @property
    def attachment_ids(self) -> list[int]:
        return [a.id for a in self.attachments]


class Attachment(SyncMixin, TimestampMixin, Base):
    """An uploaded document. The file lives on disk under a random name; this row keeps its details."""

    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    invention_id: Mapped[int] = mapped_column(ForeignKey("inventions.id", ondelete="CASCADE"))
    kind: Mapped[AttachmentKind] = mapped_column(enum_type(AttachmentKind), default=AttachmentKind.OTHER)
    filename: Mapped[str] = mapped_column(String(255))  # original name, shown to users
    stored_name: Mapped[str] = mapped_column(String(64), unique=True)  # random name on disk
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    note: Mapped[str | None] = mapped_column(String(500))
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    invention: Mapped[Invention] = relationship(back_populates="attachments")


# --- Notes and action items ---------------------------------------------------


class FilingNote(SyncMixin, TimestampMixin, Base):
    """A dated remark on an invention, usually on one filing (IP DBMS tasks/time limits).

    Some notes are action items: they then have an owner (IP team or inventor) and
    stay open until someone closes them.
    """

    __tablename__ = "filing_notes"
    __table_args__ = (Index("ix_filing_notes_open_actions", "is_action", "action_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    invention_id: Mapped[int] = mapped_column(ForeignKey("inventions.id", ondelete="CASCADE"), index=True)
    patent_id: Mapped[int | None] = mapped_column(ForeignKey("patents.id", ondelete="CASCADE"), index=True)
    note_date: Mapped[date | None] = mapped_column(Date)
    name: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    source: Mapped[NoteSource] = mapped_column(enum_type(NoteSource), default=NoteSource.MANUAL)
    # Imported notes: hash of name, date and description, so a re-import adds nothing twice.
    fingerprint: Mapped[str | None] = mapped_column(String(64))

    is_action: Mapped[bool] = mapped_column(Boolean, default=False)
    action_owner: Mapped[ActionOwner | None] = mapped_column(enum_type(ActionOwner))
    action_status: Mapped[ActionStatus | None] = mapped_column(enum_type(ActionStatus))
    done_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    invention: Mapped[Invention] = relationship(back_populates="notes")
    patent: Mapped[Patent | None] = relationship(back_populates="notes")


# --- Audit and corporate sync ------------------------------------------------


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_entity", "entity_type", "entity_id"),
        Index("ix_audit_log_invention", "invention_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int]
    # The invention this change belongs to, so its full history (including deleted
    # child records) can be shown in one place. No foreign key: history outlives records.
    invention_id: Mapped[int | None]
    action: Mapped[AuditAction] = mapped_column(enum_type(AuditAction))
    field: Mapped[str | None] = mapped_column(String(100))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)


class CorpMismatch(Base):
    """A difference between what a user entered and corporate IPMS data.

    Flagged for a person to review; local data is never overwritten.
    """

    __tablename__ = "corp_mismatches"

    id: Mapped[int] = mapped_column(primary_key=True)
    invention_id: Mapped[int] = mapped_column(ForeignKey("inventions.id", ondelete="CASCADE"))
    source: Mapped[MismatchSource] = mapped_column(enum_type(MismatchSource), default=MismatchSource.CORP_CHECK)
    # For import differences: which record and attribute the value belongs to, so it can be accepted.
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[int | None]
    attribute: Mapped[str | None] = mapped_column(String(100))
    field: Mapped[str] = mapped_column(String(200))
    local_value: Mapped[str | None] = mapped_column(Text)
    corporate_value: Mapped[str | None] = mapped_column(Text)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    # Empty when the mismatch closed itself because a later check found it fixed.
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    invention: Mapped[Invention] = relationship(back_populates="mismatches")


# --- Sharing between PCs (app/sync) -------------------------------------------------


class SyncState(Base):
    """Small settings of this copy, e.g. its device id."""

    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)


class SyncOutbox(Base):
    """Changes made on this PC, waiting to be written to the shared folder."""

    __tablename__ = "sync_outbox"

    id: Mapped[int] = mapped_column(primary_key=True)
    op: Mapped[str] = mapped_column(Text)  # JSON
    written: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class SyncApplied(Base):
    """Changes from other PCs already applied here (by change id)."""

    __tablename__ = "sync_applied"

    op_id: Mapped[str] = mapped_column(String(36), primary_key=True)


class SyncAlias(Base):
    """Two global ids for the same record (created on two PCs before they synced)."""

    __tablename__ = "sync_aliases"

    uid: Mapped[str] = mapped_column(String(36), primary_key=True)
    target_uid: Mapped[str] = mapped_column(String(36))


class SyncTombstone(Base):
    """Records deleted (here or elsewhere): later changes to them are ignored."""

    __tablename__ = "sync_tombstones"

    uid: Mapped[str] = mapped_column(String(36), primary_key=True)
