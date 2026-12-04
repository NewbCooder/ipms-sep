"""Which records are shared between PCs, and how they refer to each other.

Shared records carry a global id (``uid``). References between them travel as uids,
releases as their code and users as their username: local ids differ from PC to PC.
"""

from sqlalchemy import Column, Table

from ..models import (
    Attachment,
    ChangeRequest,
    Contribution,
    ETSIDeclaration,
    FamilyNumber,
    FilingNote,
    Invention,
    Patent,
    PatentFamily,
    ReleaseMapping,
    contribution_change_requests,
    declaration_attachments,
    invention_contributions,
)

# Parents before children (used when giving existing records their global id).
SYNCED = (Invention, PatentFamily, Patent, FamilyNumber, Contribution, ChangeRequest, ReleaseMapping,
          ETSIDeclaration, Attachment, FilingNote)
BY_NAME = {m.__name__: m for m in SYNCED}
BY_TABLE = {m.__tablename__: m for m in SYNCED}

# Many-to-many links: table -> (model a, column a, model b, column b)
LINKS: dict[str, tuple[type, str, type, str]] = {
    invention_contributions.name: (Invention, "invention_id", Contribution, "contribution_id"),
    declaration_attachments.name: (ETSIDeclaration, "declaration_id", Attachment, "attachment_id"),
    contribution_change_requests.name: (Contribution, "contribution_id", ChangeRequest, "change_request_id"),
}
LINK_TABLES: dict[str, Table] = {t.name: t for t in (invention_contributions, declaration_attachments,
                                                      contribution_change_requests)}

# Unique business keys: a record created on two PCs before they synced is the same record.
NATURAL_KEYS: dict[type, tuple[str, ...]] = {
    Invention: ("irn_value",),
    PatentFamily: ("family_number",),
    Patent: ("internal_file_number",),
    Contribution: ("tdoc_number",),
    ChangeRequest: ("spec_number", "cr_number"),
}

NOT_SHARED_FIELDS = {"id", "uid", "created_at", "updated_at"}


def columns(model) -> list[Column]:
    return [c for c in model.__table__.columns if c.key not in NOT_SHARED_FIELDS]


def fk_target(column: Column) -> str | None:
    """'user', 'release', a shared model's name, or None for a plain value."""
    for fk in column.foreign_keys:
        table = fk.column.table.name
        if table == "users":
            return "user"
        if table == "releases":
            return "release"
        if table in BY_TABLE:
            return BY_TABLE[table].__name__
        return "other"
    return None


def invention_id_of(obj) -> int | None:
    if isinstance(obj, Invention):
        return obj.id
    if getattr(obj, "invention_id", None) is not None:
        return obj.invention_id
    family = getattr(obj, "family", None)
    return family.invention_id if family is not None else None
