import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import App from "../App";
import { UserProvider } from "../user";

/** Render the whole app at a given address, with a fresh cache. */
export function renderApp(path = "/") {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <UserProvider>
          <App />
        </UserProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
