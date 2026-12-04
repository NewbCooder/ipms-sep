import { Link, Route, Routes } from "react-router";
import { AppShell } from "./components/AppShell";
import { StateMessage } from "./components/ui";
import { ImportPage } from "./pages/ImportPage";
import { InventionDetailPage } from "./pages/InventionDetailPage";
import { PortfolioPage } from "./pages/PortfolioPage";
import { AdminPage } from "./pages/admin/AdminPage";
import { AccountPage } from "./pages/auth/AccountPage";
import { EditInventionPage, NewInventionPage } from "./pages/wizard/WizardPage";

export default function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<PortfolioPage />} />
        <Route path="/import" element={<ImportPage />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="/admin/:tab" element={<AdminPage />} />
        <Route path="/account/password" element={<AccountPage />} />
        <Route path="/inventions/new" element={<NewInventionPage />} />
        <Route path="/inventions/:id" element={<InventionDetailPage />} />
        <Route path="/inventions/:id/edit" element={<EditInventionPage />} />
        <Route path="/inventions/:id/edit/:step" element={<EditInventionPage />} />
        <Route
          path="*"
          element={
            <StateMessage kind="empty">
              Page not found.{" "}
              <Link to="/" className="font-medium text-brand-dark underline">
                Back to the portfolio
              </Link>
            </StateMessage>
          }
        />
      </Routes>
    </AppShell>
  );
}
