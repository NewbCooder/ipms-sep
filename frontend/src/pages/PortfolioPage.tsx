import { useCallback, useMemo } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { useInventions, useReleases, useUsers } from "../api/hooks";
import { useAuth, useMe } from "../auth";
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
import { FilterBar } from "./portfolio/FilterBar";
import { MyActionItems } from "./portfolio/MyActionItems";
import { PortfolioTable } from "./portfolio/PortfolioTable";

export function PortfolioPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();

  const releases = useReleases();
  const users = useUsers();
  const me = useMe();
  const { can } = useAuth();

  const parsed = filtersFromParams(params);
  // A release code the backend doesn't know (e.g. an old bookmark) is ignored.
  const filters: PortfolioFilters =
    releases.data && parsed.release && !releases.data.some((r) => r.code === parsed.release)
      ? { ...parsed, release: "" }
      : parsed;

  const apiQuery = toApiQuery(filters, me.id);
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
  const linkState = { from: location.search };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Portfolio</h1>
          <p className="text-sm text-neutral-500" aria-live="polite">
            {list.data && total !== undefined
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
          {(can("ipdbms.import") || can("standardization.edit")) && (
            <Link
              to="/import"
              className="rounded-md border border-neutral-300 bg-white px-3.5 py-1.5 text-sm font-medium text-ink hover:bg-neutral-50"
            >
              Import
            </Link>
          )}
          {can("export") && <ExportButton path="/api/export.xlsx" params={apiQuery} />}
          {can("inventions.create") && (
            <Link
              to="/inventions/new"
              className="rounded-md bg-brand px-3.5 py-1.5 text-sm font-medium text-white hover:bg-brand-dark"
            >
              + New invention
            </Link>
          )}
        </div>
      </div>

      <MyActionItems />

      <FilterBar filters={filters} releases={releases.data ?? []} onChange={update} />

      {list.isError ? (
        <StateMessage kind="error">{list.error.message}</StateMessage>
      ) : list.isPending ? (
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
