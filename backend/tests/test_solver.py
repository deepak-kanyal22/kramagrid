"""Tests for the CP-SAT solver, heuristic warm start and variants."""

import pytest

from app.dataset import load_seed
from app.heuristic import greedy_schedule
from app.models import CollegeDataset
from app.solver import SolverError, TimetableSolver, solve_variants
from app.verifier import expected_blocks, verify_timetable


@pytest.fixture(scope="module")
def ds() -> CollegeDataset:
    return load_seed()


@pytest.fixture(scope="module")
def balanced(ds):
    return TimetableSolver(ds, profile="balanced", time_limit=1.0, random_seed=42).solve()


def test_schedule_contains_every_required_block(ds, balanced):
    expected = set(expected_blocks(ds).keys())
    actual = {a.id for a in balanced.assignments}
    assert actual == expected
    assert len(balanced.assignments) == len(expected) == 110


def test_balanced_schedule_has_zero_violations(ds, balanced):
    violations = verify_timetable(ds, balanced.assignments)
    assert violations == [], [v.message for v in violations]


def test_metrics_present_and_reasonable(balanced):
    m = balanced.metrics
    assert m is not None
    assert m.total_blocks == 110
    assert m.teaching_periods == 142
    assert m.rooms_used > 0
    assert 0 < m.room_utilization_pct <= 100
    assert m.score > 0


def test_elective_basket_options_run_concurrently(ds, balanced):
    by_basket = {}
    for a in balanced.assignments:
        if a.source == "elective":
            by_basket.setdefault((a.basket_id, a.session_index), set()).add((a.day, a.period))
    assert by_basket, "expected elective sessions"
    for key, times in by_basket.items():
        assert len(times) == 1, f"basket {key} options not concurrent: {times}"


def test_labs_are_two_periods_and_never_cross_lunch(ds, balanced):
    lunch = ds.grid.lunch_after
    P = ds.grid.periods_per_day
    labs = [a for a in balanced.assignments if a.source == "core" and a.kind == "lab"]
    assert len(labs) == 32
    for lab in labs:
        assert lab.duration == 2
        assert lab.period + lab.duration - 1 <= P
        assert not (lab.period <= lunch < lab.period + lab.duration - 1), lab.id


def test_fixed_classes_are_present(ds, balanced):
    fixed = {a.id for a in balanced.assignments if a.source == "fixed"}
    assert fixed == {"FX-1", "FX-2"}


def test_three_profiles_produce_valid_variants(ds):
    variants = solve_variants(ds, time_limit=1.0, random_seed=42)
    assert [v.profile for v in variants] == ["balanced", "student-comfort", "utilization"]
    for v in variants:
        violations = verify_timetable(ds, v.assignments)
        assert violations == [], f"{v.profile}: {[x.message for x in violations]}"
        assert v.metrics is not None and v.metrics.score > 0


def test_utilization_variant_keeps_rooms_low(ds):
    variants = solve_variants(ds, time_limit=1.5, random_seed=42)
    util = next(v for v in variants if v.profile == "utilization")
    assert util.metrics.rooms_used <= 6


def test_heuristic_schedule_covers_all_blocks(ds):
    placements = greedy_schedule(ds, seeds=range(20))
    expected = set(expected_blocks(ds).keys())
    fixed_ids = {fx.id for fx in ds.fixed_classes}
    # fixed classes are not part of greedy placements
    assert set(placements.keys()) == expected - fixed_ids


def test_solver_raises_when_faculty_fully_blocked(ds):
    from app.models import UnavailableSlot

    bad = ds.model_copy(deep=True)
    f15 = next(f for f in bad.faculty if f.id == "F15")
    f15.unavailable = [
        UnavailableSlot(day=d, period=p)
        for d in bad.grid.days
        for p in range(1, bad.grid.periods_per_day + 1)
    ]
    with pytest.raises(SolverError):
        TimetableSolver(bad, profile="balanced", time_limit=1.0).solve()


def test_pins_lock_a_placement(ds):
    placements = greedy_schedule(ds, seeds=range(20))
    block_id = "CSE-3A-DBMS-LEC#s0"
    day_idx, start, room = placements[block_id]
    pin_day = ds.grid.days[day_idx]
    pinned = TimetableSolver(ds, profile="balanced", time_limit=1.0).solve(
        pins={block_id: (pin_day, start, room)}
    )
    placed = next(a for a in pinned.assignments if a.id == block_id)
    assert (placed.day, placed.period, placed.room_id) == (pin_day, start, room)
    assert verify_timetable(ds, pinned.assignments) == []


def test_solver_rejects_invalid_pins(ds):
    solver = TimetableSolver(ds, profile="balanced", time_limit=0.5)
    with pytest.raises(SolverError, match="Unknown assignment id"):
        solver.solve(pins={"NOPE#s0": ("Mon", 1, "C-101")})
    with pytest.raises(SolverError, match="Cannot pin fixed class"):
        solver.solve(pins={"FX-1": ("Mon", 1, "C-101")})
    # Period 0 used to wrap onto the previous day when computing the slot.
    with pytest.raises(SolverError, match="must be between 1 and 8"):
        solver.solve(pins={"CSE-3A-DBMS-LEC#s0": ("Tue", 0, "C-101")})
    with pytest.raises(SolverError, match="unknown room"):
        solver.solve(pins={"CSE-3A-DBMS-LEC#s0": ("Mon", 1, "NOPE-ROOM")})
