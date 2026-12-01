import type { ReactNode } from "react";
import type { InventionSummary } from "../api/types";

type Tone = "neutral" | "brand" | "success" | "warning" | "muted";

const TONES: Record<Tone, string> = {
  neutral: "bg-neutral-100 text-neutral-700 ring-neutral-200",
  brand: "bg-brand-soft text-brand-dark ring-brand-tint", // highlight only
  success: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  warning: "bg-amber-50 text-amber-800 ring-amber-300",
  muted: "bg-white text-neutral-500 ring-neutral-200",
};

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}

/** Reference-number status: verified, pending, or open corporate mismatches. */
export function IrnBadges({ inv }: { inv: Pick<InventionSummary, "irn_value" | "irn_verified" | "open_mismatch_count"> }) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      {!inv.irn_value && <Badge tone="muted">Pending</Badge>}
      {inv.irn_value && inv.irn_verified && <Badge tone="success">Verified</Badge>}
      {inv.open_mismatch_count > 0 && (
        <Badge tone="warning" title="Differs from corporate IPMS; needs review">
          ⚠ {inv.open_mismatch_count} mismatch{inv.open_mismatch_count === 1 ? "" : "es"}
        </Badge>
      )}
    </span>
  );
}

export function Card({ title, aside, children }: { title?: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-neutral-200 bg-white shadow-sm">
      {title && (
        <header className="flex items-center justify-between border-b border-neutral-200 px-5 py-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-neutral-600">{title}</h2>
          {aside}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function StateMessage({ kind, children }: { kind: "loading" | "error" | "empty"; children: ReactNode }) {
  const style =
    kind === "error"
      ? "border-red-200 bg-red-50 text-red-800"
      : "border-neutral-200 bg-white text-neutral-500";
  return (
    <div role={kind === "error" ? "alert" : "status"} className={`rounded-lg border px-5 py-8 text-center text-sm ${style}`}>
      {children}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-neutral-500">{children}</p>;
}

/** Simple read-only table used on the detail page. */
export function DataTable({ headers, rows }: { headers: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="border-b border-neutral-200 text-left text-xs uppercase tracking-wide text-neutral-500">
            {headers.map((h) => (
              <th key={h} scope="col" className="px-3 py-2 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-neutral-100">
          {rows.map((cells, i) => (
            <tr key={i}>
              {cells.map((cell, j) => (
                <td key={j} className="px-3 py-2 align-top">
                  {cell ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const dash = (value: string | null | undefined) => (value ? value : "—");

/** Shown in place of a form when the signed-in user's role doesn't allow the change. */
export function NoPermission({ what }: { what: string }) {
  return (
    <div role="note" className="rounded-lg border border-neutral-200 bg-neutral-50 px-5 py-4 text-sm text-neutral-600">
      You can view this, but your role doesn't allow you to {what}. Ask the admin if you need to.
    </div>
  );
}
