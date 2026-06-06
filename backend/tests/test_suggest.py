"""Tests for the feasible placement finder ("where can this go?")."""

import pytest

from app.dataset import load_seed
from app.solver import TimetableSolver
from app.suggest import find_valid_placements
from app.verifier import verify_timetable


@pytest.fixture(scope="module")
def ds():
    return load_seed()


@pytest.fixture(scope="module")
def timetable(ds):
    return TimetableSolver(ds, profile="balanced", time_limit=1.0, random_seed=42).solve()


def test_returns_valid_placements_that_verify_clean(ds, timetable):
    aid = "CSE-3A-DM-LEC#s0"
    placements = find_valid_placements(ds, timetable.assignments, aid)
    assert len(placements) > 0
    # spot check: applying any suggested placement yields a valid timetable
    for p in placements[:5]:
        copies = [a.model_copy(deep=True) for a in timetable.assignments]
        target = next(a for a in copies if a.id == aid)
        target.day, target.period = p["day"], p["period"]
        target.room_id, target.room_name = p["room_id"], p["room_name"]
        assert verify_timetable(ds, copies) == []


def test_current_placement_not_suggested(ds, timetable):
    aid = "CSE-3A-DM-LEC#s0"
    target = next(a for a in timetable.assignments if a.id == aid)
    placements = find_valid_placements(ds, timetable.assignments, aid)
    assert all(
        (p["day"], p["period"], p["room_id"]) != (target.day, target.period, target.room_id)
        for p in placements
    )


def test_room_kind_respected_for_labs(ds, timetable):
    lab = next(
        a for a in timetable.assignments if a.source == "core" and a.kind == "lab"
    )
    placements = find_valid_placements(ds, timetable.assignments, lab.id)
    assert placements, "a lab should have at least some valid slots"
    lab_rooms = {r.id for r in ds.rooms if r.kind == "lab"}
    assert all(p["room_id"] in lab_rooms for p in placements)


def test_fixed_class_returns_no_placements(ds, timetable):
    assert find_valid_placements(ds, timetable.assignments, "FX-1") == []


def test_unknown_id_returns_empty(ds, timetable):
    assert find_valid_placements(ds, timetable.assignments, "NOPE#s0") == []


def test_elective_option_suggestions_keep_basket_concurrent(ds, timetable):
    option = next(a for a in timetable.assignments if a.source == "elective")
    placements = find_valid_placements(ds, timetable.assignments, option.id)
    assert placements
    p = placements[0]
    copies = [a.model_copy(deep=True) for a in timetable.assignments]
    siblings = [
        a
        for a in copies
        if a.source == "elective"
        and a.basket_id == option.basket_id
        and a.session_index == option.session_index
    ]
    for a in siblings:
        a.day, a.period = p["day"], p["period"]
    target = next(a for a in copies if a.id == option.id)
    target.room_id, target.room_name = p["room_id"], p["room_name"]
    assert verify_timetable(ds, copies) == []
