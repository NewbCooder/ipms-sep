from enum import StrEnum


class DecisionStatus(StrEnum):
    FIRST_FILING = "first_filing"
    SUBSEQUENT_FILING = "subsequent_filing"
    UNDER_REVIEW = "under_review"
    GRANTED = "granted"
    DECLINED = "declined"
    ABANDONED = "abandoned"


class IRNSource(StrEnum):
    MANUAL = "manual"
    SYNCED = "synced"


class CandidateSEP(StrEnum):
    """"N/A" is deliberately split into not_essential and not_yet_evaluated."""

    YES = "yes"
    UNDER_EVALUATION = "under_evaluation"
    NOT_ESSENTIAL = "not_essential"
    NOT_YET_EVALUATED = "not_yet_evaluated"


class MappingType(StrEnum):
    FULL = "full"
    PARTIAL = "partial"


class DeclarationScope(StrEnum):
    FULL = "full"
    PARTIAL = "partial"
    NOT_REPORTED = "not_reported"


class FamilyNumberKind(StrEnum):
    PUBLICATION = "publication"
    GRANT = "grant"
    NATIONAL_PHASE = "national_phase"


class PatentStatus(StrEnum):
    PENDING = "pending"
    GRANTED = "granted"
    REFUSED = "refused"
    LAPSED = "lapsed"
    WITHDRAWN = "withdrawn"
    COMPLETED = "completed"  # e.g. PCT international phase finished


class ActionOwner(StrEnum):
    """Who has to act on an action item."""

    IP_TEAM = "ip_team"
    INVENTOR = "inventor"


class ActionStatus(StrEnum):
    OPEN = "open"
    DONE = "done"


class NoteSource(StrEnum):
    IP_DBMS = "ip_dbms"  # imported from the IP DBMS export
    WCT_PORTFOLIO = "wct_portfolio"  # imported from the WCT portfolio workbook
    MANUAL = "manual"


class MismatchSource(StrEnum):
    SYNC = "sync"  # changed differently on two PCs before they synced
    CORP_CHECK = "corp_check"
    IP_DBMS_IMPORT = "ip_dbms_import"


class AttachmentKind(StrEnum):
    DISCLOSURE = "disclosure"
    CLAIM_CHART = "claim_chart"
    DECLARATION = "declaration"
    OTHER = "other"


class Permission(StrEnum):
    """What a role may change. Viewing needs only a signed-in, active account."""

    INVENTIONS_CREATE = "inventions.create"
    IDEA_EDIT = "idea.edit"  # idea fields, related disclosure, patent families
    CONTRIBUTIONS_EDIT = "contributions.edit"  # TDocs and CRs
    STANDARDIZATION_EDIT = "standardization.edit"  # claims-to-spec mapping and SEP assessment
    ETSI_EDIT = "etsi.edit"
    DOCUMENTS_MANAGE = "documents.manage"
    CORP_CHECK = "corp.check"
    EXPORT = "export"
    INVENTIONS_DELETE = "inventions.delete"
    IPDBMS_IMPORT = "ipdbms.import"
    IP_TEAM = "ip_team"  # sees and closes the IP team's action items


PERMISSION_LABELS = {
    Permission.INVENTIONS_CREATE: "Create inventions",
    Permission.IDEA_EDIT: "Edit Idea (incl. patent families)",
    Permission.CONTRIBUTIONS_EDIT: "Edit Contributions",
    Permission.STANDARDIZATION_EDIT: "Edit Standardization & SEP assessment",
    Permission.ETSI_EDIT: "Edit ETSI reporting",
    Permission.DOCUMENTS_MANAGE: "Upload and delete documents",
    Permission.CORP_CHECK: "Corporate IPMS check / mark mismatches reviewed",
    Permission.EXPORT: "Export to Excel",
    Permission.INVENTIONS_DELETE: "Delete inventions",
    Permission.IPDBMS_IMPORT: "Import the IP DBMS Excel export",
    Permission.IP_TEAM: "IP team: see and close the IP team's action items",
}


class AuditAction(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    LINK = "link"
    UNLINK = "unlink"
    EXPORT = "export"
