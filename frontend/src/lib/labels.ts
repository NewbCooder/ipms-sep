import type {
  ActionOwner,
  AttachmentKind,
  AuditAction,
  CandidateSEP,
  DeclarationScope,
  DecisionStatus,
  FamilyNumberKind,
  MappingType,
  PatentStatus,
} from "../api/types";

export const DECISION_STATUS_LABELS: Record<DecisionStatus, string> = {
  first_filing: "First filing",
  subsequent_filing: "Subsequent filing",
  under_review: "Under review",
  granted: "Granted",
  declined: "Declined",
  abandoned: "Abandoned",
};

export const CANDIDATE_SEP_LABELS: Record<CandidateSEP, string> = {
  yes: "Yes",
  under_evaluation: "Under evaluation",
  not_essential: "Not essential",
  not_yet_evaluated: "Not yet evaluated",
};

export const MAPPING_TYPE_LABELS: Record<MappingType, string> = { full: "Full", partial: "Partial" };

export const SCOPE_LABELS: Record<DeclarationScope, string> = {
  full: "Full",
  partial: "Partial",
  not_reported: "Not reported",
};

export const NUMBER_KIND_LABELS: Record<FamilyNumberKind, string> = {
  publication: "Publication",
  grant: "Grant",
  national_phase: "National phase",
};

export const PATENT_STATUS_LABELS: Record<PatentStatus, string> = {
  pending: "Pending",
  granted: "Granted",
  refused: "Refused",
  lapsed: "Lapsed",
  withdrawn: "Withdrawn",
  completed: "Completed",
};

export const ACTION_OWNER_LABELS: Record<ActionOwner, string> = { ip_team: "IP team", inventor: "Inventor" };

export const FILING_ROLE_LABELS = { first: "First filing", subsequent: "Subsequent filing" } as const;

export const AUDIT_ACTION_LABELS: Record<AuditAction, string> = {
  create: "Created",
  update: "Changed",
  delete: "Deleted",
  link: "Linked",
  unlink: "Unlinked",
  export: "Exported",
};

export const ENTITY_LABELS: Record<string, string> = {
  Invention: "Invention",
  PatentFamily: "Patent family",
  Patent: "Patent",
  FamilyNumber: "Family number",
  ReleaseMapping: "Release mapping",
  ETSIDeclaration: "ETSI declaration",
  CorpMismatch: "Corporate mismatch",
  FilingNote: "Note",
  Import: "IP DBMS import",
  Contribution: "Contribution",
  ChangeRequest: "Change request",
  Attachment: "Document",
  User: "User",
  Role: "Role",
  Export: "Excel export",
};

export const ATTACHMENT_KIND_LABELS: Record<AttachmentKind, string> = {
  disclosure: "Disclosure",
  claim_chart: "Claim chart",
  declaration: "Declaration",
  other: "Other",
};

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const DECISION_STATUSES = Object.keys(DECISION_STATUS_LABELS) as DecisionStatus[];
export const CANDIDATE_SEP_VALUES = Object.keys(CANDIDATE_SEP_LABELS) as CandidateSEP[];

/** "candidate_sep" -> "Candidate sep"; used for audit field names. */
export function humanizeField(field: string): string {
  const text = field.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** The backend stores times in UTC; SQLite drops the zone marker, so add it back. */
export function parseServerDate(value: string): Date {
  const hasTime = value.includes("T");
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/.test(value);
  return new Date(hasTime && !hasZone ? `${value}Z` : value);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = parseServerDate(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatDateTime(value: string): string {
  const date = parseServerDate(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
