"""IP DBMS import: adds only what is new, never overwrites, flags differences for review.

The workbook here is built in the test with made-up values in the export's layout.
"""

from datetime import date, timedelta
from io import BytesIO

from openpyxl import Workbook

from app.ipdbms.parse import COLUMNS, office_and_kind, parse_tasks
from app.models import AuditLog
from sqlalchemy import func, select

TODAY = date.today()
RECENT = (TODAY - timedelta(days=5)).strftime("%d.%m.%Y")
OLD = (TODAY - timedelta(days=400)).strftime("%d.%m.%Y")


def row(**values):
    base = {
        "internal_file_number": "2030P00001  DE",
        "family_number": "203000001",
        "disclosure_numbers": "2030E00001  DE",
        "country": "DE",
        "title": "Filed title A",
        "disclosure_title": "Made-up idea A_x000D_\n",
        "inventors": "Doe, Jane; Roe, Rick",
        "lead_inventor": "Doe, Jane",
        "filing_date": date(2030, 1, 10),
        "priority_date": date(2030, 1, 10),
        "application_number": "10 2030 000 001.1",
        "claim_1": "1. A made-up method._x000D_\nwith steps",
        "workflow_status": "National Procedure",
        "csi_labels": "Label X",
        "tasks": f"Invention filed / {OLD} / ...in DE ; supplement of inventors' | applicants' signatures /nat. "
                 f"subs. Fil / {RECENT} /  ; Prepare IDS / {RECENT} / prepare it ; Prepare IDS / {OLD} / old one",
    }
    base.update(values)
    return base


SECOND = dict(
    internal_file_number="2030P00001WO", country=None, title="Filed title A (PCT)", filing_date=date(2030, 12, 1),
    application_number="PCT/XX2030/000001", workflow_status="PCT Procedure - Chapter I", tasks=None,
    additional_reference="PARTNER REF: 1", publication_number="WO2030/000001",
    standard="5G", standard_version="5G_Release 18", standard_version_status="Published", declaration_status="Declared",
)


def workbook(*rows: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Property right"
    names = list(COLUMNS)
    ws.append([COLUMNS[n] for n in names])
    for r in rows:
        ws.append([r.get(n) for n in names])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def upload(client, content: bytes, commit: bool):
    return client.post("/api/import/ipdbms", files={"file": ("export.xlsx", content)},
                       data={"commit": "true" if commit else "false"})


def only_invention(client):
    items = client.get("/api/inventions").json()
    assert len(items) == 1
    return client.get(f"/api/inventions/{items[0]['id']}").json()


# --- Parsing -------------------------------------------------------------------------------


def test_offices_and_kinds_from_internal_file_numbers():
    assert office_and_kind("2030P00001  DE", "DE") == ("DE", "national")
    assert office_and_kind("2030P00001WO", None) == ("WO", "PCT")
    assert office_and_kind("2030P00001WOUS", "US") == ("US", "PCT national phase")
    assert office_and_kind("2030P00001WE", None) == ("EP", "European")
    assert office_and_kind("2030P00001WEFR", "FR") == ("FR", "EP validation")


def test_tasks_are_split_and_remarks_with_semicolons_stay_whole():
    tasks = parse_tasks("A / 01.02.2030 / one ; two ; B / 03.02.2030 /  ")
    assert [(t.name, t.created, t.description) for t in tasks] == [
        ("A", date(2030, 2, 1), "one ; two"),
        ("B", date(2030, 2, 3), None),
    ]


# --- Import -------------------------------------------------------------------------------------


def test_preview_saves_nothing(client):
    resp = upload(client, workbook(row(), row(**SECOND)), commit=False)
    assert resp.status_code == 200, resp.text
    report = resp.json()
    assert (report["inventions_added"], report["filings_added"], report["committed"]) == (1, 2, False)
    assert client.get("/api/inventions").json() == []


def test_import_creates_linked_filings_notes_and_action_items(client):
    report = upload(client, workbook(row(), row(**SECOND)), commit=True).json()
    assert report["committed"] and report["notes_added"] == 4 and report["action_items_opened"] == 2

    inv = only_invention(client)
    assert inv["irn_value"] == "2030E00001 DE" and inv["irn_source"] == "synced"
    assert inv["title"] == "Made-up idea A"
    assert inv["decision_status"] == "subsequent_filing"
    assert inv["additional_reference"] == "PARTNER REF: 1"
    assert inv["inventors"] == ["Doe, Jane", "Roe, Rick"] and inv["lead_inventor"] == "Doe, Jane"
    assert (inv["open_ip_team_actions"], inv["open_inventor_actions"]) == (1, 1)

    (family,) = inv["families"]
    assert family["family_number"] == "203000001" and family["claim_1"] == "1. A made-up method.\nwith steps"
    roles = {p["internal_file_number"]: (p["filing_role"], p["office"], p["kind"]) for p in family["patents"]}
    assert roles == {
        "2030P00001 DE": ("first", "DE", "national"),
        "2030P00001WO": ("subsequent", "WO", "PCT"),
    }
    assert [n["number"] for n in family["numbers"]] == ["WO2030/000001"]

    notes = {(n["name"], n["note_date"]): n for n in inv["notes"]}
    assert notes[("Invention filed", (TODAY - timedelta(days=400)).isoformat())]["is_action"] is False
    inventor_item = next(n for n in inv["notes"] if n["action_owner"] == "inventor")
    assert inventor_item["action_status"] == "open"
    ids = [n for n in inv["notes"] if n["name"] == "Prepare IDS"]
    assert sorted(n["action_status"] for n in ids) == ["done", "open"]  # older than 90 days starts closed

    # Linked standard version + "Declared"
    assert [(m["release"]["code"], m["candidate_sep"]) for m in inv["release_mappings"]] == [("Rel-18", "yes")]
    assert len(inv["etsi_declarations"]) == 1


def test_reimport_adds_nothing_twice(client):
    content = workbook(row(), row(**SECOND))
    upload(client, content, commit=True)
    report = upload(client, content, commit=True).json()
    added = {k: v for k, v in report.items() if k.endswith("_added") or k == "differences_flagged"}
    assert set(added.values()) == {0}
    assert report["unchanged_filings"] == 2


def test_new_rows_are_added_and_changes_are_flagged_not_overwritten(client):
    upload(client, workbook(row(), row(**SECOND)), commit=True)
    inv = only_invention(client)
    first = next(p for p in inv["families"][0]["patents"] if p["filing_role"] == "first")
    # Someone corrects a value by hand, and blanks another.
    client.patch(f"/api/patents/{first['id']}", json={"title": "Corrected by hand", "next_annuity": None})

    later = workbook(
        row(workflow_status="National Procedure - Granted", grant_number="DE1234567", next_annuity="70",
            tasks=f"Prepare IDS / {RECENT} / prepare it ; Incoming office action / {RECENT} / new"),
        row(**SECOND),
        row(internal_file_number="2030P00001WOUS", country="US", filing_date=date(2031, 7, 1),
            application_number="99/000,001", workflow_status="National Procedure", tasks=None),
    )
    report = upload(client, later, commit=True).json()
    assert report["filings_added"] == 1 and report["notes_added"] == 1
    assert report["fields_filled"] == 1  # next annuity was empty

    inv = only_invention(client)
    first = next(p for p in inv["families"][0]["patents"] if p["filing_role"] == "first")
    assert first["title"] == "Corrected by hand"  # not overwritten
    assert first["workflow_status"] == "National Procedure"  # not overwritten...
    flagged = {m["field"]: m for m in inv["open_mismatches"]}
    assert "2030P00001 DE · Workflow status" in flagged  # ...but flagged for review
    assert "2030P00001 DE · Status" in flagged
    assert "Decision status (suggested from IP DBMS filings)" in flagged
    assert "2030P00001 DE · Title as filed" in flagged
    assert flagged["2030P00001 DE · Workflow status"]["source"] == "ip_dbms_import"
    assert len(inv["families"][0]["patents"]) == 3

    # Accept one difference, keep the tool's value for another.
    accepted = client.post(f"/api/mismatches/{flagged['2030P00001 DE · Workflow status']['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    client.post(f"/api/mismatches/{flagged['2030P00001 DE · Title as filed']['id']}/resolve")
    status = client.post(f"/api/mismatches/{flagged['2030P00001 DE · Status']['id']}/accept")
    assert status.status_code == 200
    inv = only_invention(client)
    first = next(p for p in inv["families"][0]["patents"] if p["filing_role"] == "first")
    assert (first["workflow_status"], first["status"], first["title"]) == (
        "National Procedure - Granted", "granted", "Corrected by hand")

    # A reviewed difference is not raised again by the next import.
    report = upload(client, later, commit=True).json()
    assert report["differences_flagged"] == 0


def test_corporate_check_leaves_import_differences_alone(client):
    upload(client, workbook(row()), commit=True)
    inv = only_invention(client)
    client.patch(f"/api/inventions/{inv['id']}", json={"lead_inventor": "Someone Else"})
    upload(client, workbook(row()), commit=True)
    client.post(f"/api/inventions/{inv['id']}/corp-check")
    fields = [m["field"] for m in only_invention(client)["open_mismatches"]]
    assert "Lead inventor" in fields


def test_bad_files_are_refused(client):
    assert upload(client, b"not excel", commit=False).status_code == 422
    wb = Workbook()
    buf = BytesIO()
    wb.save(buf)
    resp = upload(client, buf.getvalue(), commit=False)
    assert resp.status_code == 422 and "Property right" in resp.json()["detail"]


def test_import_needs_permission(client, user_as):
    viewer = user_as("Viewer")
    assert upload(viewer, workbook(row()), commit=False).status_code == 403


# --- Action items --------------------------------------------------------------------------------


def test_action_items_reach_the_inventor_and_the_ip_team(client, user_as, db_session):
    upload(client, workbook(row()), commit=True)
    inventor = user_as("Viewer", username="jane")  # display name "Jane"; renamed below
    from app.models import User
    with db_session() as db:
        db.query(User).filter_by(username="jane").one().display_name = "Jane Doe"
        db.commit()
    outsider = user_as("Editor")  # Editor role on a fresh database includes the IP team permission

    mine = inventor.get("/api/action-items/mine").json()
    assert [i["name"] for i in mine["inventor"]] == ["supplement of inventors' | applicants' signatures /nat. subs. Fil"]
    assert mine["ip_team"] == [] and mine["is_ip_team"] is False
    team = outsider.get("/api/action-items/mine").json()
    assert team["inventor"] == [] and [i["name"] for i in team["ip_team"]] == ["Prepare IDS"]

    # The inventor closes their own item, but not the IP team's.
    item = mine["inventor"][0]
    assert inventor.patch(f"/api/notes/{item['id']}", json={"action_status": "done"}).status_code == 200
    ip_item = team["ip_team"][0]
    assert inventor.patch(f"/api/notes/{ip_item['id']}", json={"action_status": "done"}).status_code == 403
    assert inventor.patch(f"/api/notes/{ip_item['id']}", json={"action_owner": "inventor"}).status_code == 403
    assert outsider.patch(f"/api/notes/{ip_item['id']}", json={"action_status": "done"}).status_code == 200
    assert inventor.get("/api/action-items/mine").json()["inventor"] == []


def test_manual_notes(client):
    upload(client, workbook(row()), commit=True)
    inv = only_invention(client)
    patent_id = inv["families"][0]["patents"][0]["id"]
    resp = client.post(f"/api/inventions/{inv['id']}/notes", json={
        "patent_id": patent_id, "name": "Call the attorney", "is_action": True, "action_owner": "ip_team"})
    assert resp.status_code == 201 and resp.json()["action_status"] == "open"
    imported = next(n for n in inv["notes"] if n["source"] == "ip_dbms")
    assert client.delete(f"/api/notes/{imported['id']}").status_code == 409
    assert client.delete(f"/api/notes/{resp.json()['id']}").status_code == 204


def test_decision_statuses(client):
    assert client.post("/api/inventions", json={"title": "x", "decision_status": "subsequent_filing"}).status_code == 201
    assert client.post("/api/inventions", json={"title": "x", "decision_status": "full_filing"}).status_code == 422


def test_additional_reference_and_inventors_are_editable(client):
    inv = client.post("/api/inventions", json={
        "title": "x", "additional_reference": "NTU REF: 1", "inventors": [" Doe,  Jane ", "", "Doe, Jane"]}).json()
    assert inv["additional_reference"] == "NTU REF: 1" and inv["inventors"] == ["Doe, Jane"]
    found = client.get("/api/inventions", params={"q": "NTU"}).json()
    assert [i["id"] for i in found] == [inv["id"]]


# --- Specs and clauses sheet -----------------------------------------------------------------


def _template(client):
    from openpyxl import load_workbook
    resp = client.get("/api/import/specs/template.xlsx")
    assert resp.status_code == 200, resp.text
    return load_workbook(BytesIO(resp.content))


def _save(wb) -> bytes:
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def specs_upload(client, content: bytes, commit: bool):
    return client.post("/api/import/specs", files={"file": ("specs.xlsx", content)},
                       data={"commit": "true" if commit else "false"})


def test_specs_template_mirrors_the_ips_in_the_portal(client):
    upload(client, workbook(row(), row(**SECOND)), commit=True)
    client.post("/api/inventions", json={"title": "Manual idea"})
    ws = _template(client)["Specs and clauses"]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
    assert [r[0] for r in rows] == ["2030E00001 DE", "IRN-PENDING-00002"]
    assert rows[0][3:5] == ["Rel-18", None]  # the imported release, no TS yet


def test_specs_upload_fills_existing_ips_only_and_never_overwrites(client):
    upload(client, workbook(row(), row(**SECOND)), commit=True)
    wb = _template(client)
    ws = wb["Specs and clauses"]
    ws["E2"], ws["F2"], ws["G2"], ws["H2"] = "38.331", "18.2.0", "5.3.10", "Full"
    ws.append(["2030E00001 DE", None, None, "Rel-19", "38.300", None, "16.12", "Partial", "Under evaluation"])
    ws.append(["2099E99999 XX", None, None, "Rel-18", "38.331", None, "1.1"])  # not in the portal
    content = _save(wb)

    preview = specs_upload(client, content, commit=False).json()
    assert (preview["mappings_added"], preview["committed"]) == (1, False)
    assert preview["not_in_portal"] == ["Row 4: 2099E99999 XX"]
    assert only_invention(client)["release_mappings"][0]["ts_number"] is None  # preview saved nothing

    report = specs_upload(client, content, commit=True).json()
    assert (report["mappings_added"], report["fields_filled"], report["differences_flagged"]) == (1, 4, 0)
    mappings = {m["release"]["code"]: m for m in only_invention(client)["release_mappings"]}
    assert (mappings["Rel-18"]["ts_number"], mappings["Rel-18"]["clause"], mappings["Rel-18"]["mapping_type"]) == (
        "38.331", "5.3.10", "full")
    assert (mappings["Rel-19"]["ts_number"], mappings["Rel-19"]["candidate_sep"]) == ("38.300", "under_evaluation")
    assert len(client.get("/api/inventions").json()) == 1  # nothing created

    # Same file again: nothing new. A different clause: flagged, not overwritten.
    again = specs_upload(client, content, commit=True).json()
    assert (again["mappings_added"], again["fields_filled"], again["differences_flagged"]) == (0, 0, 0)
    ws["G2"] = "5.3.11"
    changed = specs_upload(client, _save(wb), commit=True).json()
    assert changed["differences_flagged"] == 1
    inv = only_invention(client)
    assert {m["release"]["code"]: m["clause"] for m in inv["release_mappings"]}["Rel-18"] == "5.3.10"
    flagged = next(m for m in inv["open_mismatches"] if m["field"] == "Rel-18 · Clause")
    assert client.post(f"/api/mismatches/{flagged['id']}/accept").status_code == 200
    assert {m["release"]["code"]: m["clause"] for m in only_invention(client)["release_mappings"]}["Rel-18"] == "5.3.11"


def test_specs_sheet_with_own_headers(client):
    upload(client, workbook(row()), commit=True)
    wb = Workbook()
    wb.active.append(["IRN", "3GPP Release", "Specification", "Section"])
    wb.active.append(["2030e00001  de", "Release 17", "38.321", "5.4"])
    report = specs_upload(client, _save(wb), commit=True).json()
    assert report["mappings_added"] == 1, report


def test_specs_import_needs_permission_and_a_key_column(client, user_as):
    viewer = user_as("Viewer")
    assert viewer.get("/api/import/specs/template.xlsx").status_code == 403
    wb = Workbook()
    wb.active.append(["Release", "Clause"])
    resp = specs_upload(client, _save(wb), commit=False)
    assert resp.status_code == 422 and "Internal Reference Number" in resp.json()["detail"]


# --- WCT portfolio workbook (essentiality mapping) --------------------------------------------

WCT_HEADER = ["Internal file number", "Invention disclosures / Internal file number", "Family / Internal file number",
              "SSO/SDO and Group (e.g. 3GPP/RAN2)", "Release (e.g. Rel19)",
              "Study/Work Item or Standard No. (e.g. NR_AIML_air; TS 38.331; TR 38.843)",
              "Part/section (e.g. 5.9.1.1)", "Relevance / supporting evidence [optional]", "Priority date",
              "National Phase Entry", "Effective filing date", "Title", "Publication number (including web link)",
              "Lead inventor"]


def wct(**sheets) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        ws.append(WCT_HEADER)
        for r in rows:
            ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def wct_upload(client, content: bytes, commit: bool):
    return client.post("/api/import/portfolio", files={"file": ("wct.xlsx", content)},
                       data={"commit": "true" if commit else "false"})


def test_parse_essentiality_cells():
    from app.ipdbms.portfolio import parse_releases, parse_sections, parse_specs
    assert parse_releases("Rel19/20") == ["Rel-19", "Rel-20"]
    assert parse_releases("Rel 21+") == ["Rel-21"]
    assert parse_specs("TS38.331\nTS38.300") == (["38.331", "38.300"], None)
    assert parse_specs("NR_AIML_air; TR 38.843") == (["TR 38.843"], "NR_AIML_air")
    sections, warnings = parse_sections("TS38.331: 5.5.1,5.5.5.1\nTS38.300: 22.2.1-22.2.4", ["38.331", "38.300"])
    assert sections == {"38.331": "5.5.1, 5.5.5.1", "38.300": "22.2.1-22.2.4"} and not warnings
    assert parse_sections("22.2.2", ["38.300"]) == ({"38.300": "22.2.2"}, [])


def test_wct_portfolio_links_essentiality_mapping_to_existing_ips(client):
    upload(client, workbook(row()), commit=True)  # one family 203000001 with its DE filing
    content = wct(
        Nationalization=[["2030P00001 DE", "2030E00001 DE", "203000001", "3GPP/RAN2", "Rel19/20",
                          "TS38.331\nTS38.300", "TS38.331: 5.5.1,6.3.2\nTS38.300: 22.2.3",
                          "Normative work in Rel-20", date(2030, 1, 10), date(2032, 7, 10), date(2030, 1, 10),
                          "Made-up", None, "Doe, Jane"]],
        Rest=[["2030P00001WO", "2030E00001 DE", "203000001", None, None, None, None, None, date(2030, 1, 10),
               None, date(2031, 1, 8), "Made-up (PCT)", "WO2031/000001", "Doe, Jane"],
              ["2099P99999 DE", None, "209900001", None, None, None, None, None, None, None, None, "Other", None,
               None]],
    )
    preview = wct_upload(client, content, commit=False).json()
    assert (preview["rows_matched"], preview["mappings_added"], preview["filings_added"]) == (2, 4, 1)
    assert preview["not_in_portal"] == ["Rest row 3: 2099P99999 DE"]
    assert only_invention(client)["release_mappings"] == []  # preview saved nothing

    assert wct_upload(client, content, commit=True).json()["committed"]
    inv = only_invention(client)
    got = sorted((m["release"]["code"], m["ts_number"], m["clause"], m["sdo_group"], m["candidate_sep"])
                 for m in inv["release_mappings"])
    assert got == [
        ("Rel-19", "38.300", "22.2.3", "3GPP/RAN2", "under_evaluation"),
        ("Rel-19", "38.331", "5.5.1, 6.3.2", "3GPP/RAN2", "under_evaluation"),
        ("Rel-20", "38.300", "22.2.3", "3GPP/RAN2", "under_evaluation"),
        ("Rel-20", "38.331", "5.5.1, 6.3.2", "3GPP/RAN2", "under_evaluation"),
    ]
    assert all(m["assessment_notes"] == "Normative work in Rel-20" for m in inv["release_mappings"])
    patents = {p["internal_file_number"]: p for p in inv["families"][0]["patents"]}
    assert patents["2030P00001 DE"]["portfolio_category"] == "Nationalization"
    assert patents["2030P00001 DE"]["national_phase_due"] == "2032-07-10"
    assert (patents["2030P00001WO"]["kind"], patents["2030P00001WO"]["portfolio_category"]) == ("PCT", "Rest")
    assert len(client.get("/api/inventions").json()) == 1  # nothing created beyond the filing

    again = wct_upload(client, content, commit=True).json()
    assert (again["mappings_added"], again["filings_added"], again["fields_filled"],
            again["differences_flagged"], again["unchanged_rows"]) == (0, 0, 0, 0, 2)


def test_wct_portfolio_needs_import_permission(client, user_as):
    viewer = user_as("Viewer")
    resp = viewer.post("/api/import/portfolio", files={"file": ("wct.xlsx", wct(Rest=[]))}, data={"commit": "false"})
    assert resp.status_code == 403
    assert wct_upload(client, workbook(row()), commit=False).status_code == 422  # not a portfolio workbook


# --- Data folder (imported by the desktop launcher at start) ----------------------------------


def test_data_folder_imports_new_files_in_order_and_only_once(client, db_session, tmp_path, monkeypatch):
    from app.ipdbms import autoload
    monkeypatch.setattr(autoload, "SessionLocal", db_session)
    folder = tmp_path / "data"
    folder.mkdir()
    # Names sort the portfolio first: the order must come from the contents.
    (folder / "a-portfolio.xlsx").write_bytes(wct(Nationalization=[[
        "2030P00001 DE", "2030E00001 DE", "203000001", "3GPP/RAN2", "Rel-19", "TS38.331", "5.5.1", None,
        None, None, None, "Made-up", None, "Doe, Jane"]]))
    (folder / "b-export.xlsx").write_bytes(workbook(row()))
    (folder / "notes.xlsx").write_bytes(_save(Workbook()))  # not recognised: skipped
    (folder / "~$b-export.xlsx").write_bytes(b"lock file")

    assert autoload.run(folder) == 0
    inv = only_invention(client)
    assert [(m["release"]["code"], m["ts_number"]) for m in inv["release_mappings"]] == [("Rel-19", "38.331")]

    with db_session() as db:
        imports_before = db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.entity_type == "Import"))
    assert imports_before == 2
    assert autoload.run(folder) == 0  # same files again: nothing to do
    with db_session() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.entity_type == "Import")) == 2

    # A shared folder with a copy of one file and a new export: only the new one is imported.
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "copy.xlsx").write_bytes((folder / "b-export.xlsx").read_bytes())
    (shared / "new-export.xlsx").write_bytes(workbook(row(), row(**SECOND)))
    assert autoload.run(folder, shared) == 0
    with db_session() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.entity_type == "Import")) == 3
    assert len(only_invention(client)["families"][0]["patents"]) == 2
