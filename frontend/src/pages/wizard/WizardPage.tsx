import { Link, Navigate, useNavigate, useParams } from "react-router";
import { useInvention } from "../../api/hooks";
import type { InventionDetail, Permission } from "../../api/types";
import { useAuth } from "../../auth";
import { Button } from "../../components/form";
import { NoPermission, StateMessage } from "../../components/ui";
import { EtsiStep } from "./EtsiStep";
import { IdeaStep } from "./IdeaStep";
import { SepStep } from "./SepStep";
import { ContributionsStep } from "./ContributionsStep";

export const STEPS = ["Idea", "Contributions", "Standardization & SEP assessment", "ETSI reporting"] as const;

/** The permission needed to change each step (1-based). */
export const STEP_PERMISSIONS: Record<number, Permission> = {
  1: "idea.edit",
  2: "contributions.edit",
  3: "standardization.edit",
  4: "etsi.edit",
};

function StepBar({ current, inventionId }: { current: number; inventionId?: number }) {
  const { can } = useAuth();
  return (
    <nav aria-label="Wizard steps">
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {STEPS.map((label, i) => {
          const n = i + 1;
          const active = n === current;
          const reachable = inventionId !== undefined;
          const style = active
            ? "border-brand bg-brand-soft text-brand-dark"
            : "border-neutral-200 bg-white text-neutral-600 hover:border-neutral-300";
          const content = (
            <>
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                  active ? "bg-brand text-white" : "bg-neutral-100 text-neutral-600"
                }`}
              >
                {n}
              </span>
              <span className="text-sm font-medium">{label}</span>
              {!can(STEP_PERMISSIONS[n]) && <span className="ml-auto text-xs text-neutral-400">view only</span>}
            </>
          );
          return (
            <li key={label}>
              {reachable && !active ? (
                <Link
                  to={`/inventions/${inventionId}/edit/${n}`}
                  className={`flex items-center gap-2 rounded-md border px-3 py-2 ${style}`}
                >
                  {content}
                </Link>
              ) : (
                <span
                  aria-current={active ? "step" : undefined}
                  title={reachable ? undefined : "Save the idea first"}
                  className={`flex items-center gap-2 rounded-md border px-3 py-2 ${style} ${
                    reachable || active ? "" : "opacity-50"
                  }`}
                >
                  {content}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function StepNav({ inv, step }: { inv: InventionDetail; step: number }) {
  const navigate = useNavigate();
  return (
    <div className="flex items-center justify-between border-t border-neutral-200 pt-4">
      <div>
        {step > 1 && (
          <Button onClick={() => navigate(`/inventions/${inv.id}/edit/${step - 1}`)}>← {STEPS[step - 2]}</Button>
        )}
      </div>
      <div className="flex gap-2">
        <Button variant={step === STEPS.length ? "primary" : "secondary"} onClick={() => navigate(`/inventions/${inv.id}`)}>
          Done
        </Button>
        {step < STEPS.length && (
          <Button variant="primary" onClick={() => navigate(`/inventions/${inv.id}/edit/${step + 1}`)}>
            {STEPS[step]} →
          </Button>
        )}
      </div>
    </div>
  );
}

export function NewInventionPage() {
  const navigate = useNavigate();
  const { can } = useAuth();
  if (!can("inventions.create")) return <NoPermission what="create inventions" />;
  return (
    <div className="space-y-5">
      <div>
        <Link to="/" className="text-sm font-medium text-neutral-600 hover:text-brand-dark">
          ← Portfolio
        </Link>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">New invention</h1>
      </div>
      <StepBar current={1} />
      <IdeaStep onSaved={(saved, next) => navigate(`/inventions/${saved.id}/edit/${next ? 2 : 1}`)} />
    </div>
  );
}

export function EditInventionPage() {
  const { can } = useAuth();
  const params = useParams();
  const navigate = useNavigate();
  const inventionId = Number(params.id);
  const step = Number(params.step ?? 1);
  const query = useInvention(inventionId);

  if (!Number.isInteger(step) || step < 1 || step > STEPS.length) {
    return <Navigate to={`/inventions/${params.id}/edit/1`} replace />;
  }
  if (query.isPending) return <StateMessage kind="loading">Loading invention…</StateMessage>;
  if (query.isError) return <StateMessage kind="error">{query.error.message}</StateMessage>;
  const inv = query.data;

  return (
    <div className="space-y-5">
      <div>
        <Link to={`/inventions/${inv.id}`} className="text-sm font-medium text-neutral-600 hover:text-brand-dark">
          ← Back to details
        </Link>
        <p className="mt-2 font-mono text-sm text-neutral-600">{inv.irn_display}</p>
        <h1 className="text-2xl font-semibold tracking-tight">{inv.title}</h1>
      </div>
      <StepBar current={step} inventionId={inv.id} />
      <div className="space-y-5">
        {step === 1 && (
          <IdeaStep inv={inv} onSaved={(_saved, next) => next && navigate(`/inventions/${inv.id}/edit/2`)} />
        )}
        {step === 2 && (can("contributions.edit") ? <ContributionsStep inv={inv} /> : <NoPermission what="change contributions" />)}
        {step === 3 &&
          (can("standardization.edit") ? <SepStep inv={inv} /> : <NoPermission what="change the standardization & SEP assessment" />)}
        {step === 4 && (can("etsi.edit") ? <EtsiStep inv={inv} /> : <NoPermission what="change ETSI reporting" />)}
      </div>
      {step > 1 && <StepNav inv={inv} step={step} />}
    </div>
  );
}
