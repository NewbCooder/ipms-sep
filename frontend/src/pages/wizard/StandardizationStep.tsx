import { useState } from "react";
import { apiSend } from "../../api/client";
import { useApiMutation, useChangeRequests, useContributions, useReleases } from "../../api/hooks";
import type { ChangeRequest, Contribution, InventionDetail } from "../../api/types";
import { Button, ErrorText, Field, Select, TextInput, orNull } from "../../components/form";
import { Badge, Card, Empty } from "../../components/ui";

type Send = (method: "POST" | "PUT" | "DELETE", path: string, body?: unknown) => Promise<unknown>;

function useSend() {
  return useApiMutation((op: { method: "POST" | "PUT" | "DELETE"; path: string; body?: unknown }) =>
    apiSend<unknown>(op.method, op.path, op.body),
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
  const linked = new Set(c.change_request_ids);
  const available = (crs.data ?? []).filter((cr) => !linked.has(cr.id));

  return (
    <li className="space-y-3 rounded-md border border-neutral-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <span className="font-mono text-sm font-medium">{c.tdoc_number}</span>
          <span className="ml-2 text-sm">{c.title}</span>
          <div className="text-xs text-neutral-500">
            {[c.working_group, c.meeting, c.status].filter(Boolean).join(" · ") || "—"}
          </div>
        </div>
        <Button size="sm" variant="ghost" onClick={() => void send("DELETE", `/api/inventions/${inv.id}/contributions/${c.id}`).catch(() => undefined)}>
          Unlink TDoc
        </Button>
      </div>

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
                  onClick={() => void send("DELETE", `/api/contributions/${c.id}/change-requests/${cr.id}`).catch(() => undefined)}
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
  const mutation = useSend();
  const send: Send = (method, path, body) => mutation.mutateAsync({ method, path, body });

  const [q, setQ] = useState("");
  const search = useContributions(q.trim());
  const linkedIds = new Set(inv.contributions.map((c) => c.id));
  const results = (search.data ?? []).filter((c) => !linkedIds.has(c.id)).slice(0, 8);

  const emptyTdoc = { tdoc_number: "", title: "", working_group: "", meeting: "", status: "" };
  const [tdoc, setTdoc] = useState(emptyTdoc);
  const createTdoc = async () => {
    const created = (await send("POST", "/api/contributions", {
      tdoc_number: tdoc.tdoc_number.trim(),
      title: tdoc.title.trim(),
      working_group: orNull(tdoc.working_group),
      meeting: orNull(tdoc.meeting),
      status: orNull(tdoc.status),
    })) as Contribution;
    await send("PUT", `/api/inventions/${inv.id}/contributions/${created.id}`);
    setTdoc(emptyTdoc);
  };

  return (
    <>
      <ErrorText error={mutation.error} />
      <Card title="Linked contributions (TDocs)">
        {inv.contributions.length ? (
          <ul className="space-y-3">
            {inv.contributions.map((c) => (
              <LinkedContribution key={c.id} inv={inv} c={c} send={send} />
            ))}
          </ul>
        ) : (
          <Empty>No TDocs linked yet. Link an existing one or create a new one below.</Empty>
        )}
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Link an existing TDoc">
          <div className="space-y-3">
            <Field label="Search by TDoc number or title" htmlFor="tdoc-search">
              <TextInput id="tdoc-search" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="R2-…" />
            </Field>
            {results.length ? (
              <ul className="divide-y divide-neutral-100 rounded-md border border-neutral-200">
                {results.map((c) => (
                  <li key={c.id} className="flex items-center justify-between gap-2 px-3 py-2">
                    <span className="text-sm">
                      <span className="font-mono font-medium">{c.tdoc_number}</span> {c.title}
                    </span>
                    <Button size="sm" onClick={() => void send("PUT", `/api/inventions/${inv.id}/contributions/${c.id}`).catch(() => undefined)}>
                      Link
                    </Button>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>{search.isPending ? "Searching…" : "No other TDocs found."}</Empty>
            )}
          </div>
        </Card>

        <Card title="Create a new TDoc">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="TDoc number" htmlFor="tdoc-number" required>
              <TextInput id="tdoc-number" value={tdoc.tdoc_number} placeholder="R2-…" className="font-mono"
                onChange={(e) => setTdoc({ ...tdoc, tdoc_number: e.target.value })} />
            </Field>
            <Field label="Working group" htmlFor="tdoc-wg">
              <TextInput id="tdoc-wg" value={tdoc.working_group} placeholder="RAN2"
                onChange={(e) => setTdoc({ ...tdoc, working_group: e.target.value })} />
            </Field>
            <Field label="Title" htmlFor="tdoc-title" required className="sm:col-span-2">
              <TextInput id="tdoc-title" value={tdoc.title} onChange={(e) => setTdoc({ ...tdoc, title: e.target.value })} />
            </Field>
            <Field label="Meeting" htmlFor="tdoc-meeting">
              <TextInput id="tdoc-meeting" value={tdoc.meeting} onChange={(e) => setTdoc({ ...tdoc, meeting: e.target.value })} />
            </Field>
            <Field label="Status" htmlFor="tdoc-status">
              <TextInput id="tdoc-status" value={tdoc.status} placeholder="agreed, noted…"
                onChange={(e) => setTdoc({ ...tdoc, status: e.target.value })} />
            </Field>
            <div className="sm:col-span-2">
              <Button
                variant="primary"
                disabled={!tdoc.tdoc_number.trim() || !tdoc.title.trim() || mutation.isPending}
                onClick={() => void createTdoc().catch(() => undefined)}
              >
                Create & link TDoc
              </Button>
            </div>
          </div>
        </Card>
      </div>
    </>
  );
}
