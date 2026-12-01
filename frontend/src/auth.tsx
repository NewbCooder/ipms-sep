import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, type ReactNode } from "react";
import { ApiError, SIGNED_OUT_EVENT, apiGet, apiSend } from "./api/client";
import type { Me, Permission } from "./api/types";

const ME_KEY = ["me"];

interface AuthValue {
  me: Me | null;
  isPending: boolean;
  error: Error | null;
  can: (permission: Permission) => boolean;
  /** Call after a successful sign-in / setup / password change with the returned user. */
  signedIn: (me: Me) => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

/** Who is signed in. The screens use `can()` only to hide what the server would refuse anyway. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ME_KEY,
    queryFn: async () => {
      try {
        return await apiGet<Me>("/api/me");
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) return null;
        throw err;
      }
    },
    staleTime: 60_000,
  });

  useEffect(() => {
    const onSignedOut = () => queryClient.setQueryData(ME_KEY, null);
    window.addEventListener(SIGNED_OUT_EVENT, onSignedOut);
    return () => window.removeEventListener(SIGNED_OUT_EVENT, onSignedOut);
  }, [queryClient]);

  const value = useMemo<AuthValue>(() => {
    const me = query.data ?? null;
    // Switch account: drop everything cached for the previous one, but keep the
    // "me" query itself so the screens watching it see the change.
    const switchTo = (next: Me | null) => {
      queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== ME_KEY[0] });
      queryClient.setQueryData(ME_KEY, next);
    };
    return {
      me,
      isPending: query.isPending,
      error: query.error,
      can: (permission) => Boolean(me?.permissions.includes(permission)),
      signedIn: switchTo,
      signOut: async () => {
        try {
          await apiSend("POST", "/api/auth/logout");
        } finally {
          switchTo(null);
        }
      },
    };
  }, [query.data, query.isPending, query.error, queryClient]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}

/** The signed-in user (only use below AuthGate, where there always is one). */
export function useMe(): Me {
  const { me } = useAuth();
  if (!me) throw new Error("useMe used while signed out");
  return me;
}

export function useAuthStatus() {
  return useQuery({
    queryKey: ["auth-status"],
    queryFn: () => apiGet<{ needs_setup: boolean; setup_allowed: boolean }>("/api/auth/status"),
  });
}
