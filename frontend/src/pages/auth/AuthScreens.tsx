import { useState, type FormEvent, type ReactNode } from "react";
import { apiSend } from "../../api/client";
import type { Me } from "../../api/types";
import { useAuth, useAuthStatus } from "../../auth";
import { Button, ErrorText, Field, TextInput } from "../../components/form";
import { StateMessage } from "../../components/ui";

const MIN_PASSWORD = 12;

/** Centered card used by the sign-in screens. The gradient is the landing header. */
function AuthCard({ title, intro, children }: { title: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-screen items-start justify-center bg-neutral-50 px-4 pt-20">
      <div className="w-full max-w-md overflow-hidden rounded-lg border border-neutral-200 bg-white shadow-sm">
        <div className="bg-gradient-to-r from-brand to-brand-purple px-6 py-4 text-white">
          <div className="text-lg font-bold tracking-tight">IPMS-SEP</div>
          <div className="text-sm text-white/85">SEP traceability · Wireless Communication Technologies</div>
        </div>
        <div className="space-y-4 p-6">
          <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
          {intro && <div className="text-sm text-neutral-600">{intro}</div>}
          {children}
        </div>
      </div>
    </div>
  );
}

function checkNewPassword(password: string, repeat: string): string | null {
  if (password.length < MIN_PASSWORD) return `Use at least ${MIN_PASSWORD} characters.`;
  if (password !== repeat) return "The two passwords differ.";
  return null;
}

export function LoginPage() {
  const { signedIn } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      signedIn(await apiSend<Me>("POST", "/api/auth/login", { username: username.trim(), password }));
    } catch (err) {
      setError(err);
      setPassword("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthCard title="Sign in">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Username" htmlFor="login-username">
          <TextInput id="login-username" autoComplete="username" autoFocus value={username}
            onChange={(e) => setUsername(e.target.value)} />
        </Field>
        <Field label="Password" htmlFor="login-password">
          <TextInput id="login-password" type="password" autoComplete="current-password" value={password}
            onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <ErrorText error={error} />
        <Button type="submit" variant="primary" className="w-full" disabled={busy || !username.trim() || !password}>
          {busy ? "Signing in…" : "Sign in"}
        </Button>
        <p className="text-xs text-neutral-500">No account, or forgot your password? Ask the admin.</p>
      </form>
    </AuthCard>
  );
}

export function SetupPage() {
  const { signedIn } = useAuth();
  const [form, setForm] = useState({ username: "", display_name: "", password: "", repeat: "" });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const problem = checkNewPassword(form.password, form.repeat);
    if (problem) return setError(problem);
    setBusy(true);
    setError(null);
    try {
      signedIn(await apiSend<Me>("POST", "/api/auth/setup", {
        username: form.username.trim(), display_name: form.display_name.trim(), password: form.password,
      }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthCard
      title="Create the admin account"
      intro={
        <>
          This copy of IPMS-SEP has no admin yet. The account you create here becomes the admin: the only one who
          can open the admin page and decide what others may change. This screen is only shown on this PC and
          disappears once the admin exists.
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="Username" htmlFor="setup-username" hint="Letters, numbers, dots, dashes. E.g. first.last">
          <TextInput id="setup-username" autoComplete="username" autoFocus value={form.username} onChange={set("username")} />
        </Field>
        <Field label="Your name" htmlFor="setup-name">
          <TextInput id="setup-name" autoComplete="name" value={form.display_name} onChange={set("display_name")} />
        </Field>
        <Field label="Password" htmlFor="setup-password" hint={`At least ${MIN_PASSWORD} characters.`}>
          <TextInput id="setup-password" type="password" autoComplete="new-password" value={form.password}
            onChange={set("password")} />
        </Field>
        <Field label="Repeat password" htmlFor="setup-repeat">
          <TextInput id="setup-repeat" type="password" autoComplete="new-password" value={form.repeat}
            onChange={set("repeat")} />
        </Field>
        <ErrorText error={error} />
        <Button type="submit" variant="primary" className="w-full"
          disabled={busy || form.username.trim().length < 3 || !form.display_name.trim() || !form.password}>
          {busy ? "Creating…" : "Create admin account"}
        </Button>
      </form>
    </AuthCard>
  );
}

export function ChangePasswordForm({ onDone }: { onDone?: () => void }) {
  const { signedIn } = useAuth();
  const [form, setForm] = useState({ current: "", next: "", repeat: "" });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const problem = checkNewPassword(form.next, form.repeat);
    if (problem) return setError(problem);
    setBusy(true);
    setError(null);
    try {
      const me = await apiSend<Me>("POST", "/api/auth/change-password", {
        current_password: form.current, new_password: form.next,
      });
      setForm({ current: "", next: "", repeat: "" });
      setDone(true);
      signedIn(me);
      onDone?.();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <Field label="Current password" htmlFor="pw-current">
        <TextInput id="pw-current" type="password" autoComplete="current-password" value={form.current}
          onChange={set("current")} />
      </Field>
      <Field label="New password" htmlFor="pw-new" hint={`At least ${MIN_PASSWORD} characters.`}>
        <TextInput id="pw-new" type="password" autoComplete="new-password" value={form.next} onChange={set("next")} />
      </Field>
      <Field label="Repeat new password" htmlFor="pw-repeat">
        <TextInput id="pw-repeat" type="password" autoComplete="new-password" value={form.repeat} onChange={set("repeat")} />
      </Field>
      <ErrorText error={error} />
      {done && <p className="text-sm text-emerald-700">Password changed. You were signed out on other devices.</p>}
      <Button type="submit" variant="primary" disabled={busy || !form.current || !form.next}>
        {busy ? "Saving…" : "Change password"}
      </Button>
    </form>
  );
}

function ForcedPasswordChange() {
  const { signOut } = useAuth();
  return (
    <AuthCard title="Choose your own password" intro="Your password was set by the admin. Please choose your own before continuing.">
      <ChangePasswordForm />
      <button type="button" onClick={() => void signOut()} className="text-sm text-neutral-500 hover:underline">
        Sign out
      </button>
    </AuthCard>
  );
}

function SignedOutScreens() {
  const status = useAuthStatus();
  if (status.isPending) return <AuthCard title="Loading…">{null}</AuthCard>;
  if (status.isError) {
    return (
      <AuthCard title="Can't reach IPMS-SEP">
        <ErrorText error={status.error} />
      </AuthCard>
    );
  }
  if (status.data.needs_setup && status.data.setup_allowed) return <SetupPage />;
  if (status.data.needs_setup) {
    return (
      <AuthCard title="Not set up yet">
        <p className="text-sm text-neutral-600">
          IPMS-SEP has no admin account yet. The admin creates it on the server; then ask them for an account.
        </p>
      </AuthCard>
    );
  }
  return <LoginPage />;
}

/** Shows sign-in, first-run setup or a required password change until the user may use the app. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { me, isPending, error } = useAuth();
  if (isPending) return <div className="p-10"><StateMessage kind="loading">Loading…</StateMessage></div>;
  if (error) return <div className="p-10"><StateMessage kind="error">{error.message}</StateMessage></div>;
  if (!me) return <SignedOutScreens />;
  if (me.must_change_password) return <ForcedPasswordChange />;
  return <>{children}</>;
}
