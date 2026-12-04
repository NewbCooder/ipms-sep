from io import BytesIO

from openpyxl import load_workbook

DATA_SHEETS = [
    "Summary",
    "Inventions",
    "Patent Families",
    "Notes & Action Items",
    "Standardization",
    "Release Assessments",
    "ETSI Declarations",
    "Contributions",
]


def make(client, **fields):
    resp = client.post("/api/inventions", json={"title": "Test", **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def rows(wb, sheet):
    """Data rows as dicts keyed by header."""
    ws = wb[sheet]
    values = list(ws.iter_rows(values_only=True))
    headers = values[0]
    return [dict(zip(headers, r)) for r in values[1:]]


def download(client, url, **params):
    resp = client.get(url, params=params)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/vnd.openxmlformats")
    return load_workbook(BytesIO(resp.content)), resp


def build_full_record(client, release_ids):
    inv = make(client, title="Dummy: full chain", irn_value="IRN-EXP-1", decision_status="granted",
               related_to_existing=True, related_disclosure_number="LEGACY-1", what_is_new="Dummy: new bit")
    fam = client.post(f"/api/inventions/{inv['id']}/families", json={"application_number": "XX-APP-1"}).json()
    ep = client.post(f"/api/families/{fam['id']}/patents", json={"office": "EP", "status": "granted"}).json()
    client.post(f"/api/families/{fam['id']}/patents", json={"office": "US"})
    client.post(f"/api/families/{fam['id']}/numbers", json={"kind": "grant", "number": "XX-GR-1", "patent_id": ep["id"]})
    client.post(f"/api/families/{fam['id']}/numbers", json={"kind": "publication", "number": "XX-PUB-1"})

    chart = client.post(f"/api/inventions/{inv['id']}/attachments",
                        files={"file": ("chart.xlsx", b"dummy", "application/octet-stream")},
                        data={"kind": "claim_chart"}).json()
    tdoc = client.post(f"/api/inventions/{inv['id']}/contributions", json={"tdoc_number": "R2-EXP-1"}).json()
    cr = client.post("/api/change-requests", json={"cr_number": "0007", "spec_number": "38.331"}).json()
    client.put(f"/api/contributions/{tdoc['id']}/change-requests/{cr['id']}")

    client.post(f"/api/inventions/{inv['id']}/release-mappings", json={
        "release_id": release_ids["Rel-18"], "candidate_sep": "yes", "mapping_type": "full",
        "ts_number": "38.331", "ts_version": "18.1.0", "clause": "5.3.10",
        "change_request_id": cr["id"], "claim_chart_attachment_id": chart["id"],
    })
    client.post(f"/api/inventions/{inv['id']}/release-mappings", json={
        "release_id": release_ids["Rel-17"], "candidate_sep": "not_essential", "assessment_notes": "Dummy note",
    })
    client.post(f"/api/inventions/{inv['id']}/etsi-declarations", json={
        "declaration_number": "ISLD-EXP-1", "frand_commitment": True, "scope": "full", "relevant_specs": ["38.331"],
    })
    return inv


def test_workbook_has_all_sheets_with_irn_first(client, release_ids):
    build_full_record(client, release_ids)
    wb, resp = download(client, "/api/export.xlsx")
    assert wb.sheetnames == ["About", *DATA_SHEETS]
    for sheet in DATA_SHEETS:
        assert wb[sheet]["A1"].value == "Internal Reference Number", sheet
    assert 'filename="IPMS-SEP_export_' in resp.headers["content-disposition"]


def test_full_chain_lands_on_the_right_sheets(client, release_ids):
    build_full_record(client, release_ids)
    wb, _ = download(client, "/api/export.xlsx")

    summary = rows(wb, "Summary")
    assert [r["Release"] for r in summary] == ["Rel-17", "Rel-18"]  # one row per release, in release order
    rel18 = summary[1]
    assert rel18["Internal Reference Number"] == "IRN-EXP-1"
    assert rel18["Candidate SEP"] == "Yes"
    assert rel18["CR"] == "TS 38.331 CR0007"
    assert rel18["Claim chart"] == "chart.xlsx"  # file name, not the file
    assert rel18["ETSI declared"] == "Yes"
    assert rel18["Declaration numbers"] == "ISLD-EXP-1"

    inv = rows(wb, "Inventions")[0]
    assert inv["Decision status"] == "Granted"
    assert inv["Related to existing disclosure"] == "Yes"
    assert inv["Existing disclosure number"] == "LEGACY-1"
    assert inv["Grant numbers"] == "XX-GR-1"
    assert inv["Publication numbers"] == "XX-PUB-1"
    assert inv["Documents"] == "chart.xlsx"

    fams = rows(wb, "Patent Families")
    assert [(f["Office"], f["Status"], f["Numbers"]) for f in fams] == [
        ("EP", "Granted", "Grant: XX-GR-1"),
        ("US", "Pending", None),
        (None, None, "Publication: XX-PUB-1"),  # number not tied to a jurisdiction
    ]

    std = rows(wb, "Standardization")
    assert [(s["TS"], s["Clause"], s["Claims map"]) for s in std] == [("38.331", "5.3.10", "Full")]

    assess = rows(wb, "Release Assessments")
    assert [(a["Release"], a["Candidate SEP"]) for a in assess] == [("Rel-17", "Not essential"), ("Rel-18", "Yes")]

    decl = rows(wb, "ETSI Declarations")[0]
    assert (decl["FRAND"], decl["Scope"], decl["Relevant specs"]) == ("Yes", "Full", "38.331")

    contrib = rows(wb, "Contributions")[0]
    assert (contrib["TDoc number"], contrib["Resulting CRs"]) == ("R2-EXP-1", "TS 38.331 CR0007")


def test_invention_without_releases_still_has_a_summary_row(client):
    make(client, title="Pending idea")
    wb, _ = download(client, "/api/export.xlsx")
    summary = rows(wb, "Summary")
    assert len(summary) == 1
    assert summary[0]["Internal Reference Number"].startswith("IRN-PENDING-")
    assert summary[0]["IRN status"] == "Pending"
    assert summary[0]["Release"] is None


def test_export_uses_the_same_filters_as_the_list(client):
    make(client, title="Alpha", decision_status="granted")
    make(client, title="Beta", decision_status="declined")
    wb, _ = download(client, "/api/export.xlsx", decision_status="granted")
    assert [r["Title"] for r in rows(wb, "Inventions")] == ["Alpha"]
    about = {r[0]: r[1] for r in wb["About"].iter_rows(values_only=True)}
    assert about["Scope"] == "Filtered portfolio"
    assert about["Filters"] == "decision_status = granted"


def test_single_record_export(client, release_ids):
    inv = build_full_record(client, release_ids)
    make(client, title="Someone else")
    wb, resp = download(client, f"/api/inventions/{inv['id']}/export.xlsx")
    assert [r["Title"] for r in rows(wb, "Inventions")] == ["Dummy: full chain"]
    assert 'filename="IPMS-SEP_IRN-EXP-1_' in resp.headers["content-disposition"]


def test_formulas_typed_by_users_stay_text(client):
    make(client, title="=HYPERLINK(\"http://example.invalid\",\"click\")", description="+1+1")
    wb, _ = download(client, "/api/export.xlsx")
    ws = wb["Inventions"]
    title_cell, desc_cell = ws["D2"], ws["E2"]
    assert title_cell.data_type == "s" and title_cell.value.startswith("=HYPERLINK")
    assert desc_cell.data_type == "s" and desc_cell.value == "+1+1"


def test_exports_are_audited(client):
    inv = make(client, title="Audited")
    client.get("/api/export.xlsx", params={"q": "Aud"})
    client.get(f"/api/inventions/{inv['id']}/export.xlsx")
    log = client.get("/api/admin/audit", params={"entity_type": "Export"}).json()
    assert [r["action"] for r in log] == ["export", "export"]
    assert any('"q": "Aud"' in r["new_value"] for r in log)
    history = client.get(f"/api/inventions/{inv['id']}/history").json()
    assert any(r["action"] == "export" for r in history)


def test_tdoc_by_number_links_existing_or_creates(client):
    a = make(client, title="A")
    b = make(client, title="B")
    first = client.post(f"/api/inventions/{a['id']}/contributions", json={"tdoc_number": "R2-NUM-1"}).json()
    assert first["title"] is None  # the number alone is enough
    again = client.post(f"/api/inventions/{b['id']}/contributions", json={"tdoc_number": "r2-num-1"}).json()
    assert again["id"] == first["id"]  # same TDoc, any letter case
    assert len(client.get("/api/contributions").json()) == 1
