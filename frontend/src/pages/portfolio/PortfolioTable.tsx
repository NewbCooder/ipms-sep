import { Link } from "react-router";
import type { InventionSummary } from "../../api/types";
import { Badge, IrnBadges } from "../../components/ui";
import type { SortDir, SortKey } from "../../lib/filters";
import { DECISION_STATUS_LABELS, formatDate } from "../../lib/labels";

interface Props {
  rows: InventionSummary[];
  sort: SortKey;
  dir: SortDir;
  onSort: (key: SortKey) => void;
  onOpen: (id: number) => void;
  userName: (id: number | null) => string;
  /** Passed to the detail page so its back link restores these filters. */
  linkState: { from: string };
}

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "irn", label: "Reference" },
  { key: "title", label: "Title" },
  { key: "decision", label: "Decision" },
  { key: "actions", label: "Open actions" },
  { key: "releases", label: "Releases" },
  { key: "candidate", label: "Candidate SEP" },
  { key: "declared", label: "ETSI" },
  { key: "owner", label: "Owner" },
  { key: "assignee", label: "Assignee" },
  { key: "updated", label: "Updated" },
];

export function PortfolioTable({ rows, sort, dir, onSort, onOpen, userName, linkState }: Props) {
  return (
    <div className="overflow-x-auto rounded-lg border border-neutral-200 bg-white shadow-sm">
      <table className="min-w-full text-[13px] leading-snug">
        <thead className="bg-neutral-50">
          <tr className="border-b border-neutral-200 text-left">
            {COLUMNS.map((col) => {
              const active = sort === col.key;
              return (
                <th
                  key={col.key}
                  scope="col"
                  aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : "none"}
                  className="px-2 py-1.5"
                >
                  <button
                    type="button"
                    onClick={() => onSort(col.key)}
                    className={`inline-flex items-center gap-1 text-xs font-semibold uppercase tracking-wide ${
                      active ? "text-brand-dark" : "text-neutral-500 hover:text-ink"
                    }`}
                  >
                    {col.label}
                    <span aria-hidden className="w-3">
                      {active ? (dir === "asc" ? "▲" : "▼") : ""}
                    </span>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody className="divide-y divide-neutral-100">
          {rows.map((r) => (
            <tr key={r.id} onClick={() => onOpen(r.id)} className="cursor-pointer hover:bg-neutral-50">
              <td className="w-36 max-w-[9rem] px-2 py-1.5 align-top">
                <div className="flex flex-wrap items-center gap-1">
                  <span className="whitespace-nowrap font-mono text-xs font-medium text-ink">{r.irn_display}</span>
                  <IrnBadges inv={r} />
                </div>
                {r.additional_reference && (
                  <div className="truncate font-mono text-xs text-neutral-500" title={r.additional_reference}>
                    {r.additional_reference}
                  </div>
                )}
              </td>
              <td className="max-w-md px-2 py-1.5 align-top">
                <Link
                  to={`/inventions/${r.id}`}
                  state={linkState}
                  onClick={(e) => e.stopPropagation()}
                  className="font-medium text-ink hover:text-brand-dark hover:underline"
                >
                  {r.title}
                </Link>
                {r.lead_inventor && <div className="text-xs text-neutral-500">{r.lead_inventor}</div>}
              </td>
              <td className="whitespace-nowrap px-2 py-1.5 align-top">
                <Badge>{DECISION_STATUS_LABELS[r.decision_status]}</Badge>
              </td>
              <td className="px-2 py-1.5 align-top">
                <div className="flex flex-wrap gap-1">
                  {r.open_ip_team_actions > 0 && (
                    <Badge tone="brand" title="Open action items for the IP team">IP team {r.open_ip_team_actions}</Badge>
                  )}
                  {r.open_inventor_actions > 0 && (
                    <Badge tone="warning" title="Open action items for the inventor">
                      Inventor {r.open_inventor_actions}
                    </Badge>
                  )}
                  {!r.open_ip_team_actions && !r.open_inventor_actions && <span className="text-neutral-400">—</span>}
                </div>
              </td>
              <td className="px-2 py-1.5 align-top">
                <div className="flex flex-wrap gap-1">
                  {r.release_codes.length
                    ? r.release_codes.map((code) => (
                        <Badge key={code} tone="muted">
                          {code}
                        </Badge>
                      ))
                    : <span className="text-neutral-400">—</span>}
                </div>
              </td>
              <td className="px-2 py-1.5 align-top">
                {r.has_candidate_sep ? <Badge tone="brand">Yes</Badge> : <span className="text-neutral-400">—</span>}
              </td>
              <td className="px-2 py-1.5 align-top">
                {r.is_declared ? <Badge tone="success">Declared</Badge> : <span className="text-neutral-400">—</span>}
              </td>
              <td className="whitespace-nowrap px-2 py-1.5 align-top">{userName(r.owner_id)}</td>
              <td className="whitespace-nowrap px-2 py-1.5 align-top">{userName(r.assignee_id)}</td>
              <td className="whitespace-nowrap px-2 py-1.5 align-top text-neutral-500">{formatDate(r.updated_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
