"""Tests for the faculty substitute suggestion engine."""

import pytest

from app.dataset import load_seed
from app.solver import TimetableSolver
from app.substitutes import suggest_substitutes


@pytest.fixture(scope="module")
def ds():
    return load_seed()


@pytest.fixture(scope="module")
def timetable(ds):
    return TimetableSolver(ds, profile="balanced", time_limit=1.0, random_seed=42).solve()


def _free_at(assignments, faculty_id, day, period, duration):
    end = period + duration - 1
    for a in assignments:
        if a.faculty_id != faculty_id or a.day != day:
            continue
        if a.period <= end and period <= a.period + a.duration - 1:
            return False
    return True


def test_returns_qualified_free_candidates(ds, timetable):
    target = next(
        a for a in timetable.assignments if a.source == "core" and a.kind == "lecture"
    )
    result = suggest_substitutes(
        ds, timetable.assignments, target.faculty_id, target.day, target.period
    )
    assert result is not None
    assert result["assignment_id"] == target.id
    assert result["faculty_id"] == target.faculty_id
    assert len(result["candidates"]) > 0
    for cand in result["candidates"]:
        assert cand["faculty_id"] != target.faculty_id
        assert cand["reasons"], "only qualified candidates are returned"
        assert _free_at(
            timetable.assignments,
            cand["faculty_id"],
            target.day,
            target.period,
            target.duration,
        )
        assert cand["weekly_load"] + target.duration <= cand["max_per_week"]
        assert cand["daily_load"] + target.duration <= cand["daily_limit"]


def test_candidates_respect_availability_windows(ds, timetable):
    # Find any class where F15 (unavailable all Saturday) is free and see
    # that F15 never appears as a substitute for a Saturday class.
    for target in timetable.assignments:
        if target.source == "core" and target.day == "Sat":
            result = suggest_substitutes(
                ds, timetable.assignments, target.faculty_id, target.day, target.period
            )
            if result:
                assert all(c["faculty_id"] != "F15" for c in result["candidates"])
            return


def test_unknown_class_returns_none(ds, timetable):
    f01_slots = {
        (a.day, a.period) for a in timetable.assignments if a.faculty_id == "F01"
    }
    for day in ds.grid.days:
        for period in range(1, ds.grid.periods_per_day + 1):
            if (day, period) not in f01_slots:
                assert suggest_substitutes(ds, timetable.assignments, "F01", day, period) is None
                return
    assert suggest_substitutes(ds, timetable.assignments, "NOPE", "Mon", 1) is None


def test_fixed_class_is_not_substitutable(ds, timetable):
    fx = next(a for a in timetable.assignments if a.source == "fixed")
    result = suggest_substitutes(ds, timetable.assignments, fx.faculty_id, fx.day, fx.period)
    # a fixed class can never be the substitute target
    assert result is None or result["assignment_id"] != fx.id
