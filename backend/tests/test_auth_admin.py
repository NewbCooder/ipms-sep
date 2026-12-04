import re

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import select

import app.admin as admin_cli
from app.deps import ANY_SIGNED_IN_USER, CHECKED_PER_RECORD
from app.main import app
from app.models import User
from tests.conftest import ADMIN_PASSWORD, USER_PASSWORD, sign_in

NEW_PASSWORD = "brand-new-password-456"


def role_id(client, name):
    return next(r["id"] for r in client.get("/api/admin/roles").json() if r["name"] == name)


# --- Sign-in -------------------------------------------------------------------------------


def test_everything_needs_sign_in_except_health_and_sign_in(anon):
    c = anon()
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/auth/status").status_code == 200
    for path in ["/api/inventions", "/api/me", "/api/users", "/api/releases", "/api/export.xlsx"]:
        assert c.get(path).status_code == 401, path


def test_wrong_password_and_unknown_user_look_the_same(client, anon):
    c = anon()
    wrong = c.post("/api/auth/login", json={"username": "admin", "password": "nope-nope-nope"})
    unknown = c.post("/api/auth/login", json={"username": "ghost", "password": "nope-nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Wrong username or password."}


def test_lockout_after_five_wrong_passwords(client, anon):
    c = anon()
    for _ in range(5):
        c.post("/api/auth/login", json={"username": "admin", "password": "wrong-password-xx"})
    locked = c.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    assert locked.status_code == 429


def test_cookie_is_httponly_and_strict(client, anon):
    resp = anon().post("/api/auth/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    cookie = resp.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_sign_out_ends_the_session(client):
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me").status_code == 401


def test_me_reports_permissions(client, user_as):
    me = client.get("/api/me").json()
    assert me["is_admin"] is True and "inventions.delete" in me["permissions"]
    viewer = user_as("Viewer").get("/api/me").json()
    assert viewer["is_admin"] is False and viewer["permissions"] == ["export"]


# --- New accounts and passwords -------------------------------------------------------------


def test_new_account_must_change_password_first(client, anon):
    client.post("/api/admin/users", json={
        "username": "new.person", "display_name": "New Person",
        "role_id": role_id(client, "Editor"), "password": USER_PASSWORD,
    })
    c = sign_in("new.person", USER_PASSWORD)
    assert c.get("/api/me").json()["must_change_password"] is True
    blocked = c.get("/api/inventions")
    assert blocked.status_code == 403 and "change your password" in blocked.json()["detail"]

    changed = c.post("/api/auth/change-password",
                     json={"current_password": USER_PASSWORD, "new_password": NEW_PASSWORD})
    assert changed.status_code == 200 and changed.json()["must_change_password"] is False
    assert c.get("/api/inventions").status_code == 200
    assert anon().post("/api/auth/login", json={"username": "new.person", "password": USER_PASSWORD}).status_code == 401


def test_password_rules(client):
    short = client.post("/api/auth/change-password", json={"current_password": ADMIN_PASSWORD, "new_password": "short"})
    assert short.status_code == 422
    same = client.post("/api/auth/change-password",
                       json={"current_password": ADMIN_PASSWORD, "new_password": ADMIN_PASSWORD})
    assert same.status_code == 422
    wrong = client.post("/api/auth/change-password", json={"current_password": "not-it-at-all", "new_password": NEW_PASSWORD})
    assert wrong.status_code == 400


def test_no_password_hash_ever_leaves_the_server(client, user_as):
    user_as("Editor")
    for path in ["/api/admin/users", "/api/me", "/api/users", "/api/admin/audit"]:
        body = client.get(path).text
        assert "password_hash" not in body and "scrypt$" not in body, path


# --- First-run setup ------------------------------------------------------------------------------


def test_setup_only_without_admin_and_only_from_this_pc(anon):
    remote = anon(local=False)
    assert remote.get("/api/auth/status").json() == {"needs_setup": True, "setup_allowed": False}
    body = {"username": "first.admin", "display_name": "First Admin", "password": ADMIN_PASSWORD}
    assert remote.post("/api/auth/setup", json=body).status_code == 403

    local = anon(local=True)
    assert local.get("/api/auth/status").json()["setup_allowed"] is True
    created = local.post("/api/auth/setup", json=body)
    assert created.status_code == 200 and created.json()["is_admin"] is True
    assert local.get("/api/inventions").status_code == 200  # signed in straight away

    # Never again once an admin exists.
    again = anon(local=True).post("/api/auth/setup", json={**body, "username": "second.admin"})
    assert again.status_code == 403


def test_setup_can_claim_an_existing_team_account(db_session, anon):
    with db_session() as db:
        db.add(User(username="team.member", display_name="Team Member"))
        db.commit()
    resp = anon(local=True).post("/api/auth/setup", json={
        "username": "team.member", "display_name": "Team Member", "password": ADMIN_PASSWORD})
    assert resp.status_code == 200 and resp.json()["is_admin"] is True


# --- Permissions ---------------------------------------------------------------------------------


def _api_routes(routes=None):
    """All API routes. (FastAPI 0.165+ keeps included routers wrapped, so look inside them.)"""
    for route in app.routes if routes is None else routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from _api_routes(route.original_router.routes)


def _protected_routes():
    """Every route guarded by a permission check, with sample path values."""
    for route in _api_routes():
        # Routes checked per record (e.g. an inventor closing their own action item) are tested
        # on their own in test_ipdbms.py.
        if route.dependencies and not {CHECKED_PER_RECORD, ANY_SIGNED_IN_USER} & set(route.dependencies):
            for method in route.methods - {"HEAD"}:
                yield method, re.sub(r"\{[^}]+\}", "1", route.path)


PROTECTED = sorted(_protected_routes())


def test_route_discovery_actually_finds_the_routes():
    # Guards the two tests below against silently checking nothing.
    assert len(list(_api_routes())) > 50
    assert len(PROTECTED) >= 36


@pytest.mark.parametrize("method,path", PROTECTED)
def test_viewer_is_refused_on_every_protected_route(method, path, client, user_as):
    viewer = user_as("Viewer")
    if path.endswith("export.xlsx"):
        return  # viewers may export
    resp = viewer.request(method, path, json={})
    assert resp.status_code == 403, (method, path, resp.status_code, resp.text)
    assert "permission" in resp.json()["detail"]


def test_every_write_route_is_protected():
    unguarded = [
        (m, r.path) for r in _api_routes()
        for m in r.methods - {"GET", "HEAD"}
        if not r.dependencies and not r.path.startswith(("/api/auth", "/api/admin"))
    ]
    assert unguarded == []


def test_editor_can_edit_but_not_delete_inventions(client, user_as):
    editor = user_as("Editor")
    created = editor.post("/api/inventions", json={"title": "By editor"})
    assert created.status_code == 201
    assert editor.delete(f"/api/inventions/{created.json()['id']}").status_code == 403
    assert client.delete(f"/api/inventions/{created.json()['id']}").status_code == 204


def test_viewer_can_view_and_export(client, user_as):
    viewer = user_as("Viewer")
    client.post("/api/inventions", json={"title": "Visible"})
    assert [i["title"] for i in viewer.get("/api/inventions").json()] == ["Visible"]
    assert viewer.get("/api/export.xlsx").status_code == 200


def test_changing_a_role_changes_what_its_users_can_do(client, user_as):
    viewer = user_as("Viewer")
    assert viewer.post("/api/inventions", json={"title": "x"}).status_code == 403
    client.patch(f"/api/admin/roles/{role_id(client, 'Viewer')}",
                 json={"permissions": ["export", "inventions.create"]})
    assert viewer.post("/api/inventions", json={"title": "x"}).status_code == 201


def test_user_without_role_can_only_view(client, user_as):
    nobody = user_as(None)
    assert nobody.get("/api/inventions").status_code == 200
    assert nobody.get("/api/export.xlsx").status_code == 403


# --- Admin area ------------------------------------------------------------------------------------


def test_admin_area_is_admin_only(client, user_as):
    editor = user_as("Editor")
    for path in ["/api/admin/users", "/api/admin/roles", "/api/admin/audit", "/api/admin/permissions"]:
        assert editor.get(path).status_code == 403, path
        assert client.get(path).status_code == 200, path


def test_admin_cannot_be_granted_through_the_api(client, user_as, db_session):
    user_as("Editor", username="sneaky")
    target = next(u for u in client.get("/api/admin/users").json() if u["username"] == "sneaky")
    client.patch(f"/api/admin/users/{target['id']}", json={"is_admin": True})
    with db_session() as db:
        assert db.scalar(select(User).where(User.username == "sneaky")).is_admin is False


def test_deactivating_signs_out_and_blocks(client, user_as):
    editor = user_as("Editor", username="leaver")
    target = next(u for u in client.get("/api/admin/users").json() if u["username"] == "leaver")
    client.patch(f"/api/admin/users/{target['id']}", json={"is_active": False})
    assert editor.get("/api/inventions").status_code == 401
    assert sign_in.__name__  # (sign_in would now fail:)
    from fastapi.testclient import TestClient
    resp = TestClient(app).post("/api/auth/login", json={"username": "leaver", "password": USER_PASSWORD})
    assert resp.status_code == 401


def test_admin_cannot_deactivate_themselves(client):
    me = client.get("/api/me").json()
    assert client.patch(f"/api/admin/users/{me['id']}", json={"is_active": False}).status_code == 409


def test_reset_password_forces_a_change_and_is_logged_without_the_password(client, user_as):
    editor = user_as("Editor", username="forgetful")
    target = next(u for u in client.get("/api/admin/users").json() if u["username"] == "forgetful")
    reset = client.post(f"/api/admin/users/{target['id']}/reset-password", json={"password": NEW_PASSWORD})
    assert reset.status_code == 200 and reset.json()["must_change_password"] is True
    assert editor.get("/api/me").status_code == 401  # old sessions ended
    log = client.get("/api/admin/audit", params={"entity_type": "User", "entity_id": target["id"]}).json()
    assert any(r["field"] == "password" and r["new_value"] == "reset by admin" for r in log)
    assert NEW_PASSWORD not in str(log)


def test_role_rules(client):
    bad = client.post("/api/admin/roles", json={"name": "Odd", "permissions": ["fly"]})
    assert bad.status_code == 422
    custom = client.post("/api/admin/roles", json={"name": "Drafter", "permissions": ["idea.edit", "inventions.create"]})
    assert custom.status_code == 201
    assert custom.json()["permissions"] == ["inventions.create", "idea.edit"]  # normalised order
    assert client.delete(f"/api/admin/roles/{role_id(client, 'Editor')}").status_code == 409  # built-in
    client.post("/api/admin/users", json={"username": "drafter.one", "display_name": "D",
                                          "role_id": custom.json()["id"], "password": USER_PASSWORD})
    assert client.delete(f"/api/admin/roles/{custom.json()['id']}").status_code == 409  # in use


def test_audit_log_filters_by_person(client, user_as):
    editor = user_as("Editor", username="writer")
    editor.post("/api/inventions", json={"title": "Written"})
    client.post("/api/inventions", json={"title": "By admin"})
    writer_id = next(u["id"] for u in client.get("/api/admin/users").json() if u["username"] == "writer")
    rows = client.get("/api/admin/audit", params={"user_id": writer_id}).json()
    assert rows and all(r["user_id"] == writer_id for r in rows)


# --- Server command line --------------------------------------------------------------------------


def test_cli_grants_and_revokes_admin(db_session, monkeypatch, capsys):
    monkeypatch.setattr(admin_cli, "SessionLocal", db_session)
    monkeypatch.setattr(admin_cli.getpass, "getpass", lambda prompt="": NEW_PASSWORD)
    monkeypatch.setattr("builtins.input", lambda prompt="": "Command Line Admin")

    assert admin_cli.main(["grant", "cli.admin"]) == 0
    c = sign_in("cli.admin", NEW_PASSWORD)
    assert c.get("/api/me").json()["is_admin"] is True

    assert admin_cli.main(["revoke", "cli.admin"]) == 0
    with db_session() as db:
        assert db.scalar(select(User).where(User.username == "cli.admin")).is_admin is False
