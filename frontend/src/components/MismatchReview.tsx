import { apiSend } from "../api/client";
import { useApiMutation } from "../api/hooks";
import type { Mismatch } from "../api/types";
import { useAuth } from "../auth";
import { humanizeField } from "../lib/labels";
import { Button, ErrorText } from "./form";
import { Badge, DataTable, dash } from "./ui";

const SOURCE_LABELS = { corp_check: "Corporate check", ip_dbms_import: "IP DBMS import" } as const;

/**
 * Differences between this tool and corporate IPMS / the IP DBMS export. Nothing is changed
 * until a person decides: accept the IP DBMS value, or keep the tool's value.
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
        headers={["Field", "In this tool", "In corporate IPMS / IP DBMS", "Source", ""]}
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
              {m.source === "ip_dbms_import" && can("idea.edit") && (
                <Button size="sm" disabled={busy} onClick={() => accept.mutate(m.id)}>
                  Use IP DBMS value
                </Button>
              )}
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => keep.mutate(m.id)}>
                {m.source === "ip_dbms_import" ? "Keep this tool's value" : "Mark reviewed"}
              </Button>
            </span>
          ) : null,
        ])}
      />
    </div>
  );
}
