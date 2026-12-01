import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { inventions, mockBackend } from "../test/fixtures";
import { renderApp } from "../test/render";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const inventionCalls = (calls: URL[]) => calls.filter((u) => u.pathname === "/api/inventions");

describe("Portfolio", () => {
  it("lists inventions with their reference-number badges", async () => {
    mockBackend();
    renderApp("/");

    expect(await screen.findByText("Dummy: Fast beam recovery signalling")).toBeInTheDocument();
    expect(screen.getByText("3 inventions")).toBeInTheDocument();
    expect(screen.getByText("IRN-PENDING-00002")).toBeInTheDocument();
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.getByText("Pending")).toBeInTheDocument();
    expect(screen.getByText(/2 mismatches/)).toBeInTheDocument();
    expect(screen.getAllByText("Bob (dummy)").length).toBeGreaterThan(0);
  });

  it("sends filters from the web address to the backend", async () => {
    const { calls } = mockBackend();
    renderApp("/?decision_status=granted&declared=yes");

    await screen.findByText("Dummy: Fast beam recovery signalling");
    const filtered = inventionCalls(calls).find((u) => u.searchParams.get("decision_status") === "granted");
    expect(filtered?.searchParams.get("declared")).toBe("true");
    expect(screen.getByLabelText("Decision status")).toHaveValue("granted");
    expect(screen.getByRole("button", { name: /Clear filters \(2\)/ })).toBeInTheDocument();
  });

  it("filters when a dropdown changes", async () => {
    const { calls } = mockBackend();
    renderApp("/");
    await screen.findByText("Dummy: Fast beam recovery signalling");

    // Wait until releases have loaded into the dropdown.
    await screen.findByRole("option", { name: "Rel-18" });
    await userEvent.selectOptions(screen.getByLabelText("3GPP release"), "Rel-18");
    await waitFor(() =>
      expect(inventionCalls(calls).some((u) => u.searchParams.get("release") === "Rel-18")).toBe(true),
    );
  });

  it("sorts by a column when its header is clicked", async () => {
    mockBackend();
    renderApp("/");
    await screen.findByText("Dummy: Fast beam recovery signalling");

    await userEvent.click(screen.getByRole("button", { name: /Title/ }));
    const titles = () =>
      screen.getAllByRole("row").slice(1).map((row) => within(row).getAllByRole("cell")[1].textContent);
    expect(titles()).toEqual([...inventions.map((i) => i.title)].sort());

    await userEvent.click(screen.getByRole("button", { name: /Title/ }));
    expect(titles()).toEqual([...inventions.map((i) => i.title)].sort().reverse());
  });

  it("explains when the backend can't be reached", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    renderApp("/");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Could not reach the backend/);
  });
});

describe("Excel export", () => {
  function stubDownloads() {
    const createObjectURL = vi.fn(() => "blob:dummy");
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }));
    const clicks: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicks.push(this.download);
    });
    return { clicks };
  }

  const xlsx = (name: string) =>
    new Response(new Blob(["dummy"]), {
      status: 200,
      headers: { "Content-Disposition": `attachment; filename="${name}"` },
    });

  it("exports the portfolio with the current filters", async () => {
    const { clicks } = stubDownloads();
    const { calls } = mockBackend({ "/api/export.xlsx": xlsx("IPMS-SEP_export_2026-12-01.xlsx") });
    renderApp("/?decision_status=granted");
    await screen.findByText("Dummy: Fast beam recovery signalling");

    await userEvent.click(screen.getByRole("button", { name: "Export to Excel" }));
    await waitFor(() => expect(clicks).toEqual(["IPMS-SEP_export_2026-12-01.xlsx"]));
    const exportCall = calls.find((u) => u.pathname === "/api/export.xlsx")!;
    expect(exportCall.searchParams.get("decision_status")).toBe("granted");
  });

  it("exports a single record from its detail page", async () => {
    const { clicks } = stubDownloads();
    mockBackend({ "/api/inventions/1/export.xlsx": xlsx("IPMS-SEP_IRN-DUMMY-0001_2026-12-01.xlsx") });
    renderApp("/inventions/1");
    await userEvent.click(await screen.findByRole("button", { name: "Export" }));
    await waitFor(() => expect(clicks).toEqual(["IPMS-SEP_IRN-DUMMY-0001_2026-12-01.xlsx"]));
  });

  it("says so when the export fails", async () => {
    stubDownloads();
    mockBackend({ "/api/export.xlsx": new Response(JSON.stringify({ detail: "Boom" }), { status: 400 }) });
    renderApp("/");
    await screen.findByText("Dummy: Fast beam recovery signalling");
    await userEvent.click(screen.getByRole("button", { name: "Export to Excel" }));
    expect(await screen.findByText(/Export failed: Boom/)).toBeInTheDocument();
  });
});

describe("Invention detail", () => {
  it("shows the full traceability chain and history", async () => {
    mockBackend();
    renderApp("/inventions/1");

    expect(await screen.findByRole("heading", { name: "Dummy: Fast beam recovery signalling" })).toBeInTheDocument();
    expect(screen.getByText("XX-DUMMY-1001")).toBeInTheDocument(); // family
    expect(screen.getByText("XX-PUB-1")).toBeInTheDocument(); // number
    expect(screen.getByText("R2-DUMMY-0001")).toBeInTheDocument(); // TDoc
    expect(screen.getByText("TS 38.331 CR0001")).toBeInTheDocument(); // CR
    expect(screen.getByText("5.3.10")).toBeInTheDocument(); // release mapping clause
    expect(screen.getByText("ISLD-DUMMY-001")).toBeInTheDocument(); // declaration
    expect(screen.getByRole("alert")).toHaveTextContent("Dummy: Something else"); // corporate mismatch
    expect(await screen.findByText("full_filing")).toBeInTheDocument(); // history entry
  });

  it("says so when the invention does not exist", async () => {
    mockBackend();
    renderApp("/inventions/999");
    expect(await screen.findByText("This invention does not exist.")).toBeInTheDocument();
  });
});
