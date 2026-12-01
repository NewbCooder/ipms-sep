import { Link } from "react-router";
import { useMe } from "../../auth";
import { Card } from "../../components/ui";
import { ChangePasswordForm } from "./AuthScreens";

export function AccountPage() {
  const me = useMe();
  return (
    <div className="max-w-lg space-y-4">
      <Link to="/" className="text-sm font-medium text-neutral-600 hover:text-brand-dark">
        ← Portfolio
      </Link>
      <h1 className="text-2xl font-semibold tracking-tight">Change password</h1>
      <p className="text-sm text-neutral-600">
        Signed in as <strong>{me.display_name}</strong> ({me.username}).
      </p>
      <Card>
        <ChangePasswordForm />
      </Card>
    </div>
  );
}
