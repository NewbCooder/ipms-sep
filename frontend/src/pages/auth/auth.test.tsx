import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AdminUser, PermissionInfo, Role } from "../../api/types";
import { meAs, mockBackend } from "../../test/fixtures";
import { renderApp } from "../../test/render";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const signedOut = () => new Response(JSON.stringify({ detail: "Please sign in." }), { status: 401 });
const VIEWER = meAs(["export"], { id: 5, username: "viewer", display_name: "Vera Viewer" });

describe("Signing in", () => {
  it("shows the sign-in screen when not signed in, and the app after signing in", async () => {
    const { writes } = mockBackend({
      "/api/me": signedOut(),
      "/api/auth/status": { needs_setup: false, setup_allowed: false },
      "POST /api/auth/login": meAs(),
    });
    renderApp("/");
    await userEvent.type(await screen.findByLabelText("Username"), "dev.user");
    await userEvent.type(screen.getByLabelText("Password"), "a-good-long-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Dummy: Fast beam recovery signalling")).toBeInTheDocument();
    expect(writes[0]).toEqual({
      method: "POST",
      path: "/api/auth/login",
      body: { username: "dev.user", password: "a-good-long-password" },
    });
  });

  it("shows the server's message on a wrong password and clears the field", async () => {
    mockBackend({
      "/api/me": signedOut(),
      "/api/auth/status": { needs_setup: false, setup_allowed: false },
      "POST /api/auth/login": new Response(JSON.stringify({ detail: "Wrong username or password." }), { status: 401 }),
    });
    renderApp("/");
    await userEvent.type(await screen.findByLabelText("Username"), "someone");
    await userEvent.type(screen.getByLabelText("Password"), "not-the-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password.");
    expect(screen.getByLabelText("Password")).toHaveValue("");
  });

  it("offers the one-time admin setup on a fresh copy, and checks the passwords match", async () => {
    const { writes } = mockBackend({
      "/api/me": signedOut(),
      "/api/auth/status": { needs_setup: true, setup_allowed: true },
    });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Create the admin account" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Username/), "first.admin");
    await userEvent.type(screen.getByLabelText("Your name"), "First Admin");
    await userEvent.type(screen.getByLabelText(/^Password/), "a-good-long-password");
    await userEvent.type(screen.getByLabelText("Repeat password"), "a-different-password");
    await userEvent.click(screen.getByRole("button", { name: "Create admin account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The two passwords differ.");
    expect(writes).toEqual([]);
  });

  it("says so when setup is needed but not allowed from this computer", async () => {
    mockBackend({ "/api/me": signedOut(), "/api/auth/status": { needs_setup: true, setup_allowed: false } });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Not set up yet" })).toBeInTheDocument();
  });

  it("requires a new password before anything else when the admin set it", async () => {
    mockBackend({ "/api/me": meAs(undefined, { must_change_password: true }) });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Choose your own password" })).toBeInTheDocument();
    expect(screen.queryByText("Portfolio")).not.toBeInTheDocument();
  });

  it("signs out", async () => {
    const { writes } = mockBackend({ "/api/auth/status": { needs_setup: false, setup_allowed: false } });
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(writes.some((w) => w.path === "/api/auth/logout")).toBe(true));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });
});

describe("What a role may do", () => {
  it("a viewer can export but not create, edit or delete", async () => {
    mockBackend({ "/api/me": VIEWER });
    renderApp("/");
    await screen.findByText("Dummy: Fast beam recovery signalling");
    expect(screen.getByRole("button", { name: "Export to Excel" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /New invention/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("link", { name: "Dummy: Fast beam recovery signalling" }));
    await screen.findByRole("heading", { name: "Dummy: Fast beam recovery signalling" });
    expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  });

  it("shows a notice instead of a form on steps the role can't change", async () => {
    mockBackend({ "/api/me": VIEWER });
    renderApp("/inventions/1/edit/2");
    expect(await screen.findByRole("note")).toHaveTextContent("your role doesn't allow you to change contributions");
    expect(screen.queryByLabelText("TDoc number")).not.toBeInTheDocument();
  });

  it("the admin sees Delete and the Admin link", async () => {
    mockBackend();
    renderApp("/inventions/1");
    expect(await screen.findByRole("button", { name: "Delete" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin" })).toBeInTheDocument();
  });
});

describe("Admin page", () => {
  const roles: Role[] = [
    { id: 1, name: "Editor", description: null, permissions: ["idea.edit", "export"], is_builtin: true },
    { id: 2, name: "Viewer", description: null, permissions: ["export"], is_builtin: true },
  ];
  const permissions: PermissionInfo[] = [
    { key: "idea.edit", label: "Edit Idea (incl. patent families)" },
    { key: "export", label: "Export to Excel" },
    { key: "inventions.delete", label: "Delete inventions" },
  ];
  const adminUsers: AdminUser[] = [
    {
      id: 1, username: "dev.user", display_name: "Dev User", is_active: true, is_admin: true, role_id: 1,
      has_password: true, must_change_password: false, locked: false, last_login_at: null,
    },
    {
      id: 2, username: "test.user", display_name: "Test User", is_active: true, is_admin: false, role_id: 1,
      has_password: false, must_change_password: false, locked: false, last_login_at: null,
    },
  ];
  const adminRoutes = {
    "/api/admin/users": adminUsers,
    "/api/admin/roles": roles,
    "/api/admin/permissions": permissions,
    "/api/admin/audit": [],
    "/api/admin/audit/entity-types": ["Invention"],
  };

  it("is closed to everyone but the admin", async () => {
    mockBackend({ "/api/me": VIEWER });
    renderApp("/admin");
    expect(await screen.findByText("Only the admin can open this page.")).toBeInTheDocument();
  });

  it("lists people with their status and lets the admin change a role", async () => {
    const { writes } = mockBackend(adminRoutes);
    renderApp("/admin");
    const row = (await screen.findByText("Test User")).closest("tr")!;
    expect(within(row).getByText("No password yet")).toBeInTheDocument();
    await userEvent.selectOptions(within(row).getByLabelText("Role of Test User"), "Viewer");
    await waitFor(() =>
      expect(writes).toContainEqual({ method: "PATCH", path: "/api/admin/users/2", body: { role_id: 2 } }),
    );
  });

  it("toggles a permission for a role", async () => {
    const { writes } = mockBackend(adminRoutes);
    renderApp("/admin/roles");
    await userEvent.click(await screen.findByLabelText("Viewer: Edit Idea (incl. patent families)"));
    await waitFor(() =>
      expect(writes).toContainEqual({
        method: "PATCH",
        path: "/api/admin/roles/2",
        body: { permissions: ["export", "idea.edit"] },
      }),
    );
  });

  it("adds a person with a first password", async () => {
    const { writes } = mockBackend({ ...adminRoutes, "POST /api/admin/users": adminUsers[1] });
    renderApp("/admin");
    await userEvent.type(await screen.findByLabelText(/^Username/), "new.person");
    await userEvent.type(screen.getByLabelText("Name"), "New Person");
    await userEvent.type(screen.getByLabelText(/First password/), "first-password-123");
    await userEvent.click(screen.getByRole("button", { name: "Add user" }));
    await waitFor(() =>
      expect(writes).toContainEqual({
        method: "POST",
        path: "/api/admin/users",
        body: { username: "new.person", display_name: "New Person", role_id: 1, password: "first-password-123" },
      }),
    );
  });
});
