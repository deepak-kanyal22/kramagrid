"""API integration tests for KramaGrid."""

import os

import pytest
from fastapi.testclient import TestClient

from app import storage
from app.dataset import load_seed, reset_active
from app.heuristic import greedy_schedule
from app.main import app
from app.models import Assignment, Timetable
from app.verifier import verify_timetable


@pytest.fixture(scope="module", autouse=True)
def temp_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "test_schedules.db"
    old = os.environ.get("KRAMAGRID_DB")
    os.environ["KRAMAGRID_DB"] = str(path)
    reset_active()
    yield
    if old is None:
        os.environ.pop("KRAMAGRID_DB", None)
    else:
        os.environ["KRAMAGRID_DB"] = old
    reset_active()


@pytest.fixture(scope="module")
def client(temp_db):
    return TestClient(app)


@pytest.fixture(scope="module")
def generated(client):
    r = client.post("/api/generate", json={"profiles": ["balanced"], "time_limit": 1.0})
    assert r.status_code == 200, r.text
    return r.json()["variants"][0]


def test_health_and_meta(client):
    assert client.get("/api/health").json()["status"] == "ok"
    meta = client.get("/api/meta").json()
    ids = [p["id"] for p in meta["profiles"]]
    assert ids == ["balanced", "student-comfort", "utilization"]
    assert all(p["label"] and p["description"] for p in meta["profiles"])


def test_dataset_endpoint(client):
    ds = client.get("/api/dataset").json()
    assert len(ds["divisions"]) == 6
    assert len(ds["faculty"]) == 24
    assert len(ds["rooms"]) == 14
    assert len(ds["courses"]) == 56


def test_validate_feasible(client):
    r = client.post("/api/validate")
    assert r.status_code == 200
    body = r.json()
    assert body["feasible"] is True
    assert body["errors"] == []


def test_validate_infeasible_payload_explains_why(client):
    ds = client.get("/api/dataset").json()
    f07 = next(f for f in ds["faculty"] if f["id"] == "F07")
    f07["max_per_week"] = 4
    r = client.post("/api/validate", json=ds)
    assert r.status_code == 200
    body = r.json()
    assert body["feasible"] is False
    overload = [e for e in body["errors"] if e["code"] == "faculty_overloaded"]
    assert overload and "Dr. Vikram Rao" in overload[0]["message"]


def test_generated_variant_shape(generated):
    assert len(generated["assignments"]) == 110
    assert generated["metrics"]["total_blocks"] == 110
    assert generated["metrics"]["score"] > 0
    assert generated["profile"] == "balanced"
    assert generated["status"] == "draft"
    # Internal dataset snapshot must not leak in API responses.
    assert "dataset" not in generated


def test_generated_schedule_listed_stored_and_verified(client, generated):
    sid = generated["id"]
    listed = client.get("/api/schedules").json()["schedules"]
    assert any(s["id"] == sid for s in listed)

    full = client.get(f"/api/schedules/{sid}")
    assert full.status_code == 200
    assert len(full.json()["assignments"]) == 110

    verified = client.get(f"/api/schedules/{sid}/verify").json()
    assert verified["valid"] is True
    assert verified["violations"] == []


def test_schedule_views_filter_by_resource(client, generated):
    sid = generated["id"]

    div = client.get(f"/api/schedules/{sid}/view", params={"by": "division", "id": "CSE-3A"}).json()
    assigns = div["assignments"]
    assert any(a["source"] == "core" and a["division_id"] == "CSE-3A" for a in assigns)
    assert not any(a["source"] == "core" and a["division_id"] not in (None, "CSE-3A") for a in assigns)
    assert sum(1 for a in assigns if a["source"] == "elective") == 6
    assert sum(1 for a in assigns if a["source"] == "fixed") == 1

    fac = client.get(f"/api/schedules/{sid}/view", params={"by": "faculty", "id": "F01"}).json()
    assert fac["assignments"] and all(a["faculty_id"] == "F01" for a in fac["assignments"])

    room = client.get(f"/api/schedules/{sid}/view", params={"by": "room", "id": "C-101"}).json()
    assert room["assignments"] and all(a["room_id"] == "C-101" for a in room["assignments"])

    basket = client.get(f"/api/schedules/{sid}/view", params={"by": "basket", "id": "MDC-1"}).json()
    assert len(basket["assignments"]) == 2
    assert all(a["basket_id"] == "MDC-1" for a in basket["assignments"])

    bad = client.get(f"/api/schedules/{sid}/view", params={"by": "nope", "id": "x"})
    assert bad.status_code == 400


def test_unknown_profile_rejected(client):
    r = client.post("/api/generate", json={"profiles": ["does-not-exist"], "time_limit": 0.5})
    assert r.status_code == 400


def test_empty_profile_list_rejected(client):
    r = client.post("/api/generate", json={"profiles": [], "time_limit": 0.5})
    assert r.status_code == 400
    assert "at least one profile" in r.json()["detail"]


def test_duplicate_profiles_rejected(client):
    r = client.post(
        "/api/generate",
        json={"profiles": ["balanced", "balanced"], "time_limit": 0.5},
    )
    assert r.status_code == 422


def test_unknown_profile_checked_before_infeasible_dataset(client):
    ds = client.get("/api/dataset").json()
    f07 = next(f for f in ds["faculty"] if f["id"] == "F07")
    f07["max_per_week"] = 4
    try:
        assert client.put("/api/dataset", json=ds).status_code == 200
        r = client.post(
            "/api/generate",
            json={"profiles": ["does-not-exist"], "time_limit": 0.5},
        )
        assert r.status_code == 400
    finally:
        assert client.post("/api/dataset/reset").status_code == 200


def test_dataset_rejects_structural_errors_without_saving(client):
    before = client.get("/api/dataset").json()
    ds = client.get("/api/dataset").json()
    ds["courses"][0]["faculty_id"] = "F999"
    r = client.put("/api/dataset", json=ds)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert "not saved" in detail["message"]
    assert any(e["code"] == "course_unknown_faculty" for e in detail["errors"])
    assert detail["feasibility"]["feasible"] is False
    assert client.get("/api/dataset").json() == before


def test_generate_rejects_invalid_pins_without_saving(client, generated):
    before = {s["id"] for s in client.get("/api/schedules").json()["schedules"]}
    cases = [
        ({"NOPE#s0": ["Mon", 1, "C-101"]}, "Unknown assignment id"),
        ({"FX-1": ["Mon", 1, "C-101"]}, "Cannot pin fixed class"),
        ({"CSE-3A-DBMS-LEC#s0": ["Tue", 0, "C-101"]}, "must be between 1 and 8"),
        ({"CSE-3A-DBMS-LEC#s0": ["Mon", 1, "NOPE-ROOM"]}, "unknown room"),
    ]
    for pins, fragment in cases:
        r = client.post(
            "/api/generate",
            json={"profiles": ["balanced"], "time_limit": 0.5, "pins": pins},
        )
        assert r.status_code == 422, r.text
        assert fragment in r.json()["detail"]["message"]
    after = {s["id"] for s in client.get("/api/schedules").json()["schedules"]}
    assert after == before


def test_infeasible_dataset_blocks_generation_then_reset(client):
    ds = client.get("/api/dataset").json()
    f07 = next(f for f in ds["faculty"] if f["id"] == "F07")
    f07["max_per_week"] = 4

    put = client.put("/api/dataset", json=ds)
    assert put.status_code == 200
    assert put.json()["saved"] is True
    assert put.json()["feasibility"]["feasible"] is False

    gen = client.post("/api/generate", json={"profiles": ["balanced"], "time_limit": 0.5})
    assert gen.status_code == 422

    reset = client.post("/api/dataset/reset")
    assert reset.status_code == 200
    assert reset.json()["feasibility"]["feasible"] is True
    assert client.post("/api/generate", json={"profiles": ["balanced"], "time_limit": 0.5, "store": False}).status_code == 200


def test_publish_and_delete(client, generated):
    r2 = client.post("/api/generate", json={"profiles": ["balanced"], "time_limit": 0.5})
    other = r2.json()["variants"][0]
    sid1, sid2 = generated["id"], other["id"]
    assert sid1 != sid2

    pub1 = client.post(f"/api/schedules/{sid1}/publish").json()
    assert pub1["status"] == "published"

    pub2 = client.post(f"/api/schedules/{sid2}/publish").json()
    assert pub2["status"] == "published"
    assert client.get(f"/api/schedules/{sid1}").json()["status"] == "draft"

    assert client.delete(f"/api/schedules/{sid2}").status_code == 200
    assert client.get(f"/api/schedules/{sid2}").status_code == 404
    assert client.delete(f"/api/schedules/{sid2}").status_code == 404


def test_move_into_conflict_is_rejected_with_violations(client, generated):
    sid = generated["id"]
    current = client.get(f"/api/schedules/{sid}").json()
    assignments = current["assignments"]
    a = next(x for x in assignments if x["id"] == "CSE-3A-DM-LEC#s0")
    b = next(
        x
        for x in assignments
        if x["source"] == "core"
        and x["room_id"] != a["room_id"]
        and (x["day"], x["period"]) != (a["day"], a["period"])
    )
    resp = client.post(
        f"/api/schedules/{sid}/move",
        json={
            "assignment_id": a["id"],
            "day": b["day"],
            "period": b["period"],
            "room_id": b["room_id"],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is False
    assert body["schedule"] is None
    assert len(body["violations"]) > 0
    # stored schedule untouched
    after = client.get(f"/api/schedules/{sid}").json()
    assert after["version"] == current["version"]


def _find_valid_move(ds, assignments):
    target = next(a for a in assignments if a.id == "CSE-3A-DM-LEC#s0")
    rooms = [r for r in ds.rooms if r.kind == "classroom"]
    room_names = {r.id: r.name for r in ds.rooms}
    for day in ds.grid.days:
        for period in range(1, ds.grid.periods_per_day + 1):
            if day == target.day and period == target.period:
                continue
            for room in rooms:
                copies = [x.model_copy(deep=True) for x in assignments]
                t2 = next(x for x in copies if x.id == target.id)
                t2.day, t2.period, t2.room_id, t2.room_name = day, period, room.id, room_names[room.id]
                if not verify_timetable(ds, copies):
                    return target.id, day, period, room.id
    raise AssertionError("no valid move found")


def test_move_valid_updates_schedule_version(client, generated):
    sid = generated["id"]
    ds = load_seed()
    current = client.get(f"/api/schedules/{sid}").json()
    assignments = [Assignment.model_validate(a) for a in current["assignments"]]
    aid, day, period, room_id = _find_valid_move(ds, assignments)

    resp = client.post(
        f"/api/schedules/{sid}/move",
        json={"assignment_id": aid, "day": day, "period": period, "room_id": room_id},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is True
    sched = body["schedule"]
    assert sched["version"] == current["version"] + 1
    moved = next(a for a in sched["assignments"] if a["id"] == aid)
    assert (moved["day"], moved["period"], moved["room_id"]) == (day, period, room_id)
    assert client.get(f"/api/schedules/{sid}/verify").json()["valid"] is True


def test_move_with_resolve_pins_and_reschedules(client, generated):
    sid = generated["id"]
    ds = load_seed()
    aid = "CSE-3A-OS-LEC#s0"
    placements = greedy_schedule(ds, seeds=range(20))
    day_idx, start, room = placements[aid]
    day = ds.grid.days[day_idx]

    before = client.get(f"/api/schedules/{sid}").json()
    resp = client.post(
        f"/api/schedules/{sid}/move",
        json={
            "assignment_id": aid,
            "day": day,
            "period": start,
            "room_id": room,
            "resolve": True,
            "time_limit": 1.0,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["valid"] is True
    sched = body["schedule"]
    assert sched["version"] == before["version"] + 1
    pinned = next(a for a in sched["assignments"] if a["id"] == aid)
    assert (pinned["day"], pinned["period"], pinned["room_id"]) == (day, start, room)
    assert client.get(f"/api/schedules/{sid}/verify").json()["valid"] is True


def test_move_without_room_picks_a_valid_room(client, generated):
    """Omitted room_id lets the server choose the first valid room in one request."""
    sid = generated["id"]
    ds = load_seed()
    current = client.get(f"/api/schedules/{sid}").json()
    assignments = [Assignment.model_validate(a) for a in current["assignments"]]
    aid, day, period, _room = _find_valid_move(ds, assignments)

    resp = client.post(
        f"/api/schedules/{sid}/move",
        json={"assignment_id": aid, "day": day, "period": period},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["valid"] is True
    sched = body["schedule"]
    assert sched["version"] == current["version"] + 1
    moved = next(a for a in sched["assignments"] if a["id"] == aid)
    assert (moved["day"], moved["period"]) == (day, period)
    assert moved["room_id"]
    assert client.get(f"/api/schedules/{sid}/verify").json()["valid"] is True


def test_move_without_room_reports_conflicts_when_no_room_works(client, generated):
    sid = generated["id"]
    current = client.get(f"/api/schedules/{sid}").json()
    target = next(a for a in current["assignments"] if a["id"] == "CSE-3A-DM-LEC#s0")
    other = next(
        a
        for a in current["assignments"]
        if a["source"] == "core"
        and a["division_id"] == "CSE-3A"
        and a["id"] != target["id"]
        and (a["day"], a["period"]) != (target["day"], target["period"])
    )
    resp = client.post(
        f"/api/schedules/{sid}/move",
        json={"assignment_id": target["id"], "day": other["day"], "period": other["period"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is False
    assert body["schedule"] is None
    assert body["violations"]
    after = client.get(f"/api/schedules/{sid}").json()
    assert after["version"] == current["version"]
    assert after["assignments"] == current["assignments"]


def test_move_keeps_schedule_name_and_published_status(client, generated):
    """Published timetables stay live through edits and rollback; names survive resolve."""
    r = client.post("/api/generate", json={"profiles": ["balanced"], "time_limit": 1.0})
    assert r.status_code == 200, r.text
    sid = r.json()["variants"][0]["id"]
    try:
        tt = storage.get_schedule(sid)
        assert tt is not None
        tt.name = "Custom Published Timetable"
        storage.save_schedule(tt)
        pub = client.post(f"/api/schedules/{sid}/publish")
        assert pub.status_code == 200, pub.text
        assert pub.json()["status"] == "published"

        ds = load_seed()
        current = client.get(f"/api/schedules/{sid}").json()
        assignments = [Assignment.model_validate(a) for a in current["assignments"]]
        aid, day, period, _room = _find_valid_move(ds, assignments)
        moved = client.post(
            f"/api/schedules/{sid}/move",
            json={"assignment_id": aid, "day": day, "period": period},
        )
        assert moved.status_code == 200, moved.text
        moved_body = moved.json()
        assert moved_body["valid"] is True
        assert moved_body["schedule"]["status"] == "published"
        assert moved_body["schedule"]["name"] == "Custom Published Timetable"
        assert client.get("/api/student/timetable").status_code == 200
        version_after_move = moved_body["schedule"]["version"]

        # resolve mode pins one class and re-solves the rest
        os_aid = "CSE-3A-OS-LEC#s0"
        placements = greedy_schedule(ds, seeds=range(20))
        day_idx, start, room = placements[os_aid]
        resolved = client.post(
            f"/api/schedules/{sid}/move",
            json={
                "assignment_id": os_aid,
                "day": ds.grid.days[day_idx],
                "period": start,
                "room_id": room,
                "resolve": True,
                "time_limit": 1.0,
            },
        )
        assert resolved.status_code == 200, resolved.text
        resolved_body = resolved.json()
        assert resolved_body["valid"] is True
        assert resolved_body["schedule"]["status"] == "published"
        assert resolved_body["schedule"]["name"] == "Custom Published Timetable"
        assert resolved_body["schedule"]["version"] == version_after_move + 1
        assert client.get("/api/student/timetable").status_code == 200

        # rolling back a live timetable keeps it live
        current_version = resolved_body["schedule"]["version"]
        rolled = client.post(f"/api/schedules/{sid}/rollback/1")
        assert rolled.status_code == 200, rolled.text
        rolled_body = rolled.json()
        assert rolled_body["status"] == "published"
        assert rolled_body["version"] == current_version + 1
        assert client.get("/api/student/timetable").status_code == 200
        assert client.get(f"/api/schedules/{sid}/verify").json()["valid"] is True
    finally:
        storage.delete_schedule(sid)


def test_move_fixed_class_rejected(client, generated):
    sid = generated["id"]
    resp = client.post(
        f"/api/schedules/{sid}/move",
        json={"assignment_id": "FX-1", "day": "Tue", "period": 2, "room_id": "C-101"},
    )
    assert resp.status_code == 400


def test_exports_xlsx_and_csv(client, generated):
    sid = generated["id"]
    xlsx = client.get(f"/api/schedules/{sid}/export.xlsx")
    assert xlsx.status_code == 200
    assert xlsx.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert xlsx.content[:2] == b"PK"
    assert len(xlsx.content) > 5000

    csv = client.get(f"/api/schedules/{sid}/export.csv")
    assert csv.status_code == 200
    text = csv.text
    assert text.startswith("id,day,period,duration,subject,kind")
    assert "CSE-3A-DBMS-LEC#s0" in text


def test_where_can_this_go_endpoint(client, generated):
    from urllib.parse import quote

    sid = generated["id"]
    aid = "CSE-3A-DM-LEC#s0"
    r = client.get(f"/api/schedules/{sid}/where-can-this-go/{quote(aid, safe='')}")
    assert r.status_code == 200
    body = r.json()
    assert body["assignment_id"] == aid
    assert isinstance(body["placements"], list) and len(body["placements"]) > 0
    p = body["placements"][0]
    assert set(p.keys()) >= {"day", "period", "room_id", "room_name"}

    missing = client.get(f"/api/schedules/{sid}/where-can-this-go/{quote('NOPE#s0', safe='')}")
    assert missing.status_code == 404

    fixed = client.get(f"/api/schedules/{sid}/where-can-this-go/FX-1")
    assert fixed.status_code == 200
    assert fixed.json()["placements"] == []


def test_substitutes_endpoint(client, generated):
    sid = generated["id"]
    current = client.get(f"/api/schedules/{sid}").json()
    target = next(a for a in current["assignments"] if a["source"] == "core")
    r = client.get(
        f"/api/schedules/{sid}/substitutes",
        params={"faculty_id": target["faculty_id"], "day": target["day"], "period": target["period"]},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["assignment_id"] == target["id"]
    assert body["faculty_id"] == target["faculty_id"]
    assert isinstance(body["candidates"], list)
    for cand in body["candidates"]:
        assert cand["faculty_id"] != target["faculty_id"]
        assert cand["reasons"]
        assert cand["weekly_load"] <= cand["max_per_week"]

    missing = client.get(
        f"/api/schedules/{sid}/substitutes",
        params={"faculty_id": "NOPE", "day": "Mon", "period": 1},
    )
    assert missing.status_code == 404


def test_schedule_uses_dataset_snapshot_after_active_dataset_edit(client, generated):
    sid = generated["id"]
    ds = client.get("/api/dataset").json()
    current = client.get(f"/api/schedules/{sid}").json()
    target = next(
        a for a in current["assignments"] if a["source"] == "core" and a["faculty_id"]
    )
    fac = next(f for f in ds["faculty"] if f["id"] == target["faculty_id"])
    fac["unavailable"].append({"day": target["day"], "period": target["period"]})

    saved = client.put("/api/dataset", json=ds)
    assert saved.status_code == 200
    try:
        # The old schedule is pinned to the dataset it was generated from, so
        # the new unavailability must not make it invalid.
        verified = client.get(f"/api/schedules/{sid}/verify").json()
        assert verified["valid"] is True
        assert verified["violations"] == []
        from urllib.parse import quote

        placements = client.get(
            f"/api/schedules/{sid}/where-can-this-go/{quote(target['id'], safe='')}"
        ).json()["placements"]
        assert isinstance(placements, list)
        assert client.get(f"/api/schedules/{sid}/export.xlsx").status_code == 200
    finally:
        assert client.post("/api/dataset/reset").status_code == 200


def _valid_timetable_payload(client, sid: str) -> Timetable:
    data = client.get(f"/api/schedules/{sid}").json()
    tt = Timetable.model_validate(data)
    tt.dataset = load_seed()
    return tt


def test_publish_rejects_invalid_schedule(client, generated):
    base = _valid_timetable_payload(client, generated["id"])
    bad = base.model_copy(deep=True)
    bad.id = "invalid-publish"
    bad.version = 1
    bad.status = "draft"
    bad.assignments[0].day = "Notaday"
    storage.save_schedule(bad)
    try:
        r = client.post("/api/schedules/invalid-publish/publish")
        assert r.status_code == 422
        detail = r.json()["detail"]
        assert "Cannot publish an invalid timetable" in detail["message"]
        assert detail["violations"]
        stored = client.get("/api/schedules/invalid-publish").json()
        assert stored["status"] == "draft"
    finally:
        storage.delete_schedule("invalid-publish")


def test_rollback_rejects_invalid_version(client, generated):
    base = _valid_timetable_payload(client, generated["id"])
    bad_v1 = base.model_copy(deep=True)
    bad_v1.id = "rollback-bad"
    bad_v1.version = 1
    bad_v1.status = "draft"
    bad_v1.assignments[0].day = "Notaday"
    storage.save_schedule(bad_v1)

    good_v2 = base.model_copy(deep=True)
    good_v2.id = "rollback-bad"
    good_v2.version = 2
    good_v2.status = "draft"
    storage.save_schedule(good_v2)
    try:
        r = client.post("/api/schedules/rollback-bad/rollback/1")
        assert r.status_code == 422
        detail = r.json()["detail"]
        assert "Cannot restore an invalid timetable" in detail["message"]
        assert detail["violations"]
        stored = client.get("/api/schedules/rollback-bad").json()
        assert stored["version"] == 2
        assert stored["status"] == "draft"
        assert client.get("/api/schedules/rollback-bad/verify").json()["valid"] is True
    finally:
        storage.delete_schedule("rollback-bad")


def test_generate_failure_does_not_partially_save(client, generated, monkeypatch):
    import app.api as api_module
    from app.solver import SolverError, TimetableSolver as RealSolver

    before = {s["id"] for s in client.get("/api/schedules").json()["schedules"]}
    calls = {"n": 0}

    class FailingSecondVariant:
        def __init__(self, *args, **kwargs):
            self._args = args
            self._kwargs = kwargs

        def solve(self, pins=None):
            calls["n"] += 1
            if calls["n"] == 2:
                raise SolverError("simulated failure on second profile")
            return RealSolver(*self._args, **self._kwargs).solve(pins=pins)

    monkeypatch.setattr(api_module, "TimetableSolver", FailingSecondVariant)
    r = client.post(
        "/api/generate",
        json={"profiles": ["balanced", "student-comfort"], "time_limit": 0.5},
    )
    assert r.status_code == 422
    assert "simulated failure" in r.json()["detail"]["message"]
    after = {s["id"] for s in client.get("/api/schedules").json()["schedules"]}
    assert after == before


def test_storage_maintenance_endpoint(client):
    r = client.post(
        "/api/maintenance/storage", json={"keep": 1000, "vacuum": False}
    )
    assert r.status_code == 200, r.text
    report = r.json()
    assert report["integrity"] == "ok"
    assert report["vacuumed"] is False
    assert report["keep"] == 1000
    assert report["orphaned_versions"] == 0
    assert report["schedules"] >= 1
    assert "versions" in report

    bad = client.post("/api/maintenance/storage", json={"keep": 0})
    assert bad.status_code == 422
