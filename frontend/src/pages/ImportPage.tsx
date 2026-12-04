import { useState } from "react";
import { Link } from "react-router";
import { apiUpload } from "../api/client";
import { useApiMutation } from "../api/hooks";
import type { ImportReport } from "../api/types";
import { useAuth } from "../auth";
import { Button, ErrorText } from "../components/form";
import { Card, NoPermission } from "../components/ui";

const LINES: { key: keyof ImportReport; label: string }[] = [
  { key: "inventions_added", label: "New inventions" },
  { key: "families_added", label: "New patent families" },
  { key: "filings_added", label: "New filings (first and subsequent)" },
  { key: "numbers_added", label: "New publication / grant numbers" },
  { key: "notes_added", label: "New notes (remarks)" },
  { key: "action_items_opened", label: "New open action items" },
  { key: "release_links_added", label: "New release links" },
  { key: "declarations_added", label: "New ETSI declaration records" },
  { key: "fields_filled", label: "Empty fields filled in" },
  { key: "differences_flagged", label: "Differences flagged for review (not changed)" },
  { key: "unchanged_filings", label: "Filings with nothing new" },
];

function Report({ report }: { report: ImportReport }) {
  return (
    <div className="space-y-3">
      <p className="text-sm text-neutral-600">{report.rows_read} rows read from the export.</p>
      <dl className="grid max-w-xl grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-sm">
        {LINES.map(({ key, label }) => (
          <div key={key} className="contents">
            <dt className={key === "differences_flagged" && report.differences_flagged ? "text-amber-800" : ""}>{label}</dt>
            <dd className="text-right font-mono">{report[key] as number}</dd>
          </div>
        ))}
      </dl>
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

/**
 * Upload the IP DBMS Excel export. First a preview of what would change, then the import.
 * Only what is new is added; values already in the tool are never overwritten.
 */
export function ImportPage() {
  const { can } = useAuth();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportReport | null>(null);
  const [done, setDone] = useState<ImportReport | null>(null);

  const send = useApiMutation((commit: boolean) => {
    const form = new FormData();
    form.append("file", file as File);
    form.append("commit", commit ? "true" : "false");
    return apiUpload<ImportReport>("/api/import/ipdbms", form);
  });

  if (!can("ipdbms.import")) return <NoPermission what="import the IP DBMS export" />;

  const nothingNew =
    preview !== null &&
    LINES.filter((l) => l.key !== "unchanged_filings").every(({ key }) => (preview[key] as number) === 0);

  return (
    <div className="space-y-4">
      <Link to="/" className="text-sm font-medium text-neutral-600 hover:text-brand-dark">
        ← Portfolio
      </Link>
      <h1 className="text-2xl font-semibold tracking-tight">Import from IP DBMS</h1>

      <Card title="1. Choose the export">
        <div className="space-y-2 text-sm text-neutral-600">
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
          <input
            type="file"
            aria-label="IP DBMS export"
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
            <Button
              disabled={!file || send.isPending}
              onClick={() => send.mutate(false, { onSuccess: (r) => setPreview(r) })}
            >
              {send.isPending && !preview ? "Reading…" : "Preview changes"}
            </Button>
          </div>
        </div>
      </Card>

      <ErrorText error={send.error} />

      {preview && !done && (
        <Card title="2. Preview — nothing saved yet">
          <Report report={preview} />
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
          <Report report={done} />
          <p className="mt-4 text-sm">
            <Link to="/" className="font-medium text-brand-dark hover:underline">
              Back to the portfolio
            </Link>
          </p>
        </Card>
      )}
    </div>
  );
}
