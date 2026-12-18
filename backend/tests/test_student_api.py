"""Tests for the published-only student timetable endpoint."""

import os

import pytest
from fastapi.testclient import TestClient

from app import storage
from app.dataset import reset_active
from app.main import app


@pytest.fixture(scope="module", autouse=True)
def temp_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("student-db") / "student.db"
    old = os.environ.get("KRAMAGRID_DB")
    os.environ["KRAMAGRID_DB"] = str(path)
    reset_active()
    yield
    if old is None:
        os.environ.pop("KRAMAGRID_DB", None)
    else:
        os.environ["KRAMAGRID_DB"] = old
    reset_active()


@pytest.fixture(autouse=True)
def clean_db():
    storage.clear_all()
    yield
    storage.clear_all()


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def _save(seed_ds, solved_balanced, schedule_id: str, status: str):
    tt = solved_balanced.model_copy(deep=True)
    tt.id = schedule_id
    tt.status = status
    tt.version = 1
    tt.dataset = seed_ds
    storage.save_schedule(tt)
    return tt


def test_student_timetable_404_until_published(client, seed_ds, solved_balanced):
    _save(seed_ds, solved_balanced, "student-draft", "draft")
    r = client.get("/api/student/timetable")
    assert r.status_code == 404
    assert "No timetable has been published yet" in r.json()["detail"]


def test_student_timetable_returns_only_published_minimal_payload(
    client, seed_ds, solved_balanced
):
    _save(seed_ds, solved_balanced, "student-draft", "draft")
    _save(seed_ds, solved_balanced, "student-published", "published")
    # A later draft must not replace the published timetable.
    _save(seed_ds, solved_balanced, "student-draft-2", "draft")

    r = client.get("/api/student/timetable")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "student-published"
    assert body["status"] == "published"
    assert len(body["assignments"]) == len(solved_balanced.assignments)

    # No internal dataset snapshot or metrics leak.
    assert "dataset" not in body
    assert "metrics" not in body
    assert set(body.keys()) == {
        "id", "name", "profile", "created_at", "version", "status",
        "grid", "divisions", "assignments", "division_id", "batch",
    }
    assert set(body["grid"].keys()) == {
        "days", "periods_per_day", "lunch_after", "period_labels", "lunch_label",
    }
    assert body["divisions"]
    for div in body["divisions"]:
        assert set(div.keys()) == {"id", "name", "year", "batches"}
    # Student payload must not include admin dataset collections.
    assert "faculty" not in body and "rooms" not in body and "courses" not in body


def test_student_timetable_filters_by_division_and_batch(client, seed_ds, solved_balanced):
    _save(seed_ds, solved_balanced, "student-published", "published")

    full = client.get("/api/student/timetable").json()
    all_electives = [a for a in full["assignments"] if a["source"] == "elective"]

    by_div = client.get(
        "/api/student/timetable", params={"division_id": "CSE-3A"}
    )
    assert by_div.status_code == 200
    div_body = by_div.json()
    assert div_body["division_id"] == "CSE-3A"
    assert div_body["assignments"]
    assert [a for a in div_body["assignments"] if a["source"] == "elective"] == all_electives
    for a in div_body["assignments"]:
        if a["source"] != "elective":
            assert a["division_id"] == "CSE-3A"

    full_div_assigns = [
        a for a in full["assignments"]
        if a["source"] != "elective" and a["division_id"] == "CSE-3A"
    ]
    assert any(a["batch"] == "B" for a in full_div_assigns)

    by_batch = client.get(
        "/api/student/timetable",
        params={"division_id": "CSE-3A", "batch": "A"},
    )
    assert by_batch.status_code == 200
    batch_body = by_batch.json()
    assert batch_body["batch"] == "A"
    assert [a for a in batch_body["assignments"] if a["source"] == "elective"] == all_electives
    for a in batch_body["assignments"]:
        if a["source"] != "elective":
            assert a["division_id"] == "CSE-3A"
            assert a["batch"] in (None, "A")
    assert not any(a["batch"] == "B" for a in batch_body["assignments"])


def test_student_timetable_rejects_invalid_filters(client, seed_ds, solved_balanced):
    _save(seed_ds, solved_balanced, "student-published", "published")
    assert client.get(
        "/api/student/timetable", params={"batch": "A"}
    ).status_code == 400
    assert client.get(
        "/api/student/timetable", params={"division_id": "NOPE"}
    ).status_code == 400
    assert client.get(
        "/api/student/timetable", params={"division_id": "CSE-3A", "batch": "Z"}
    ).status_code == 400
