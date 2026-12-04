import type { ReactNode } from "react";
import { Link, NavLink } from "react-router";
import { useAuth, useMe } from "../auth";
import { SyncIndicator } from "./SyncIndicator";

function UserMenu() {
  const me = useMe();
  const { signOut } = useAuth();
  const link = "rounded px-2 py-1 text-sm text-white/90 hover:bg-white/15 hover:text-white";
  return (
    <nav aria-label="Account" className="flex items-center gap-1">
      <SyncIndicator />
      {me.is_admin && (
        <NavLink to="/admin" className={({ isActive }) => `${link} ${isActive ? "bg-white/20 text-white" : ""}`}>
          Admin
        </NavLink>
      )}
      <span className="px-2 text-sm font-medium text-white" title={me.username}>
        {me.display_name}
      </span>
      <Link to="/account/password" className={link}>
        Change password
      </Link>
      <button type="button" onClick={() => void signOut()} className={link}>
        Sign out
      </button>
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      {/* The gradient belongs to the header only. */}
      <header className="bg-gradient-to-r from-brand to-brand-purple text-white shadow">
        <div className="mx-auto flex max-w-screen-2xl items-center justify-between gap-4 px-4 py-2.5">
          <Link to="/" className="flex items-baseline gap-3">
            <span className="text-lg font-bold tracking-tight">IPMS-SEP</span>
            <span className="hidden text-sm text-white/85 lg:inline">
              SEP traceability · Wireless Communication Technologies
            </span>
          </Link>
          <UserMenu />
        </div>
      </header>
      <main className="mx-auto max-w-screen-2xl px-4 py-4">{children}</main>
    </div>
  );
}
