import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { getApiUser, setApiUser } from "./api/client";

interface UserContextValue {
  username: string;
  setUsername: (username: string) => void;
}

const UserContext = createContext<UserContextValue | null>(null);

/** Who the app acts as. Stand-in for real login; sent as the X-User header. */
export function UserProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [username, setState] = useState(getApiUser);

  const setUsername = useCallback(
    (next: string) => {
      setApiUser(next);
      setState(next);
      void queryClient.invalidateQueries();
    },
    [queryClient],
  );

  const value = useMemo(() => ({ username, setUsername }), [username, setUsername]);
  return <UserContext.Provider value={value}>{children}</UserContext.Provider>;
}

export function useCurrentUser(): UserContextValue {
  const value = useContext(UserContext);
  if (!value) throw new Error("useCurrentUser must be used inside UserProvider");
  return value;
}
