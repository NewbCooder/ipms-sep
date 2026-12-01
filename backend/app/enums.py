from enum import StrEnum


class DecisionStatus(StrEnum):
    FIRST_FILING = "first_filing"
    FULL_FILING = "full_filing"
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


class AttachmentKind(StrEnum):
    DISCLOSURE = "disclosure"
    CLAIM_CHART = "claim_chart"
    DECLARATION = "declaration"
    OTHER = "other"


class AuditAction(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    LINK = "link"
    UNLINK = "unlink"
    EXPORT = "export"
