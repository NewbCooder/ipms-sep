import { useState, type FormEvent } from "react";
import { apiSend } from "../../api/client";
import { useApiMutation, useUsers } from "../../api/hooks";
import type { DecisionStatus, InventionDetail } from "../../api/types";
import { Button, ErrorText, Field, Select, TextArea, TextInput, orNull } from "../../components/form";
import { Card, IrnBadges, NoPermission } from "../../components/ui";
import { useAuth } from "../../auth";
import { DECISION_STATUSES, DECISION_STATUS_LABELS } from "../../lib/labels";
import { AttachmentsPanel } from "./AttachmentsPanel";
import { CorpCheckPanel } from "./CorpCheckPanel";
import { FamiliesEditor } from "./FamiliesEditor";

interface IdeaForm {
  title: string;
  irn_value: string;
  additional_reference: string;
  inventors: string;
  lead_inventor: string;
  description: string;
  decision_status: DecisionStatus;
  owner_id: string;
  assignee_id: string;
  related_to_existing: boolean;
  related_disclosure_number: string;
  what_is_new: string;
}

function initialForm(inv?: InventionDetail): IdeaForm {
  return {
    title: inv?.title ?? "",
    irn_value: inv?.irn_value ?? "",
    additional_reference: inv?.additional_reference ?? "",
    inventors: (inv?.inventors ?? []).join("; "),
    lead_inventor: inv?.lead_inventor ?? "",
    description: inv?.description ?? "",
    decision_status: inv?.decision_status ?? "under_review",
    owner_id: inv?.owner_id?.toString() ?? "",
    assignee_id: inv?.assignee_id?.toString() ?? "",
    related_to_existing: inv?.related_to_existing ?? false,
    related_disclosure_number: inv?.related_disclosure_number ?? "",
    what_is_new: inv?.what_is_new ?? "",
  };
}

/** Field-level checks, mirroring the backend rules so mistakes show before saving. */
export function validateIdea(form: IdeaForm): Partial<Record<keyof IdeaForm, string>> {
  const errors: Partial<Record<keyof IdeaForm, string>> = {};
  if (!form.title.trim()) errors.title = "Enter a title.";
  if (form.related_to_existing) {
    if (!form.related_disclosure_number.trim()) errors.related_disclosure_number = "Enter the existing disclosure number.";
    if (!form.what_is_new.trim()) errors.what_is_new = "Describe what is new compared with that disclosure.";
  }
  return errors;
}

export function IdeaStep({
  inv,
  onSaved,
}: {
  inv?: InventionDetail;
  onSaved: (saved: InventionDetail, goNext: boolean) => void;
}) {
  const users = useUsers();
  const { can } = useAuth();
  const [form, setForm] = useState<IdeaForm>(() => initialForm(inv));
  const [errors, setErrors] = useState<Partial<Record<keyof IdeaForm, string>>>({});
  const [savedNote, setSavedNote] = useState(false);
  const set = <K extends keyof IdeaForm>(key: K, value: IdeaForm[K]) => {
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => ({ ...e, [key]: undefined }));
    setSavedNote(false);
  };

  const save = useApiMutation((body: Record<string, unknown>) =>
    inv
      ? apiSend<InventionDetail>("PATCH", `/api/inventions/${inv.id}`, body)
      : apiSend<InventionDetail>("POST", "/api/inventions", body),
  );

  const submit = (goNext: boolean) => (e?: FormEvent) => {
    e?.preventDefault();
    const found = validateIdea(form);
    setErrors(found);
    if (Object.keys(found).length) return;
    const body = {
      title: form.title.trim(),
      irn_value: orNull(form.irn_value),
      additional_reference: orNull(form.additional_reference),
      inventors: form.inventors.split(";").map((n) => n.trim()).filter(Boolean),
      lead_inventor: orNull(form.lead_inventor),
      description: orNull(form.description),
      decision_status: form.decision_status,
      owner_id: form.owner_id ? Number(form.owner_id) : null,
      assignee_id: form.assignee_id ? Number(form.assignee_id) : null,
      related_to_existing: form.related_to_existing,
      related_disclosure_number: form.related_to_existing ? orNull(form.related_disclosure_number) : null,
      what_is_new: form.related_to_existing ? orNull(form.what_is_new) : null,
    };
    save.mutate(body, {
      onSuccess: (saved) => {
        setSavedNote(true);
        onSaved(saved, goNext);
      },
    });
  };

  const userOptions = (users.data ?? []).map((u) => (
    <option key={u.id} value={u.id}>
      {u.display_name}
    </option>
  ));

  if (inv && !can("idea.edit")) {
    return (
      <>
        <NoPermission what="change the idea or patent families" />
        <CorpCheckPanel inv={inv} />
        <AttachmentsPanel inv={inv} />
      </>
    );
  }

  return (
    <>
      <form onSubmit={submit(false)} noValidate className="space-y-5">
        <Card title="The idea">
          <div className="grid gap-4 md:grid-cols-3">
            <Field label="Title" htmlFor="idea-title" required className="md:col-span-2">
              <TextInput
                id="idea-title"
                value={form.title}
                onChange={(e) => set("title", e.target.value)}
                aria-invalid={Boolean(errors.title)}
                maxLength={300}
              />
              {errors.title && <p className="text-xs text-red-700">{errors.title}</p>}
            </Field>
            <Field
              label="Internal Reference Number"
              htmlFor="idea-irn"
              hint={
                inv ? (
                  <span className="inline-flex flex-wrap items-center gap-1">
                    Issued by corporate IPMS. Leave blank while pending. <IrnBadges inv={inv} />
                  </span>
                ) : (
                  "Issued by corporate IPMS. Leave blank while pending."
                )
              }
            >
              <TextInput
                id="idea-irn"
                value={form.irn_value}
                onChange={(e) => set("irn_value", e.target.value)}
                placeholder="IRN pending"
                className="font-mono"
                maxLength={50}
              />
            </Field>

            <Field
              label="Additional reference number"
              htmlFor="idea-additional-ref"
              hint="Any further reference, e.g. a partner's file reference."
              className="md:col-start-3"
            >
              <TextInput
                id="idea-additional-ref"
                value={form.additional_reference}
                onChange={(e) => set("additional_reference", e.target.value)}
                className="font-mono"
                maxLength={200}
              />
            </Field>

            <Field
              label="Inventors"
              htmlFor="idea-inventors"
              hint="As “Last, First”, separated by semicolons. Inventors see their action items."
              className="md:col-span-2"
            >
              <TextInput
                id="idea-inventors"
                value={form.inventors}
                onChange={(e) => set("inventors", e.target.value)}
                placeholder="Doe, Jane; Roe, Rick"
              />
            </Field>
            <Field label="Lead inventor" htmlFor="idea-lead">
              <TextInput
                id="idea-lead"
                value={form.lead_inventor}
                onChange={(e) => set("lead_inventor", e.target.value)}
                maxLength={200}
              />
            </Field>

            <Field label="Description" htmlFor="idea-description" className="md:col-span-3">
              <TextArea
                id="idea-description"
                value={form.description}
                onChange={(e) => set("description", e.target.value)}
              />
            </Field>

            <Field label="Decision status" htmlFor="idea-status">
              <Select
                id="idea-status"
                value={form.decision_status}
                onChange={(e) => set("decision_status", e.target.value as DecisionStatus)}
              >
                {DECISION_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {DECISION_STATUS_LABELS[s]}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Owner" htmlFor="idea-owner" hint={inv ? undefined : "Defaults to you."}>
              <Select id="idea-owner" value={form.owner_id} onChange={(e) => set("owner_id", e.target.value)}>
                <option value="">—</option>
                {userOptions}
              </Select>
            </Field>
            <Field label="Assignee" htmlFor="idea-assignee">
              <Select id="idea-assignee" value={form.assignee_id} onChange={(e) => set("assignee_id", e.target.value)}>
                <option value="">—</option>
                {userOptions}
              </Select>
            </Field>
          </div>
        </Card>

        <Card title="Related disclosure">
          <fieldset className="space-y-4">
            <legend className="text-sm font-medium text-neutral-700">Is this related to an existing disclosure?</legend>
            <div className="flex gap-6">
              {[
                { value: false, label: "No" },
                { value: true, label: "Yes" },
              ].map((opt) => (
                <label key={opt.label} className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name="related_to_existing"
                    checked={form.related_to_existing === opt.value}
                    onChange={() => set("related_to_existing", opt.value)}
                    className="h-4 w-4 accent-brand"
                  />
                  {opt.label}
                </label>
              ))}
            </div>

            {form.related_to_existing && (
              <div className="grid gap-4 md:grid-cols-3">
                <Field
                  label="Existing disclosure number"
                  htmlFor="idea-related-number"
                  required
                  hint="If it matches a reference number in this tool, the two are linked."
                >
                  <TextInput
                    id="idea-related-number"
                    value={form.related_disclosure_number}
                    onChange={(e) => set("related_disclosure_number", e.target.value)}
                    aria-invalid={Boolean(errors.related_disclosure_number)}
                    className="font-mono"
                    maxLength={50}
                  />
                  {errors.related_disclosure_number && (
                    <p className="text-xs text-red-700">{errors.related_disclosure_number}</p>
                  )}
                  {inv?.related_invention && inv.related_disclosure_number === form.related_disclosure_number.trim() && (
                    <p className="text-xs text-emerald-700">
                      Linked to {inv.related_invention.irn_display}: {inv.related_invention.title}
                    </p>
                  )}
                </Field>
                <Field label="What is new in this?" htmlFor="idea-what-is-new" required className="md:col-span-2">
                  <TextArea
                    id="idea-what-is-new"
                    value={form.what_is_new}
                    onChange={(e) => set("what_is_new", e.target.value)}
                    aria-invalid={Boolean(errors.what_is_new)}
                  />
                  {errors.what_is_new && <p className="text-xs text-red-700">{errors.what_is_new}</p>}
                </Field>
              </div>
            )}
          </fieldset>
        </Card>

        <ErrorText error={save.error} />
        <div className="flex flex-wrap items-center justify-end gap-2">
          {savedNote && !save.isPending && <span className="text-sm text-emerald-700">Saved.</span>}
          <Button type="submit" disabled={save.isPending}>
            {inv ? "Save" : "Create"}
          </Button>
          <Button variant="primary" disabled={save.isPending} onClick={() => submit(true)()}>
            {inv ? "Save" : "Create"} & continue to Contributions →
          </Button>
        </div>
      </form>

      {inv ? (
        <>
          <CorpCheckPanel inv={inv} />
          <FamiliesEditor inv={inv} />
          <AttachmentsPanel inv={inv} />
        </>
      ) : (
        <p className="text-sm text-neutral-500">
          Patent families, documents and the corporate IPMS check become available once the idea is created.
        </p>
      )}
    </>
  );
}
