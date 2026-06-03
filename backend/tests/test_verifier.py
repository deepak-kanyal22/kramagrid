"""Tests for the independent verifier: it must catch every planted violation."""

from copy import deepcopy

import pytest

from app.dataset import load_seed
from app.models import Assignment
from app.solver import TimetableSolver
from app.verifier import expected_blocks, verify_timetable


@pytest.fixture(scope="module")
def ds():
    return load_seed()


@pytest.fixture(scope="module")
def timetable(ds):
    return TimetableSolver(ds, profile="balanced", time_limit=1.0, random_seed=7).solve()


def codes(violations):
    return {v.code for v in violations}


def mutated(timetable):
    return [a.model_copy(deep=True) for a in timetable.assignments]


def find(assignments, predicate):
    return next(a for a in assignments if predicate(a))


def test_clean_timetable_passes(ds, timetable):
    assert verify_timetable(ds, timetable.assignments) == []


def test_missing_assignment_detected(ds, timetable):
    assignments = mutated(timetable)
    assignments.pop(0)
    assert "missing_assignment" in codes(verify_timetable(ds, assignments))


def test_duplicate_assignment_detected(ds, timetable):
    assignments = mutated(timetable)
    assignments.append(assignments[0].model_copy())
    assert "duplicate_assignment" in codes(verify_timetable(ds, assignments))


def test_unknown_assignment_detected(ds, timetable):
    assignments = mutated(timetable)
    bogus = assignments[0].model_copy()
    bogus.id = "NOT-A-REAL-BLOCK"
    assignments.append(bogus)
    assert "unknown_assignment" in codes(verify_timetable(ds, assignments))


def test_room_clash_detected(ds, timetable):
    assignments = mutated(timetable)
    a, b = assignments[0], assignments[5]
    b.day, b.period, b.room_id = a.day, a.period, a.room_id
    assert "room_clash" in codes(verify_timetable(ds, assignments))


def test_faculty_clash_detected(ds, timetable):
    assignments = mutated(timetable)
    first = find(assignments, lambda x: x.source == "core" and x.faculty_id)
    second = find(
        assignments,
        lambda x: x.source == "core"
        and x.faculty_id == first.faculty_id
        and x.id != first.id,
    )
    second.day, second.period = first.day, first.period
    assert "faculty_clash" in codes(verify_timetable(ds, assignments))


def test_faculty_unavailable_detected(ds, timetable):
    assignments = mutated(timetable)
    # F15 (Ritu Bansal) is unavailable all day Saturday
    ritu = find(assignments, lambda x: x.faculty_id == "F15" and x.source == "core")
    ritu.day, ritu.period = "Sat", 1
    assert "faculty_unavailable" in codes(verify_timetable(ds, assignments))


def test_spans_lunch_detected(ds, timetable):
    assignments = mutated(timetable)
    lab = find(assignments, lambda x: x.source == "core" and x.kind == "lab")
    lab.period = ds.grid.lunch_after  # 2-period lab starting at period 4 crosses lunch
    assert "spans_lunch" in codes(verify_timetable(ds, assignments))


def test_room_kind_mismatch_detected(ds, timetable):
    assignments = mutated(timetable)
    lecture = find(assignments, lambda x: x.source == "core" and x.kind == "lecture")
    lecture.room_id = "L-101"  # a lab for a lecture
    assert "room_kind_mismatch" in codes(verify_timetable(ds, assignments))


def test_room_capacity_detected(ds, timetable):
    small = deepcopy(ds)
    for room in small.rooms:
        if room.kind == "classroom":
            room.capacity = 10
    assert "room_capacity" in codes(verify_timetable(small, timetable.assignments))


def test_room_tag_detected(ds, timetable):
    assignments = mutated(timetable)
    exp = expected_blocks(ds)
    lab = find(assignments, lambda x: x.source == "core" and x.kind == "lab")
    needed_tag = exp[lab.id]["room_tag"]
    wrong_room = next(r for r in ds.rooms if r.kind == "lab" and needed_tag not in r.tags)
    lab.room_id = wrong_room.id
    assert "room_tag_mismatch" in codes(verify_timetable(ds, assignments))


def test_basket_concurrency_detected(ds, timetable):
    assignments = mutated(timetable)
    option = find(assignments, lambda x: x.source == "elective")
    other = find(
        assignments,
        lambda x: x.source == "elective"
        and x.basket_id == option.basket_id
        and x.id != option.id,
    )
    assert other.day == option.day and other.period == option.period
    option.day = next(d for d in ds.grid.days if d != other.day)
    assert "basket_not_concurrent" in codes(verify_timetable(ds, assignments))


def test_student_clash_detected(ds, timetable):
    assignments = mutated(timetable)
    lecture = find(
        assignments, lambda x: x.source == "core" and x.kind == "lecture" and x.batch is None
    )
    same_div_lab = find(
        assignments,
        lambda x: x.source == "core"
        and x.kind == "lab"
        and x.division_id == lecture.division_id
        and x.id != lecture.id,
    )
    # move one batch lab onto the division lecture slot
    same_div_lab.day, same_div_lab.period = lecture.day, lecture.period
    assert "student_clash" in codes(verify_timetable(ds, assignments))


def test_faculty_weekly_limit_detected(ds, timetable):
    tight = deepcopy(ds)
    for f in tight.faculty:
        f.max_per_week = 1
    assert "faculty_weekly_limit" in codes(verify_timetable(tight, timetable.assignments))


def test_fixed_class_move_detected(ds, timetable):
    assignments = mutated(timetable)
    fx = find(assignments, lambda x: x.id == "FX-1")
    fx.period = 2
    assert "fixed_mismatch" in codes(verify_timetable(ds, assignments))


def test_course_same_day_detected(ds, timetable):
    assignments = mutated(timetable)
    first = find(assignments, lambda x: x.id == "CSE-3A-DBMS-LEC#s0")
    second = find(assignments, lambda x: x.id == "CSE-3A-DBMS-LEC#s1")
    second.day = first.day
    second.period = first.period + 1  # different slot, same day -> rule breach
    assert "course_same_day" in codes(verify_timetable(ds, assignments))
