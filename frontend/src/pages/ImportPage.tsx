import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { apiUpload } from "../api/client";
import { useApiMutation } from "../api/hooks";
import type { ImportReport, PortfolioReport, SpecsReport } from "../api/types";
import { useAuth } from "../auth";
import { ExportButton } from "../components/ExportButton";
import { Button, ErrorText } from "../components/form";
import { Card, NoPermission } from "../components/ui";

type AnyReport = ImportReport | SpecsReport | PortfolioReport;
type Line = { key: string; label: string; warn?: boolean };

interface Kind {
  id: "ipdbms" | "portfolio" | "specs";
  title: string;
  endpoint: string;
  permission: "ipdbms.import" | "standardization.edit";
  fileLabel: string;
  intro: ReactNode;
  lines: Line[];
  /** Lines that don't count as "something new". */
  ignore: string[];
}

const KINDS: Kind[] = [
  {
    id: "ipdbms",
    title: "IP DBMS export",
    endpoint: "/api/import/ipdbms",
    permission: "ipdbms.import",
    fileLabel: "IP DBMS export",
    intro: (
      <>
        <p>
          Use the Excel export of the IP DBMS search (sheet “Property right”). Rows are matched on the internal file
          number, so the same file can be imported again safely.
        </p>
        <ul className="list-disc pl-5">
          <li>New inventions, families, filings and remarks are added. Subsequent filings join their family.</li>
          <li>Empty fields are filled in. Values already in this tool are never overwritten.</li>
          <li>Where the export differs, the invention is flagged for review: you decide which value to keep.</li>
          <li>Remarks that need action become action items for the IP team or the inventor.</li>
        </ul>
      </>
    ),
    lines: [
      { key: "inventions_added", label: "New inventions" },
      { key: "families_added", label: "New patent families" },
      { key: "filings_added", label: "New filings (first and subsequent)" },
      { key: "numbers_added", label: "New publication / grant numbers" },
      { key: "notes_added", label: "New notes (remarks)" },
      { key: "action_items_opened", label: "New open action items" },
      { key: "release_links_added", label: "New release links" },
      { key: "declarations_added", label: "New ETSI declaration records" },
      { key: "fields_filled", label: "Empty fields filled in" },
      { key: "differences_flagged", label: "Differences flagged for review (not changed)", warn: true },
      { key: "unchanged_filings", label: "Filings with nothing new" },
    ],
    ignore: ["unchanged_filings"],
  },
  {
    id: "portfolio",
    title: "Essentiality mapping (WCT portfolio)",
    endpoint: "/api/import/portfolio",
    permission: "ipdbms.import",
    fileLabel: "WCT portfolio workbook",
    intro: (
      <>
        <p>
          The WCT portfolio workbook: one sheet per portfolio category (e.g. Granted, Priorities, Nationalization,
          Rest), with the essentiality mapping columns (SSO/SDO group, release, study/work item or standard number,
          part/section, relevance).
        </p>
        <ul className="list-disc pl-5">
          <li>Rows are linked to the IPs already in the portal by internal file number and family number.</li>
          <li>
            Each release and specification becomes a release mapping (candidate SEP “Under evaluation”) with its
            clauses; “Rel19/20” gives both releases. Relevance goes to the assessment notes.
          </li>
          <li>Portfolio category and national phase entry date are recorded per filing.</li>
          <li>Filings missing from the IP DBMS export (e.g. the PCT application) are added to their family.</li>
          <li>Nothing is overwritten: differences are flagged for review. Families not in the portal are skipped.</li>
        </ul>
      </>
    ),
    lines: [
      { key: "rows_matched", label: "Rows linked to IPs in the portal" },
      { key: "mappings_added", label: "New release / spec mappings" },
      { key: "filings_added", label: "New filings added to their family" },
      { key: "numbers_added", label: "New publication / grant numbers" },
      { key: "notes_added", label: "New notes" },
      { key: "fields_filled", label: "Empty fields filled in" },
      { key: "differences_flagged", label: "Differences flagged for review (not changed)", warn: true },
      { key: "unchanged_rows", label: "Rows with nothing new" },
    ],
    ignore: ["rows_matched", "unchanged_rows"],
  },
  {
    id: "specs",
    title: "Specs & clauses",
    endpoint: "/api/import/specs",
    permission: "standardization.edit",
    fileLabel: "Specs and clauses sheet",
    intro: (
      <>
        <p>
          The relevant 3GPP specifications and clauses of the IPs already in the portal. Download the template: it lists
          every IP with its current releases. Fill in release, TS number, version, clause (and optionally mapping type,
          candidate SEP, claim chart reference, notes), then upload it here.
        </p>
        <ul className="list-disc pl-5">
          <li>Only IPs already in the portal are updated; rows for other IPs are listed and skipped.</li>
          <li>A release + TS not yet assessed is added; empty fields are filled in.</li>
          <li>Values already in this tool are never overwritten: differences are flagged for review.</li>
          <li>Your own sheet works too if it has columns like “Internal Reference Number”, “Release”, “TS”, “Clause”.</li>
        </ul>
        <div className="pt-1">
          <ExportButton path="/api/import/specs/template.xlsx" label="Download template (all IPs in the portal)" />
        </div>
      </>
    ),
    lines: [
      { key: "rows_matched", label: "Rows matched to IPs in the portal" },
      { key: "mappings_added", label: "New release / spec mappings" },
      { key: "fields_filled", label: "Empty fields filled in" },
      { key: "differences_flagged", label: "Differences flagged for review (not changed)", warn: true },
      { key: "unchanged_rows", label: "Rows with nothing new" },
    ],
    ignore: ["rows_matched", "unchanged_rows"],
  },
];

function Report({ report, kind }: { report: AnyReport; kind: Kind }) {
  const values = report as unknown as Record<string, number>;
  const notInPortal = "not_in_portal" in report ? report.not_in_portal : [];
  return (
    <div className="space-y-3">
      <p className="text-sm text-neutral-600">{report.rows_read} rows read from the file.</p>
      <dl className="grid max-w-xl grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-sm">
        {kind.lines.map(({ key, label, warn }) => (
          <div key={key} className="contents">
            <dt className={warn && values[key] ? "text-amber-800" : ""}>{label}</dt>
            <dd className="text-right font-mono">{values[key]}</dd>
          </div>
        ))}
      </dl>
      {notInPortal.length > 0 && (
        <details className="rounded-md border border-neutral-200 p-3 text-sm">
          <summary className="cursor-pointer">Not in the portal, skipped ({notInPortal.length})</summary>
          <ul className="mt-1 list-disc pl-5 text-neutral-600">
            {notInPortal.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </details>
      )}
      {report.warnings.length > 0 && (
        <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          <p className="font-medium">Warnings</p>
          <ul className="list-disc pl-5">
            {report.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ImportFlow({ kind }: { kind: Kind }) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<AnyReport | null>(null);
  const [done, setDone] = useState<AnyReport | null>(null);

  const send = useApiMutation((commit: boolean) => {
    const form = new FormData();
    form.append("file", file as File);
    form.append("commit", commit ? "true" : "false");
    return apiUpload<AnyReport>(kind.endpoint, form);
  });

  const values = preview as unknown as Record<string, number> | null;
  const nothingNew =
    values !== null &&
    kind.lines.filter((l) => !kind.ignore.includes(l.key)).every(({ key }) => values[key] === 0);

  return (
    <>
      <Card title="1. Choose the file">
        <div className="space-y-2 text-sm text-neutral-600">
          {kind.intro}
          <input
            type="file"
            aria-label={kind.fileLabel}
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setPreview(null);
              setDone(null);
              send.reset();
            }}
            className="block text-sm file:mr-3 file:rounded-md file:border file:border-neutral-300 file:bg-white file:px-3 file:py-1.5 file:text-sm file:font-medium hover:file:bg-neutral-50"
          />
          <div>
            <Button disabled={!file || send.isPending} onClick={() => send.mutate(false, { onSuccess: (r) => setPreview(r) })}>
              {send.isPending && !preview ? "Reading…" : "Preview changes"}
            </Button>
          </div>
        </div>
      </Card>

      <ErrorText error={send.error} />

      {preview && !done && (
        <Card title="2. Preview — nothing saved yet">
          <Report report={preview} kind={kind} />
          <div className="mt-4 flex items-center gap-3">
            <Button
              variant="primary"
              disabled={send.isPending || nothingNew}
              onClick={() => send.mutate(true, { onSuccess: (r) => setDone(r) })}
            >
              {send.isPending ? "Importing…" : "Import these changes"}
            </Button>
            {nothingNew && <span className="text-sm text-neutral-600">Nothing new in this file.</span>}
          </div>
        </Card>
      )}

      {done && (
        <Card title="Imported">
          <Report report={done} kind={kind} />
          <p className="mt-4 text-sm">
            <Link to="/" className="font-medium text-brand-dark hover:underline">
              Back to the portfolio
            </Link>
          </p>
        </Card>
      )}
    </>
  );
}

/**
 * Upload an Excel file: the IP DBMS export, or the specs & clauses sheet. Always a preview
 * first; only what is new is added and values already in the tool are never overwritten.
 */
export function ImportPage() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const allowed = KINDS.filter((k) => can(k.permission));
  if (!allowed.length) return <NoPermission what="import Excel files" />;
  const kind = allowed.find((k) => k.id === params.get("kind")) ?? allowed[0];

  return (
    <div className="space-y-4">
      <Link to="/" className="text-sm font-medium text-neutral-600 hover:text-brand-dark">
        ← Portfolio
      </Link>
      <h1 className="text-xl font-semibold tracking-tight">Import from Excel</h1>
      {allowed.length > 1 && (
        <div role="tablist" className="flex gap-1 border-b border-neutral-200">
          {allowed.map((k) => (
            <button
              key={k.id}
              type="button"
              role="tab"
              aria-selected={k.id === kind.id}
              onClick={() => setParams({ kind: k.id }, { replace: true })}
              className={`-mb-px border-b-2 px-3 py-1.5 text-sm font-medium ${
                k.id === kind.id ? "border-brand text-ink" : "border-transparent text-neutral-500 hover:text-ink"
              }`}
            >
              {k.title}
            </button>
          ))}
        </div>
      )}
      <ImportFlow key={kind.id} kind={kind} />
    </div>
  );
}
