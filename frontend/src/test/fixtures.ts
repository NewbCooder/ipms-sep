import { vi } from "vitest";
import type {
  AuditEntry,
  ImportReport,
  InventionDetail,
  InventionSummary,
  Me,
  Permission,
  Release,
  User,
} from "../api/types";

export const ALL_PERMISSIONS: Permission[] = [
  "inventions.create", "idea.edit", "contributions.edit", "standardization.edit", "etsi.edit",
  "documents.manage", "corp.check", "export", "inventions.delete", "ipdbms.import", "ip_team",
];

/** The signed-in user in tests: the admin unless a test says otherwise. */
export function meAs(permissions: Permission[] = ALL_PERMISSIONS, extra: Partial<Me> = {}): Me {
  return {
    id: 1,
    username: "dev.user",
    display_name: "Dev User",
    is_admin: permissions === ALL_PERMISSIONS,
    must_change_password: false,
    permissions,
    ...extra,
  };
}

export const releases: Release[] = [
  { id: 1, code: "Rel-17", name: "Release 17", sort_order: 0 },
  { id: 2, code: "Rel-18", name: "Release 18", sort_order: 1 },
];

export const users: User[] = [
  { id: 1, username: "dev.user", display_name: "Dev User" },
  { id: 2, username: "test.user", display_name: "Test User" },
];

const base: InventionSummary = {
  id: 1,
  irn_display: "IRN-DUMMY-0001",
  irn_value: "IRN-DUMMY-0001",
  irn_source: "manual",
  irn_verified: true,
  additional_reference: "PARTNER REF: 7",
  title: "Dummy: Fast beam recovery signalling",
  decision_status: "granted",
  lead_inventor: "User, Dev",
  owner_id: 1,
  assignee_id: 2,
  release_codes: ["Rel-18"],
  has_candidate_sep: true,
  is_declared: true,
  open_mismatch_count: 0,
  open_ip_team_actions: 1,
  open_inventor_actions: 1,
  updated_at: "2026-11-30T10:00:00",
};

export const inventions: InventionSummary[] = [
  base,
  {
    ...base,
    id: 2,
    irn_display: "IRN-PENDING-00002",
    irn_value: null,
    irn_verified: false,
    title: "Dummy: Paging idea",
    decision_status: "under_review",
    release_codes: [],
    has_candidate_sep: false,
    is_declared: false,
  },
  {
    ...base,
    id: 3,
    irn_display: "IRN-DUMMY-0003",
    irn_value: "IRN-DUMMY-0003",
    irn_verified: false,
    title: "Dummy: Sidelink relay",
    open_mismatch_count: 2,
    is_declared: false,
  },
];

export const detail: InventionDetail = {
  ...base,
  description: "A dummy description.",
  inventors: ["User, Dev", "User, Test"],
  csi_labels: "Dummy label",
  tech_cluster_1: null,
  tech_cluster_2: null,
  tech_cluster_3: null,
  notes: [
    {
      id: 100, patent_id: 20, note_date: "2026-11-20", name: "Dummy: sign the declaration", description: "please sign",
      source: "ip_dbms", is_action: true, action_owner: "inventor", action_status: "open", done_by_id: null, done_at: null,
    },
    {
      id: 101, patent_id: 20, note_date: "2026-11-21", name: "Dummy: prepare IDS", description: null,
      source: "ip_dbms", is_action: true, action_owner: "ip_team", action_status: "open", done_by_id: null, done_at: null,
    },
    {
      id: 102, patent_id: 20, note_date: "2026-01-02", name: "Dummy: invention filed", description: "in EP",
      source: "ip_dbms", is_action: false, action_owner: null, action_status: null, done_by_id: null, done_at: null,
    },
  ],
  related_to_existing: true,
  related_disclosure_number: "LEGACY-0042",
  what_is_new: "Dummy: faster recovery than the legacy idea.",
  related_invention: null,
  later_disclosures: [{ id: 3, irn_display: "IRN-DUMMY-0003", title: "Dummy: Sidelink relay" }],
  attachments: [
    {
      id: 90,
      kind: "claim_chart",
      filename: "dummy_chart.xlsx",
      content_type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      size_bytes: 2048,
      note: null,
      uploaded_by_id: 1,
      created_at: "2026-11-30T10:00:00",
    },
  ],
  families: [
    {
      id: 10,
      family_number: "DUMMY-FAM-1",
      application_number: "XX-DUMMY-1001",
      filing_date: "2024-01-10",
      priority_date: "2024-01-10",
      disclosure_numbers: "IRN-DUMMY-0001",
      claim_1: "1. A dummy method.",
      notes: null,
      patents: [
        {
          id: 20, internal_file_number: "DUMMY-P-1 EP", office: "EP", kind: "regional", title: null,
          application_number: "XX-DUMMY-1001", filing_date: "2024-01-10", filing_role: "first", status: "granted",
          workflow_status: "EPC Procedure - Granted", additional_reference: null, next_annuity: null,
          next_annuity_due: null, portfolio_category: null, national_phase_due: null,
        },
        {
          id: 21, internal_file_number: "DUMMY-P-1 WOUS", office: "US", kind: "PCT national phase", title: null,
          application_number: "XX-DUMMY-2001", filing_date: "2025-07-10", filing_role: "subsequent",
          status: "pending", workflow_status: "National Procedure", additional_reference: null, next_annuity: null,
          next_annuity_due: null, portfolio_category: null, national_phase_due: null,
        },
      ],
      numbers: [{ id: 30, kind: "publication", number: "XX-PUB-1", office: "EP", number_date: null, patent_id: 20 }],
    },
  ],
  contributions: [
    {
      id: 40,
      tdoc_number: "R2-DUMMY-0001",
      title: "Dummy contribution 1",
      working_group: "RAN2",
      meeting: "RAN2#DUMMY-1",
      status: "agreed",
      owner_id: 1,
      assignee_id: null,
      change_request_ids: [50],
      change_requests: [{ id: 50, cr_number: "0001", spec_number: "38.331" }],
    },
  ],
  release_mappings: [
    {
      id: 60,
      release: releases[1],
      candidate_sep: "yes",
      mapping_type: "full",
      ts_number: "38.331",
      ts_version: "18.0.0",
      clause: "5.3.10", sdo_group: null, work_item: null,
      claim_chart_ref: null,
      claim_chart_attachment_id: 90,
      assessment_notes: null,
      change_request_id: 50,
      change_request: { id: 50, cr_number: "0001", spec_number: "38.331" },
    },
  ],
  etsi_declarations: [
    {
      id: 70,
      declaration_number: "ISLD-DUMMY-001",
      declaration_date: "2025-03-01",
      frand_commitment: true,
      scope: "full",
      relevant_specs: ["38.331"],
      documents: ["dummy_declaration_1.pdf"],
      attachment_ids: [],
    },
  ],
  open_mismatches: [
    {
      id: 80,
      source: "corp_check",
      entity_type: null,
      attribute: null,
      field: "title",
      local_value: "Dummy: Fast beam recovery signalling",
      corporate_value: "Dummy: Something else",
      detected_at: "2026-11-30T10:00:00",
      resolved: false,
      resolved_at: null,
    },
  ],
};

export const importReport: ImportReport = {
  rows_read: 3,
  inventions_added: 1,
  families_added: 1,
  filings_added: 3,
  numbers_added: 1,
  release_links_added: 0,
  declarations_added: 0,
  notes_added: 5,
  action_items_opened: 2,
  fields_filled: 0,
  differences_flagged: 1,
  unchanged_filings: 0,
  warnings: [],
  committed: false,
};

export const history: AuditEntry[] = [
  {
    id: 1,
    timestamp: "2026-11-30T10:00:00",
    user_id: 2,
    entity_type: "Invention",
    entity_id: 1,
    invention_id: 1,
    action: "update",
    field: "decision_status",
    old_value: "subsequent_filing",
    new_value: "granted",
  },
];

export interface RecordedRequest {
  method: string;
  path: string;
  body: unknown;
}

type RouteValue = unknown | Response | ((body: unknown) => unknown);

/**
 * Fake backend. Keys are "/path" for GET or "METHOD /path" for writes; a value can be
 * data, a Response (e.g. an error), or a function of the request body.
 * Records every URL (`calls`) and every write (`writes`).
 */
export function mockBackend(overrides: Record<string, RouteValue> = {}) {
  const routes: Record<string, RouteValue> = {
    "/api/releases": releases,
    "/api/users": users,
    "/api/me": meAs(),
    "/api/inventions": inventions,
    "/api/inventions/1": detail,
    "/api/inventions/1/history": history,
    "/api/contributions": [],
    "/api/change-requests": [],
    "/api/action-items/mine": { is_ip_team: true, inventor: [], ip_team: [] },
    "/api/sync/status": {
      enabled: true, folder: "C:/Teams/IPMS-SEP", device: "PC-1", last_sync_at: new Date().toISOString(),
      last_error: null, sent: 0, received: 0, waiting: 0, conflicts: 0, pending_out: 0, other_pcs: [],
    },
    ...overrides,
  };
  const calls: URL[] = [];
  const writes: RecordedRequest[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(input instanceof Request ? input.url : String(input));
    const method = init?.method ?? "GET";
    calls.push(url);
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    if (method !== "GET") writes.push({ method, path: url.pathname, body });

    const key = method === "GET" ? url.pathname : `${method} ${url.pathname}`;
    if (!(key in routes)) {
      if (method === "DELETE" || method === "PUT") return new Response(null, { status: 204 });
      return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
    }
    const value = routes[key];
    if (value instanceof Response) return value.clone(); // a body can only be read once
    const data = typeof value === "function" ? (value as (b: unknown) => unknown)(body) : value;
    return new Response(JSON.stringify(data), { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, writes };
}
