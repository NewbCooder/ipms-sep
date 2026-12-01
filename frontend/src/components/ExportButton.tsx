import { useState } from "react";
import { apiDownload } from "../api/client";
import { Button } from "./form";

/** Downloads an Excel export. Errors are shown next to the button. */
export function ExportButton({
  path,
  params,
  label = "Export to Excel",
}: {
  path: string;
  params?: Record<string, string>;
  label?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      await apiDownload(path, params);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <span className="inline-flex items-center gap-2">
      {error && (
        <span role="alert" className="text-sm text-red-700">
          Export failed: {error}
        </span>
      )}
      <Button onClick={() => void run()} disabled={busy}>
        {busy ? "Preparing…" : label}
      </Button>
    </span>
  );
}
