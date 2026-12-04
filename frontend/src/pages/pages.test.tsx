import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { detail, importReport, inventions, meAs, mockBackend } from "../test/fixtures";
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
    expect(screen.getAllByText("Test User").length).toBeGreaterThan(0);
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
      screen
        .getAllByRole("row")
        .slice(1)
        .map((row) => within(within(row).getAllByRole("cell")[1]).getByRole("link").textContent);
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
    expect(screen.getAllByText("XX-DUMMY-1001").length).toBeGreaterThan(0); // family / first filing
    expect(screen.getByText("XX-PUB-1")).toBeInTheDocument(); // number
    expect(screen.getByText("R2-DUMMY-0001")).toBeInTheDocument(); // TDoc
    expect(screen.getByText("TS 38.331 CR0001")).toBeInTheDocument(); // CR
    expect(screen.getByText("5.3.10")).toBeInTheDocument(); // release mapping clause
    expect(screen.getByText("ISLD-DUMMY-001")).toBeInTheDocument(); // declaration
    expect(screen.getByRole("alert")).toHaveTextContent("Dummy: Something else"); // corporate mismatch
    expect(await screen.findByText("subsequent_filing")).toBeInTheDocument(); // history entry
  });

  it("says so when the invention does not exist", async () => {
    mockBackend();
    renderApp("/inventions/999");
    expect(await screen.findByText("This invention does not exist.")).toBeInTheDocument();
  });
});

describe("Filings, notes and action items", () => {
  it("lists the first filing before the subsequent ones and highlights open action items", async () => {
    mockBackend();
    renderApp("/inventions/1");
    await screen.findByRole("heading", { name: "Dummy: Fast beam recovery signalling" });

    expect(screen.getByText("PARTNER REF: 7")).toBeInTheDocument(); // additional reference
    const families = screen.getByRole("heading", { name: "Patent families, filings and notes" }).closest("section")!;
    const filingNumbers = within(families).getAllByText(/^DUMMY-P-1 /).map((el) => el.textContent);
    expect(filingNumbers.slice(0, 2)).toEqual(["DUMMY-P-1 EP", "DUMMY-P-1 WOUS"]);

    const open = screen.getByRole("heading", { name: /Open action items \(2\)/ }).closest("section")!;
    expect(within(open).getByText("Dummy: sign the declaration")).toBeInTheDocument();
    expect(within(open).getByText("Dummy: prepare IDS")).toBeInTheDocument();
  });

  it("closes an action item", async () => {
    const { writes } = mockBackend({ "PATCH /api/notes/101": { ...detail.notes[1], action_status: "done" } });
    renderApp("/inventions/1");
    const open = (await screen.findByRole("heading", { name: /Open action items/ })).closest("section")!;
    const item = within(open).getByText("Dummy: prepare IDS").closest("li")!;
    await userEvent.click(within(item).getByRole("button", { name: "Mark done" }));
    await waitFor(() => expect(writes).toContainEqual({ method: "PATCH", path: "/api/notes/101", body: { action_status: "done" } }));
  });

  it("lets an inventor close only their own items", async () => {
    // Dev User is an inventor (fixture: "User, Dev") but not in the IP team and can't edit.
    mockBackend({ "/api/me": meAs(["export"]) });
    renderApp("/inventions/1");
    const open = (await screen.findByRole("heading", { name: /Open action items/ })).closest("section")!;
    const mine = within(open).getByText("Dummy: sign the declaration").closest("li")!;
    const team = within(open).getByText("Dummy: prepare IDS").closest("li")!;
    expect(within(mine).getByRole("button", { name: "Mark done" })).toBeInTheDocument();
    expect(within(team).queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows my action items on the portfolio", async () => {
    const item = {
      ...detail.notes[0],
      invention: { id: 1, irn_display: "IRN-DUMMY-0001", title: "Dummy: Fast beam recovery signalling" },
      internal_file_number: "DUMMY-P-1 EP",
    };
    mockBackend({ "/api/action-items/mine": { is_ip_team: false, inventor: [item], ip_team: [] } });
    renderApp("/");
    const panel = await screen.findByRole("region", { name: "My action items" });
    expect(within(panel).getByText("As inventor (1)")).toBeInTheDocument();
    expect(within(panel).getByText("Dummy: sign the declaration")).toBeInTheDocument();
    expect(within(panel).queryByText(/^IP team \(/)).not.toBeInTheDocument();
  });
});

describe("Portfolio paging", () => {
  it("shows 25 inventions per page", async () => {
    const many = Array.from({ length: 30 }, (_, i) => ({
      ...inventions[0], id: 100 + i, irn_display: `IRN-PAGE-${String(i + 1).padStart(2, "0")}`, title: `Paged idea ${i + 1}`,
    }));
    mockBackend({ "/api/inventions": many });
    renderApp("/?sort=irn&dir=asc");
    expect(await screen.findByText("IRN-PAGE-25")).toBeInTheDocument();
    expect(screen.queryByText("IRN-PAGE-26")).not.toBeInTheDocument();
    expect(screen.getByText(/showing 1–25/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("IRN-PAGE-26")).toBeInTheDocument();
    expect(screen.queryByText("IRN-PAGE-01")).not.toBeInTheDocument();
    expect(screen.getByText("Page 2 of 2")).toBeInTheDocument();
  });
});

describe("Import from IP DBMS", () => {
  it("previews first and imports only after confirmation", async () => {
    const commits: string[] = [];
    mockBackend({
      "POST /api/import/ipdbms": (body: unknown) => {
        const commit = String((body as FormData).get("commit"));
        commits.push(commit);
        return { ...importReport, committed: commit === "true" };
      },
    });
    renderApp("/import");
    const input = await screen.findByLabelText("IP DBMS export");
    await userEvent.upload(input, new File(["x"], "export.xlsx"));
    await userEvent.click(screen.getByRole("button", { name: "Preview changes" }));
    expect(await screen.findByText(/Preview — nothing saved yet/)).toBeInTheDocument();
    expect(screen.getByText("Differences flagged for review (not changed)")).toBeInTheDocument();
    expect(commits).toEqual(["false"]);

    await userEvent.click(screen.getByRole("button", { name: "Import these changes" }));
    expect(await screen.findByText("Imported")).toBeInTheDocument();
    expect(commits).toEqual(["false", "true"]);
  });

  it("imports a specs & clauses sheet from its own tab", async () => {
    const report = {
      rows_read: 3, rows_matched: 2, mappings_added: 1, fields_filled: 2, differences_flagged: 0, unchanged_rows: 0,
      not_in_portal: ["Row 4: XX-UNKNOWN"], warnings: [], committed: false,
    };
    const { calls } = mockBackend({ "POST /api/import/specs": report });
    renderApp("/import");
    await userEvent.click(await screen.findByRole("tab", { name: "Specs & clauses" }));
    expect(screen.getByRole("button", { name: /Download template/ })).toBeInTheDocument();
    await userEvent.upload(screen.getByLabelText("Specs and clauses sheet"), new File(["x"], "specs.xlsx"));
    await userEvent.click(screen.getByRole("button", { name: "Preview changes" }));
    expect(await screen.findByText("New release / spec mappings")).toBeInTheDocument();
    expect(screen.getByText("Not in the portal, skipped (1)")).toBeInTheDocument();
    expect(calls.some((u) => u.pathname === "/api/import/specs")).toBe(true);
  });

  it("imports the WCT portfolio workbook from its own tab", async () => {
    const report = {
      rows_read: 2, rows_matched: 2, filings_added: 1, numbers_added: 1, mappings_added: 4, notes_added: 0,
      fields_filled: 3, differences_flagged: 0, unchanged_rows: 0, by_sheet: { Rest: 2 }, not_in_portal: [],
      warnings: [], committed: false,
    };
    const { calls } = mockBackend({ "POST /api/import/portfolio": report });
    renderApp("/import?kind=portfolio");
    await userEvent.upload(await screen.findByLabelText("WCT portfolio workbook"), new File(["x"], "wct.xlsx"));
    await userEvent.click(screen.getByRole("button", { name: "Preview changes" }));
    expect(await screen.findByText("New filings added to their family")).toBeInTheDocument();
    expect(calls.some((u) => u.pathname === "/api/import/portfolio")).toBe(true);
  });

  it("shows the portfolio Import button to people allowed to import", async () => {
    mockBackend();
    renderApp("/");
    expect(await screen.findByRole("link", { name: "Import" })).toBeInTheDocument();
  });

  it("is offered only to people allowed to import", async () => {
    mockBackend({ "/api/me": meAs(["export"]) });
    renderApp("/");
    await screen.findByText("Dummy: Fast beam recovery signalling");
    expect(screen.queryByRole("link", { name: "Import" })).not.toBeInTheDocument();
  });
});

describe("Sharing with other PCs", () => {
  it("shows in the header that changes are shared", async () => {
    mockBackend();
    renderApp("/");
    expect(await screen.findByRole("button", { name: /Shared · just now/ })).toBeInTheDocument();
  });

  it("says when this PC is not linked to a shared folder", async () => {
    mockBackend({
      "/api/sync/status": {
        enabled: false, folder: null, device: "PC-1", last_sync_at: null, last_error: null, sent: 0, received: 0,
        waiting: 0, conflicts: 0, pending_out: 3, other_pcs: [],
      },
    });
    renderApp("/");
    expect(await screen.findByText("Not shared")).toBeInTheDocument();
  });

  it("offers both values when two PCs changed the same field", async () => {
    const clash = {
      id: 77, invention_id: 1, source: "sync", entity_type: "Invention", entity_id: 1, attribute: "title",
      field: "Invention · title (changed by Bob)", local_value: "Mine", corporate_value: "Theirs",
      detected_at: "2026-12-04T10:00:00Z", resolved: false, resolved_by_id: null, resolved_at: null,
    };
    const { writes } = mockBackend({
      "/api/inventions/1": { ...detail, open_mismatches: [clash], open_mismatch_count: 1 },
      "POST /api/mismatches/77/accept": { ...clash, resolved: true },
    });
    renderApp("/inventions/1");
    await userEvent.click(await screen.findByRole("button", { name: "Use the other PC's value" }));
    await waitFor(() => expect(writes.map((w) => w.path)).toContain("/api/mismatches/77/accept"));
    expect(screen.getByRole("button", { name: "Keep this tool's value" })).toBeInTheDocument();
  });
});
