"""Timetable metrics and scoring.

Completely independent from the solver: metrics are recomputed from the
final assignments, so the dashboard never trusts the optimizer's own word.
"""

from __future__ import annotations

from collections import defaultdict

from .models import Assignment, CollegeDataset, ScheduleMetrics
from .roster import (
    assignment_divisions,
    assignment_student_groups,
    student_groups,
    teaching_blocks,
)


def _occupied_slots(a: Assignment, days: list[str], P: int) -> list[int]:
    """Absolute slot indices (day_index * P + period - 1) covered by a block."""
    day_index = days.index(a.day)
    base = day_index * P + (a.period - 1)
    return [base + o for o in range(a.duration)]


def count_holes(occupied: set[int], ds: CollegeDataset) -> int:
    """Count idle periods between classes inside each teaching block."""
    P = ds.grid.periods_per_day
    holes = 0
    for day_index in range(len(ds.grid.days)):
        base = day_index * P
        for block in teaching_blocks(ds):
            busy = [base + (p - 1) for p in block if base + (p - 1) in occupied]
            if len(busy) >= 2:
                holes += (busy[-1] - busy[0] + 1) - len(busy)
    return holes


def count_consecutive_breaches(occupied: set[int], ds: CollegeDataset, limit: int) -> int:
    """Count windows of (limit + 1) back-to-back busy periods inside a block."""
    P = ds.grid.periods_per_day
    window = limit + 1
    breaches = 0
    for day_index in range(len(ds.grid.days)):
        base = day_index * P
        for block in teaching_blocks(ds):
            if len(block) < window:
                continue
            slots = [base + (p - 1) for p in block]
            for start in range(0, len(slots) - window + 1):
                chunk = slots[start : start + window]
                if all(s in occupied for s in chunk):
                    breaches += 1
    return breaches


def compute_metrics(ds: CollegeDataset, assignments: list[Assignment]) -> ScheduleMetrics:
    days = ds.grid.days
    P = ds.grid.periods_per_day
    D = len(days)
    slots_per_week = D * P
    rooms_by_id = {r.id: r for r in ds.rooms}

    # --- student calendars ------------------------------------------------
    student_occ: dict[str, set[int]] = defaultdict(set)
    for a in assignments:
        slots = _occupied_slots(a, days, P)
        for g in assignment_student_groups(ds, a):
            student_occ[g].update(slots)

    student_gaps = sum(count_holes(occ, ds) for occ in student_occ.values())

    # student-attended periods in the last two periods of the day
    late_slots: set[int] = set()
    for d in range(D):
        base = d * P
        for p in range(max(1, P - 1), P + 1):
            late_slots.add(base + (p - 1))
    late_periods = sum(len(occ & late_slots) for occ in student_occ.values())

    # --- faculty calendars ------------------------------------------------
    faculty_occ: dict[str, set[int]] = defaultdict(set)
    faculty_periods: dict[str, int] = defaultdict(int)
    for a in assignments:
        if not a.faculty_id:
            continue
        slots = _occupied_slots(a, days, P)
        faculty_occ[a.faculty_id].update(slots)
        faculty_periods[a.faculty_id] += a.duration

    faculty_gaps = sum(count_holes(occ, ds) for occ in faculty_occ.values())

    # --- utilization ------------------------------------------------------
    total_periods = sum(a.duration for a in assignments)
    rooms_used = len({a.room_id for a in assignments if a.room_id})
    classroom_periods = 0
    lab_periods = 0
    for a in assignments:
        room = rooms_by_id.get(a.room_id or "")
        if room is None:
            continue
        if room.kind == "classroom":
            classroom_periods += a.duration
        else:
            lab_periods += a.duration

    classroom_count = sum(1 for r in ds.rooms if r.kind == "classroom")
    lab_count = sum(1 for r in ds.rooms if r.kind == "lab")
    room_util = 100.0 * total_periods / (rooms_used * slots_per_week) if rooms_used else 0.0
    classroom_util = (
        100.0 * classroom_periods / (classroom_count * slots_per_week)
        if classroom_count
        else 0.0
    )
    lab_util = 100.0 * lab_periods / (lab_count * slots_per_week) if lab_count else 0.0
    campus_util = 100.0 * total_periods / (len(ds.rooms) * slots_per_week) if ds.rooms else 0.0

    # --- active days per division ----------------------------------------
    div_days: dict[str, set[str]] = defaultdict(set)
    for a in assignments:
        for div_id in assignment_divisions(ds, a):
            div_days[div_id].add(a.day)
    active_days_avg = (
        sum(len(div_days.get(d.id, set())) for d in ds.divisions) / len(ds.divisions)
        if ds.divisions
        else 0.0
    )

    # --- faculty balance ---------------------------------------------------
    loads = [faculty_periods.get(f.id, 0) for f in ds.faculty]
    load_spread = (max(loads) - min(loads)) if loads else 0

    # --- consecutive breaches ---------------------------------------------
    limit = ds.constraints.max_consecutive_periods
    breaches = sum(count_consecutive_breaches(o, ds, limit) for o in student_occ.values())
    breaches += sum(count_consecutive_breaches(o, ds, limit) for o in faculty_occ.values())

    # --- composite score (0-100) ------------------------------------------
    n_groups = max(1, len(student_groups(ds)))
    student_compact = 100.0 * max(0.0, 1.0 - student_gaps / (2.0 * n_groups * D))
    late_comfort = 100.0 * max(0.0, 1.0 - late_periods / (2.0 * n_groups * D))
    n_fac = max(1, len(ds.faculty))
    faculty_compact = 100.0 * max(0.0, 1.0 - faculty_gaps / (2.0 * n_fac * D))
    max_load = max(loads) if loads and max(loads) > 0 else 1
    balance = 100.0 * max(0.0, 1.0 - load_spread / max_load)

    # total possible consecutive windows, for normalising breaches
    windows_per_day = sum(max(0, len(b) - limit) for b in teaching_blocks(ds))
    total_windows = max(1, (len(student_occ) + len(faculty_occ)) * D * windows_per_day)
    consecutive_score = 100.0 * max(0.0, 1.0 - breaches / total_windows)

    utilization_score = min(100.0, room_util)
    score = (
        0.40 * utilization_score
        + 0.25 * student_compact
        + 0.15 * late_comfort
        + 0.10 * faculty_compact
        + 0.05 * balance
        + 0.05 * consecutive_score
    )

    return ScheduleMetrics(
        total_blocks=len(assignments),
        teaching_periods=total_periods,
        room_utilization_pct=round(room_util, 1),
        campus_utilization_pct=round(campus_util, 1),
        classroom_utilization_pct=round(classroom_util, 1),
        lab_utilization_pct=round(lab_util, 1),
        student_gaps=student_gaps,
        late_periods=late_periods,
        faculty_gaps=faculty_gaps,
        rooms_used=rooms_used,
        active_days_avg=round(active_days_avg, 1),
        faculty_load_spread=load_spread,
        consecutive_breaches=breaches,
        score=round(score, 1),
    )
