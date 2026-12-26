"""Security regression tests for CORS, auth token, headers and limits."""

import base64

import pytest
from fastapi.testclient import TestClient

from app.config import cors_origins
from app.dataset import load_seed, reset_active
from app.main import create_app
from app.security import SolverBusyError, solver_slot


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("KRAMAGRID_DB", str(tmp_path / "security.db"))
    monkeypatch.delenv("KRAMAGRID_API_TOKEN", raising=False)
    monkeypatch.delenv("KRAMAGRID_BASIC_AUTH_USER", raising=False)
    monkeypatch.delenv("KRAMAGRID_BASIC_AUTH_PASSWORD", raising=False)
    monkeypatch.delenv("KRAMAGRID_RATE_LIMIT_GENERATE", raising=False)
    monkeypatch.delenv("KRAMAGRID_RATE_LIMIT_MOVE", raising=False)
    monkeypatch.delenv("KRAMAGRID_CORS_ORIGINS", raising=False)
    monkeypatch.delenv("KRAMAGRID_MAX_BODY_BYTES", raising=False)
    monkeypatch.delenv("KRAMAGRID_ENABLE_HSTS", raising=False)
    reset_active()
    yield
    reset_active()


def test_cors_default_is_same_origin_only(isolated_db, monkeypatch):
    app = create_app()
    client = TestClient(app)
    r = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 200
    assert "access-control-allow-origin" not in r.headers


def test_cors_wildcard_env_is_ignored(monkeypatch):
    monkeypatch.setenv("KRAMAGRID_CORS_ORIGINS", "*")
    assert cors_origins() == []
    client = TestClient(create_app())
    r = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_cors_explicit_origin_allowlist(monkeypatch):
    monkeypatch.setenv("KRAMAGRID_CORS_ORIGINS", "https://trusted.example")
    client = TestClient(create_app())
    simple = client.get("/api/health", headers={"Origin": "https://trusted.example"})
    assert simple.headers.get("access-control-allow-origin") == "https://trusted.example"

    preflight = client.options(
        "/api/dataset",
        headers={
            "Origin": "https://trusted.example",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type,x-api-key",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "https://trusted.example"
    assert "PUT" in preflight.headers.get("access-control-allow-methods", "")
    assert "x-api-key" in preflight.headers.get("access-control-allow-headers", "").lower()

    rejected = client.options(
        "/api/dataset",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "PUT",
        },
    )
    assert rejected.status_code == 400
    assert rejected.headers.get("access-control-allow-origin") in (None, "https://trusted.example")
    assert rejected.headers.get("access-control-allow-origin") != "*"


def test_security_headers_present_and_hsts_opt_in(isolated_db):
    client = TestClient(create_app())
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "strict-transport-security" not in r.headers


def test_docs_csp_allows_cdn_assets(isolated_db):
    client = TestClient(create_app())
    r = client.get("/docs")
    assert r.status_code == 200
    assert "https://cdn.jsdelivr.net" in r.headers["content-security-policy"]


def test_api_root_advertises_docs_when_enabled(isolated_db):
    client = TestClient(create_app())
    assert client.get("/api").json()["docs"] == "/docs"


def test_api_root_hides_docs_when_disabled(isolated_db, monkeypatch):
    monkeypatch.setenv("KRAMAGRID_DISABLE_DOCS", "1")
    client = TestClient(create_app())
    root = client.get("/api").json()
    assert "docs" not in root
    assert root["health"] == "/api/health"
    assert client.get("/docs").status_code == 404


def test_hsts_can_be_enabled(monkeypatch):
    monkeypatch.setenv("KRAMAGRID_ENABLE_HSTS", "1")
    client = TestClient(create_app())
    r = client.get("/api/health")
    assert "max-age=" in r.headers["strict-transport-security"]


def test_api_token_guards_mutating_routes_only(isolated_db, monkeypatch):
    client = TestClient(create_app())
    monkeypatch.setenv("KRAMAGRID_API_TOKEN", "dummy-test-token")

    assert client.get("/api/dataset").status_code == 200
    assert client.post("/api/dataset/reset").status_code == 401
    assert client.post("/api/dataset/reset", headers={"X-API-Key": "wrong"}).status_code == 401
    assert (
        client.post("/api/dataset/reset", headers={"X-API-Key": "dummy-test-token"}).status_code
        == 200
    )
    assert client.delete("/api/schedules/nope").status_code == 401
    assert (
        client.post("/api/maintenance/storage", json={"vacuum": False}).status_code == 401
    )
    maintained = client.post(
        "/api/maintenance/storage",
        json={"keep": 5, "vacuum": False},
        headers={"X-API-Key": "dummy-test-token"},
    )
    assert maintained.status_code == 200
    assert maintained.json()["integrity"] == "ok"


def test_body_size_limit_rejects_oversized_payload(isolated_db, monkeypatch):
    monkeypatch.setenv("KRAMAGRID_MAX_BODY_BYTES", "100")
    client = TestClient(create_app())
    big = client.post(
        "/api/validate",
        content=b"{" + b" " * 200 + b"}",
        headers={"Content-Type": "application/json"},
    )
    assert big.status_code == 413
    small = client.post("/api/validate", json={})
    assert small.status_code != 413


def test_generate_request_bounds(isolated_db):
    client = TestClient(create_app())

    too_many = client.post(
        "/api/generate",
        json={"profiles": ["balanced", "student-comfort", "utilization", "balanced"]},
    )
    assert too_many.status_code == 422

    duplicate = client.post("/api/generate", json={"profiles": ["balanced", "balanced"]})
    assert duplicate.status_code == 422

    too_long = client.post(
        "/api/generate",
        json={"profiles": ["balanced"], "time_limit": 31.0},
    )
    assert too_long.status_code == 422

    many_pins = {
        f"CSE-3A-DBMS-LEC#s{i}": ["Mon", 1, "C-101"] for i in range(501)
    }
    assert client.post("/api/generate", json={"pins": many_pins}).status_code == 422


def test_generate_pins_unknown_day_returns_422_not_500(isolated_db):
    client = TestClient(create_app())
    r = client.post(
        "/api/generate",
        json={
            "profiles": ["balanced"],
            "time_limit": 0.5,
            "pins": {"CSE-3A-DBMS-LEC#s0": ["Funday", 1, "C-101"]},
        },
    )
    assert r.status_code == 422


def test_dataset_cardinality_caps_are_enforced(isolated_db):
    client = TestClient(create_app())
    ds = load_seed().model_dump()
    base_room = ds["rooms"][0]
    ds["rooms"] = [
        {**base_room, "id": f"R{i}", "name": f"Room {i}"} for i in range(201)
    ]
    r = client.put("/api/dataset", json=ds)
    assert r.status_code == 422


def test_solver_concurrency_limit(isolated_db, monkeypatch):
    monkeypatch.setenv("KRAMAGRID_SOLVER_CONCURRENCY", "1")
    with solver_slot():
        with pytest.raises(SolverBusyError):
            with solver_slot():
                pass
        client = TestClient(create_app())
        busy = client.post(
            "/api/generate",
            json={"profiles": ["balanced"], "time_limit": 0.5},
        )
        assert busy.status_code == 429
    # Slot released after the outer context exits.
    with solver_slot():
        pass


def _basic(user: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def test_basic_auth_gate_is_optional_and_protects_app(isolated_db, monkeypatch):
    client = TestClient(create_app())
    # Disabled by default.
    assert client.get("/api/meta").status_code == 200

    monkeypatch.setenv("KRAMAGRID_BASIC_AUTH_USER", "admin")
    monkeypatch.setenv("KRAMAGRID_BASIC_AUTH_PASSWORD", "s3cret")
    gated = TestClient(create_app())

    # Health stays public for platform liveness checks.
    health = gated.get("/api/health")
    assert health.status_code == 200

    unauth = gated.get("/api/meta")
    assert unauth.status_code == 401
    assert unauth.headers["www-authenticate"].startswith("Basic ")
    assert "x-content-type-options" in unauth.headers

    assert gated.get("/api/meta", headers=_basic("admin", "wrong")).status_code == 401
    assert gated.get("/api/meta", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert gated.get("/api/meta", headers={"Authorization": "Basic !!!"}).status_code == 401
    ok = gated.get("/api/meta", headers=_basic("admin", "s3cret"))
    assert ok.status_code == 200


def test_generate_rate_limit_returns_429_with_retry_after(isolated_db, monkeypatch):
    monkeypatch.setenv("KRAMAGRID_RATE_LIMIT_GENERATE", "1")
    client = TestClient(create_app())
    first = client.post(
        "/api/generate",
        json={"profiles": ["does-not-exist"], "time_limit": 0.5},
    )
    assert first.status_code == 400
    second = client.post(
        "/api/generate",
        json={"profiles": ["does-not-exist"], "time_limit": 0.5},
    )
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1
    assert "Rate limit exceeded" in second.json()["detail"]


def test_move_rate_limit_returns_429_with_retry_after(isolated_db, monkeypatch):
    monkeypatch.setenv("KRAMAGRID_RATE_LIMIT_MOVE", "1")
    client = TestClient(create_app())
    payload = {
        "assignment_id": "CSE-3A-DM-LEC#s0",
        "day": "Mon",
        "period": 1,
        "room_id": "C-101",
    }
    first = client.post("/api/schedules/missing/move", json=payload)
    assert first.status_code == 404
    second = client.post("/api/schedules/missing/move", json=payload)
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1
