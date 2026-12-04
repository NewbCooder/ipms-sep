import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { ApiError, apiSend, downloadUrl } from "../api/client";
import { useApiMutation, useInvention, useInventionHistory, useUsers } from "../api/hooks";
import type { ActionOwner, AuditEntry, InventionDetail, Note, Patent, PatentFamily, Permission } from "../api/types";
import { useAuth } from "../auth";
import { ExportButton } from "../components/ExportButton";
import { Button, ErrorText, Field, Select, TextInput, orNull } from "../components/form";
import { MismatchReview } from "../components/MismatchReview";
import { ActionControls, NotesList } from "../components/notes";
import { orderedFilings } from "../lib/filings";
import { Badge, Card, DataTable, Empty, IrnBadges, StateMessage, dash } from "../components/ui";
import {
  ATTACHMENT_KIND_LABELS,
  AUDIT_ACTION_LABELS,
  CANDIDATE_SEP_LABELS,
  DECISION_STATUS_LABELS,
  ENTITY_LABELS,
  FILING_ROLE_LABELS,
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

function FilingNotes({
  patent,
  notes,
  inventors,
  userName,
}: {
  patent: Patent;
  notes: Note[];
  inventors: string[];
  userName: (id: number | null) => string;
}) {
  const open = notes.filter((n) => n.is_action && n.action_status === "open");
  return (
    <details open={open.length > 0} className="rounded-md border border-neutral-200 bg-white">
      <summary className="flex cursor-pointer flex-wrap items-center gap-2 px-3 py-2 text-sm">
        <span className="font-mono font-medium">{patent.internal_file_number ?? patent.office}</span>
        {patent.filing_role && <Badge tone="muted">{FILING_ROLE_LABELS[patent.filing_role]}</Badge>}
        <span className="text-neutral-500">
          {notes.length} note{notes.length === 1 ? "" : "s"}
        </span>
        {open.length > 0 && (
          <Badge tone="brand">
            {open.length} open action{open.length === 1 ? "" : "s"}
          </Badge>
        )}
      </summary>
      <div className="border-t border-neutral-100 px-3 py-2">
        <NotesList notes={notes} inventors={inventors} userName={userName} />
      </div>
    </details>
  );
}

function FamilyBlock({
  family,
  index,
  inv,
  userName,
}: {
  family: PatentFamily;
  index: number;
  inv: InventionDetail;
  userName: (id: number | null) => string;
}) {
  const filings = orderedFilings(family.patents);
  const numbersOf = (patentId: number) => family.numbers.filter((n) => n.patent_id === patentId);
  const loose = family.numbers.filter((n) => n.patent_id === null);
  const notesOf = (patentId: number) => inv.notes.filter((n) => n.patent_id === patentId);
  return (
    <div className="rounded-md border border-neutral-200 p-4">
      <div className="mb-3 flex flex-wrap items-baseline gap-x-6 gap-y-1">
        <h3 className="text-sm font-semibold">
          Family {family.family_number ? <span className="font-mono">{family.family_number}</span> : index + 1}
        </h3>
        <span className="text-sm text-neutral-600">Priority date: {formatDate(family.priority_date)}</span>
        <span className="text-sm">
          First filing:{" "}
          {family.application_number ? (
            <span className="font-mono">{family.application_number}</span>
          ) : (
            <span className="text-neutral-500">{filings.length ? "not in the tool" : "not filed yet"}</span>
          )}
          {family.filing_date && <span className="text-neutral-600"> · {formatDate(family.filing_date)}</span>}
        </span>
        {family.disclosure_numbers && family.disclosure_numbers !== inv.irn_value && (
          <span className="text-sm text-neutral-600">
            Disclosures: <span className="font-mono">{family.disclosure_numbers}</span>
          </span>
        )}
      </div>
      {family.notes && <p className="mb-3 text-sm text-neutral-600">{family.notes}</p>}
      {family.claim_1 && (
        <details className="mb-3">
          <summary className="cursor-pointer text-sm font-medium text-neutral-700">Claim 1</summary>
          <p className="mt-1 max-h-72 overflow-auto whitespace-pre-line rounded bg-neutral-50 p-3 text-sm text-neutral-700">
            {family.claim_1}
          </p>
        </details>
      )}

      <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">Filings</h4>
      {filings.length ? (
        <DataTable
          headers={["Filing", "Internal file no.", "Office", "Application no.", "Filed", "Numbers", "Status", "Next annuity"]}
          rows={filings.map((p) => [
            p.filing_role ? (
              <Badge tone={p.filing_role === "first" ? "neutral" : "muted"}>{FILING_ROLE_LABELS[p.filing_role]}</Badge>
            ) : (
              "—"
            ),
            <span className="whitespace-nowrap font-mono">{dash(p.internal_file_number)}</span>,
            <span className="whitespace-nowrap">
              <span className="font-mono">{p.office}</span>
              {p.kind && <span className="block text-xs text-neutral-500">{p.kind}</span>}
            </span>,
            <span className="whitespace-nowrap font-mono">{dash(p.application_number)}</span>,
            <span className="whitespace-nowrap">{formatDate(p.filing_date)}</span>,
            numbersOf(p.id).length ? (
              <span className="flex flex-col">
                {numbersOf(p.id).map((n) => (
                  <span key={n.id} className="whitespace-nowrap">
                    <span className="text-xs text-neutral-500">{NUMBER_KIND_LABELS[n.kind]}:</span>{" "}
                    <span className="font-mono">{n.number}</span>
                    {n.number_date && <span className="text-xs text-neutral-500"> ({formatDate(n.number_date)})</span>}
                  </span>
                ))}
              </span>
            ) : (
              "—"
            ),
            <span>
              <Badge tone={p.status === "granted" ? "success" : "neutral"}>{PATENT_STATUS_LABELS[p.status]}</Badge>
              {p.workflow_status && <span className="mt-0.5 block text-xs text-neutral-500">{p.workflow_status}</span>}
              {p.portfolio_category && (
                <span className="mt-0.5 block text-xs text-neutral-500">Portfolio: {p.portfolio_category}</span>
              )}
              {p.national_phase_due && (
                <span className="block whitespace-nowrap text-xs text-neutral-500">
                  National phase by {formatDate(p.national_phase_due)}
                </span>
              )}
            </span>,
            p.next_annuity_due ? (
              <span className="whitespace-nowrap">
                {formatDate(p.next_annuity_due)}
                {p.next_annuity && <span className="block text-xs text-neutral-500">{p.next_annuity}</span>}
              </span>
            ) : (
              "—"
            ),
          ])}
        />
      ) : (
        <Empty>No filings yet.</Empty>
      )}
      {loose.length > 0 && (
        <p className="mt-2 text-sm text-neutral-600">
          Other numbers:{" "}
          {loose.map((n) => `${NUMBER_KIND_LABELS[n.kind]} ${n.number}`).join(", ")}
        </p>
      )}

      {filings.some((p) => notesOf(p.id).length) && (
        <div className="mt-4 space-y-2">
          <h4 className="text-xs font-medium uppercase tracking-wide text-neutral-500">Notes by filing</h4>
          {filings
            .filter((p) => notesOf(p.id).length)
            .map((p) => (
              <FilingNotes key={p.id} patent={p} notes={notesOf(p.id)} inventors={inv.inventors} userName={userName} />
            ))}
        </div>
      )}
    </div>
  );
}

/** Add a note (optionally an action item for the IP team or the inventor) to the invention or one filing. */
function AddNote({ inv }: { inv: InventionDetail }) {
  const [form, setForm] = useState({ patent_id: "", name: "", description: "", owner: "" as "" | ActionOwner });
  const save = useApiMutation(() =>
    apiSend("POST", `/api/inventions/${inv.id}/notes`, {
      patent_id: form.patent_id ? Number(form.patent_id) : null,
      name: form.name.trim(),
      description: orNull(form.description),
      note_date: new Date().toISOString().slice(0, 10),
      is_action: form.owner !== "",
      action_owner: form.owner || null,
    }),
  );
  const filings = inv.families.flatMap((f) => orderedFilings(f.patents));
  return (
    <form
      className="grid items-end gap-2 md:grid-cols-6"
      onSubmit={(e) => {
        e.preventDefault();
        if (form.name.trim()) save.mutate(undefined, { onSuccess: () => setForm({ ...form, name: "", description: "" }) });
      }}
    >
      <Field label="Filing" htmlFor="note-filing">
        <Select id="note-filing" value={form.patent_id} onChange={(e) => setForm({ ...form, patent_id: e.target.value })}>
          <option value="">Whole invention</option>
          {filings.map((p) => (
            <option key={p.id} value={p.id}>
              {p.internal_file_number ?? p.office}
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Note" htmlFor="note-name" className="md:col-span-2">
        <TextInput id="note-name" value={form.name} maxLength={500} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      </Field>
      <Field label="Remark" htmlFor="note-description" className="md:col-span-2">
        <TextInput
          id="note-description"
          value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
        />
      </Field>
      <Field label="Action item for" htmlFor="note-owner">
        <Select
          id="note-owner"
          value={form.owner}
          onChange={(e) => setForm({ ...form, owner: e.target.value as "" | ActionOwner })}
        >
          <option value="">No action (note only)</option>
          <option value="ip_team">IP team</option>
          <option value="inventor">Inventor</option>
        </Select>
      </Field>
      <div className="md:col-span-6 flex items-center justify-end gap-2">
        <ErrorText error={save.error} />
        <Button type="submit" disabled={!form.name.trim() || save.isPending}>
          Add note
        </Button>
      </div>
    </form>
  );
}

/** Every open action item of this invention, so nothing is missed in a long filing list. */
function OpenActions({ inv }: { inv: InventionDetail }) {
  const open = inv.notes.filter((n) => n.is_action && n.action_status === "open");
  if (!open.length) return null;
  const fileNo = new Map(inv.families.flatMap((f) => f.patents.map((p) => [p.id, p.internal_file_number ?? p.office])));
  const groups: { owner: ActionOwner; title: string }[] = [
    { owner: "inventor", title: "For the inventor" },
    { owner: "ip_team", title: "For the IP team" },
  ];
  return (
    <Card title={`Open action items (${open.length})`}>
      <div className="grid gap-4 lg:grid-cols-2">
        {groups.map(({ owner, title }) => {
          const items = open.filter((n) => n.action_owner === owner);
          return (
            <div key={owner}>
              <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">
                {title} ({items.length})
              </h3>
              {items.length ? (
                <ul className="divide-y divide-neutral-100">
                  {items.map((n) => (
                    <li key={n.id} className="flex flex-wrap items-start justify-between gap-2 border-l-4 border-brand py-2 pl-3">
                      <div className="min-w-0 flex-1 text-sm">
                        <div>
                          <span className="text-xs text-neutral-500">{formatDate(n.note_date)}</span>{" "}
                          {n.patent_id && <span className="font-mono text-xs">{fileNo.get(n.patent_id)}</span>}{" "}
                          <span className="font-medium">{n.name}</span>
                        </div>
                        {n.description && <p className="whitespace-pre-line text-neutral-600">{n.description}</p>}
                      </div>
                      <ActionControls note={n} inventors={inv.inventors} />
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>None.</Empty>
              )}
            </div>
          );
        })}
      </div>
    </Card>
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
  const { can } = useAuth();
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
                {inv.additional_reference && (
                  <div className="text-sm">
                    <span className="text-xs text-neutral-500">Additional reference: </span>
                    <span className="font-mono">{inv.additional_reference}</span>
                  </div>
                )}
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
          <div className="col-span-2">
            <Meta label="Inventors">
              {inv.inventors.length
                ? inv.inventors.map((name, i) => (
                    <span key={name}>
                      {i > 0 && "; "}
                      {name === inv.lead_inventor ? <span className="font-medium">{name} (lead)</span> : name}
                    </span>
                  ))
                : dash(inv.lead_inventor)}
            </Meta>
          </div>
          {(inv.csi_labels || inv.tech_cluster_1 || inv.tech_cluster_2 || inv.tech_cluster_3) && (
            <div className="col-span-2">
              <Meta label="Classification">
                <span className="block">{inv.csi_labels}</span>
                <span className="block text-neutral-600">
                  {[inv.tech_cluster_1, inv.tech_cluster_2, inv.tech_cluster_3].filter(Boolean).join(" › ")}
                </span>
              </Meta>
            </div>
          )}
        </dl>
      </div>

      {inv.open_mismatches.length > 0 && (
        <div role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-5">
          <h2 className="text-sm font-semibold text-amber-900">
            Differs from corporate IPMS / the IP DBMS export — needs review ({inv.open_mismatches.length})
          </h2>
          <p className="mt-1 text-sm text-amber-900/80">
            Nothing here has been changed automatically. Take the IP DBMS value, or keep this tool's value.
          </p>
          <div className="mt-3 max-h-[32rem] overflow-auto rounded bg-white">
            <MismatchReview mismatches={inv.open_mismatches} />
          </div>
        </div>
      )}

      <OpenActions inv={inv} />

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

      <Card title="Patent families, filings and notes">
        {inv.families.length ? (
          <div className="space-y-4">
            {inv.families.map((f, i) => (
              <FamilyBlock key={f.id} family={f} index={i} inv={inv} userName={userName} />
            ))}
          </div>
        ) : (
          <Empty>No patent family yet.</Empty>
        )}
        {inv.notes.some((n) => n.patent_id === null) && (
          <div className="mt-4 space-y-1">
            <h4 className="text-xs font-medium uppercase tracking-wide text-neutral-500">Notes on the whole invention</h4>
            <NotesList notes={inv.notes.filter((n) => n.patent_id === null)} inventors={inv.inventors} userName={userName} />
          </div>
        )}
        {can("idea.edit") && (
          <div className="mt-4 border-t border-neutral-100 pt-4">
            <AddNote inv={inv} />
          </div>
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
            headers={["Release", "Group", "Candidate SEP", "Mapping", "TS", "Version", "Clause", "CR", "Claim chart", "Notes"]}
            rows={inv.release_mappings.map((m) => [
              <span className="whitespace-nowrap font-medium">{m.release.code}</span>,
              <span className="whitespace-nowrap">
                {dash(m.sdo_group)}
                {m.work_item && <span className="block text-xs text-neutral-500">{m.work_item}</span>}
              </span>,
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
