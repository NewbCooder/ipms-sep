import { Link, Route, Routes } from "react-router";
import { AppShell } from "./components/AppShell";
import { StateMessage } from "./components/ui";
import { InventionDetailPage } from "./pages/InventionDetailPage";
import { PortfolioPage } from "./pages/PortfolioPage";

export default function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<PortfolioPage />} />
        <Route path="/inventions/:id" element={<InventionDetailPage />} />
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
