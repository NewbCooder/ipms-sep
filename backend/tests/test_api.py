def make_invention(client, **fields):
    body = {"title": "Test invention", **fields}
    resp = client.post("/api/inventions", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def add_mapping(client, inv_id, release_id, candidate="yes", **fields):
    resp = client.post(
        f"/api/inventions/{inv_id}/release-mappings",
        json={"release_id": release_id, "candidate_sep": candidate, **fields},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Releases and identifiers ---------------------------------------------------


def test_releases_come_from_one_ordered_list(client):
    codes = [r["code"] for r in client.get("/api/releases").json()]
    assert codes[0] == "Rel-8"
    assert codes[-1] == "Rel-20"
    assert codes.index("Rel-15") < codes.index("Rel-16")


def test_irn_pending_placeholder_until_irn_entered(client):
    inv = make_invention(client)
    assert inv["irn_value"] is None
    assert inv["irn_display"] == f"IRN-PENDING-{inv['id']:05d}"

    inv = client.patch(f"/api/inventions/{inv['id']}", json={"irn_value": "IRN-TEST-1"}).json()
    assert inv["irn_display"] == "IRN-TEST-1"
    assert inv["irn_source"] == "manual"
    assert inv["irn_verified"] is False


def test_blank_irn_is_treated_as_pending(client):
    inv = make_invention(client, irn_value="   ")
    assert inv["irn_value"] is None


def test_duplicate_irn_rejected(client):
    make_invention(client, irn_value="IRN-TEST-1")
    resp = client.post("/api/inventions", json={"title": "Other", "irn_value": "IRN-TEST-1"})
    assert resp.status_code == 409


def test_owner_defaults_to_current_user(client):
    inv = make_invention(client)
    me = client.get("/api/me").json()
    assert inv["owner_id"] == me["id"]


# --- Full chain ----------------------------------------------------------------


def test_full_traceability_chain(client, release_ids):
    inv = make_invention(client, irn_value="IRN-TEST-CHAIN")
    inv_id = inv["id"]

    family = client.post(f"/api/inventions/{inv_id}/families", json={"application_number": "XX-APP-1"}).json()
    patent = client.post(f"/api/families/{family['id']}/patents", json={"office": "EP"}).json()
    number = client.post(
        f"/api/families/{family['id']}/numbers",
        json={"kind": "publication", "number": "XX-PUB-1", "patent_id": patent["id"]},
    )
    assert number.status_code == 201, number.text
    client.post(f"/api/families/{family['id']}/numbers", json={"kind": "grant", "number": "XX-GR-1"})

    tdoc_a = client.post("/api/contributions", json={"tdoc_number": "R2-TEST-1", "title": "A"}).json()
    tdoc_b = client.post("/api/contributions", json={"tdoc_number": "R2-TEST-2", "title": "B"}).json()
    cr = client.post(
        "/api/change-requests",
        json={"cr_number": "0001", "spec_number": "38.331", "release_id": release_ids["Rel-18"]},
    ).json()

    # One CR bundles two TDocs; one TDoc supports two inventions.
    for tdoc in (tdoc_a, tdoc_b):
        assert client.put(f"/api/contributions/{tdoc['id']}/change-requests/{cr['id']}").status_code == 204
    other = make_invention(client, title="Other invention")
    for target in (inv_id, other["id"]):
        assert client.put(f"/api/inventions/{target}/contributions/{tdoc_a['id']}").status_code == 204

    add_mapping(client, inv_id, release_ids["Rel-18"], mapping_type="full", ts_number="38.331",
                clause="5.3.10", change_request_id=cr["id"], claim_chart_ref="chart.xlsx")
    decl = client.post(f"/api/inventions/{inv_id}/etsi-declarations",
                       json={"scope": "full", "frand_commitment": True, "relevant_specs": ["38.331"]})
    assert decl.status_code == 201, decl.text

    detail = client.get(f"/api/inventions/{inv_id}").json()
    assert detail["families"][0]["application_number"] == "XX-APP-1"
    assert len(detail["families"][0]["numbers"]) == 2
    assert detail["families"][0]["numbers"][0]["patent_id"] == patent["id"]
    assert [c["tdoc_number"] for c in detail["contributions"]] == ["R2-TEST-1"]
    assert detail["contributions"][0]["change_request_ids"] == [cr["id"]]
    assert detail["release_mappings"][0]["change_request_id"] == cr["id"]
    assert detail["release_codes"] == ["Rel-18"]
    assert detail["has_candidate_sep"] is True
    assert detail["is_declared"] is True

    cr_out = client.get("/api/change-requests").json()[0]
    assert cr_out["contribution_ids"] == [tdoc_a["id"], tdoc_b["id"]]


def test_family_number_must_point_at_patent_in_same_family(client):
    inv = make_invention(client)
    fam1 = client.post(f"/api/inventions/{inv['id']}/families", json={}).json()
    fam2 = client.post(f"/api/inventions/{inv['id']}/families", json={}).json()
    patent = client.post(f"/api/families/{fam1['id']}/patents", json={"office": "US"}).json()
    resp = client.post(f"/api/families/{fam2['id']}/numbers",
                       json={"kind": "grant", "number": "X", "patent_id": patent["id"]})
    assert resp.status_code == 422


# --- ETSI rule -------------------------------------------------------------------


def test_etsi_declaration_needs_a_candidate_sep_release(client, release_ids):
    inv = make_invention(client)
    url = f"/api/inventions/{inv['id']}/etsi-declarations"

    assert client.post(url, json={}).status_code == 409
    add_mapping(client, inv["id"], release_ids["Rel-17"], candidate="under_evaluation")
    assert client.post(url, json={}).status_code == 409

    mapping = add_mapping(client, inv["id"], release_ids["Rel-18"], candidate="yes")
    assert client.post(url, json={}).status_code == 201

    # The last candidate release can't be downgraded or deleted while a declaration exists.
    resp = client.patch(f"/api/release-mappings/{mapping['id']}", json={"candidate_sep": "not_essential"})
    assert resp.status_code == 409
    assert client.delete(f"/api/release-mappings/{mapping['id']}").status_code == 409
    detail = client.get(f"/api/inventions/{inv['id']}").json()
    assert {m["candidate_sep"] for m in detail["release_mappings"]} == {"under_evaluation", "yes"}


# --- Portfolio filters -------------------------------------------------------------


def test_portfolio_filters(client, release_ids):
    a = make_invention(client, title="Alpha", decision_status="granted")
    b = make_invention(client, title="Beta", decision_status="under_review")
    c = make_invention(client, title="Gamma", decision_status="granted")
    add_mapping(client, a["id"], release_ids["Rel-18"], candidate="yes")
    client.post(f"/api/inventions/{a['id']}/etsi-declarations", json={})
    add_mapping(client, b["id"], release_ids["Rel-18"], candidate="not_essential")
    add_mapping(client, c["id"], release_ids["Rel-17"], candidate="yes")

    def ids(**params):
        return [i["id"] for i in client.get("/api/inventions", params=params).json()]

    assert ids(decision_status="granted") == [a["id"], c["id"]]
    assert ids(release="Rel-18") == [a["id"], b["id"]]
    assert ids(candidate_sep="yes") == [a["id"], c["id"]]
    # Release and candidate status must match on the same mapping.
    assert ids(release="Rel-18", candidate_sep="yes") == [a["id"]]
    assert ids(declared=True) == [a["id"]]
    assert ids(declared=False) == [b["id"], c["id"]]
    assert ids(q="gam") == [c["id"]]


# --- Audit -------------------------------------------------------------------------


def test_audit_records_who_changed_what(client):
    inv = make_invention(client, title="Before")
    client.patch(f"/api/inventions/{inv['id']}", json={"title": "After"})

    rows = client.get("/api/audit", params={"entity_type": "Invention", "entity_id": inv["id"]}).json()
    me = client.get("/api/me").json()
    actions = [r["action"] for r in rows]
    assert "create" in actions
    update = next(r for r in rows if r["action"] == "update" and r["field"] == "title")
    assert (update["old_value"], update["new_value"]) == ("Before", "After")
    assert update["user_id"] == me["id"]


def test_audit_records_links(client):
    inv = make_invention(client)
    tdoc = client.post("/api/contributions", json={"tdoc_number": "R2-TEST-9", "title": "T"}).json()
    client.put(f"/api/inventions/{inv['id']}/contributions/{tdoc['id']}")
    rows = client.get("/api/audit", params={"entity_type": "Invention", "entity_id": inv["id"]}).json()
    assert any(r["action"] == "link" and r["new_value"] == f"Contribution#{tdoc['id']}" for r in rows)


# --- Corporate IPMS check ------------------------------------------------------------


def test_corp_check_flags_mismatch_and_never_overwrites(client):
    # Mock record IRN-DUMMY-0002: "Dummy: Low-power paging indication", no applications, first_filing.
    inv = make_invention(client, title="Typed by user", irn_value="IRN-DUMMY-0002", decision_status="first_filing")
    result = client.post(f"/api/inventions/{inv['id']}/corp-check").json()

    assert result["found"] is True
    assert result["verified"] is False
    assert [(m["field"], m["local_value"], m["corporate_value"]) for m in result["open_mismatches"]] == [
        ("title", "Typed by user", "Dummy: Low-power paging indication")
    ]
    assert client.get(f"/api/inventions/{inv['id']}").json()["title"] == "Typed by user"

    # Running the check again does not duplicate the flag.
    again = client.post(f"/api/inventions/{inv['id']}/corp-check").json()
    assert len(again["open_mismatches"]) == 1

    # Once the user fixes it, the next check verifies and closes the flag.
    client.patch(f"/api/inventions/{inv['id']}", json={"title": "Dummy: Low-power paging indication"})
    fixed = client.post(f"/api/inventions/{inv['id']}/corp-check").json()
    assert fixed["verified"] is True
    assert fixed["open_mismatches"] == []


def test_corp_check_flags_unknown_irn(client):
    inv = make_invention(client, irn_value="IRN-DUMMY-9999")
    result = client.post(f"/api/inventions/{inv['id']}/corp-check").json()
    assert result["found"] is False
    assert result["open_mismatches"][0]["field"] == "irn_value"


def test_corp_check_needs_an_irn(client):
    inv = make_invention(client)
    assert client.post(f"/api/inventions/{inv['id']}/corp-check").status_code == 400


def test_editing_irn_clears_verification(client):
    inv = make_invention(client, title="Dummy: Low-power paging indication",
                         irn_value="IRN-DUMMY-0002", decision_status="first_filing")
    assert client.post(f"/api/inventions/{inv['id']}/corp-check").json()["verified"] is True
    updated = client.patch(f"/api/inventions/{inv['id']}", json={"irn_value": "IRN-DUMMY-0001"}).json()
    assert updated["irn_verified"] is False


def test_resolving_a_mismatch_records_the_reviewer(client):
    inv = make_invention(client, title="Wrong", irn_value="IRN-DUMMY-0002", decision_status="first_filing")
    mismatch = client.post(f"/api/inventions/{inv['id']}/corp-check").json()["open_mismatches"][0]
    resolved = client.post(f"/api/mismatches/{mismatch['id']}/resolve").json()
    assert resolved["resolved"] is True
    assert client.get(f"/api/inventions/{inv['id']}").json()["open_mismatches"] == []


# --- Portfolio additions (module 2) ------------------------------------------------


def test_list_shows_open_mismatch_count(client):
    inv = make_invention(client, title="Wrong", irn_value="IRN-DUMMY-0002", decision_status="first_filing")
    client.post(f"/api/inventions/{inv['id']}/corp-check")
    row = client.get("/api/inventions").json()[0]
    assert row["open_mismatch_count"] == 1


def test_filter_by_owner_and_assignee(client):
    me = client.get("/api/me").json()
    other = client.get("/api/me", headers={"X-User": "someone.else"}).json()
    mine = make_invention(client, title="Mine", assignee_id=me["id"])
    theirs = make_invention(client, title="Theirs", owner_id=other["id"], assignee_id=other["id"])

    def ids(**params):
        return [i["id"] for i in client.get("/api/inventions", params=params).json()]

    assert ids(assignee_id=me["id"]) == [mine["id"]]
    assert ids(owner_id=other["id"]) == [theirs["id"]]


def test_history_includes_child_records_even_after_delete(client, release_ids):
    inv = make_invention(client)
    family = client.post(f"/api/inventions/{inv['id']}/families", json={"application_number": "XX-1"}).json()
    patent = client.post(f"/api/families/{family['id']}/patents", json={"office": "EP"}).json()
    mapping = add_mapping(client, inv["id"], release_ids["Rel-18"], candidate="under_evaluation")
    client.delete(f"/api/release-mappings/{mapping['id']}")
    client.delete(f"/api/patents/{patent['id']}")

    rows = client.get(f"/api/inventions/{inv['id']}/history").json()
    seen = {(r["entity_type"], r["action"]) for r in rows}
    assert ("Invention", "create") in seen
    assert ("PatentFamily", "create") in seen
    assert ("ReleaseMapping", "delete") in seen
    assert ("Patent", "delete") in seen
    assert all(r["invention_id"] == inv["id"] for r in rows)


def test_history_includes_contribution_links(client):
    inv = make_invention(client)
    tdoc = client.post("/api/contributions", json={"tdoc_number": "R2-TEST-7", "title": "T"}).json()
    client.put(f"/api/inventions/{inv['id']}/contributions/{tdoc['id']}")
    client.delete(f"/api/inventions/{inv['id']}/contributions/{tdoc['id']}")
    rows = client.get(f"/api/inventions/{inv['id']}/history").json()
    label = f"Contribution#{tdoc['id']}"
    assert any(r["action"] == "link" and r["new_value"] == label for r in rows)
    assert any(r["action"] == "unlink" and r["old_value"] == label for r in rows)


def test_detail_includes_cr_numbers(client, release_ids):
    inv = make_invention(client)
    cr = client.post("/api/change-requests", json={"cr_number": "0042", "spec_number": "38.300"}).json()
    add_mapping(client, inv["id"], release_ids["Rel-18"], change_request_id=cr["id"])
    detail = client.get(f"/api/inventions/{inv['id']}").json()
    assert detail["release_mappings"][0]["change_request"]["cr_number"] == "0042"
