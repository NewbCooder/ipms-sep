import { useState } from "react";
import { Link } from "react-router";
import { useMyActionItems } from "../../api/hooks";
import type { ActionItem } from "../../api/types";
import { useMe } from "../../auth";
import { ActionControls } from "../../components/notes";
import { formatDate } from "../../lib/labels";

const PAGE = 5;

function ItemList({ items, inventors }: { items: ActionItem[]; inventors: string[] }) {
  const [all, setAll] = useState(false);
  if (!items.length) return <p className="text-sm text-neutral-500">Nothing open.</p>;
  const shown = all ? items : items.slice(0, PAGE);
  return (
    <>
      <ul className="divide-y divide-neutral-100">
        {shown.map((n) => (
          <li key={n.id} className="flex flex-wrap items-start justify-between gap-2 border-l-4 border-brand py-1 pl-2">
            <div className="min-w-0 flex-1 text-sm">
              <div className="flex flex-wrap items-baseline gap-x-2">
                <span className="text-xs text-neutral-500">{formatDate(n.note_date)}</span>
                <Link to={`/inventions/${n.invention.id}`} className="font-mono text-xs text-brand-dark hover:underline">
                  {n.internal_file_number ?? n.invention.irn_display}
                </Link>
                <span className="font-medium">{n.name}</span>
              </div>
              <div className="truncate text-neutral-600" title={n.invention.title}>
                {n.invention.title}
                {n.description && <span className="text-neutral-500"> · {n.description}</span>}
              </div>
            </div>
            <ActionControls note={n} inventors={inventors} />
          </li>
        ))}
      </ul>
      {items.length > PAGE && (
        <button type="button" onClick={() => setAll(!all)} className="mt-1 text-sm font-medium text-brand-dark hover:underline">
          {all ? "Show fewer" : `Show all ${items.length}`}
        </button>
      )}
    </>
  );
}

/**
 * Open action items for the signed-in user: those where they are an inventor, and, for IP
 * team members, the IP team's. Shown on the portfolio so they are seen first thing.
 */
export function MyActionItems() {
  const me = useMe();
  const query = useMyActionItems();
  if (!query.data) return null;
  const { inventor, ip_team, is_ip_team } = query.data;
  if (!inventor.length && !ip_team.length) return null;
  return (
    <section aria-label="My action items" className="rounded-lg border border-neutral-200 bg-white shadow-sm">
      <details open>
      <summary className="cursor-pointer px-4 py-2">
        <h2 className="inline text-sm font-semibold uppercase tracking-wide text-neutral-600">
          My action items ({inventor.length + ip_team.length})
        </h2>
      </summary>
      <div className={`grid gap-4 border-t border-neutral-200 px-4 py-3 ${is_ip_team && inventor.length ? "lg:grid-cols-2" : ""}`}>
        {inventor.length > 0 && (
          <div>
            <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">
              As inventor ({inventor.length})
            </h3>
            <ItemList items={inventor} inventors={[me.display_name]} />
          </div>
        )}
        {is_ip_team && (
          <div>
            <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">
              IP team ({ip_team.length})
            </h3>
            <ItemList items={ip_team} inventors={[]} />
          </div>
        )}
      </div>
      </details>
    </section>
  );
}
