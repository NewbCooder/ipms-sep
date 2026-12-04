import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { detail, mockBackend } from "../../test/fixtures";
import { renderApp } from "../../test/render";

afterEach(() => vi.unstubAllGlobals());

describe("Step 1: Idea", () => {
  it("has Title and Internal Reference Number as separate fields", async () => {
    mockBackend();
    renderApp("/inventions/new");
    expect(await screen.findByLabelText(/^Title/)).toBeInTheDocument();
    expect(screen.getByLabelText("Internal Reference Number")).toBeInTheDocument();
  });

  it("saves the additional reference number and the inventors", async () => {
    const { writes } = mockBackend({ "POST /api/inventions": { ...detail, id: 1 } });
    renderApp("/inventions/new");
    await userEvent.type(await screen.findByLabelText(/^Title/), "Dummy: new idea");
    await userEvent.type(screen.getByLabelText("Additional reference number"), "PARTNER REF: 9");
    await userEvent.type(screen.getByLabelText("Inventors"), "Doe, Jane;  Roe, Rick ;");
    await userEvent.selectOptions(screen.getByLabelText("Decision status"), "subsequent_filing");
    await userEvent.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(writes[0].body).toMatchObject({
      additional_reference: "PARTNER REF: 9",
      inventors: ["Doe, Jane", "Roe, Rick"],
      decision_status: "subsequent_filing",
    });
  });

  it("asks for a title before creating anything", async () => {
    const { writes } = mockBackend();
    renderApp("/inventions/new");
    await userEvent.click(await screen.findByRole("button", { name: "Create" }));
    expect(screen.getByText("Enter a title.")).toBeInTheDocument();
    expect(writes).toEqual([]);
  });

  it("shows the related-disclosure fields only when the answer is Yes, and requires them", async () => {
    const { writes } = mockBackend({ "POST /api/inventions": { ...detail, id: 1 } });
    renderApp("/inventions/new");
    await userEvent.type(await screen.findByLabelText(/^Title/), "Dummy: new idea");

    expect(screen.queryByLabelText(/Existing disclosure number/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Yes" }));
    expect(screen.getByLabelText(/Existing disclosure number/)).toBeInTheDocument();
    expect(screen.getByLabelText(/What is new in this/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Create" }));
    expect(screen.getByText("Enter the existing disclosure number.")).toBeInTheDocument();
    expect(screen.getByText(/Describe what is new/)).toBeInTheDocument();
    expect(writes).toEqual([]);

    await userEvent.type(screen.getByLabelText(/Existing disclosure number/), "LEGACY-7");
    await userEvent.type(screen.getByLabelText(/What is new in this/), "Lower latency");
    await userEvent.click(screen.getByRole("button", { name: /Create & continue/ }));

    await waitFor(() => expect(writes).toHaveLength(1));
    expect(writes[0]).toMatchObject({
      method: "POST",
      path: "/api/inventions",
      body: {
        title: "Dummy: new idea",
        irn_value: null,
        related_to_existing: true,
        related_disclosure_number: "LEGACY-7",
        what_is_new: "Lower latency",
      },
    });
    // Continues to step 2 of the new invention.
    expect(await screen.findByText("Contributions resulting from this disclosure")).toBeInTheDocument();
  });

  it("uploads documents with the chosen type", async () => {
    const { writes } = mockBackend({ "POST /api/inventions/1/attachments": detail.attachments[0] });
    const { container } = renderApp("/inventions/1/edit/1");
    await screen.findByText("Documents");

    await userEvent.selectOptions(screen.getByDisplayValue("Disclosure"), "Claim chart");
    const input = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    await userEvent.upload(input, new File(["dummy"], "dummy.pdf", { type: "application/pdf" }));

    await waitFor(() => expect(writes.some((w) => w.path === "/api/inventions/1/attachments")).toBe(true));
    const sent = writes.find((w) => w.path === "/api/inventions/1/attachments")!.body as FormData;
    expect((sent.get("file") as File).name).toBe("dummy.pdf");
    expect(sent.get("kind")).toBe("claim_chart");
  });
});

describe("Step 2: Contributions", () => {
  it("adds a TDoc by typing its number", async () => {
    const { writes } = mockBackend({
      "POST /api/inventions/1/contributions": { ...detail.contributions[0], id: 41, tdoc_number: "R2-2409999" },
    });
    renderApp("/inventions/1/edit/2");
    await userEvent.type(await screen.findByLabelText("TDoc number"), " R2-2409999 ");
    await userEvent.click(screen.getByRole("button", { name: "Add TDoc" }));

    await waitFor(() =>
      expect(writes).toContainEqual({
        method: "POST",
        path: "/api/inventions/1/contributions",
        body: { tdoc_number: "R2-2409999" },
      }),
    );
    expect(screen.getByLabelText("TDoc number")).toHaveValue("");
  });

  it("keeps the Add button disabled until a number is typed", async () => {
    mockBackend();
    renderApp("/inventions/1/edit/2");
    expect(await screen.findByRole("button", { name: "Add TDoc" })).toBeDisabled();
  });
});

describe("Step 3: Standardization & SEP assessment", () => {
  it("shows the backend's reason when a change is refused", async () => {
    vi.stubGlobal("confirm", () => true);
    mockBackend({
      "DELETE /api/release-mappings/60": new Response(
        JSON.stringify({ detail: "This invention has an ETSI declaration, so at least one release mapping must stay candidate SEP = Yes." }),
        { status: 409 },
      ),
    });
    renderApp("/inventions/1/edit/3");
    await screen.findByText("Rel-18");
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/must stay candidate SEP = Yes/);
  });
});

describe("Step 4: ETSI reporting", () => {
  it("is locked until a release is a candidate SEP", async () => {
    mockBackend({
      "/api/inventions/1": { ...detail, has_candidate_sep: false, etsi_declarations: [], release_mappings: [] },
    });
    renderApp("/inventions/1/edit/4");
    expect(await screen.findByText(/Locked: no release is a candidate SEP yet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Add declaration/ })).not.toBeInTheDocument();
  });

  it("lists declarations when allowed", async () => {
    mockBackend();
    renderApp("/inventions/1/edit/4");
    expect(await screen.findByText("ISLD-DUMMY-001")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Add declaration/ })).toBeInTheDocument();
  });
});

describe("Detail page additions", () => {
  it("shows reference number, related disclosure and documents", async () => {
    mockBackend();
    renderApp("/inventions/1");
    await screen.findByRole("heading", { name: detail.title });
    expect(screen.getByText("Internal Reference Number")).toBeInTheDocument();
    expect(screen.getByText("LEGACY-0042")).toBeInTheDocument();
    expect(screen.getByText(/faster recovery than the legacy idea/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Dummy: Sidelink relay" })).toBeInTheDocument(); // later disclosure
    expect(screen.getAllByRole("link", { name: "dummy_chart.xlsx" }).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Edit" })).toHaveAttribute("href", "/inventions/1/edit/1");
  });
});

describe("Step 3: claim chart upload", () => {
  it("uploads a claim chart and attaches it to the release mapping", async () => {
    const { writes } = mockBackend({
      "POST /api/inventions/1/attachments": { ...detail.attachments[0], id: 91, filename: "chart.xlsx" },
      "PATCH /api/release-mappings/60": detail.release_mappings[0],
    });
    renderApp("/inventions/1/edit/3");
    const input = await screen.findByLabelText(/Replace claim chart… \(IRN-DUMMY-0001\)/);
    await userEvent.upload(input, new File(["x"], "chart.xlsx"));
    await waitFor(() =>
      expect(writes.map((w) => `${w.method} ${w.path}`)).toEqual([
        "POST /api/inventions/1/attachments",
        "PATCH /api/release-mappings/60",
      ]),
    );
    expect((writes[0].body as FormData).get("kind")).toBe("claim_chart");
    expect(writes[1].body).toEqual({ claim_chart_attachment_id: 91 });
  });
});
