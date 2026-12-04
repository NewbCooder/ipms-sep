import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiGet } from "./client";
import type {
  AuditEntry,
  ChangeRequest,
  Contribution,
  InventionDetail,
  InventionSummary,
  MyActionItems,
  Release,
  User,
} from "./types";

/** Any write. On success every cached query is refreshed, so all screens stay in step. */
export function useApiMutation<TVars, TResult>(fn: (vars: TVars) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => queryClient.invalidateQueries(),
  });
}

export function useContributions(q: string) {
  return useQuery({
    queryKey: ["contributions", q],
    queryFn: () => apiGet<Contribution[]>("/api/contributions", { q }),
    placeholderData: keepPreviousData,
  });
}

export function useChangeRequests() {
  return useQuery({ queryKey: ["change-requests"], queryFn: () => apiGet<ChangeRequest[]>("/api/change-requests") });
}

export function useReleases() {
  return useQuery({
    queryKey: ["releases"],
    queryFn: () => apiGet<Release[]>("/api/releases"),
    staleTime: Infinity,
  });
}

export function useUsers() {
  return useQuery({ queryKey: ["users"], queryFn: () => apiGet<User[]>("/api/users") });
}

export function useInventions(query: Record<string, string>) {
  return useQuery({
    queryKey: ["inventions", query],
    queryFn: () => apiGet<InventionSummary[]>("/api/inventions", query),
    placeholderData: keepPreviousData,
  });
}

export function useInvention(id: number) {
  return useQuery({
    queryKey: ["invention", id],
    queryFn: () => apiGet<InventionDetail>(`/api/inventions/${id}`),
  });
}

export function useInventionHistory(id: number) {
  return useQuery({
    queryKey: ["invention-history", id],
    queryFn: () => apiGet<AuditEntry[]>(`/api/inventions/${id}/history`),
  });
}

export function useMyActionItems() {
  return useQuery({ queryKey: ["action-items", "mine"], queryFn: () => apiGet<MyActionItems>("/api/action-items/mine") });
}
