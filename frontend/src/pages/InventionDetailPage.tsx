import type { ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { ApiError, apiSend, downloadUrl } from "../api/client";
import { useApiMutation, useInvention, useInventionHistory, useUsers } from "../api/hooks";
import type { AuditEntry, InventionDetail, PatentFamily, Permission } from "../api/types";
import { useAuth } from "../auth";
import { ExportButton } from "../components/ExportButton";
import { Button, ErrorText } from "../components/form";
import { Badge, Card, DataTable, Empty, IrnBadges, StateMessage, dash } from "../components/ui";
import {
  ATTACHMENT_KIND_LABELS,
  AUDIT_ACTION_LABELS,
  CANDIDATE_SEP_LABELS,
  DECISION_STATUS_LABELS,
  ENTITY_LABELS,
  MAPPING_TYPE_LABELS,
  NUMBER_KIND_LABELS,
  PATENT_STATUS_LABELS,
  SCOPE_LABELS,
  formatDate,
  formatDateTime,
  formatSize,
  humanizeField,
} from "../lib/labels";

function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-neutral-500">{label}</dt>
      <dd className="mt-0.5 text-sm">{children}</dd>
    </div>
  );
}

function FamilyBlock({ family, index }: { family: PatentFamily; index: number }) {
  const officeOf = (patentId: number | null) => family.patents.find((p) => p.id === patentId)?.office;
  return (
    <div className="rounded-md border border-neutral-200 p-4">
      <div className="mb-3 flex flex-wrap items-baseline gap-x-6 gap-y-1">
        <h3 className="text-sm font-semibold">Family {index + 1}</h3>
        <span className="text-sm">
          Application number:{" "}
          {family.application_number ? (
            <span className="font-mono">{family.application_number}</span>
          ) : (
            <span className="text-neutral-500">not filed yet</span>
          )}
        </span>
        <span className="text-sm text-neutral-600">Filed: {formatDate(family.filing_date)}</span>
      </div>
      {family.notes && <p className="mb-3 text-sm text-neutral-600">{family.notes}</p>}

      <div className="grid gap-4 lg:grid-cols-2">
        <div>
          <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">Jurisdictions</h4>
          {family.patents.length ? (
            <DataTable
              headers={["Office", "Kind", "Filed", "Status"]}
              rows={family.patents.map((p) => [
                <span className="font-mono">{p.office}</span>,
                dash(p.kind),
                formatDate(p.filing_date),
                <Badge tone={p.status === "granted" ? "success" : "neutral"}>{PATENT_STATUS_LABELS[p.status]}</Badge>,
              ])}
            />
          ) : (
            <Empty>No jurisdictions yet.</Empty>
          )}
        </div>
        <div>
          <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">
            Publication / grant / national-phase numbers
          </h4>
          {family.numbers.length ? (
            <DataTable
              headers={["Type", "Number", "Office", "Date"]}
              rows={family.numbers.map((n) => [
                NUMBER_KIND_LABELS[n.kind],
                <span className="font-mono">{n.number}</span>,
                dash(n.office ?? officeOf(n.patent_id)),
                formatDate(n.number_date),
              ])}
            />
          ) : (
            <Empty>No numbers yet.</Empty>
          )}
        </div>
      </div>
    </div>
  );
}

function describeChange(e: AuditEntry): ReactNode {
  if (e.action === "update") {
    return (
      <>
        <span className="font-medium">{humanizeField(e.field ?? "")}</span>:{" "}
        <span className="text-neutral-500 line-through decoration-neutral-300">{dash(e.old_value)}</span> →{" "}
        {dash(e.new_value)}
      </>
    );
  }
  if (e.action === "link") return <>{e.new_value}</>;
  if (e.action === "unlink") return <>{e.old_value}</>;
  return null;
}

function History({ inventionId, userName }: { inventionId: number; userName: (id: number | null) => string }) {
  const history = useInventionHistory(inventionId);
  if (history.isPending) return <Empty>Loading history…</Empty>;
  if (history.isError) return <Empty>Could not load history: {history.error.message}</Empty>;
  if (!history.data.length) return <Empty>No recorded changes.</Empty>;
  return (
    <DataTable
      headers={["When", "Who", "What", "Change"]}
      rows={history.data.map((e) => [
        <span className="whitespace-nowrap text-neutral-600">{formatDateTime(e.timestamp)}</span>,
        <span className="whitespace-nowrap">{e.user_id === null ? "System" : userName(e.user_id)}</span>,
        <span className="whitespace-nowrap">
          {AUDIT_ACTION_LABELS[e.action]} {(ENTITY_LABELS[e.entity_type] ?? e.entity_type).toLowerCase()}
          <span className="text-neutral-400"> #{e.entity_id}</span>
        </span>,
        describeChange(e),
      ])}
    />
  );
}

const EDIT_PERMISSIONS: Permission[] = [
  "idea.edit", "contributions.edit", "standardization.edit", "etsi.edit", "documents.manage", "corp.check",
];

/** Export / Edit / Delete, each shown only to people whose role allows it. */
function DetailActions({ inv }: { inv: InventionDetail }) {
  const { can } = useAuth();
  const navigate = useNavigate();
  const remove = useApiMutation(() => apiSend("DELETE", `/api/inventions/${inv.id}`));
  const confirmDelete = () => {
    const ok = window.confirm(
      `Delete ${inv.irn_display} "${inv.title}" with all its families, mappings, declarations and documents? ` +
        "This can't be undone (the history keeps a record of it).",
    );
    if (ok) remove.mutate(undefined, { onSuccess: () => navigate("/") });
  };
  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex items-center gap-2">
        {can("inventions.delete") && (
          <Button variant="danger" onClick={confirmDelete} disabled={remove.isPending}>
            Delete
          </Button>
        )}
        {can("export") && <ExportButton path={`/api/inventions/${inv.id}/export.xlsx`} label="Export" />}
        {EDIT_PERMISSIONS.some(can) && (
          <Link
            to={`/inventions/${inv.id}/edit/1`}
            className="rounded-md bg-brand px-3.5 py-1.5 text-sm font-medium text-white hover:bg-brand-dark"
          >
            Edit
          </Link>
        )}
      </div>
      <ErrorText error={remove.error} />
    </div>
  );
}

function Detail({ inv, userName }: { inv: InventionDetail; userName: (id: number | null) => string }) {
  return (
    <div className="space-y-5">
      <div className="rounded-lg border border-neutral-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <dl className="grid flex-1 gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <dt className="text-xs font-medium uppercase tracking-wide text-neutral-500">Title</dt>
              <dd>
                <h1 className="text-2xl font-semibold tracking-tight">{inv.title}</h1>
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-neutral-500">Internal Reference Number</dt>
              <dd className="mt-1 space-y-1">
                <div className="font-mono text-sm font-medium">{inv.irn_display}</div>
                <div className="flex flex-wrap items-center gap-1">
                  <IrnBadges inv={inv} />
                  {inv.irn_value && (
                    <span className="text-xs text-neutral-500">
                      ({inv.irn_source === "synced" ? "synced from corporate IPMS" : "entered manually"})
                    </span>
                  )}
                </div>
              </dd>
            </div>
          </dl>
          <DetailActions inv={inv} />
        </div>
        {inv.description && <p className="mt-3 max-w-3xl text-sm text-neutral-600">{inv.description}</p>}
        <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Meta label="Decision status">
            <Badge>{DECISION_STATUS_LABELS[inv.decision_status]}</Badge>
          </Meta>
          <Meta label="Owner">{userName(inv.owner_id)}</Meta>
          <Meta label="Assignee">{userName(inv.assignee_id)}</Meta>
          <Meta label="Last updated">{formatDate(inv.updated_at)}</Meta>
        </dl>
      </div>

      {inv.open_mismatches.length > 0 && (
        <div role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-5">
          <h2 className="text-sm font-semibold text-amber-900">Differs from corporate IPMS — needs review</h2>
          <p className="mt-1 text-sm text-amber-900/80">
            Nothing here has been changed automatically. Compare and correct where needed.
          </p>
          <div className="mt-3">
            <DataTable
              headers={["Field", "In this tool", "In corporate IPMS", "Detected"]}
              rows={inv.open_mismatches.map((m) => [
                humanizeField(m.field),
                dash(m.local_value),
                m.corporate_value ?? <span className="text-neutral-500">not found</span>,
                formatDate(m.detected_at),
              ])}
            />
          </div>
        </div>
      )}

      <Card title="Related disclosure">
        {inv.related_to_existing ? (
          <dl className="grid gap-4 sm:grid-cols-3">
            <Meta label="Builds on">
              <span className="font-mono">{inv.related_disclosure_number}</span>
              {inv.related_invention && (
                <span className="block">
                  <Link to={`/inventions/${inv.related_invention.id}`} className="text-brand-dark hover:underline">
                    {inv.related_invention.title}
                  </Link>
                </span>
              )}
            </Meta>
            <div className="sm:col-span-2">
              <Meta label="What is new">
                <span className="whitespace-pre-line">{inv.what_is_new}</span>
              </Meta>
            </div>
          </dl>
        ) : (
          <Empty>Not related to an existing disclosure.</Empty>
        )}
        {inv.later_disclosures.length > 0 && (
          <div className="mt-4 border-t border-neutral-100 pt-3">
            <Meta label="Later disclosures building on this">
              <ul className="space-y-0.5">
                {inv.later_disclosures.map((d) => (
                  <li key={d.id}>
                    <span className="font-mono text-xs">{d.irn_display}</span>{" "}
                    <Link to={`/inventions/${d.id}`} className="text-brand-dark hover:underline">
                      {d.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </Meta>
          </div>
        )}
      </Card>

      <Card title="Documents">
        {inv.attachments.length ? (
          <DataTable
            headers={["File", "Type", "Size", "Uploaded"]}
            rows={inv.attachments.map((a) => [
              <a href={downloadUrl(a.id)} className="font-medium underline decoration-neutral-300 hover:text-brand-dark">
                {a.filename}
              </a>,
              ATTACHMENT_KIND_LABELS[a.kind],
              formatSize(a.size_bytes),
              `${formatDate(a.created_at)} · ${userName(a.uploaded_by_id)}`,
            ])}
          />
        ) : (
          <Empty>No documents.</Empty>
        )}
      </Card>

      <Card title="Patent families">
        {inv.families.length ? (
          <div className="space-y-4">
            {inv.families.map((f, i) => (
              <FamilyBlock key={f.id} family={f} index={i} />
            ))}
          </div>
        ) : (
          <Empty>No patent family yet.</Empty>
        )}
      </Card>

      <Card title="Contributions">
        {inv.contributions.length ? (
          <DataTable
            headers={["TDoc", "Title", "Group", "Meeting", "Status", "Change requests"]}
            rows={inv.contributions.map((c) => [
              <span className="whitespace-nowrap font-mono">{c.tdoc_number}</span>,
              dash(c.title),
              dash(c.working_group),
              dash(c.meeting),
              dash(c.status),
              c.change_requests.length ? (
                <span className="flex flex-wrap gap-1">
                  {c.change_requests.map((cr) => (
                    <Badge key={cr.id} tone="muted">
                      TS {cr.spec_number} CR{cr.cr_number}
                    </Badge>
                  ))}
                </span>
              ) : (
                "—"
              ),
            ])}
          />
        ) : (
          <Empty>No contributions linked.</Empty>
        )}
      </Card>

      <Card title="Standardization & SEP assessment by release">
        {inv.release_mappings.length ? (
          <DataTable
            headers={["Release", "Candidate SEP", "Mapping", "TS", "Version", "Clause", "CR", "Claim chart", "Notes"]}
            rows={inv.release_mappings.map((m) => [
              <span className="whitespace-nowrap font-medium">{m.release.code}</span>,
              <Badge tone={m.candidate_sep === "yes" ? "brand" : "neutral"}>{CANDIDATE_SEP_LABELS[m.candidate_sep]}</Badge>,
              m.mapping_type ? MAPPING_TYPE_LABELS[m.mapping_type] : "—",
              dash(m.ts_number),
              dash(m.ts_version),
              dash(m.clause),
              m.change_request ? `CR${m.change_request.cr_number}` : "—",
              m.claim_chart_attachment_id ? (
                <a href={downloadUrl(m.claim_chart_attachment_id)} className="underline hover:text-brand-dark">
                  {inv.attachments.find((a) => a.id === m.claim_chart_attachment_id)?.filename ?? "file"}
                </a>
              ) : (
                dash(m.claim_chart_ref)
              ),
              dash(m.assessment_notes),
            ])}
          />
        ) : (
          <Empty>Not assessed against any release yet.</Empty>
        )}
      </Card>

      <Card title="ETSI declarations">
        {inv.etsi_declarations.length ? (
          <DataTable
            headers={["Declaration", "Date", "FRAND", "Scope", "Specs", "Documents"]}
            rows={inv.etsi_declarations.map((d) => [
              <span className="font-mono">{dash(d.declaration_number)}</span>,
              formatDate(d.declaration_date),
              d.frand_commitment ? "Yes" : "No",
              SCOPE_LABELS[d.scope],
              d.relevant_specs.length ? d.relevant_specs.join(", ") : "—",
              [
                ...d.attachment_ids.map((fid) => inv.attachments.find((a) => a.id === fid)?.filename ?? `File #${fid}`),
                ...d.documents,
              ].join(", ") || "—",
            ])}
          />
        ) : (
          <Empty>
            Not declared.{" "}
            {!inv.has_candidate_sep && "A declaration needs at least one release with candidate SEP = Yes."}
          </Empty>
        )}
      </Card>

      <Card title="History">
        <History inventionId={inv.id} userName={userName} />
      </Card>
    </div>
  );
}

export function InventionDetailPage() {
  const { id } = useParams();
  const location = useLocation();
  const inventionId = Number(id);
  const query = useInvention(inventionId);
  const users = useUsers();

  const from = (location.state as { from?: string } | null)?.from ?? "";
  const userName = (uid: number | null) =>
    uid === null ? "—" : (users.data?.find((u) => u.id === uid)?.display_name ?? `User #${uid}`);

  let body: ReactNode;
  if (!Number.isInteger(inventionId) || (query.error instanceof ApiError && query.error.status === 404)) {
    body = <StateMessage kind="empty">This invention does not exist.</StateMessage>;
  } else if (query.isError) {
    body = <StateMessage kind="error">{query.error.message}</StateMessage>;
  } else if (query.isPending) {
    body = <StateMessage kind="loading">Loading invention…</StateMessage>;
  } else {
    body = <Detail inv={query.data} userName={userName} />;
  }

  return (
    <div className="space-y-4">
      <Link to={`/${from}`} className="text-sm font-medium text-neutral-600 hover:text-brand-dark">
        ← Portfolio
      </Link>
      {body}
    </div>
  );
}
