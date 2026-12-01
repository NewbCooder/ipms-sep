import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { apiGet } from "./client";
import type { AuditEntry, InventionDetail, InventionSummary, Release, User } from "./types";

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

export function useMe(username: string) {
  return useQuery({ queryKey: ["me", username], queryFn: () => apiGet<User>("/api/me") });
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
