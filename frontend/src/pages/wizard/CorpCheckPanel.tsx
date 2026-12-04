import { apiSend } from "../../api/client";
import { useApiMutation } from "../../api/hooks";
import type { InventionDetail } from "../../api/types";
import { Button, ErrorText } from "../../components/form";
import { MismatchReview } from "../../components/MismatchReview";
import { Card } from "../../components/ui";
import { useAuth } from "../../auth";

/** Compare with corporate IPMS. Differences are flagged for review; nothing is overwritten. */
export function CorpCheckPanel({ inv }: { inv: InventionDetail }) {
  const { can } = useAuth();
  const allowed = can("corp.check");
  const check = useApiMutation(() => apiSend("POST", `/api/inventions/${inv.id}/corp-check`));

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
        <ErrorText error={check.error} />
        {inv.open_mismatches.length ? (
          <>
            <p className="text-sm text-amber-900">
              These differ from corporate IPMS or the IP DBMS export. Nothing was changed automatically: take the
              IP DBMS value, correct the field yourself, or keep this tool's value.
            </p>
            <MismatchReview mismatches={inv.open_mismatches} />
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
