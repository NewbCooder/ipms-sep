// Shapes returned by the backend (see backend/app/schemas.py).

export type DecisionStatus =
  | "first_filing"
  | "subsequent_filing"
  | "under_review"
  | "granted"
  | "declined"
  | "abandoned";
export type CandidateSEP = "yes" | "under_evaluation" | "not_essential" | "not_yet_evaluated";
export type MappingType = "full" | "partial";
export type DeclarationScope = "full" | "partial" | "not_reported";
export type FamilyNumberKind = "publication" | "grant" | "national_phase";
export type PatentStatus = "pending" | "granted" | "refused" | "lapsed" | "withdrawn" | "completed";
export type ActionOwner = "ip_team" | "inventor";
export type ActionStatus = "open" | "done";
export type NoteSource = "ip_dbms" | "wct_portfolio" | "manual";
export type MismatchSource = "corp_check" | "ip_dbms_import" | "sync";
export type IRNSource = "manual" | "synced";
export type AuditAction = "create" | "update" | "delete" | "link" | "unlink" | "export";
export type AttachmentKind = "disclosure" | "claim_chart" | "declaration" | "other";

export interface Attachment {
  id: number;
  kind: AttachmentKind;
  filename: string;
  content_type: string;
  size_bytes: number;
  note: string | null;
  uploaded_by_id: number | null;
  created_at: string;
}

export interface InventionRef {
  id: number;
  irn_display: string;
  title: string;
}

export interface ChangeRequest {
  id: number;
  cr_number: string;
  spec_number: string;
  release: Release | null;
  title: string | null;
  status: string | null;
  owner_id: number | null;
  assignee_id: number | null;
  contribution_ids: number[];
}

export interface User {
  id: number;
  username: string;
  display_name: string;
}

export type Permission =
  | "inventions.create"
  | "idea.edit"
  | "contributions.edit"
  | "standardization.edit"
  | "etsi.edit"
  | "documents.manage"
  | "corp.check"
  | "export"
  | "inventions.delete"
  | "ipdbms.import"
  | "ip_team";

export interface Me extends User {
  is_admin: boolean;
  must_change_password: boolean;
  permissions: Permission[];
}

export interface AuthStatus {
  needs_setup: boolean;
  setup_allowed: boolean;
}

export interface Role {
  id: number;
  name: string;
  description: string | null;
  permissions: Permission[];
  is_builtin: boolean;
}

export interface PermissionInfo {
  key: Permission;
  label: string;
}

export interface AdminUser {
  id: number;
  username: string;
  display_name: string;
  is_active: boolean;
  is_admin: boolean;
  role_id: number | null;
  has_password: boolean;
  must_change_password: boolean;
  locked: boolean;
  last_login_at: string | null;
}

export interface Release {
  id: number;
  code: string;
  name: string;
  sort_order: number;
}

export interface InventionSummary {
  id: number;
  irn_display: string;
  irn_value: string | null;
  irn_source: IRNSource;
  irn_verified: boolean;
  additional_reference: string | null;
  title: string;
  decision_status: DecisionStatus;
  lead_inventor: string | null;
  owner_id: number | null;
  assignee_id: number | null;
  release_codes: string[];
  has_candidate_sep: boolean;
  is_declared: boolean;
  open_mismatch_count: number;
  open_ip_team_actions: number;
  open_inventor_actions: number;
  updated_at: string;
}

export interface Patent {
  id: number;
  internal_file_number: string | null;
  office: string;
  kind: string | null;
  title: string | null;
  application_number: string | null;
  filing_date: string | null;
  filing_role: "first" | "subsequent" | null;
  status: PatentStatus;
  workflow_status: string | null;
  additional_reference: string | null;
  next_annuity: string | null;
  next_annuity_due: string | null;
  portfolio_category: string | null;
  national_phase_due: string | null;
}

export interface Note {
  id: number;
  patent_id: number | null;
  note_date: string | null;
  name: string;
  description: string | null;
  source: NoteSource;
  is_action: boolean;
  action_owner: ActionOwner | null;
  action_status: ActionStatus | null;
  done_by_id: number | null;
  done_at: string | null;
}

export interface ActionItem extends Note {
  invention: InventionRef;
  internal_file_number: string | null;
}

export interface MyActionItems {
  is_ip_team: boolean;
  inventor: ActionItem[];
  ip_team: ActionItem[];
}

export interface ImportReport {
  rows_read: number;
  inventions_added: number;
  families_added: number;
  filings_added: number;
  numbers_added: number;
  release_links_added: number;
  declarations_added: number;
  notes_added: number;
  action_items_opened: number;
  fields_filled: number;
  differences_flagged: number;
  unchanged_filings: number;
  warnings: string[];
  committed: boolean;
}

export interface FamilyNumber {
  id: number;
  kind: FamilyNumberKind;
  number: string;
  office: string | null;
  number_date: string | null;
  patent_id: number | null;
}

export interface PatentFamily {
  id: number;
  family_number: string | null;
  application_number: string | null;
  filing_date: string | null;
  priority_date: string | null;
  disclosure_numbers: string | null;
  claim_1: string | null;
  notes: string | null;
  patents: Patent[];
  numbers: FamilyNumber[];
}

export interface ChangeRequestBrief {
  id: number;
  cr_number: string;
  spec_number: string;
}

export interface Contribution {
  id: number;
  tdoc_number: string;
  title: string | null;
  working_group: string | null;
  meeting: string | null;
  status: string | null;
  owner_id: number | null;
  assignee_id: number | null;
  change_request_ids: number[];
  change_requests: ChangeRequestBrief[];
}

export interface ReleaseMapping {
  id: number;
  release: Release;
  candidate_sep: CandidateSEP;
  mapping_type: MappingType | null;
  ts_number: string | null;
  ts_version: string | null;
  clause: string | null;
  sdo_group: string | null;
  work_item: string | null;
  claim_chart_ref: string | null;
  claim_chart_attachment_id: number | null;
  assessment_notes: string | null;
  change_request_id: number | null;
  change_request: ChangeRequestBrief | null;
}

export interface ETSIDeclaration {
  id: number;
  declaration_number: string | null;
  declaration_date: string | null;
  frand_commitment: boolean;
  scope: DeclarationScope;
  relevant_specs: string[];
  documents: string[];
  attachment_ids: number[];
}

export interface Mismatch {
  id: number;
  source: MismatchSource;
  entity_type: string | null;
  attribute: string | null;
  field: string;
  local_value: string | null;
  corporate_value: string | null;
  detected_at: string;
  resolved: boolean;
  resolved_at: string | null;
}

export interface InventionDetail extends InventionSummary {
  description: string | null;
  inventors: string[];
  csi_labels: string | null;
  tech_cluster_1: string | null;
  tech_cluster_2: string | null;
  tech_cluster_3: string | null;
  notes: Note[];
  related_to_existing: boolean;
  related_disclosure_number: string | null;
  what_is_new: string | null;
  related_invention: InventionRef | null;
  later_disclosures: InventionRef[];
  attachments: Attachment[];
  families: PatentFamily[];
  contributions: Contribution[];
  release_mappings: ReleaseMapping[];
  etsi_declarations: ETSIDeclaration[];
  open_mismatches: Mismatch[];
}

export interface AuditEntry {
  id: number;
  timestamp: string;
  user_id: number | null;
  entity_type: string;
  entity_id: number;
  invention_id: number | null;
  action: AuditAction;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
}

export interface SpecsReport {
  rows_read: number;
  rows_matched: number;
  mappings_added: number;
  fields_filled: number;
  differences_flagged: number;
  unchanged_rows: number;
  not_in_portal: string[];
  warnings: string[];
  committed: boolean;
}

export interface PortfolioReport {
  rows_read: number;
  rows_matched: number;
  filings_added: number;
  numbers_added: number;
  mappings_added: number;
  notes_added: number;
  fields_filled: number;
  differences_flagged: number;
  unchanged_rows: number;
  by_sheet: Record<string, number>;
  not_in_portal: string[];
  warnings: string[];
  committed: boolean;
}

export interface SyncStatus {
  enabled: boolean;
  folder: string | null;
  device: string | null;
  last_sync_at: string | null;
  last_error: string | null;
  sent: number;
  received: number;
  waiting: number;
  conflicts: number;
  pending_out: number;
  other_pcs: { device: string; changes: number; last_change_at: string | null }[];
}
