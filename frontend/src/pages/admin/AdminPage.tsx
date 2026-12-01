import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, NavLink, useParams } from "react-router";
import { apiGet, apiSend } from "../../api/client";
import { useApiMutation, useUsers } from "../../api/hooks";
import type { AdminUser, AuditAction, AuditEntry, Permission, PermissionInfo, Role } from "../../api/types";
import { useMe } from "../../auth";
import { Button, ErrorText, Field, Select, TextInput } from "../../components/form";
import { Badge, Card, DataTable, Empty, StateMessage, dash } from "../../components/ui";
import { AUDIT_ACTION_LABELS, ENTITY_LABELS, formatDateTime, humanizeField } from "../../lib/labels";

const MIN_PASSWORD = 12;

function useRoles() {
  return useQuery({ queryKey: ["admin", "roles"], queryFn: () => apiGet<Role[]>("/api/admin/roles") });
}

// --- Users ---------------------------------------------------------------------------------

function ResetPassword({ user }: { user: AdminUser }) {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const reset = useApiMutation((pw: string) => apiSend("POST", `/api/admin/users/${user.id}/reset-password`, { password: pw }));
  if (!open) {
    return (
      <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>
        {user.has_password ? "Reset password" : "Set password"}
      </Button>
    );
  }
  return (
    <form
      className="flex flex-wrap items-center gap-1"
      onSubmit={(e) => {
        e.preventDefault();
        reset.mutate(password, { onSuccess: () => { setOpen(false); setPassword(""); } });
      }}
    >
      <TextInput
        type="password"
        aria-label={`New password for ${user.display_name}`}
        placeholder={`At least ${MIN_PASSWORD} characters`}
        autoComplete="new-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        className="w-48 py-1"
      />
      <Button size="sm" type="submit" disabled={password.length < MIN_PASSWORD || reset.isPending}>
        Save
      </Button>
      <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
        Cancel
      </Button>
      <ErrorText error={reset.error} />
    </form>
  );
}

function AddUserForm({ roles }: { roles: Role[] }) {
  const empty = { username: "", display_name: "", role_id: "", password: "" };
  const [form, setForm] = useState(() => ({ ...empty, role_id: roles.find((r) => r.name === "Editor")?.id.toString() ?? "" }));
  const create = useApiMutation((body: unknown) => apiSend("POST", "/api/admin/users", body));
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    create.mutate(
      {
        username: form.username.trim(),
        display_name: form.display_name.trim(),
        role_id: form.role_id ? Number(form.role_id) : null,
        password: form.password,
      },
      { onSuccess: () => setForm({ ...empty, role_id: form.role_id }) },
    );
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid items-end gap-3 md:grid-cols-5">
        <Field label="Username" htmlFor="new-username" hint="e.g. first.last">
          <TextInput id="new-username" value={form.username} onChange={set("username")} autoComplete="off" />
        </Field>
        <Field label="Name" htmlFor="new-name">
          <TextInput id="new-name" value={form.display_name} onChange={set("display_name")} autoComplete="off" />
        </Field>
        <Field label="Role" htmlFor="new-role">
          <Select id="new-role" value={form.role_id} onChange={set("role_id")}>
            <option value="">No role (view only)</option>
            {roles.map((r) => (
              <option key={r.id} value={r.id}>{r.name}</option>
            ))}
          </Select>
        </Field>
        <Field label="First password" htmlFor="new-password" hint="They choose their own at first sign-in.">
          <TextInput id="new-password" type="password" value={form.password} onChange={set("password")} autoComplete="new-password" />
        </Field>
        <Button
          type="submit"
          variant="primary"
          className="mb-5"
          disabled={form.username.trim().length < 3 || !form.display_name.trim() || form.password.length < MIN_PASSWORD || create.isPending}
        >
          Add user
        </Button>
      </div>
      <ErrorText error={create.error} />
    </form>
  );
}

function UsersTab() {
  const me = useMe();
  const users = useQuery({ queryKey: ["admin", "users"], queryFn: () => apiGet<AdminUser[]>("/api/admin/users") });
  const roles = useRoles();
  const update = useApiMutation((op: { id: number; body: unknown }) => apiSend("PATCH", `/api/admin/users/${op.id}`, op.body));

  if (users.isPending || roles.isPending) return <StateMessage kind="loading">Loading users…</StateMessage>;
  if (users.isError) return <StateMessage kind="error">{users.error.message}</StateMessage>;
  if (roles.isError) return <StateMessage kind="error">{roles.error.message}</StateMessage>;

  return (
    <div className="space-y-5">
      <Card title="People">
        <div className="space-y-3">
          <ErrorText error={update.error} />
          <DataTable
            headers={["Name", "Role", "Status", "Last sign-in", ""]}
            rows={users.data.map((u) => [
              <div>
                <div className="font-medium">{u.display_name}</div>
                <div className="font-mono text-xs text-neutral-500">{u.username}</div>
              </div>,
              u.is_admin ? (
                <Badge tone="brand">Admin</Badge>
              ) : (
                <Select
                  aria-label={`Role of ${u.display_name}`}
                  value={u.role_id?.toString() ?? ""}
                  onChange={(e) => update.mutate({ id: u.id, body: { role_id: e.target.value ? Number(e.target.value) : null } })}
                  className="w-auto py-1"
                >
                  <option value="">No role (view only)</option>
                  {roles.data.map((r) => (
                    <option key={r.id} value={r.id}>{r.name}</option>
                  ))}
                </Select>
              ),
              <span className="flex flex-wrap gap-1">
                {!u.is_active && <Badge tone="muted">Deactivated</Badge>}
                {u.is_active && !u.has_password && <Badge tone="warning">No password yet</Badge>}
                {u.is_active && u.has_password && u.must_change_password && <Badge>Must change password</Badge>}
                {u.locked && <Badge tone="warning">Locked (wrong passwords)</Badge>}
                {u.is_active && u.has_password && !u.must_change_password && !u.locked && <Badge tone="success">Active</Badge>}
              </span>,
              <span className="whitespace-nowrap text-neutral-600">{u.last_login_at ? formatDateTime(u.last_login_at) : "Never"}</span>,
              <span className="flex flex-wrap justify-end gap-1">
                <ResetPassword user={u} />
                {u.id !== me.id && (
                  <Button
                    size="sm"
                    variant={u.is_active ? "danger" : "secondary"}
                    onClick={() => update.mutate({ id: u.id, body: { is_active: !u.is_active } })}
                  >
                    {u.is_active ? "Deactivate" : "Reactivate"}
                  </Button>
                )}
              </span>,
            ])}
          />
          <p className="text-xs text-neutral-500">
            Admin rights can only be given or taken on the server (python -m app.admin). Deactivated people are
            signed out at once and kept for the history.
          </p>
        </div>
      </Card>
      <Card title="Add a person">
        <AddUserForm roles={roles.data} />
      </Card>
    </div>
  );
}

// --- Roles & permissions ---------------------------------------------------------------------

function RolesTab() {
  const roles = useRoles();
  const permissions = useQuery({ queryKey: ["admin", "permissions"], queryFn: () => apiGet<PermissionInfo[]>("/api/admin/permissions") });
  const update = useApiMutation((op: { id: number; permissions: Permission[] }) =>
    apiSend("PATCH", `/api/admin/roles/${op.id}`, { permissions: op.permissions }),
  );
  const remove = useApiMutation((id: number) => apiSend("DELETE", `/api/admin/roles/${id}`));
  const create = useApiMutation((body: unknown) => apiSend("POST", "/api/admin/roles", body));
  const [newRole, setNewRole] = useState({ name: "", description: "" });

  if (roles.isPending || permissions.isPending) return <StateMessage kind="loading">Loading roles…</StateMessage>;
  if (roles.isError) return <StateMessage kind="error">{roles.error.message}</StateMessage>;
  if (permissions.isError) return <StateMessage kind="error">{permissions.error.message}</StateMessage>;

  const toggle = (role: Role, key: Permission) => {
    const next = role.permissions.includes(key) ? role.permissions.filter((p) => p !== key) : [...role.permissions, key];
    update.mutate({ id: role.id, permissions: next });
  };

  return (
    <div className="space-y-5">
      <Card title="What each role may do">
        <div className="space-y-3">
          <p className="text-sm text-neutral-600">
            Everyone who is signed in can view everything. Tick what each role may change; it applies at once to
            everyone with that role. You (the admin) can always do everything.
          </p>
          <ErrorText error={update.error ?? remove.error} />
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b border-neutral-200 text-left">
                  <th scope="col" className="px-3 py-2 text-xs font-medium uppercase tracking-wide text-neutral-500">
                    Permission
                  </th>
                  {roles.data.map((r) => (
                    <th key={r.id} scope="col" className="px-3 py-2 text-center">
                      <div className="font-semibold">{r.name}</div>
                      {!r.is_builtin && (
                        <button
                          type="button"
                          onClick={() => window.confirm(`Delete the role "${r.name}"?`) && remove.mutate(r.id)}
                          className="text-xs font-normal text-red-700 hover:underline"
                        >
                          delete
                        </button>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-100">
                {permissions.data.map((p) => (
                  <tr key={p.key}>
                    <td className="px-3 py-2">{p.label}</td>
                    {roles.data.map((r) => (
                      <td key={r.id} className="px-3 py-2 text-center">
                        <input
                          type="checkbox"
                          aria-label={`${r.name}: ${p.label}`}
                          checked={r.permissions.includes(p.key)}
                          disabled={update.isPending}
                          onChange={() => toggle(r, p.key)}
                          className="h-4 w-4 accent-brand"
                        />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </Card>

      <Card title="Add a role">
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            create.mutate(
              { name: newRole.name.trim(), description: newRole.description.trim() || null, permissions: [] },
              { onSuccess: () => setNewRole({ name: "", description: "" }) },
            );
          }}
        >
          <div className="grid items-end gap-3 md:grid-cols-3">
            <Field label="Role name" htmlFor="role-name">
              <TextInput id="role-name" value={newRole.name} onChange={(e) => setNewRole({ ...newRole, name: e.target.value })} />
            </Field>
            <Field label="Description" htmlFor="role-description">
              <TextInput id="role-description" value={newRole.description}
                onChange={(e) => setNewRole({ ...newRole, description: e.target.value })} />
            </Field>
            <Button type="submit" variant="primary" className="w-fit" disabled={!newRole.name.trim() || create.isPending}>
              Add role
            </Button>
          </div>
          <p className="text-xs text-neutral-500">A new role starts with no permissions; tick them in the table above.</p>
          <ErrorText error={create.error} />
        </form>
      </Card>
    </div>
  );
}

// --- Audit log -------------------------------------------------------------------------------

const ACTIONS = Object.keys(AUDIT_ACTION_LABELS) as AuditAction[];

function AuditTab() {
  const users = useUsers();
  const entityTypes = useQuery({ queryKey: ["admin", "entity-types"], queryFn: () => apiGet<string[]>("/api/admin/audit/entity-types") });
  const [filters, setFilters] = useState({ user_id: "", entity_type: "", action: "", date_from: "", date_to: "" });
  const [pages, setPages] = useState<AuditEntry[][]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<unknown>(null);

  const first = useQuery({
    queryKey: ["admin", "audit", filters],
    queryFn: () => apiGet<AuditEntry[]>("/api/admin/audit", { ...filters, limit: "100" }),
  });
  const rows = [...(first.data ?? []), ...pages.flat()];
  const set = (k: keyof typeof filters) => (e: { target: { value: string } }) => {
    setPages([]);
    setFilters({ ...filters, [k]: e.target.value });
  };
  const userName = (id: number | null) => (id === null ? "System" : users.data?.find((u) => u.id === id)?.display_name ?? `User #${id}`);
  const lastPage = pages.length ? pages[pages.length - 1] : first.data;
  const mayHaveMore = (lastPage?.length ?? 0) === 100;

  const loadMore = async () => {
    setLoadingMore(true);
    setMoreError(null);
    try {
      const older = await apiGet<AuditEntry[]>("/api/admin/audit", { ...filters, limit: "100", before_id: String(rows[rows.length - 1].id) });
      setPages([...pages, older]);
    } catch (err) {
      setMoreError(err);
    } finally {
      setLoadingMore(false);
    }
  };

  return (
    <Card title="Audit log">
      <div className="space-y-4">
        <div className="grid gap-3 md:grid-cols-5">
          <Field label="Person" htmlFor="audit-user">
            <Select id="audit-user" value={filters.user_id} onChange={set("user_id")}>
              <option value="">Anyone</option>
              {(users.data ?? []).map((u) => (
                <option key={u.id} value={u.id}>{u.display_name}</option>
              ))}
            </Select>
          </Field>
          <Field label="Record type" htmlFor="audit-entity">
            <Select id="audit-entity" value={filters.entity_type} onChange={set("entity_type")}>
              <option value="">Any</option>
              {(entityTypes.data ?? []).map((t) => (
                <option key={t} value={t}>{ENTITY_LABELS[t] ?? t}</option>
              ))}
            </Select>
          </Field>
          <Field label="Action" htmlFor="audit-action">
            <Select id="audit-action" value={filters.action} onChange={set("action")}>
              <option value="">Any</option>
              {ACTIONS.map((a) => (
                <option key={a} value={a}>{AUDIT_ACTION_LABELS[a]}</option>
              ))}
            </Select>
          </Field>
          <Field label="From" htmlFor="audit-from">
            <TextInput id="audit-from" type="date" value={filters.date_from} onChange={set("date_from")} />
          </Field>
          <Field label="To" htmlFor="audit-to">
            <TextInput id="audit-to" type="date" value={filters.date_to} onChange={set("date_to")} />
          </Field>
        </div>

        {first.isPending ? (
          <Empty>Loading…</Empty>
        ) : first.isError ? (
          <ErrorText error={first.error} />
        ) : rows.length === 0 ? (
          <Empty>No entries match.</Empty>
        ) : (
          <DataTable
            headers={["When", "Who", "What", "Field", "Change"]}
            rows={rows.map((e) => [
              <span className="whitespace-nowrap text-neutral-600">{formatDateTime(e.timestamp)}</span>,
              <span className="whitespace-nowrap">{userName(e.user_id)}</span>,
              <span className="whitespace-nowrap">
                {AUDIT_ACTION_LABELS[e.action]} {(ENTITY_LABELS[e.entity_type] ?? e.entity_type).toLowerCase()}{" "}
                {e.invention_id ? (
                  <Link to={`/inventions/${e.invention_id}`} className="text-brand-dark hover:underline">#{e.entity_id}</Link>
                ) : (
                  <span className="text-neutral-400">#{e.entity_id}</span>
                )}
              </span>,
              e.field ? humanizeField(e.field) : "—",
              e.action === "update" ? `${dash(e.old_value)} → ${dash(e.new_value)}` : dash(e.new_value ?? e.old_value),
            ])}
          />
        )}
        <ErrorText error={moreError} />
        {mayHaveMore && rows.length > 0 && (
          <Button onClick={() => void loadMore()} disabled={loadingMore}>
            {loadingMore ? "Loading…" : "Load older entries"}
          </Button>
        )}
      </div>
    </Card>
  );
}

// --- Page --------------------------------------------------------------------------------------

const TABS = [
  { key: "users", label: "Users" },
  { key: "roles", label: "Roles & permissions" },
  { key: "audit", label: "Audit log" },
] as const;

export function AdminPage() {
  const me = useMe();
  const { tab = "users" } = useParams();
  if (!me.is_admin) {
    return <StateMessage kind="empty">Only the admin can open this page.</StateMessage>;
  }
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold tracking-tight">Admin</h1>
      <nav aria-label="Admin sections" className="flex gap-1 border-b border-neutral-200">
        {TABS.map((t) => (
          <NavLink
            key={t.key}
            to={t.key === "users" ? "/admin" : `/admin/${t.key}`}
            end
            className={({ isActive }) =>
              `-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
                isActive ? "border-brand text-brand-dark" : "border-transparent text-neutral-600 hover:text-ink"
              }`
            }
          >
            {t.label}
          </NavLink>
        ))}
      </nav>
      {tab === "users" && <UsersTab />}
      {tab === "roles" && <RolesTab />}
      {tab === "audit" && <AuditTab />}
    </div>
  );
}
