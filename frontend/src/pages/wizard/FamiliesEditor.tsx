import { useState } from "react";
import { apiSend } from "../../api/client";
import { useApiMutation } from "../../api/hooks";
import type { FamilyNumberKind, InventionDetail, PatentFamily, PatentStatus } from "../../api/types";
import { Button, ErrorText, Field, Select, TextInput, orNull } from "../../components/form";
import { Card, DataTable, Empty, dash } from "../../components/ui";
import { FILING_ROLE_LABELS, NUMBER_KIND_LABELS, PATENT_STATUS_LABELS, formatDate } from "../../lib/labels";
import { orderedFilings } from "../../lib/filings";

const PATENT_STATUSES = Object.keys(PATENT_STATUS_LABELS) as PatentStatus[];
const NUMBER_KINDS = Object.keys(NUMBER_KIND_LABELS) as FamilyNumberKind[];

function FamilyCard({ family, index }: { family: PatentFamily; index: number }) {
  const [app, setApp] = useState({
    application_number: family.application_number ?? "",
    filing_date: family.filing_date ?? "",
    priority_date: family.priority_date ?? "",
    notes: family.notes ?? "",
  });
  const emptyPatent = {
    internal_file_number: "", office: "", kind: "", application_number: "", filing_date: "", status: "pending" as PatentStatus,
  };
  const [patent, setPatent] = useState(emptyPatent);
  const [number, setNumber] = useState({
    kind: "publication" as FamilyNumberKind,
    number: "",
    office: "",
    number_date: "",
    patent_id: "",
  });

  const mutation = useApiMutation((op: { method: "POST" | "PATCH" | "DELETE"; path: string; body?: unknown }) =>
    apiSend(op.method, op.path, op.body),
  );
  const run = (method: "POST" | "PATCH" | "DELETE", path: string, body?: unknown, after?: () => void) =>
    mutation.mutate({ method, path, body }, { onSuccess: after });

  const id = `fam-${family.id}`;
  return (
    <div className="space-y-4 rounded-md border border-neutral-200 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold">
          Family {family.family_number ? <span className="font-mono">{family.family_number}</span> : index + 1}
          {family.priority_date && (
            <span className="ml-3 font-normal text-neutral-600">Priority date: {formatDate(family.priority_date)}</span>
          )}
        </h3>
        <Button
          size="sm"
          variant="danger"
          onClick={() => window.confirm("Delete this patent family and its jurisdictions and numbers?") &&
            run("DELETE", `/api/families/${family.id}`)}
        >
          Delete family
        </Button>
      </div>

      <div className="grid items-end gap-3 md:grid-cols-5">
        <Field label="Application number (from the patent office)" htmlFor={`${id}-app`}>
          <TextInput
            id={`${id}-app`}
            value={app.application_number}
            onChange={(e) => setApp({ ...app, application_number: e.target.value })}
            placeholder="Not filed yet"
            className="font-mono"
          />
        </Field>
        <Field label="Filing date" htmlFor={`${id}-date`}>
          <TextInput
            id={`${id}-date`}
            type="date"
            value={app.filing_date}
            onChange={(e) => setApp({ ...app, filing_date: e.target.value })}
          />
        </Field>
        <Field label="Priority date" htmlFor={`${id}-prio`}>
          <TextInput
            id={`${id}-prio`}
            type="date"
            value={app.priority_date}
            onChange={(e) => setApp({ ...app, priority_date: e.target.value })}
          />
        </Field>
        <Field label="Notes" htmlFor={`${id}-notes`}>
          <TextInput id={`${id}-notes`} value={app.notes} onChange={(e) => setApp({ ...app, notes: e.target.value })} />
        </Field>
        <div className="pb-0.5">
          <Button
            disabled={mutation.isPending}
            onClick={() =>
              run("PATCH", `/api/families/${family.id}`, {
                application_number: orNull(app.application_number),
                filing_date: app.filing_date || null,
                priority_date: app.priority_date || null,
                notes: orNull(app.notes),
              })
            }
          >
            Save family
          </Button>
        </div>
      </div>

      <div>
        <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">
          Filings (first filing, then subsequent filings)
        </h4>
        {family.patents.length ? (
          <DataTable
            headers={["Filing", "Internal file no.", "Office", "Kind", "Application no.", "Filed", "Status", ""]}
            rows={orderedFilings(family.patents).map((p) => [
              p.filing_role ? FILING_ROLE_LABELS[p.filing_role] : "—",
              <span className="font-mono">{dash(p.internal_file_number)}</span>,
              <span className="font-mono">{p.office}</span>,
              dash(p.kind),
              <span className="font-mono">{dash(p.application_number)}</span>,
              formatDate(p.filing_date),
              <Select
                aria-label={`Status of ${p.office}`}
                value={p.status}
                onChange={(e) => run("PATCH", `/api/patents/${p.id}`, { status: e.target.value })}
                className="w-auto py-1"
              >
                {PATENT_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {PATENT_STATUS_LABELS[s]}
                  </option>
                ))}
              </Select>,
              <Button size="sm" variant="ghost" onClick={() => run("DELETE", `/api/patents/${p.id}`)}>
                Remove
              </Button>,
            ])}
          />
        ) : (
          <Empty>No filings yet.</Empty>
        )}
        <div className="mt-2 grid items-end gap-2 sm:grid-cols-7">
          <Field label="Internal file no." htmlFor={`${id}-p-ifn`}>
            <TextInput
              id={`${id}-p-ifn`}
              value={patent.internal_file_number}
              onChange={(e) => setPatent({ ...patent, internal_file_number: e.target.value })}
              className="font-mono"
              maxLength={40}
            />
          </Field>
          <Field label="Office" htmlFor={`${id}-p-office`}>
            <TextInput
              id={`${id}-p-office`}
              value={patent.office}
              onChange={(e) => setPatent({ ...patent, office: e.target.value.toUpperCase() })}
              placeholder="EP, US, CN…"
              maxLength={10}
            />
          </Field>
          <Field label="Kind" htmlFor={`${id}-p-kind`}>
            <TextInput
              id={`${id}-p-kind`}
              value={patent.kind}
              onChange={(e) => setPatent({ ...patent, kind: e.target.value })}
              placeholder="national, regional, PCT"
            />
          </Field>
          <Field label="Application no." htmlFor={`${id}-p-app`}>
            <TextInput
              id={`${id}-p-app`}
              value={patent.application_number}
              onChange={(e) => setPatent({ ...patent, application_number: e.target.value })}
              className="font-mono"
              maxLength={50}
            />
          </Field>
          <Field label="Filed" htmlFor={`${id}-p-date`}>
            <TextInput
              id={`${id}-p-date`}
              type="date"
              value={patent.filing_date}
              onChange={(e) => setPatent({ ...patent, filing_date: e.target.value })}
            />
          </Field>
          <Field label="Status" htmlFor={`${id}-p-status`}>
            <Select
              id={`${id}-p-status`}
              value={patent.status}
              onChange={(e) => setPatent({ ...patent, status: e.target.value as PatentStatus })}
            >
              {PATENT_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {PATENT_STATUS_LABELS[s]}
                </option>
              ))}
            </Select>
          </Field>
          <Button
            disabled={patent.office.trim().length < 2 || mutation.isPending}
            onClick={() =>
              run(
                "POST",
                `/api/families/${family.id}/patents`,
                {
                  internal_file_number: orNull(patent.internal_file_number),
                  office: patent.office.trim(),
                  kind: orNull(patent.kind),
                  application_number: orNull(patent.application_number),
                  filing_date: patent.filing_date || null,
                  status: patent.status,
                },
                () => setPatent(emptyPatent),
              )
            }
          >
            Add filing
          </Button>
        </div>
      </div>

      <div>
        <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-neutral-500">
          Publication / grant / national-phase numbers
        </h4>
        {family.numbers.length ? (
          <DataTable
            headers={["Type", "Number", "Office", "Date", ""]}
            rows={family.numbers.map((n) => [
              NUMBER_KIND_LABELS[n.kind],
              <span className="font-mono">{n.number}</span>,
              dash(n.office ?? family.patents.find((p) => p.id === n.patent_id)?.office),
              formatDate(n.number_date),
              <Button size="sm" variant="ghost" onClick={() => run("DELETE", `/api/family-numbers/${n.id}`)}>
                Remove
              </Button>,
            ])}
          />
        ) : (
          <Empty>No numbers yet.</Empty>
        )}
        <div className="mt-2 grid items-end gap-2 sm:grid-cols-6">
          <Field label="Type" htmlFor={`${id}-n-kind`}>
            <Select
              id={`${id}-n-kind`}
              value={number.kind}
              onChange={(e) => setNumber({ ...number, kind: e.target.value as FamilyNumberKind })}
            >
              {NUMBER_KINDS.map((k) => (
                <option key={k} value={k}>
                  {NUMBER_KIND_LABELS[k]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Number" htmlFor={`${id}-n-number`}>
            <TextInput
              id={`${id}-n-number`}
              value={number.number}
              onChange={(e) => setNumber({ ...number, number: e.target.value })}
              className="font-mono"
            />
          </Field>
          <Field label="Jurisdiction" htmlFor={`${id}-n-patent`}>
            <Select
              id={`${id}-n-patent`}
              value={number.patent_id}
              onChange={(e) => setNumber({ ...number, patent_id: e.target.value })}
            >
              <option value="">—</option>
              {family.patents.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.office}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Office" htmlFor={`${id}-n-office`}>
            <TextInput
              id={`${id}-n-office`}
              value={number.office}
              onChange={(e) => setNumber({ ...number, office: e.target.value.toUpperCase() })}
              maxLength={10}
            />
          </Field>
          <Field label="Date" htmlFor={`${id}-n-date`}>
            <TextInput
              id={`${id}-n-date`}
              type="date"
              value={number.number_date}
              onChange={(e) => setNumber({ ...number, number_date: e.target.value })}
            />
          </Field>
          <Button
            disabled={!number.number.trim() || mutation.isPending}
            onClick={() =>
              run(
                "POST",
                `/api/families/${family.id}/numbers`,
                {
                  kind: number.kind,
                  number: number.number.trim(),
                  office: orNull(number.office),
                  number_date: number.number_date || null,
                  patent_id: number.patent_id ? Number(number.patent_id) : null,
                },
                () => setNumber({ kind: number.kind, number: "", office: "", number_date: "", patent_id: "" }),
              )
            }
          >
            Add number
          </Button>
        </div>
      </div>

      <ErrorText error={mutation.error} />
    </div>
  );
}

export function FamiliesEditor({ inv }: { inv: InventionDetail }) {
  const add = useApiMutation(() => apiSend("POST", `/api/inventions/${inv.id}/families`, {}));
  return (
    <Card
      title="Patent families"
      aside={
        <Button size="sm" disabled={add.isPending} onClick={() => add.mutate(undefined)}>
          + Add patent family
        </Button>
      }
    >
      <div className="space-y-4">
        <ErrorText error={add.error} />
        {inv.families.length ? (
          inv.families.map((f, i) => <FamilyCard key={f.id} family={f} index={i} />)
        ) : (
          <Empty>No patent family yet. Add one when the first application is filed or planned.</Empty>
        )}
      </div>
    </Card>
  );
}
