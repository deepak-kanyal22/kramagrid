"""Tests for SPA static serving: client routes fall back, API/assets stay 404."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import _SPAStaticFiles, _spa_fallback_allowed


def _make_app(tmp_path):
    (tmp_path / "index.html").write_text("<html><body>KramaGrid SPA</body></html>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log('ok');")
    app = FastAPI()
    app.mount("/", _SPAStaticFiles(directory=str(tmp_path), html=True), name="frontend")
    return TestClient(app)


def test_fallback_rules():
    assert _spa_fallback_allowed("schedules") is True
    assert _spa_fallback_allowed("schedule/abc123") is True
    assert _spa_fallback_allowed("data") is True
    assert _spa_fallback_allowed("api/does-not-exist") is False
    assert _spa_fallback_allowed("api") is False
    assert _spa_fallback_allowed("assets/nope.js") is False
    assert _spa_fallback_allowed("assets/nope") is False
    assert _spa_fallback_allowed("favicon.ico") is False
    assert _spa_fallback_allowed("docs") is False
    assert _spa_fallback_allowed("redoc") is False
    assert _spa_fallback_allowed("openapi.json") is False
    assert _spa_fallback_allowed("") is False


def test_client_route_serves_spa_index(tmp_path):
    client = _make_app(tmp_path)
    r = client.get("/schedule/abc123")
    assert r.status_code == 200
    assert "KramaGrid SPA" in r.text


def test_existing_asset_is_served(tmp_path):
    client = _make_app(tmp_path)
    r = client.get("/assets/app.js")
    assert r.status_code == 200
    assert "console.log" in r.text


def test_unknown_api_route_returns_404_not_index(tmp_path):
    client = _make_app(tmp_path)
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404
    assert "KramaGrid SPA" not in r.text


def test_missing_asset_returns_404_not_index(tmp_path):
    client = _make_app(tmp_path)
    for path in ("/assets/nope.js", "/assets/nope", "/favicon.ico"):
        r = client.get(path)
        assert r.status_code == 404, path
        assert "KramaGrid SPA" not in r.text
