"""Faculty substitution suggestions.

When a faculty member takes leave, list qualified colleagues who can take
over one of their classes at the scheduled day/period:

  * free at that exact time (no overlapping class, fixed or elective)
  * available (not in their `unavailable` windows)
  * within their weekly and daily load limits
  * qualified: same department, or shares a subject tag with the teacher

Results are sorted by qualification strength then lowest weekly load.
"""

from __future__ import annotations

from collections import defaultdict

from .models import Assignment, CollegeDataset, Faculty


def _overlaps(
    assignments: list[Assignment],
    faculty_id: str,
    day: str,
    start: int,
    duration: int,
) -> bool:
    end = start + duration - 1
    for a in assignments:
        if a.faculty_id != faculty_id or a.day != day:
            continue
        a_end = a.period + a.duration - 1
        if a.period <= end and start <= a_end:
            return True
    return False


def _qualified(original: Faculty, candidate: Faculty) -> list[str]:
    reasons: list[str] = []
    if candidate.department == original.department:
        reasons.append("same department")
    shared_tags = sorted(set(original.tags) & set(candidate.tags))
    if shared_tags:
        reasons.append("expertise: " + ", ".join(shared_tags))
    return reasons


def suggest_substitutes(
    ds: CollegeDataset,
    assignments: list[Assignment],
    faculty_id: str,
    day: str,
    period: int,
) -> dict | None:
    """Suggest substitutes for the class a faculty teaches at (day, period).

    Returns None when that faculty has no movable class at that slot.
    """
    target = next(
        (
            a
            for a in assignments
            if a.faculty_id == faculty_id
            and a.day == day
            and a.period == period
            and a.source != "fixed"
        ),
        None,
    )
    if target is None:
        return None

    original = next((f for f in ds.faculty if f.id == faculty_id), None)
    if original is None:
        return None

    weekly: dict[str, int] = defaultdict(int)
    daily: dict[tuple[str, str], int] = defaultdict(int)
    for a in assignments:
        if a.faculty_id:
            weekly[a.faculty_id] += a.duration
            daily[(a.faculty_id, a.day)] += a.duration

    duration = target.duration
    candidates: list[dict] = []
    for fac in ds.faculty:
        if fac.id == faculty_id:
            continue
        reasons = _qualified(original, fac)
        if not reasons:
            continue

        # availability windows
        if any(
            u.day == day and target.period <= u.period <= target.period + duration - 1
            for u in fac.unavailable
        ):
            continue

        # already teaching (or busy with fixed class) at that time
        if _overlaps(assignments, fac.id, day, target.period, target.duration):
            continue

        weekly_load = weekly.get(fac.id, 0)
        daily_load = daily.get((fac.id, day), 0)
        daily_limit = min(fac.max_per_day, ds.constraints.max_faculty_periods_per_day)
        if weekly_load + duration > fac.max_per_week:
            continue
        if daily_load + duration > daily_limit:
            continue

        candidates.append(
            {
                "faculty_id": fac.id,
                "name": fac.name,
                "department": fac.department,
                "reasons": reasons,
                "weekly_load": weekly_load,
                "max_per_week": fac.max_per_week,
                "daily_load": daily_load,
                "daily_limit": daily_limit,
            }
        )

    candidates.sort(key=lambda c: (-len(c["reasons"]), c["weekly_load"], c["name"]))
    return {
        "assignment_id": target.id,
        "subject": target.subject,
        "day": day,
        "period": period,
        "faculty_id": faculty_id,
        "faculty_name": original.name,
        "candidates": candidates,
    }
