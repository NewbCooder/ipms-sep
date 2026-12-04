import { useRef, useState } from "react";
import { apiSend, apiUpload, downloadUrl } from "../../api/client";
import { useApiMutation, useChangeRequests, useReleases } from "../../api/hooks";
import type { Attachment, CandidateSEP, InventionDetail, MappingType, ReleaseMapping } from "../../api/types";
import { useAuth } from "../../auth";
import { Button, ErrorText, Field, Select, TextArea, TextInput, orNull } from "../../components/form";
import { Badge, Card, Empty, dash } from "../../components/ui";
import { CANDIDATE_SEP_LABELS, CANDIDATE_SEP_VALUES, MAPPING_TYPE_LABELS } from "../../lib/labels";

const CHART_FILES = ".xlsx,.xls,.docx,.doc,.pdf,.pptx,.ppt,.zip";

/**
 * "Upload claim chart…": stores the file with the invention's documents (tagged claim chart)
 * and hands the new document to onUploaded.
 */
function ClaimChartUpload({
  inv,
  label = "Upload claim chart…",
  onUploaded,
}: {
  inv: InventionDetail;
  label?: string;
  onUploaded: (attachment: Attachment) => Promise<unknown> | void;
}) {
  const { can } = useAuth();
  const input = useRef<HTMLInputElement>(null);
  const upload = useApiMutation(async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    form.append("kind", "claim_chart");
    const attachment = await apiUpload<Attachment>(`/api/inventions/${inv.id}/attachments`, form);
    await onUploaded(attachment);
    return attachment;
  });
  if (!can("documents.manage")) return null;
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <input
        ref={input}
        type="file"
        accept={CHART_FILES}
        className="sr-only"
        aria-label={`${label} (${inv.irn_display})`}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) upload.mutate(file);
          e.target.value = "";
        }}
      />
      <Button size="sm" disabled={upload.isPending} onClick={() => input.current?.click()}>
        {upload.isPending ? "Uploading…" : label}
      </Button>
      {upload.error && (
        <span role="alert" className="text-xs text-red-700">
          {upload.error.message}
        </span>
      )}
    </span>
  );
}

interface MappingForm {
  release_id: string;
  candidate_sep: CandidateSEP;
  mapping_type: MappingType | "";
  ts_number: string;
  ts_version: string;
  clause: string;
  sdo_group: string;
  work_item: string;
  change_request_id: string;
  claim_chart_attachment_id: string;
  claim_chart_ref: string;
  assessment_notes: string;
}

function toForm(m?: ReleaseMapping): MappingForm {
  return {
    release_id: m?.release.id.toString() ?? "",
    candidate_sep: m?.candidate_sep ?? "not_yet_evaluated",
    mapping_type: m?.mapping_type ?? "",
    ts_number: m?.ts_number ?? "",
    ts_version: m?.ts_version ?? "",
    clause: m?.clause ?? "",
    sdo_group: m?.sdo_group ?? "",
    work_item: m?.work_item ?? "",
    change_request_id: m?.change_request_id?.toString() ?? "",
    claim_chart_attachment_id: m?.claim_chart_attachment_id?.toString() ?? "",
    claim_chart_ref: m?.claim_chart_ref ?? "",
    assessment_notes: m?.assessment_notes ?? "",
  };
}

function MappingEditor({
  inv,
  mapping,
  onDone,
}: {
  inv: InventionDetail;
  mapping?: ReleaseMapping;
  onDone: () => void;
}) {
  const releases = useReleases();
  const crs = useChangeRequests();
  const [form, setForm] = useState<MappingForm>(() => toForm(mapping));
  const set = <K extends keyof MappingForm>(k: K, v: MappingForm[K]) => setForm((f) => ({ ...f, [k]: v }));
  const save = useApiMutation((body: unknown) =>
    mapping
      ? apiSend("PATCH", `/api/release-mappings/${mapping.id}`, body)
      : apiSend("POST", `/api/inventions/${inv.id}/release-mappings`, body),
  );
  const id = `map-${mapping?.id ?? "new"}`;

  // CRs this invention's TDocs lead to come first; any CR can be chosen.
  const ownCrIds = new Set(inv.contributions.flatMap((c) => c.change_request_ids));
  const crOptions = [...(crs.data ?? [])].sort((a, b) => Number(ownCrIds.has(b.id)) - Number(ownCrIds.has(a.id)));
  const charts = [...inv.attachments].sort((a, b) => Number(b.kind === "claim_chart") - Number(a.kind === "claim_chart"));

  const submit = () =>
    save.mutate(
      {
        release_id: Number(form.release_id),
        candidate_sep: form.candidate_sep,
        mapping_type: form.mapping_type || null,
        ts_number: orNull(form.ts_number),
        ts_version: orNull(form.ts_version),
        clause: orNull(form.clause),
        sdo_group: orNull(form.sdo_group),
        work_item: orNull(form.work_item),
        change_request_id: form.change_request_id ? Number(form.change_request_id) : null,
        claim_chart_attachment_id: form.claim_chart_attachment_id ? Number(form.claim_chart_attachment_id) : null,
        claim_chart_ref: orNull(form.claim_chart_ref),
        assessment_notes: orNull(form.assessment_notes),
      },
      { onSuccess: onDone },
    );

  return (
    <div className="space-y-3 rounded-md border border-brand-tint bg-white p-4">
      <div className="grid gap-3 md:grid-cols-4">
        <Field label="3GPP release" htmlFor={`${id}-release`} required>
          <Select id={`${id}-release`} value={form.release_id} onChange={(e) => set("release_id", e.target.value)}>
            <option value="">Choose…</option>
            {(releases.data ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.code}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Candidate SEP" htmlFor={`${id}-candidate`}>
          <Select id={`${id}-candidate`} value={form.candidate_sep}
            onChange={(e) => set("candidate_sep", e.target.value as CandidateSEP)}>
            {CANDIDATE_SEP_VALUES.map((v) => (
              <option key={v} value={v}>
                {CANDIDATE_SEP_LABELS[v]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Mapping type" htmlFor={`${id}-type`}>
          <Select id={`${id}-type`} value={form.mapping_type}
            onChange={(e) => set("mapping_type", e.target.value as MappingType | "")}>
            <option value="">—</option>
            <option value="full">{MAPPING_TYPE_LABELS.full}</option>
            <option value="partial">{MAPPING_TYPE_LABELS.partial}</option>
          </Select>
        </Field>
        <Field label="Change request" htmlFor={`${id}-cr`}>
          <Select id={`${id}-cr`} value={form.change_request_id} onChange={(e) => set("change_request_id", e.target.value)}>
            <option value="">—</option>
            {crOptions.map((cr) => (
              <option key={cr.id} value={cr.id}>
                TS {cr.spec_number} CR{cr.cr_number}
                {ownCrIds.has(cr.id) ? " (from linked TDoc)" : ""}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="TS number" htmlFor={`${id}-ts`}>
          <TextInput id={`${id}-ts`} value={form.ts_number} placeholder="38.331" onChange={(e) => set("ts_number", e.target.value)} />
        </Field>
        <Field label="Version" htmlFor={`${id}-version`}>
          <TextInput id={`${id}-version`} value={form.ts_version} placeholder="18.0.0" onChange={(e) => set("ts_version", e.target.value)} />
        </Field>
        <Field label="Clause" htmlFor={`${id}-clause`}>
          <TextInput id={`${id}-clause`} value={form.clause} placeholder="5.3.10, 6.3.2" onChange={(e) => set("clause", e.target.value)} />
        </Field>
        <Field label="SSO/SDO group" htmlFor={`${id}-sdo`}>
          <TextInput id={`${id}-sdo`} value={form.sdo_group} placeholder="3GPP/RAN2" onChange={(e) => set("sdo_group", e.target.value)} />
        </Field>
        <Field label="Study / work item" htmlFor={`${id}-wi`}>
          <TextInput id={`${id}-wi`} value={form.work_item} placeholder="NR_AIML_air" onChange={(e) => set("work_item", e.target.value)} />
        </Field>
        <Field
          label="Claim chart file"
          htmlFor={`${id}-chart`}
          hint={
            <ClaimChartUpload
              inv={inv}
              label="Upload a new claim chart…"
              onUploaded={(a) => set("claim_chart_attachment_id", String(a.id))}
            />
          }
        >
          <Select id={`${id}-chart`} value={form.claim_chart_attachment_id}
            onChange={(e) => set("claim_chart_attachment_id", e.target.value)}>
            <option value="">—</option>
            {charts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.filename}
              </option>
            ))}
            {form.claim_chart_attachment_id && !charts.some((a) => String(a.id) === form.claim_chart_attachment_id) && (
              <option value={form.claim_chart_attachment_id}>Uploaded file</option>
            )}
          </Select>
        </Field>
        <Field label="Claim chart reference (link or location)" htmlFor={`${id}-chart-ref`} className="md:col-span-2">
          <TextInput id={`${id}-chart-ref`} value={form.claim_chart_ref} onChange={(e) => set("claim_chart_ref", e.target.value)} />
        </Field>
        <Field label="Assessment notes" htmlFor={`${id}-notes`} className="md:col-span-2">
          <TextArea id={`${id}-notes`} rows={2} value={form.assessment_notes} onChange={(e) => set("assessment_notes", e.target.value)} />
        </Field>
      </div>
      <ErrorText error={save.error} />
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <Button variant="primary" disabled={!form.release_id || save.isPending} onClick={submit}>
          {mapping ? "Save mapping" : "Add mapping"}
        </Button>
      </div>
    </div>
  );
}

export function SepStep({ inv }: { inv: InventionDetail }) {
  const [editing, setEditing] = useState<number | "new" | null>(inv.release_mappings.length ? null : "new");
  const remove = useApiMutation((id: number) => apiSend("DELETE", `/api/release-mappings/${id}`));
  const attach = useApiMutation((v: { mappingId: number; attachmentId: number }) =>
    apiSend("PATCH", `/api/release-mappings/${v.mappingId}`, { claim_chart_attachment_id: v.attachmentId }),
  );
  const fileName = (id: number | null) => inv.attachments.find((a) => a.id === id)?.filename;

  return (
    <Card
      title="Standardization & SEP assessment by release"
      aside={
        editing === null && (
          <Button size="sm" onClick={() => setEditing("new")}>
            + Add release
          </Button>
        )
      }
    >
      <div className="space-y-3">
        <p className="text-sm text-neutral-600">
          An ETSI declaration needs at least one release with candidate SEP = <strong>Yes</strong>.
        </p>
        <ErrorText error={remove.error} />
        {inv.release_mappings.length === 0 && editing !== "new" && <Empty>Not assessed against any release yet.</Empty>}
        <ul className="space-y-3">
          {inv.release_mappings.map((m) =>
            editing === m.id ? (
              <li key={m.id}>
                <MappingEditor inv={inv} mapping={m} onDone={() => setEditing(null)} />
              </li>
            ) : (
              <li key={m.id} className="flex flex-wrap items-start justify-between gap-3 rounded-md border border-neutral-200 p-3">
                <div className="space-y-1 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{m.release.code}</span>
                    <Badge tone={m.candidate_sep === "yes" ? "brand" : "neutral"}>{CANDIDATE_SEP_LABELS[m.candidate_sep]}</Badge>
                    {m.mapping_type && <Badge tone="muted">{MAPPING_TYPE_LABELS[m.mapping_type]}</Badge>}
                    {m.sdo_group && <span className="text-xs text-neutral-500">{m.sdo_group}</span>}
                  </div>
                  <div className="text-neutral-600">
                    TS {dash(m.ts_number)} · v{dash(m.ts_version)} · clause {dash(m.clause)}
                    {m.change_request && ` · CR${m.change_request.cr_number}`}
                    {m.work_item && ` · ${m.work_item}`}
                  </div>
                  {(m.claim_chart_attachment_id || m.claim_chart_ref) && (
                    <div className="text-neutral-600">
                      Claim chart:{" "}
                      {m.claim_chart_attachment_id ? (
                        <a className="underline hover:text-brand-dark" href={downloadUrl(m.claim_chart_attachment_id)}>
                          {fileName(m.claim_chart_attachment_id)}
                        </a>
                      ) : (
                        m.claim_chart_ref
                      )}
                    </div>
                  )}
                  {m.assessment_notes && <div className="text-neutral-600">{m.assessment_notes}</div>}
                </div>
                <div className="flex flex-wrap items-start gap-2">
                  <ClaimChartUpload
                    inv={inv}
                    label={m.claim_chart_attachment_id ? "Replace claim chart…" : "Upload claim chart…"}
                    onUploaded={(a) => attach.mutateAsync({ mappingId: m.id, attachmentId: a.id })}
                  />
                  <Button size="sm" onClick={() => setEditing(m.id)} disabled={editing !== null}>
                    Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    disabled={remove.isPending}
                    onClick={() => window.confirm(`Delete the ${m.release.code} mapping?`) && remove.mutate(m.id)}
                  >
                    Delete
                  </Button>
                </div>
              </li>
            ),
          )}
          {editing === "new" && (
            <li>
              <MappingEditor inv={inv} onDone={() => setEditing(null)} />
            </li>
          )}
        </ul>
      </div>
    </Card>
  );
}
