// Portfolio filters and sorting live in the web address, so a filtered view can be
// bookmarked or shared. These pure functions convert between the address and the API.

import type { CandidateSEP, DecisionStatus, InventionSummary } from "../api/types";
import { CANDIDATE_SEP_VALUES, DECISION_STATUSES } from "./labels";

export const SORT_KEYS = [
  "irn",
  "title",
  "decision",
  "actions",
  "releases",
  "candidate",
  "declared",
  "owner",
  "assignee",
  "updated",
] as const;
export type SortKey = (typeof SORT_KEYS)[number];
export type SortDir = "asc" | "desc";

export interface PortfolioFilters {
  q: string;
  decisionStatus: DecisionStatus | "";
  release: string;
  candidateSep: CandidateSEP | "";
  declared: "" | "yes" | "no";
  mine: boolean;
  sort: SortKey;
  dir: SortDir;
}

export const DEFAULT_FILTERS: PortfolioFilters = {
  q: "",
  decisionStatus: "",
  release: "",
  candidateSep: "",
  declared: "",
  mine: false,
  sort: "irn",
  dir: "asc",
};

function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | "" {
  return value !== null && (allowed as readonly string[]).includes(value) ? (value as T) : "";
}

export function filtersFromParams(params: URLSearchParams): PortfolioFilters {
  const sort = oneOf(params.get("sort"), SORT_KEYS);
  const declared = params.get("declared");
  return {
    q: params.get("q") ?? "",
    decisionStatus: oneOf(params.get("decision_status"), DECISION_STATUSES),
    // Checked against the backend's release list when the dropdown renders.
    release: params.get("release") ?? "",
    candidateSep: oneOf(params.get("candidate_sep"), CANDIDATE_SEP_VALUES),
    declared: declared === "yes" || declared === "no" ? declared : "",
    mine: params.get("mine") === "1",
    sort: sort || DEFAULT_FILTERS.sort,
    dir: params.get("dir") === "desc" ? "desc" : "asc",
  };
}

export function filtersToParams(f: PortfolioFilters): URLSearchParams {
  const params = new URLSearchParams();
  if (f.q.trim()) params.set("q", f.q.trim());
  if (f.decisionStatus) params.set("decision_status", f.decisionStatus);
  if (f.release) params.set("release", f.release);
  if (f.candidateSep) params.set("candidate_sep", f.candidateSep);
  if (f.declared) params.set("declared", f.declared);
  if (f.mine) params.set("mine", "1");
  if (f.sort !== DEFAULT_FILTERS.sort) params.set("sort", f.sort);
  if (f.dir !== DEFAULT_FILTERS.dir) params.set("dir", f.dir);
  return params;
}

/** Query parameters for GET /api/inventions. */
export function toApiQuery(f: PortfolioFilters, myUserId: number | undefined): Record<string, string> {
  const query: Record<string, string> = {};
  if (f.q.trim()) query.q = f.q.trim();
  if (f.decisionStatus) query.decision_status = f.decisionStatus;
  if (f.release) query.release = f.release;
  if (f.candidateSep) query.candidate_sep = f.candidateSep;
  if (f.declared) query.declared = f.declared === "yes" ? "true" : "false";
  if (f.mine && myUserId !== undefined) query.assignee_id = String(myUserId);
  return query;
}

export function activeFilterCount(f: PortfolioFilters): number {
  return [f.q.trim(), f.decisionStatus, f.release, f.candidateSep, f.declared, f.mine].filter(Boolean).length;
}

export function sortInventions(
  rows: InventionSummary[],
  key: SortKey,
  dir: SortDir,
  userName: (id: number | null) => string,
  releaseOrder: (code: string) => number,
): InventionSummary[] {
  const value = (r: InventionSummary): string | number => {
    switch (key) {
      case "irn":
        // Real reference numbers first, then pending ones.
        return `${r.irn_value ? 0 : 1}${r.irn_display}`;
      case "title":
        return r.title.toLowerCase();
      case "decision":
        return DECISION_STATUSES.indexOf(r.decision_status);
      case "actions":
        return r.open_ip_team_actions + r.open_inventor_actions;
      case "releases":
        return r.release_codes.length ? Math.max(...r.release_codes.map(releaseOrder)) : -1;
      case "candidate":
        return r.has_candidate_sep ? 1 : 0;
      case "declared":
        return r.is_declared ? 1 : 0;
      case "owner":
        return userName(r.owner_id).toLowerCase();
      case "assignee":
        return userName(r.assignee_id).toLowerCase();
      case "updated":
        return r.updated_at;
    }
  };
  const sign = dir === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const va = value(a);
    const vb = value(b);
    if (va < vb) return -sign;
    if (va > vb) return sign;
    return a.id - b.id;
  });
}
