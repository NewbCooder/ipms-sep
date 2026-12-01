import { vi } from "vitest";
import type { AuditEntry, InventionDetail, InventionSummary, Release, User } from "../api/types";

export const releases: Release[] = [
  { id: 1, code: "Rel-17", name: "Release 17", sort_order: 0 },
  { id: 2, code: "Rel-18", name: "Release 18", sort_order: 1 },
];

export const users: User[] = [
  { id: 1, username: "dev.user", display_name: "Dev User" },
  { id: 2, username: "dummy.bob", display_name: "Bob (dummy)" },
];

const base: InventionSummary = {
  id: 1,
  irn_display: "IRN-DUMMY-0001",
  irn_value: "IRN-DUMMY-0001",
  irn_source: "manual",
  irn_verified: true,
  title: "Dummy: Fast beam recovery signalling",
  decision_status: "granted",
  owner_id: 1,
  assignee_id: 2,
  release_codes: ["Rel-18"],
  has_candidate_sep: true,
  is_declared: true,
  open_mismatch_count: 0,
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
  families: [
    {
      id: 10,
      application_number: "XX-DUMMY-1001",
      filing_date: "2024-01-10",
      notes: null,
      patents: [{ id: 20, office: "EP", kind: "regional", filing_date: "2024-01-10", status: "granted" }],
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
      clause: "5.3.10",
      claim_chart_ref: "dummy_claim_chart_1.xlsx",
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
    },
  ],
  open_mismatches: [
    {
      id: 80,
      field: "title",
      local_value: "Dummy: Fast beam recovery signalling",
      corporate_value: "Dummy: Something else",
      detected_at: "2026-11-30T10:00:00",
      resolved: false,
      resolved_at: null,
    },
  ],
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
    old_value: "full_filing",
    new_value: "granted",
  },
];

/** Fake backend: answers by path, records every request URL. */
export function mockBackend(overrides: Record<string, unknown> = {}) {
  const routes: Record<string, unknown> = {
    "/api/releases": releases,
    "/api/users": users,
    "/api/me": users[0],
    "/api/inventions": inventions,
    "/api/inventions/1": detail,
    "/api/inventions/1/history": history,
    ...overrides,
  };
  const calls: URL[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(input instanceof Request ? input.url : String(input));
    calls.push(url);
    if (url.pathname in routes) {
      return new Response(JSON.stringify(routes[url.pathname]), { status: 200 });
    }
    return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls };
}
