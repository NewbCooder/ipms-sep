import { useRef, useState, type DragEvent } from "react";
import { apiSend, apiUpload, downloadUrl } from "../../api/client";
import { useApiMutation, useUsers } from "../../api/hooks";
import type { AttachmentKind, InventionDetail } from "../../api/types";
import { Button, ErrorText, Select } from "../../components/form";
import { Card, DataTable, Empty } from "../../components/ui";
import { useAuth } from "../../auth";
import { ATTACHMENT_KIND_LABELS, formatDate, formatSize } from "../../lib/labels";

const KINDS = Object.keys(ATTACHMENT_KIND_LABELS) as AttachmentKind[];
export const ACCEPTED_FILES = ".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.png,.jpg,.jpeg,.gif,.txt,.csv,.zip";

export function AttachmentsPanel({ inv }: { inv: InventionDetail }) {
  const users = useUsers();
  const { can } = useAuth();
  const manage = can("documents.manage");
  const input = useRef<HTMLInputElement>(null);
  const [kind, setKind] = useState<AttachmentKind>("disclosure");
  const [dragging, setDragging] = useState(false);

  const upload = useApiMutation(async (files: File[]) => {
    // One at a time, so an error names the file that failed.
    for (const file of files) {
      const form = new FormData();
      form.append("file", file);
      form.append("kind", kind);
      try {
        await apiUpload(`/api/inventions/${inv.id}/attachments`, form);
      } catch (err) {
        throw new Error(`${file.name}: ${err instanceof Error ? err.message : String(err)}`);
      }
    }
  });
  const change = useApiMutation((op: { id: number; method: "PATCH" | "DELETE"; body?: unknown }) =>
    apiSend(op.method, `/api/attachments/${op.id}`, op.body),
  );

  const send = (list: FileList | null) => {
    if (list?.length) upload.mutate(Array.from(list));
    if (input.current) input.current.value = "";
  };
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    send(e.dataTransfer.files);
  };
  const userName = (id: number | null) => users.data?.find((u) => u.id === id)?.display_name ?? "—";

  return (
    <Card title="Documents">
      <div className="space-y-4">
        <p className="text-xs text-neutral-500">
          PDF, Office files, images, text or ZIP, up to 25 MB. Claim charts can also be uploaded in step 3, next to
          the release they belong to.
        </p>

        {!manage && (
          <p className="text-sm text-neutral-600">You can download documents, but your role doesn't allow uploading or deleting them.</p>
        )}
        {manage && (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`flex flex-col items-center gap-3 rounded-md border-2 border-dashed px-4 py-6 text-center sm:flex-row sm:justify-center ${
            dragging ? "border-brand bg-brand-soft" : "border-neutral-300 bg-neutral-50"
          }`}
        >
          <span className="text-sm text-neutral-600">Drop files here, or</span>
          <input
            ref={input}
            type="file"
            multiple
            accept={ACCEPTED_FILES}
            onChange={(e) => send(e.target.files)}
            className="sr-only"
            id={`upload-${inv.id}`}
          />
          <label
            htmlFor={`upload-${inv.id}`}
            className="cursor-pointer rounded-md border border-neutral-300 bg-white px-3.5 py-1.5 text-sm font-medium hover:bg-neutral-50"
          >
            Choose files
          </label>
          <label className="flex items-center gap-2 text-sm text-neutral-600">
            as
            <Select value={kind} onChange={(e) => setKind(e.target.value as AttachmentKind)} className="w-auto">
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {ATTACHMENT_KIND_LABELS[k]}
                </option>
              ))}
            </Select>
          </label>
          {upload.isPending && <span className="text-sm text-neutral-600">Uploading…</span>}
        </div>
        )}

        <ErrorText error={upload.error ?? change.error} />

        {inv.attachments.length ? (
          <DataTable
            headers={["File", "Type", "Size", "Uploaded", ""]}
            rows={inv.attachments.map((a) => [
              <a href={downloadUrl(a.id)} className="font-medium text-ink underline decoration-neutral-300 hover:text-brand-dark">
                {a.filename}
              </a>,
              <Select
                disabled={!manage}
                aria-label={`Type of ${a.filename}`}
                value={a.kind}
                onChange={(e) => change.mutate({ id: a.id, method: "PATCH", body: { kind: e.target.value } })}
                className="w-auto py-1"
              >
                {KINDS.map((k) => (
                  <option key={k} value={k}>
                    {ATTACHMENT_KIND_LABELS[k]}
                  </option>
                ))}
              </Select>,
              <span className="whitespace-nowrap">{formatSize(a.size_bytes)}</span>,
              <span className="whitespace-nowrap text-neutral-600">
                {formatDate(a.created_at)} · {userName(a.uploaded_by_id)}
              </span>,
              manage ? (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    window.confirm(`Delete ${a.filename}?`) && change.mutate({ id: a.id, method: "DELETE" })
                  }
                >
                  Delete
                </Button>
              ) : null,
            ])}
          />
        ) : (
          <Empty>No documents yet.</Empty>
        )}
      </div>
    </Card>
  );
}
