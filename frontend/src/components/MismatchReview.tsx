import { apiSend } from "../api/client";
import { useApiMutation } from "../api/hooks";
import type { Mismatch } from "../api/types";
import { useAuth } from "../auth";
import { humanizeField } from "../lib/labels";
import { Button, ErrorText } from "./form";
import { Badge, DataTable, dash } from "./ui";

const SOURCE_LABELS = { corp_check: "Corporate check", ip_dbms_import: "IP DBMS import", sync: "Another PC" } as const;

/**
 * Differences with corporate IPMS, the IP DBMS export, or another PC (a value changed
 * differently on two PCs). Nothing is changed until a person decides; the decision is then
 * shared with the other PCs.
 */
export function MismatchReview({ mismatches }: { mismatches: Mismatch[] }) {
  const { can } = useAuth();
  const review = can("corp.check");
  const accept = useApiMutation((id: number) => apiSend("POST", `/api/mismatches/${id}/accept`));
  const keep = useApiMutation((id: number) => apiSend("POST", `/api/mismatches/${id}/resolve`));
  const busy = accept.isPending || keep.isPending;
  return (
    <div className="space-y-2">
      <ErrorText error={accept.error ?? keep.error} />
      <DataTable
        headers={["Field", "In this tool", "Other value", "Source", ""]}
        rows={mismatches.map((m) => [
          humanizeField(m.field),
          <div className="max-h-40 overflow-auto whitespace-pre-line">{dash(m.local_value)}</div>,
          m.corporate_value === null ? (
            <span className="text-neutral-500">not found</span>
          ) : (
            <div className="max-h-40 overflow-auto whitespace-pre-line">{m.corporate_value}</div>
          ),
          <Badge tone="muted">{SOURCE_LABELS[m.source]}</Badge>,
          review ? (
            <span className="inline-flex flex-wrap gap-1">
              {m.source !== "corp_check" && can("idea.edit") && (
                <Button size="sm" disabled={busy} onClick={() => accept.mutate(m.id)}>
                  {m.source === "sync" ? "Use the other PC's value" : "Use IP DBMS value"}
                </Button>
              )}
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => keep.mutate(m.id)}>
                {m.source === "corp_check" ? "Mark reviewed" : "Keep this tool's value"}
              </Button>
            </span>
          ) : null,
        ])}
      />
    </div>
  );
}
