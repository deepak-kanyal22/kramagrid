"""Unit tests for scorer metrics and gap/consecutive counting."""

from app.scorer import compute_metrics, count_consecutive_breaches, count_holes
from app.verifier import expected_blocks


def slot(ds, day_index, period):
    return day_index * ds.grid.periods_per_day + (period - 1)


def test_count_holes_no_gap_when_consecutive(seed_ds):
    occupied = {slot(seed_ds, 0, p) for p in (1, 2, 3, 4)}
    assert count_holes(occupied, seed_ds) == 0


def test_count_holes_single_gap(seed_ds):
    occupied = {slot(seed_ds, 0, 1), slot(seed_ds, 0, 3)}
    assert count_holes(occupied, seed_ds) == 1


def test_count_holes_double_gap(seed_ds):
    occupied = {slot(seed_ds, 0, 1), slot(seed_ds, 0, 4)}
    assert count_holes(occupied, seed_ds) == 2


def test_lunch_break_is_not_a_gap(seed_ds):
    # period 4 (morning) and period 5 (afternoon) are separated by lunch
    occupied = {slot(seed_ds, 0, 4), slot(seed_ds, 0, 5)}
    assert count_holes(occupied, seed_ds) == 0


def test_days_are_counted_independently(seed_ds):
    occupied = {slot(seed_ds, 0, 1), slot(seed_ds, 1, 4)}
    assert count_holes(occupied, seed_ds) == 0


def test_consecutive_breach_detected(seed_ds):
    limit = seed_ds.constraints.max_consecutive_periods  # 3
    occupied = {slot(seed_ds, 0, p) for p in (1, 2, 3, 4)}
    assert count_consecutive_breaches(occupied, seed_ds, limit) == 1


def test_no_breach_within_limit(seed_ds):
    limit = seed_ds.constraints.max_consecutive_periods
    occupied = {slot(seed_ds, 0, p) for p in (1, 2, 3)}
    assert count_consecutive_breaches(occupied, seed_ds, limit) == 0


def test_consecutive_breach_per_block(seed_ds):
    limit = seed_ds.constraints.max_consecutive_periods
    morning = {slot(seed_ds, 0, p) for p in (1, 2, 3, 4)}
    afternoon = {slot(seed_ds, 0, p) for p in (5, 6, 7, 8)}
    assert count_consecutive_breaches(morning | afternoon, seed_ds, limit) == 2


def test_metrics_on_valid_timetable(seed_ds, solved_balanced):
    m = compute_metrics(seed_ds, solved_balanced.assignments)
    assert m.total_blocks == 110
    assert m.teaching_periods == 142
    assert 0 < m.rooms_used <= len(seed_ds.rooms)
    assert m.student_gaps >= 0
    assert m.faculty_gaps >= 0
    assert m.late_periods >= 0
    assert 0 <= m.room_utilization_pct <= 100
    assert 0 <= m.campus_utilization_pct <= 100
    assert 0 < m.active_days_avg <= len(seed_ds.grid.days)
    assert m.faculty_load_spread >= 0
    assert 0 < m.score <= 100


def test_metrics_match_expected_block_count(seed_ds, solved_balanced):
    assert len(solved_balanced.assignments) == len(expected_blocks(seed_ds))
    assert solved_balanced.metrics is not None
    assert solved_balanced.metrics.total_blocks == len(solved_balanced.assignments)
