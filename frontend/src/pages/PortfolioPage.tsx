import { useCallback, useMemo } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { useInventions, useMe, useReleases, useUsers } from "../api/hooks";
import { ExportButton } from "../components/ExportButton";
import { StateMessage } from "../components/ui";
import {
  DEFAULT_FILTERS,
  activeFilterCount,
  filtersFromParams,
  filtersToParams,
  sortInventions,
  toApiQuery,
  type PortfolioFilters,
  type SortKey,
} from "../lib/filters";
import { useCurrentUser } from "../user";
import { FilterBar } from "./portfolio/FilterBar";
import { PortfolioTable } from "./portfolio/PortfolioTable";

export function PortfolioPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const { username } = useCurrentUser();

  const releases = useReleases();
  const users = useUsers();
  const me = useMe(username);

  const parsed = filtersFromParams(params);
  // A release code the backend doesn't know (e.g. an old bookmark) is ignored.
  const filters: PortfolioFilters =
    releases.data && parsed.release && !releases.data.some((r) => r.code === parsed.release)
      ? { ...parsed, release: "" }
      : parsed;

  const apiQuery = toApiQuery(filters, me.data?.id);
  const list = useInventions(apiQuery);
  const all = useInventions({});

  const paramString = params.toString();
  const update = useCallback(
    (patch: Partial<PortfolioFilters>) => {
      const current = filtersFromParams(new URLSearchParams(paramString));
      setParams(filtersToParams({ ...current, ...patch }), { replace: true });
    },
    [paramString, setParams],
  );

  const onSort = (key: SortKey) =>
    update(filters.sort === key ? { dir: filters.dir === "asc" ? "desc" : "asc" } : { sort: key, dir: "asc" });

  const userName = useCallback(
    (id: number | null) => {
      if (id === null) return "—";
      return users.data?.find((u) => u.id === id)?.display_name ?? `User #${id}`;
    },
    [users.data],
  );

  const rows = useMemo(() => {
    const order = new Map((releases.data ?? []).map((r) => [r.code, r.sort_order]));
    return sortInventions(list.data ?? [], filters.sort, filters.dir, userName, (c) => order.get(c) ?? -1);
  }, [list.data, filters.sort, filters.dir, userName, releases.data]);

  const filterCount = activeFilterCount(filters);
  const total = all.data?.length;
  // "Assigned to me" can't be applied until we know who "me" is.
  const waitingForMe = filters.mine && !me.data;
  const linkState = { from: location.search };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Portfolio</h1>
          <p className="text-sm text-neutral-500" aria-live="polite">
            {list.data && total !== undefined && !waitingForMe
              ? filterCount
                ? `${list.data.length} of ${total} inventions`
                : `${total} inventions`
              : " "}
          </p>
        </div>
        <div className="flex items-center gap-4">
          {filterCount > 0 && (
            <button
              type="button"
              onClick={() => setParams(filtersToParams({ ...DEFAULT_FILTERS, sort: filters.sort, dir: filters.dir }))}
              className="text-sm font-medium text-brand-dark hover:underline"
            >
              Clear filters ({filterCount})
            </button>
          )}
          <ExportButton path="/api/export.xlsx" params={apiQuery} />
          <Link
            to="/inventions/new"
            className="rounded-md bg-brand px-3.5 py-1.5 text-sm font-medium text-white hover:bg-brand-dark"
          >
            + New invention
          </Link>
        </div>
      </div>

      <FilterBar filters={filters} releases={releases.data ?? []} onChange={update} />

      {list.isError ? (
        <StateMessage kind="error">{list.error.message}</StateMessage>
      ) : list.isPending || waitingForMe ? (
        <StateMessage kind="loading">Loading inventions…</StateMessage>
      ) : rows.length === 0 ? (
        <StateMessage kind="empty">
          {filterCount ? "No inventions match these filters." : "No inventions yet."}
        </StateMessage>
      ) : (
        <PortfolioTable
          rows={rows}
          sort={filters.sort}
          dir={filters.dir}
          onSort={onSort}
          onOpen={(id) => navigate(`/inventions/${id}`, { state: linkState })}
          userName={userName}
          linkState={linkState}
        />
      )}
    </div>
  );
}
