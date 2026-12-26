"""Feasible placement finder — "Where can this go?".

Given a timetable and one assignment, brute-forces every (day, period, room)
candidate and keeps the ones that pass the independent verifier with zero
violations. Used by the drag-and-drop editor to highlight legal slots.

Elective options move as a basket session: changing the time of one option
moves every option of that basket session together, exactly like the
move endpoint does.
"""

from __future__ import annotations

from .models import Assignment, CollegeDataset
from .verifier import expected_blocks, verify_timetable


def candidate_rooms(ds: CollegeDataset, assignment_id: str):
    """Rooms that can physically host an assignment (kind, capacity, tag)."""
    spec = expected_blocks(ds).get(assignment_id)
    if spec is None:
        return []
    room_kind = spec["room_kind"]
    room_tag = spec["room_tag"]
    headcount = spec["headcount"]
    if room_kind is None:
        return list(ds.rooms)
    return [
        r
        for r in ds.rooms
        if r.kind == room_kind
        and (headcount is None or r.capacity >= headcount)
        and (not room_tag or room_tag in r.tags)
    ]


def find_valid_placements(
    ds: CollegeDataset,
    assignments: list[Assignment],
    assignment_id: str,
) -> list[dict]:
    """Return every valid placement for one assignment.

    Each result is {"day", "period", "room_id", "room_name"}.
    Fixed classes and unknown ids return an empty list.
    """
    spec = expected_blocks(ds).get(assignment_id)
    if spec is None:
        return []

    working = [a.model_copy(deep=True) for a in assignments]
    target = next((a for a in working if a.id == assignment_id), None)
    if target is None or target.source == "fixed":
        return []

    # rooms that can host this requirement (kind, capacity, tag)
    candidates = candidate_rooms(ds, assignment_id)

    P = ds.grid.periods_per_day
    days = ds.grid.days
    original_day, original_period, original_room = target.day, target.period, target.room_id

    # assignments that share the elective basket time slot with the target
    siblings: list[Assignment] = []
    if target.source == "elective":
        siblings = [
            a
            for a in working
            if a.source == "elective"
            and a.id != target.id
            and a.basket_id == target.basket_id
            and a.session_index == target.session_index
        ]

    results: list[dict] = []
    for day in days:
        for period in range(1, P + 1):
            if day == original_day and period == original_period:
                # same time slot: only a room change can be an option
                pass
            for room in candidates:
                if (day, period, room.id) == (original_day, original_period, original_room):
                    continue
                target.day = day
                target.period = period
                target.room_id = room.id
                target.room_name = room.name
                for sib in siblings:
                    sib.day = day
                    sib.period = period
                violations = verify_timetable(ds, working)
                if not violations:
                    results.append(
                        {
                            "day": day,
                            "period": period,
                            "room_id": room.id,
                            "room_name": room.name,
                        }
                    )

    # restore (working is a throwaway copy, but keep it tidy)
    target.day, target.period = original_day, original_period
    target.room_id = original_room
    for sib in siblings:
        sib.day, sib.period = original_day, original_period
    return results
