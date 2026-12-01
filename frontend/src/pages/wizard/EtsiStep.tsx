import { useState } from "react";
import { Link } from "react-router";
import { apiSend, downloadUrl } from "../../api/client";
import { useApiMutation } from "../../api/hooks";
import type { DeclarationScope, ETSIDeclaration, InventionDetail } from "../../api/types";
import { Button, ErrorText, Field, Select, TextInput, orNull } from "../../components/form";
import { Card, Empty, dash } from "../../components/ui";
import { SCOPE_LABELS, formatDate } from "../../lib/labels";

const SCOPES = Object.keys(SCOPE_LABELS) as DeclarationScope[];

function candidateSpecs(inv: InventionDetail): string[] {
  const specs = inv.release_mappings.filter((m) => m.candidate_sep === "yes" && m.ts_number).map((m) => m.ts_number!);
  return [...new Set(specs)];
}

function DeclarationEditor({
  inv,
  declaration,
  onDone,
}: {
  inv: InventionDetail;
  declaration?: ETSIDeclaration;
  onDone: () => void;
}) {
  const [form, setForm] = useState({
    declaration_number: declaration?.declaration_number ?? "",
    declaration_date: declaration?.declaration_date ?? "",
    frand_commitment: declaration?.frand_commitment ?? true,
    scope: declaration?.scope ?? ("full" as DeclarationScope),
    relevant_specs: (declaration?.relevant_specs ?? candidateSpecs(inv)).join(", "),
    attachment_ids: new Set(declaration?.attachment_ids ?? []),
  });
  const save = useApiMutation((body: unknown) =>
    declaration
      ? apiSend("PATCH", `/api/etsi-declarations/${declaration.id}`, body)
      : apiSend("POST", `/api/inventions/${inv.id}/etsi-declarations`, body),
  );
  const id = `decl-${declaration?.id ?? "new"}`;

  const toggleFile = (fileId: number) =>
    setForm((f) => {
      const next = new Set(f.attachment_ids);
      if (next.has(fileId)) next.delete(fileId);
      else next.add(fileId);
      return { ...f, attachment_ids: next };
    });

  const submit = () =>
    save.mutate(
      {
        declaration_number: orNull(form.declaration_number),
        declaration_date: form.declaration_date || null,
        frand_commitment: form.frand_commitment,
        scope: form.scope,
        relevant_specs: form.relevant_specs.split(",").map((s) => s.trim()).filter(Boolean),
        attachment_ids: [...form.attachment_ids],
      },
      { onSuccess: onDone },
    );

  return (
    <div className="space-y-3 rounded-md border border-brand-tint bg-white p-4">
      <div className="grid gap-3 md:grid-cols-4">
        <Field label="Declaration number" htmlFor={`${id}-number`} hint="Leave blank until ETSI assigns it.">
          <TextInput id={`${id}-number`} value={form.declaration_number} className="font-mono"
            onChange={(e) => setForm({ ...form, declaration_number: e.target.value })} />
        </Field>
        <Field label="Date" htmlFor={`${id}-date`}>
          <TextInput id={`${id}-date`} type="date" value={form.declaration_date}
            onChange={(e) => setForm({ ...form, declaration_date: e.target.value })} />
        </Field>
        <Field label="Scope" htmlFor={`${id}-scope`}>
          <Select id={`${id}-scope`} value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value as DeclarationScope })}>
            {SCOPES.map((s) => (
              <option key={s} value={s}>
                {SCOPE_LABELS[s]}
              </option>
            ))}
          </Select>
        </Field>
        <div className="flex items-end pb-2">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.frand_commitment} className="h-4 w-4 accent-brand"
              onChange={(e) => setForm({ ...form, frand_commitment: e.target.checked })} />
            FRAND commitment
          </label>
        </div>
        <Field label="Relevant specs" htmlFor={`${id}-specs`} hint="Comma-separated, e.g. 38.331, 38.300" className="md:col-span-4">
          <TextInput id={`${id}-specs`} value={form.relevant_specs}
            onChange={(e) => setForm({ ...form, relevant_specs: e.target.value })} />
        </Field>
      </div>

      <fieldset>
        <legend className="text-sm font-medium text-neutral-700">Declaration documents</legend>
        {inv.attachments.length ? (
          <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1">
            {inv.attachments.map((a) => (
              <label key={a.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="h-4 w-4 accent-brand" checked={form.attachment_ids.has(a.id)}
                  onChange={() => toggleFile(a.id)} />
                {a.filename}
              </label>
            ))}
          </div>
        ) : (
          <p className="text-xs text-neutral-500">Upload documents under Documents in step 1 to attach them here.</p>
        )}
      </fieldset>

      <ErrorText error={save.error} />
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <Button variant="primary" disabled={save.isPending} onClick={submit}>
          {declaration ? "Save declaration" : "Add declaration"}
        </Button>
      </div>
    </div>
  );
}

export function EtsiStep({ inv }: { inv: InventionDetail }) {
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const remove = useApiMutation((id: number) => apiSend("DELETE", `/api/etsi-declarations/${id}`));
  const locked = !inv.has_candidate_sep;
  const fileName = (id: number) => inv.attachments.find((a) => a.id === id)?.filename ?? `File #${id}`;

  if (locked && inv.etsi_declarations.length === 0) {
    return (
      <Card title="ETSI reporting">
        <div className="space-y-2 text-sm">
          <p className="font-medium">Locked: no release is a candidate SEP yet.</p>
          <p className="text-neutral-600">
            An ETSI declaration can only be made once at least one release mapping has candidate SEP = Yes.
          </p>
          <Link to={`/inventions/${inv.id}/edit/3`} className="font-medium text-brand-dark hover:underline">
            Go to Standardization & SEP assessment →
          </Link>
        </div>
      </Card>
    );
  }

  return (
    <Card
      title="ETSI declarations"
      aside={
        editing === null && !locked && (
          <Button size="sm" onClick={() => setEditing("new")}>
            + Add declaration
          </Button>
        )
      }
    >
      <div className="space-y-3">
        <ErrorText error={remove.error} />
        {inv.etsi_declarations.length === 0 && editing !== "new" && <Empty>Not declared yet.</Empty>}
        <ul className="space-y-3">
          {inv.etsi_declarations.map((d) =>
            editing === d.id ? (
              <li key={d.id}>
                <DeclarationEditor inv={inv} declaration={d} onDone={() => setEditing(null)} />
              </li>
            ) : (
              <li key={d.id} className="flex flex-wrap items-start justify-between gap-3 rounded-md border border-neutral-200 p-3 text-sm">
                <div className="space-y-1">
                  <div>
                    <span className="font-mono font-medium">{dash(d.declaration_number)}</span>
                    <span className="ml-2 text-neutral-600">
                      {formatDate(d.declaration_date)} · {SCOPE_LABELS[d.scope]} · FRAND {d.frand_commitment ? "yes" : "no"}
                    </span>
                  </div>
                  <div className="text-neutral-600">Specs: {d.relevant_specs.join(", ") || "—"}</div>
                  {d.attachment_ids.length > 0 && (
                    <div className="text-neutral-600">
                      Documents:{" "}
                      {d.attachment_ids.map((fid, i) => (
                        <span key={fid}>
                          {i > 0 && ", "}
                          <a className="underline hover:text-brand-dark" href={downloadUrl(fid)}>
                            {fileName(fid)}
                          </a>
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div className="flex gap-2">
                  <Button size="sm" onClick={() => setEditing(d.id)} disabled={editing !== null}>
                    Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    disabled={remove.isPending}
                    onClick={() => window.confirm("Delete this declaration?") && remove.mutate(d.id)}
                  >
                    Delete
                  </Button>
                </div>
              </li>
            ),
          )}
          {editing === "new" && (
            <li>
              <DeclarationEditor inv={inv} onDone={() => setEditing(null)} />
            </li>
          )}
        </ul>
      </div>
    </Card>
  );
}
