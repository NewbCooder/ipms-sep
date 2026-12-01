import { apiSend } from "../../api/client";
import { useApiMutation } from "../../api/hooks";
import type { InventionDetail } from "../../api/types";
import { Button, ErrorText } from "../../components/form";
import { Card, DataTable, dash } from "../../components/ui";
import { useAuth } from "../../auth";
import { humanizeField } from "../../lib/labels";

/** Compare with corporate IPMS. Differences are flagged for review; nothing is overwritten. */
export function CorpCheckPanel({ inv }: { inv: InventionDetail }) {
  const { can } = useAuth();
  const allowed = can("corp.check");
  const check = useApiMutation(() => apiSend("POST", `/api/inventions/${inv.id}/corp-check`));
  const resolve = useApiMutation((id: number) => apiSend("POST", `/api/mismatches/${id}/resolve`));

  return (
    <Card
      title="Corporate IPMS"
      aside={
        <Button
          size="sm"
          disabled={!allowed || !inv.irn_value || check.isPending}
          title={
            !allowed
              ? "Your role doesn't allow running the corporate check"
              : inv.irn_value
                ? undefined
                : "Enter and save an Internal Reference Number first"
          }
          onClick={() => check.mutate(undefined)}
        >
          {check.isPending ? "Checking…" : "Check against corporate IPMS"}
        </Button>
      }
    >
      <div className="space-y-3">
        <ErrorText error={check.error ?? resolve.error} />
        {inv.open_mismatches.length ? (
          <>
            <p className="text-sm text-amber-900">
              These differ from corporate IPMS. Nothing was changed automatically: correct the field above if needed,
              or mark the difference as reviewed.
            </p>
            <DataTable
              headers={["Field", "In this tool", "In corporate IPMS", ""]}
              rows={inv.open_mismatches.map((m) => [
                humanizeField(m.field),
                dash(m.local_value),
                m.corporate_value ?? <span className="text-neutral-500">not found</span>,
                allowed ? (
                  <Button size="sm" variant="ghost" disabled={resolve.isPending} onClick={() => resolve.mutate(m.id)}>
                    Mark reviewed
                  </Button>
                ) : null,
              ])}
            />
          </>
        ) : (
          <p className="text-sm text-neutral-600">
            {inv.irn_verified
              ? "Verified: matches corporate IPMS."
              : inv.irn_value
                ? "Not checked yet, or changed since the last check."
                : "No Internal Reference Number yet."}
          </p>
        )}
      </div>
    </Card>
  );
}
