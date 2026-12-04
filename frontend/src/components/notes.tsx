import { apiSend } from "../api/client";
import { useApiMutation } from "../api/hooks";
import type { ActionOwner, Note } from "../api/types";
import { useAuth, useMe } from "../auth";
import { ACTION_OWNER_LABELS, formatDate, formatDateTime } from "../lib/labels";
import { isInventor } from "../lib/people";
import { Button, ErrorText } from "./form";
import { Badge } from "./ui";

/** Who has to act, as a badge. Open items are highlighted; closed ones are muted. */
export function OwnerBadge({ note }: { note: Pick<Note, "action_owner" | "action_status"> }) {
  if (!note.action_owner) return null;
  const open = note.action_status === "open";
  return (
    <Badge tone={open ? (note.action_owner === "inventor" ? "warning" : "brand") : "muted"}>
      {open ? "Action: " : ""}
      {ACTION_OWNER_LABELS[note.action_owner]}
    </Badge>
  );
}

/** Close / reopen an action item and hand it to the other owner, as far as the signed-in user may. */
export function ActionControls({ note, inventors }: { note: Note; inventors: string[] }) {
  const me = useMe();
  const { can } = useAuth();
  const update = useApiMutation((body: { action_status?: string; action_owner?: ActionOwner }) =>
    apiSend("PATCH", `/api/notes/${note.id}`, body),
  );
  if (!note.is_action) return null;
  const ipTeam = can("ip_team");
  const mayClose = ipTeam || (note.action_owner === "inventor" && isInventor(me.display_name, inventors));
  const mayHandOver = ipTeam || can("idea.edit");
  const other: ActionOwner = note.action_owner === "inventor" ? "ip_team" : "inventor";
  if (!mayClose && !mayHandOver) return null;
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      {mayClose && (
        <Button
          size="sm"
          variant={note.action_status === "open" ? "secondary" : "ghost"}
          disabled={update.isPending}
          onClick={() => update.mutate({ action_status: note.action_status === "open" ? "done" : "open" })}
        >
          {note.action_status === "open" ? "Mark done" : "Reopen"}
        </Button>
      )}
      {mayHandOver && note.action_status === "open" && (
        <Button size="sm" variant="ghost" disabled={update.isPending} onClick={() => update.mutate({ action_owner: other })}>
          Give to {ACTION_OWNER_LABELS[other]}
        </Button>
      )}
      <ErrorText error={update.error} />
    </span>
  );
}

function NoteRow({ note, inventors, userName }: { note: Note; inventors: string[]; userName: (id: number | null) => string }) {
  const open = note.is_action && note.action_status === "open";
  return (
    <li
      className={`flex flex-wrap items-start justify-between gap-2 py-2 pl-3 ${
        open ? "border-l-4 border-brand bg-neutral-50" : "border-l-4 border-transparent"
      }`}
    >
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="whitespace-nowrap text-xs text-neutral-500">{formatDate(note.note_date)}</span>
          <span className={open ? "font-medium" : ""}>{note.name}</span>
          <OwnerBadge note={note} />
          {note.is_action && note.action_status === "done" && (
            <span className="text-xs text-neutral-500">
              Done{note.done_by_id ? ` · ${userName(note.done_by_id)}` : ""}
              {note.done_at ? ` · ${formatDateTime(note.done_at)}` : ""}
            </span>
          )}
          {note.source === "manual" && <Badge tone="muted">Added here</Badge>}
        </div>
        {note.description && <p className="mt-0.5 whitespace-pre-line text-sm text-neutral-600">{note.description}</p>}
      </div>
      <ActionControls note={note} inventors={inventors} />
    </li>
  );
}

/**
 * The remarks of one filing in date order. Open action items are always shown, highlighted;
 * everything else (history, closed items) folds away.
 */
export function NotesList({
  notes,
  inventors,
  userName,
}: {
  notes: Note[];
  inventors: string[];
  userName: (id: number | null) => string;
}) {
  if (!notes.length) return <p className="text-sm text-neutral-500">No notes.</p>;
  const byDate = [...notes].sort((a, b) => (b.note_date ?? "").localeCompare(a.note_date ?? "") || b.id - a.id);
  const open = byDate.filter((n) => n.is_action && n.action_status === "open");
  const rest = byDate.filter((n) => !(n.is_action && n.action_status === "open"));
  return (
    <div className="space-y-1">
      {open.length > 0 && (
        <ul className="divide-y divide-neutral-100">
          {open.map((n) => (
            <NoteRow key={n.id} note={n} inventors={inventors} userName={userName} />
          ))}
        </ul>
      )}
      {rest.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-neutral-600 hover:text-ink">
            {open.length ? "Earlier notes and closed items" : "Notes"} ({rest.length})
          </summary>
          <ul className="mt-1 divide-y divide-neutral-100">
            {rest.map((n) => (
              <NoteRow key={n.id} note={n} inventors={inventors} userName={userName} />
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
