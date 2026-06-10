"""API tests for schedule version history and rollback."""

import os
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app import storage
from app.dataset import reset_active
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KRAMAGRID_DB", str(tmp_path / "versions.db"))
    reset_active()
    storage.clear_all()
    return TestClient(app)


@pytest.fixture()
def schedule(client):
    r = client.post("/api/generate", json={"profiles": ["balanced"], "time_limit": 1.0})
    assert r.status_code == 200, r.text
    return r.json()["variants"][0]


def _first_valid_placement(client, sid, aid):
    r = client.get(f"/api/schedules/{sid}/where-can-this-go/{quote(aid, safe='')}")
    assert r.status_code == 200
    placements = r.json()["placements"]
    assert placements
    return placements[0]


def test_versions_empty_until_an_edit_happens(client, schedule):
    r = client.get(f"/api/schedules/{schedule['id']}/versions")
    assert r.status_code == 200
    assert r.json()["versions"] == []


def test_edit_creates_version_and_rollback_restores_it(client, schedule):
    sid = schedule["id"]
    aid = "CSE-3A-DM-LEC#s0"
    original = next(a for a in schedule["assignments"] if a["id"] == aid)

    placement = _first_valid_placement(client, sid, aid)
    move = client.post(
        f"/api/schedules/{sid}/move",
        json={
            "assignment_id": aid,
            "day": placement["day"],
            "period": placement["period"],
            "room_id": placement["room_id"],
        },
    )
    assert move.status_code == 200
    assert move.json()["valid"] is True
    assert move.json()["schedule"]["version"] == 2

    versions = client.get(f"/api/schedules/{sid}/versions").json()["versions"]
    assert [v["version"] for v in versions] == [1]
    assert versions[0]["schedule_id"] == sid

    rolled = client.post(f"/api/schedules/{sid}/rollback/1")
    assert rolled.status_code == 200
    restored = rolled.json()
    assert restored["version"] == 3
    restored_assignment = next(a for a in restored["assignments"] if a["id"] == aid)
    assert restored_assignment["day"] == original["day"]
    assert restored_assignment["period"] == original["period"]
    assert restored_assignment["room_id"] == original["room_id"]
    assert client.get(f"/api/schedules/{sid}/verify").json()["valid"] is True

    versions_after = client.get(f"/api/schedules/{sid}/versions").json()["versions"]
    assert {1, 2}.issubset({v["version"] for v in versions_after})


def test_rollback_unknown_version_returns_404(client, schedule):
    sid = schedule["id"]
    r = client.post(f"/api/schedules/{sid}/rollback/99")
    assert r.status_code == 404


def test_versions_for_unknown_schedule_returns_404(client):
    assert client.get("/api/schedules/nope/versions").status_code == 404
    assert client.post("/api/schedules/nope/rollback/1").status_code == 404
