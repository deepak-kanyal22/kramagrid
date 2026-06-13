"""Tests for the profile-aware greedy warm-start heuristic."""

import pytest

from app.heuristic import greedy_schedule
from app.solver import PROFILES, assignments_from_placements
from app.verifier import expected_blocks, verify_timetable


def test_greedy_covers_every_non_fixed_block(seed_ds):
    placements = greedy_schedule(seed_ds, seeds=range(20))
    expected = set(expected_blocks(seed_ds).keys())
    fixed_ids = {fx.id for fx in seed_ds.fixed_classes}
    assert set(placements.keys()) == expected - fixed_ids


def test_greedy_placements_form_a_valid_timetable(seed_ds):
    placements = greedy_schedule(seed_ds, seeds=range(20))
    assignments = assignments_from_placements(seed_ds, placements)
    assert verify_timetable(seed_ds, assignments) == []


def test_greedy_is_deterministic_with_same_seed(seed_ds):
    a = greedy_schedule(seed_ds, seeds=[7])
    b = greedy_schedule(seed_ds, seeds=[7])
    assert a == b


def test_greedy_respects_pins(seed_ds):
    base = greedy_schedule(seed_ds, seeds=range(20))
    aid = "CSE-3A-DBMS-LEC#s0"
    pinned = greedy_schedule(seed_ds, seeds=range(20), pins={aid: base[aid]})
    assert pinned[aid] == base[aid]
    assignments = assignments_from_placements(seed_ds, pinned)
    assert verify_timetable(seed_ds, assignments) == []


def test_greedy_rejects_impossible_pin(seed_ds):
    base = greedy_schedule(seed_ds, seeds=range(20))
    aid = "CSE-3A-DBMS-LEC#s0"
    day_idx, start, _room = base[aid]
    # a lecture cannot be pinned into a lab room; all attempts must fail
    with pytest.raises(RuntimeError):
        greedy_schedule(seed_ds, seeds=range(5), pins={aid: (day_idx, start, "L-101")})


def test_profile_weights_change_the_schedule(seed_ds):
    comfort = greedy_schedule(seed_ds, seeds=range(20), weights=PROFILES["student-comfort"])
    util = greedy_schedule(seed_ds, seeds=range(20), weights=PROFILES["utilization"])
    assert comfort != util
    for placements in (comfort, util):
        assignments = assignments_from_placements(seed_ds, placements)
        assert verify_timetable(seed_ds, assignments) == []
