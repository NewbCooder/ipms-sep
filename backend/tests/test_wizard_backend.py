from pathlib import Path

from app.config import get_settings


def make_invention(client, **fields):
    resp = client.post("/api/inventions", json={"title": "Test", **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def upload(client, inv_id, name="dummy.pdf", data=b"%PDF dummy", kind="disclosure"):
    return client.post(
        f"/api/inventions/{inv_id}/attachments",
        files={"file": (name, data, "application/pdf")},
        data={"kind": kind},
    )


def stored_files():
    folder = Path(get_settings().attachments_dir)
    return list(folder.iterdir()) if folder.exists() else []


# --- Title and reference number stay separate ----------------------------------------


def test_title_and_reference_number_are_separate_fields(client):
    inv = make_invention(client, title="My idea", irn_value="IRN-TEST-1")
    assert inv["title"] == "My idea"
    assert inv["irn_value"] == "IRN-TEST-1"


# --- Related to an existing disclosure ------------------------------------------------


def test_related_disclosure_requires_number_and_what_is_new(client):
    resp = client.post("/api/inventions", json={"title": "T", "related_to_existing": True})
    assert resp.status_code == 422
    assert "existing disclosure number" in resp.json()["detail"]
    assert "what is new" in resp.json()["detail"]

    resp = client.post(
        "/api/inventions",
        json={"title": "T", "related_to_existing": True, "related_disclosure_number": "OLD-1"},
    )
    assert resp.status_code == 422
    assert "what is new" in resp.json()["detail"]


def test_unknown_disclosure_number_is_kept_as_typed(client):
    inv = make_invention(
        client, related_to_existing=True, related_disclosure_number="LEGACY-123", what_is_new="Faster recovery"
    )
    assert inv["related_disclosure_number"] == "LEGACY-123"
    assert inv["what_is_new"] == "Faster recovery"
    assert inv["related_invention"] is None


def test_matching_number_links_both_ways(client):
    base = make_invention(client, title="Base", irn_value="IRN-BASE")
    follow = make_invention(
        client, title="Follow-up", related_to_existing=True, related_disclosure_number="IRN-BASE", what_is_new="Adds X"
    )
    assert follow["related_invention"]["id"] == base["id"]
    base_detail = client.get(f"/api/inventions/{base['id']}").json()
    assert [d["id"] for d in base_detail["later_disclosures"]] == [follow["id"]]


def test_link_appears_when_the_number_is_entered_later(client):
    follow = make_invention(
        client, related_to_existing=True, related_disclosure_number="IRN-LATER", what_is_new="Adds Y"
    )
    assert follow["related_invention"] is None
    base = make_invention(client, title="Base")
    client.patch(f"/api/inventions/{base['id']}", json={"irn_value": "IRN-LATER"})
    assert client.get(f"/api/inventions/{follow['id']}").json()["related_invention"]["id"] == base["id"]

    # Changing the base's number breaks the link again.
    client.patch(f"/api/inventions/{base['id']}", json={"irn_value": "IRN-OTHER"})
    assert client.get(f"/api/inventions/{follow['id']}").json()["related_invention"] is None


def test_answering_no_clears_the_related_fields(client):
    inv = make_invention(client, related_to_existing=True, related_disclosure_number="OLD-9", what_is_new="Z")
    inv = client.patch(f"/api/inventions/{inv['id']}", json={"related_to_existing": False}).json()
    assert inv["related_disclosure_number"] is None
    assert inv["what_is_new"] is None


def test_cannot_build_on_itself(client):
    resp = client.post(
        "/api/inventions",
        json={
            "title": "T",
            "irn_value": "IRN-SELF",
            "related_to_existing": True,
            "related_disclosure_number": "IRN-SELF",
            "what_is_new": "x",
        },
    )
    assert resp.status_code == 422


# --- Attachments -------------------------------------------------------------------------


def test_upload_list_download_retag_delete(client):
    inv = make_invention(client)
    resp = upload(client, inv["id"], name="Idea disclosure.pdf")
    assert resp.status_code == 201, resp.text
    att = resp.json()
    assert (att["filename"], att["kind"], att["size_bytes"]) == ("Idea disclosure.pdf", "disclosure", 10)
    assert att["content_type"] == "application/pdf"
    assert att["uploaded_by_id"] == client.get("/api/me").json()["id"]
    assert len(stored_files()) == 1

    detail = client.get(f"/api/inventions/{inv['id']}").json()
    assert [a["id"] for a in detail["attachments"]] == [att["id"]]

    download = client.get(f"/api/attachments/{att['id']}/download")
    assert download.status_code == 200
    assert download.content == b"%PDF dummy"
    assert "attachment" in download.headers["content-disposition"]

    retagged = client.patch(f"/api/attachments/{att['id']}", json={"kind": "claim_chart"}).json()
    assert retagged["kind"] == "claim_chart"

    assert client.delete(f"/api/attachments/{att['id']}").status_code == 204
    assert stored_files() == []


def test_upload_rejects_bad_type_empty_and_too_large(client, monkeypatch):
    inv = make_invention(client)
    assert upload(client, inv["id"], name="script.exe").status_code == 415
    assert upload(client, inv["id"], data=b"").status_code == 422

    monkeypatch.setattr(get_settings(), "max_attachment_mb", 1)
    assert upload(client, inv["id"], data=b"x" * (1024 * 1024 + 1)).status_code == 413
    assert stored_files() == []  # nothing left behind


def test_file_name_cannot_choose_the_storage_path(client):
    inv = make_invention(client)
    att = upload(client, inv["id"], name="..\\..\\evil.pdf").json()
    assert att["filename"] == "evil.pdf"
    folder = Path(get_settings().attachments_dir).resolve()
    assert all(f.resolve().parent == folder for f in stored_files())


def test_deleting_invention_removes_its_files(client):
    inv = make_invention(client)
    upload(client, inv["id"])
    upload(client, inv["id"], name="second.pdf")
    assert len(stored_files()) == 2
    client.delete(f"/api/inventions/{inv['id']}")
    assert stored_files() == []


def test_upload_is_in_history(client):
    inv = make_invention(client)
    upload(client, inv["id"])
    rows = client.get(f"/api/inventions/{inv['id']}/history").json()
    assert any(r["entity_type"] == "Attachment" and r["action"] == "create" for r in rows)


def test_claim_chart_and_declaration_can_point_at_files(client, release_ids):
    inv = make_invention(client)
    chart = upload(client, inv["id"], name="chart.xlsx", kind="claim_chart").json()
    decl_doc = upload(client, inv["id"], name="decl.pdf", kind="declaration").json()

    mapping = client.post(
        f"/api/inventions/{inv['id']}/release-mappings",
        json={"release_id": release_ids["Rel-18"], "candidate_sep": "yes", "claim_chart_attachment_id": chart["id"]},
    )
    assert mapping.status_code == 201, mapping.text
    assert mapping.json()["claim_chart_attachment_id"] == chart["id"]

    decl = client.post(f"/api/inventions/{inv['id']}/etsi-declarations", json={"attachment_ids": [decl_doc["id"]]})
    assert decl.status_code == 201, decl.text
    assert decl.json()["attachment_ids"] == [decl_doc["id"]]

    cleared = client.patch(f"/api/etsi-declarations/{decl.json()['id']}", json={"attachment_ids": []}).json()
    assert cleared["attachment_ids"] == []

    # Deleting the chart file clears the link instead of failing.
    client.delete(f"/api/attachments/{chart['id']}")
    detail = client.get(f"/api/inventions/{inv['id']}").json()
    assert detail["release_mappings"][0]["claim_chart_attachment_id"] is None


def test_files_from_another_invention_are_refused(client, release_ids):
    a = make_invention(client, title="A")
    b = make_invention(client, title="B")
    other_file = upload(client, b["id"]).json()
    resp = client.post(
        f"/api/inventions/{a['id']}/release-mappings",
        json={"release_id": release_ids["Rel-18"], "claim_chart_attachment_id": other_file["id"]},
    )
    assert resp.status_code == 422
