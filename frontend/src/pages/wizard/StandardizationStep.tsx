import { useState, type FormEvent } from "react";
import { apiSend } from "../../api/client";
import { useApiMutation, useChangeRequests, useContributions, useReleases } from "../../api/hooks";
import type { ChangeRequest, Contribution, InventionDetail } from "../../api/types";
import { Button, ErrorText, Field, Select, TextInput, orNull } from "../../components/form";
import { Badge, Card, Empty } from "../../components/ui";

type Send = (method: "POST" | "PUT" | "PATCH" | "DELETE", path: string, body?: unknown) => Promise<unknown>;

/** Type a TDoc number: it is linked if it already exists, otherwise created. */
function AddTdocBox({ inv, send, busy }: { inv: InventionDetail; send: Send; busy: boolean }) {
  const [number, setNumber] = useState("");
  const known = useContributions("");
  const linked = new Set(inv.contributions.map((c) => c.tdoc_number.toUpperCase()));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const value = number.trim();
    if (!value) return;
    void send("POST", `/api/inventions/${inv.id}/contributions`, { tdoc_number: value }).then(
      () => setNumber(""),
      () => undefined,
    );
  };

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
      <Field
        label="TDoc number"
        htmlFor="tdoc-number"
        hint="A contribution that resulted from this disclosure. Existing TDocs are linked; new ones are created."
        className="min-w-64 flex-1"
      >
        <TextInput
          id="tdoc-number"
          value={number}
          onChange={(e) => setNumber(e.target.value)}
          placeholder="e.g. R2-2401234"
          className="font-mono"
          list="known-tdocs"
          maxLength={30}
          autoComplete="off"
        />
        <datalist id="known-tdocs">
          {(known.data ?? [])
            .filter((c) => !linked.has(c.tdoc_number.toUpperCase()))
            .map((c) => (
              <option key={c.id} value={c.tdoc_number}>
                {c.title ?? ""}
              </option>
            ))}
        </datalist>
      </Field>
      <Button type="submit" variant="primary" disabled={!number.trim() || busy} className="mb-5">
        Add TDoc
      </Button>
    </form>
  );
}

function DetailsForm({ c, send, onDone }: { c: Contribution; send: Send; onDone: () => void }) {
  const [form, setForm] = useState({
    title: c.title ?? "",
    working_group: c.working_group ?? "",
    meeting: c.meeting ?? "",
    status: c.status ?? "",
  });
  const id = `tdoc-${c.id}`;
  const save = () =>
    void send("PATCH", `/api/contributions/${c.id}`, {
      title: orNull(form.title),
      working_group: orNull(form.working_group),
      meeting: orNull(form.meeting),
      status: orNull(form.status),
    }).then(onDone, () => undefined);

  return (
    <div className="grid items-end gap-2 rounded-md bg-neutral-50 p-3 sm:grid-cols-5">
      <Field label="Title" htmlFor={`${id}-title`} className="sm:col-span-2">
        <TextInput id={`${id}-title`} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
      </Field>
      <Field label="Working group" htmlFor={`${id}-wg`}>
        <TextInput id={`${id}-wg`} value={form.working_group} placeholder="RAN2"
          onChange={(e) => setForm({ ...form, working_group: e.target.value })} />
      </Field>
      <Field label="Meeting" htmlFor={`${id}-meeting`}>
        <TextInput id={`${id}-meeting`} value={form.meeting} onChange={(e) => setForm({ ...form, meeting: e.target.value })} />
      </Field>
      <Field label="Status" htmlFor={`${id}-status`}>
        <TextInput id={`${id}-status`} value={form.status} placeholder="agreed, noted…"
          onChange={(e) => setForm({ ...form, status: e.target.value })} />
      </Field>
      <div className="flex gap-2 sm:col-span-5 sm:justify-end">
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <Button onClick={save}>Save details</Button>
      </div>
    </div>
  );
}

function NewChangeRequestForm({ contributionId, send }: { contributionId: number; send: Send }) {
  const releases = useReleases();
  const empty = { cr_number: "", spec_number: "", release_id: "", title: "" };
  const [form, setForm] = useState(empty);
  const id = `cr-new-${contributionId}`;
  const valid = form.cr_number.trim() && form.spec_number.trim();

  const create = async () => {
    const cr = (await send("POST", "/api/change-requests", {
      cr_number: form.cr_number.trim(),
      spec_number: form.spec_number.trim(),
      release_id: form.release_id ? Number(form.release_id) : null,
      title: orNull(form.title),
    })) as ChangeRequest;
    await send("PUT", `/api/contributions/${contributionId}/change-requests/${cr.id}`);
    setForm(empty);
  };

  return (
    <div className="grid items-end gap-2 sm:grid-cols-5">
      <Field label="Spec (TS)" htmlFor={`${id}-spec`}>
        <TextInput id={`${id}-spec`} value={form.spec_number} placeholder="38.331"
          onChange={(e) => setForm({ ...form, spec_number: e.target.value })} />
      </Field>
      <Field label="CR number" htmlFor={`${id}-num`}>
        <TextInput id={`${id}-num`} value={form.cr_number} placeholder="0001"
          onChange={(e) => setForm({ ...form, cr_number: e.target.value })} />
      </Field>
      <Field label="Release" htmlFor={`${id}-rel`}>
        <Select id={`${id}-rel`} value={form.release_id} onChange={(e) => setForm({ ...form, release_id: e.target.value })}>
          <option value="">—</option>
          {(releases.data ?? []).map((r) => (
            <option key={r.id} value={r.id}>
              {r.code}
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Title" htmlFor={`${id}-title`}>
        <TextInput id={`${id}-title`} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
      </Field>
      <Button disabled={!valid} onClick={() => void create().catch(() => undefined)}>
        Create & link CR
      </Button>
    </div>
  );
}

function LinkedContribution({ inv, c, send }: { inv: InventionDetail; c: Contribution; send: Send }) {
  const crs = useChangeRequests();
  const [pick, setPick] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [editing, setEditing] = useState(false);
  const linked = new Set(c.change_request_ids);
  const available = (crs.data ?? []).filter((cr) => !linked.has(cr.id));

  return (
    <li className="space-y-3 rounded-md border border-neutral-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <span className="font-mono text-sm font-medium">{c.tdoc_number}</span>
          {c.title && <span className="ml-2 text-sm">{c.title}</span>}
          <div className="text-xs text-neutral-500">
            {[c.working_group, c.meeting, c.status].filter(Boolean).join(" · ") || "No details yet"}
          </div>
        </div>
        <div className="flex gap-1">
          {!editing && (
            <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
              Edit details
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void send("DELETE", `/api/inventions/${inv.id}/contributions/${c.id}`).catch(() => undefined)}
          >
            Unlink
          </Button>
        </div>
      </div>

      {editing && <DetailsForm c={c} send={send} onDone={() => setEditing(false)} />}

      <div>
        <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">Change requests</h4>
        <div className="flex flex-wrap gap-1.5">
          {c.change_requests.length ? (
            c.change_requests.map((cr) => (
              <Badge key={cr.id} tone="muted">
                TS {cr.spec_number} CR{cr.cr_number}
                <button
                  type="button"
                  aria-label={`Unlink CR${cr.cr_number}`}
                  onClick={() =>
                    void send("DELETE", `/api/contributions/${c.id}/change-requests/${cr.id}`).catch(() => undefined)
                  }
                  className="ml-1 text-neutral-400 hover:text-red-700"
                >
                  ×
                </button>
              </Badge>
            ))
          ) : (
            <span className="text-sm text-neutral-500">None linked.</span>
          )}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Select aria-label={`Existing CR for ${c.tdoc_number}`} value={pick} onChange={(e) => setPick(e.target.value)} className="w-auto">
            <option value="">Link an existing CR…</option>
            {available.map((cr) => (
              <option key={cr.id} value={cr.id}>
                TS {cr.spec_number} CR{cr.cr_number}
                {cr.release ? ` (${cr.release.code})` : ""}
              </option>
            ))}
          </Select>
          <Button
            size="sm"
            disabled={!pick}
            onClick={() =>
              void send("PUT", `/api/contributions/${c.id}/change-requests/${pick}`).then(() => setPick(""), () => undefined)
            }
          >
            Link
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setShowNew((v) => !v)}>
            {showNew ? "Cancel new CR" : "+ New CR"}
          </Button>
        </div>
        {showNew && (
          <div className="mt-3">
            <NewChangeRequestForm contributionId={c.id} send={send} />
          </div>
        )}
      </div>
    </li>
  );
}

export function StandardizationStep({ inv }: { inv: InventionDetail }) {
  const mutation = useApiMutation((op: { method: "POST" | "PUT" | "PATCH" | "DELETE"; path: string; body?: unknown }) =>
    apiSend<unknown>(op.method, op.path, op.body),
  );
  const send: Send = (method, path, body) => mutation.mutateAsync({ method, path, body });

  return (
    <Card title="Contributions resulting from this disclosure">
      <div className="space-y-4">
        <AddTdocBox inv={inv} send={send} busy={mutation.isPending} />
        <ErrorText error={mutation.error} />
        {inv.contributions.length ? (
          <ul className="space-y-3">
            {inv.contributions.map((c) => (
              <LinkedContribution key={c.id} inv={inv} c={c} send={send} />
            ))}
          </ul>
        ) : (
          <Empty>No TDocs yet. Type a TDoc number above to add one.</Empty>
        )}
      </div>
    </Card>
  );
}
