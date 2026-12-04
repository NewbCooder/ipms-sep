import { describe, expect, it } from "vitest";
import type { InventionSummary } from "../api/types";
import {
  DEFAULT_FILTERS,
  activeFilterCount,
  filtersFromParams,
  filtersToParams,
  sortInventions,
  toApiQuery,
} from "./filters";

describe("filters in the web address", () => {
  it("round-trips every filter", () => {
    const filters = {
      ...DEFAULT_FILTERS,
      q: "beam",
      decisionStatus: "granted" as const,
      release: "Rel-18",
      candidateSep: "yes" as const,
      declared: "no" as const,
      mine: true,
      sort: "updated" as const,
      dir: "desc" as const,
    };
    expect(filtersFromParams(filtersToParams(filters))).toEqual(filters);
  });

  it("keeps the address clean when nothing is set", () => {
    expect(filtersToParams(DEFAULT_FILTERS).toString()).toBe("");
  });

  it("ignores values it does not recognise", () => {
    const f = filtersFromParams(new URLSearchParams("decision_status=bogus&candidate_sep=maybe&declared=x&sort=zzz"));
    expect(f.decisionStatus).toBe("");
    expect(f.candidateSep).toBe("");
    expect(f.declared).toBe("");
    expect(f.sort).toBe(DEFAULT_FILTERS.sort);
  });

  it("counts active filters", () => {
    expect(activeFilterCount(DEFAULT_FILTERS)).toBe(0);
    expect(activeFilterCount({ ...DEFAULT_FILTERS, q: "x", mine: true })).toBe(2);
  });
});

describe("API query", () => {
  it("maps filters to backend parameters", () => {
    const f = { ...DEFAULT_FILTERS, release: "Rel-17", declared: "yes" as const, mine: true };
    expect(toApiQuery(f, 7)).toEqual({ release: "Rel-17", declared: "true", assignee_id: "7" });
  });

  it("leaves out 'assigned to me' until the user is known", () => {
    expect(toApiQuery({ ...DEFAULT_FILTERS, mine: true }, undefined)).toEqual({});
  });
});

describe("sorting", () => {
  const row = (id: number, irn: string | null, title: string): InventionSummary => ({
    id,
    irn_display: irn ?? `IRN-PENDING-${String(id).padStart(5, "0")}`,
    irn_value: irn,
    irn_source: "manual",
    irn_verified: false,
    additional_reference: null,
    title,
    decision_status: "under_review",
    lead_inventor: null,
    owner_id: null,
    assignee_id: null,
    release_codes: [],
    has_candidate_sep: false,
    is_declared: false,
    open_mismatch_count: 0,
    open_ip_team_actions: 0,
    open_inventor_actions: 0,
    updated_at: "2026-01-01T00:00:00",
  });
  const rows = [row(1, null, "b"), row(2, "IRN-2", "c"), row(3, "IRN-1", "a")];
  const noName = () => "";
  const noOrder = () => 0;

  it("puts real reference numbers before pending ones", () => {
    expect(sortInventions(rows, "irn", "asc", noName, noOrder).map((r) => r.id)).toEqual([3, 2, 1]);
  });

  it("sorts by title both ways", () => {
    expect(sortInventions(rows, "title", "asc", noName, noOrder).map((r) => r.title)).toEqual(["a", "b", "c"]);
    expect(sortInventions(rows, "title", "desc", noName, noOrder).map((r) => r.title)).toEqual(["c", "b", "a"]);
  });
});

describe("server dates", async () => {
  const { parseServerDate } = await import("./labels");

  it("treats times without a zone as UTC", () => {
    expect(parseServerDate("2026-12-01T02:04:00").toISOString()).toBe("2026-12-01T02:04:00.000Z");
  });

  it("keeps an explicit zone", () => {
    expect(parseServerDate("2026-12-01T02:04:00+05:30").toISOString()).toBe("2026-11-30T20:34:00.000Z");
  });
});
