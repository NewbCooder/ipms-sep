import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { apiGet, apiSend } from "../api/client";
import type { SyncStatus } from "../api/types";

function ago(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  return `${Math.round(minutes / 60)} h ago`;
}

/**
 * Header badge: is this PC sharing its changes with the others (through the shared folder),
 * and when did it last exchange them? Click to exchange now. When changes from other PCs
 * arrive, every screen is refreshed.
 */
export function SyncIndicator() {
  const queryClient = useQueryClient();
  const status = useQuery({
    queryKey: ["sync-status"],
    queryFn: () => apiGet<SyncStatus>("/api/sync/status"),
    refetchInterval: 30_000,
  });
  const lastSeen = useRef<string | null>(null);
  const s = status.data;

  useEffect(() => {
    if (!s?.last_sync_at || s.last_sync_at === lastSeen.current) return;
    const first = lastSeen.current === null;
    lastSeen.current = s.last_sync_at;
    if (!first && s.received > 0) {
      void queryClient.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "sync-status" });
    }
  }, [s, queryClient]);

  if (!s) return null;
  const base = "rounded px-2 py-1 text-xs font-medium";
  if (!s.enabled) {
    return (
      <span
        className={`${base} bg-white/15 text-white/90`}
        title='Changes stay on this PC. To share them, link the team folder: double-click "Set shared Excel folder.cmd" in the tool folder, then start IPMS-SEP again.'
      >
        Not shared
      </span>
    );
  }
  const syncNow = async () => {
    const fresh = await apiSend<SyncStatus>("POST", "/api/sync/now");
    queryClient.setQueryData(["sync-status"], fresh);
    if (fresh.received > 0) {
      lastSeen.current = fresh.last_sync_at;
      void queryClient.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "sync-status" });
    }
  };
  const others = s.other_pcs.length;
  const detail = [
    `Shared folder: ${s.folder}`,
    `Other PCs seen: ${others}`,
    s.pending_out ? `Changes waiting to be sent: ${s.pending_out}` : null,
    s.waiting ? `Changes from others waiting for records not here yet: ${s.waiting}` : null,
    s.last_error ? `Problem: ${s.last_error}` : null,
    "Click to share now (it also happens every minute).",
  ]
    .filter(Boolean)
    .join("\n");
  return (
    <button
      type="button"
      onClick={() => void syncNow()}
      title={detail}
      className={`${base} ${s.last_error ? "bg-amber-300 text-ink" : "bg-white/15 text-white hover:bg-white/25"}`}
    >
      {s.last_error
        ? "Sharing problem"
        : s.last_sync_at
          ? `Shared · ${ago(s.last_sync_at)}`
          : "Shared · starting…"}
    </button>
  );
}
