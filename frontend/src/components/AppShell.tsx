import type { ReactNode } from "react";
import { Link } from "react-router";
import { useUsers } from "../api/hooks";
import { useCurrentUser } from "../user";

function UserPicker() {
  const { username, setUsername } = useCurrentUser();
  const { data: users } = useUsers();
  const names = new Set((users ?? []).map((u) => u.username));
  names.add(username);

  return (
    <label className="flex items-center gap-2 text-sm text-white/90">
      Working as
      <select
        value={username}
        onChange={(e) => setUsername(e.target.value)}
        className="rounded-md border-0 bg-white/95 px-2 py-1 text-sm text-ink focus:ring-2 focus:ring-white"
      >
        {[...names].sort().map((name) => (
          <option key={name} value={name}>
            {users?.find((u) => u.username === name)?.display_name ?? name}
          </option>
        ))}
      </select>
    </label>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      {/* The gradient belongs to the header only. */}
      <header className="bg-gradient-to-r from-brand to-brand-purple text-white shadow">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-6 py-3">
          <Link to="/" className="flex items-baseline gap-3">
            <span className="text-lg font-bold tracking-tight">IPMS-SEP</span>
            <span className="hidden text-sm text-white/85 sm:inline">
              SEP traceability · Wireless Communication Technologies
            </span>
          </Link>
          <UserPicker />
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-6 py-6">{children}</main>
    </div>
  );
}
