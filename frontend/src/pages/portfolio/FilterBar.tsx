import { useEffect, useState, type ReactNode } from "react";
import type { Release } from "../../api/types";
import type { PortfolioFilters } from "../../lib/filters";
import { CANDIDATE_SEP_LABELS, CANDIDATE_SEP_VALUES, DECISION_STATUSES, DECISION_STATUS_LABELS } from "../../lib/labels";

interface Props {
  filters: PortfolioFilters;
  releases: Release[];
  onChange: (patch: Partial<PortfolioFilters>) => void;
}

// Active filters get the orange accent so it's obvious what's narrowing the list.
const fieldClass = (active: boolean) =>
  `w-full rounded-md border bg-white px-2.5 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-brand/40 ${
    active ? "border-brand ring-1 ring-brand/30" : "border-neutral-300"
  }`;

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={htmlFor} className="text-xs font-medium text-neutral-600">
        {label}
      </label>
      {children}
    </div>
  );
}

export function FilterBar({ filters, releases, onChange }: Props) {
  // Typing updates the list after a short pause, not on every key.
  const [q, setQ] = useState(filters.q);
  useEffect(() => setQ(filters.q), [filters.q]);
  useEffect(() => {
    if (q === filters.q) return;
    const timer = setTimeout(() => onChange({ q }), 250);
    return () => clearTimeout(timer);
  }, [q, filters.q, onChange]);

  return (
    <div className="grid grid-cols-1 gap-2 rounded-lg border border-neutral-200 bg-white px-3 py-2 shadow-sm sm:grid-cols-2 lg:grid-cols-6">
      <div className="lg:col-span-2">
        <Field label="Search" htmlFor="f-q">
          <input
            id="f-q"
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Title or reference number"
            className={fieldClass(Boolean(filters.q))}
          />
        </Field>
      </div>

      <Field label="Decision status" htmlFor="f-status">
        <select
          id="f-status"
          value={filters.decisionStatus}
          onChange={(e) => onChange({ decisionStatus: e.target.value as PortfolioFilters["decisionStatus"] })}
          className={fieldClass(Boolean(filters.decisionStatus))}
        >
          <option value="">All</option>
          {DECISION_STATUSES.map((s) => (
            <option key={s} value={s}>
              {DECISION_STATUS_LABELS[s]}
            </option>
          ))}
        </select>
      </Field>

      <Field label="3GPP release" htmlFor="f-release">
        <select
          id="f-release"
          value={filters.release}
          onChange={(e) => onChange({ release: e.target.value })}
          className={fieldClass(Boolean(filters.release))}
        >
          <option value="">All</option>
          {releases.map((r) => (
            <option key={r.code} value={r.code}>
              {r.code}
            </option>
          ))}
        </select>
      </Field>

      <Field label="Candidate SEP" htmlFor="f-candidate">
        <select
          id="f-candidate"
          value={filters.candidateSep}
          onChange={(e) => onChange({ candidateSep: e.target.value as PortfolioFilters["candidateSep"] })}
          className={fieldClass(Boolean(filters.candidateSep))}
        >
          <option value="">Any</option>
          {CANDIDATE_SEP_VALUES.map((v) => (
            <option key={v} value={v}>
              {CANDIDATE_SEP_LABELS[v]}
            </option>
          ))}
        </select>
      </Field>

      <Field label="ETSI declared" htmlFor="f-declared">
        <select
          id="f-declared"
          value={filters.declared}
          onChange={(e) => onChange({ declared: e.target.value as PortfolioFilters["declared"] })}
          className={fieldClass(Boolean(filters.declared))}
        >
          <option value="">Any</option>
          <option value="yes">Declared</option>
          <option value="no">Not declared</option>
        </select>
      </Field>

      <label className="flex items-center gap-2 text-sm text-neutral-700 sm:col-span-2 lg:col-span-6">
        <input
          type="checkbox"
          checked={filters.mine}
          onChange={(e) => onChange({ mine: e.target.checked })}
          className="h-4 w-4 rounded border-neutral-300 accent-brand"
        />
        Only items assigned to me
      </label>
    </div>
  );
}
