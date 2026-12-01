import pytest

from app.config import get_settings


@pytest.fixture
def ui(tmp_path, monkeypatch):
    root = tmp_path / "ui"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<html>app</html>")
    (root / "assets" / "app-123.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("outside")
    monkeypatch.setattr(get_settings(), "ui_dir", str(root))
    return root


def test_serves_index_and_assets(client, ui):
    home = client.get("/")
    assert home.status_code == 200 and "app" in home.text
    asset = client.get("/assets/app-123.js")
    assert asset.status_code == 200
    assert "immutable" in asset.headers["cache-control"]


def test_app_page_addresses_get_index(client, ui):
    page = client.get("/inventions/42/edit/3")
    assert page.status_code == 200 and "app" in page.text


def test_api_paths_are_never_the_ui(client, ui):
    resp = client.get("/api/does-not-exist")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/json")
    assert client.get("/api/health").json() == {"status": "ok"}


def test_cannot_read_files_outside_the_ui_folder(client, ui):
    for path in ["/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt"]:
        resp = client.get(path)
        assert "outside" not in resp.text, path


def test_clear_message_when_not_built(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "ui_dir", str(tmp_path / "missing"))
    resp = client.get("/")
    assert resp.status_code == 404
    assert "build:desktop" in resp.json()["detail"]
