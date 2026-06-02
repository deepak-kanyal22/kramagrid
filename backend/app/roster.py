"""Student-group and room helpers shared by solver, verifier and scorer."""

from __future__ import annotations

from collections import defaultdict

from .models import Assignment, CollegeDataset, Room


def div_group(division_id: str) -> str:
    return f"DIV:{division_id}"


def batch_group(division_id: str, batch: str) -> str:
    return f"BATCH:{division_id}:{batch}"


def division_by_id(ds: CollegeDataset, division_id: str):
    for d in ds.divisions:
        if d.id == division_id:
            return d
    return None


def student_groups(ds: CollegeDataset) -> list[str]:
    """One calendar per student cohort (batch if the division has batches)."""
    out: list[str] = []
    for d in ds.divisions:
        if d.batches:
            for b in d.batches:
                out.append(batch_group(d.id, b.id))
        else:
            out.append(div_group(d.id))
    return out


def all_group_keys(ds: CollegeDataset) -> list[str]:
    out: list[str] = []
    for d in ds.divisions:
        out.append(div_group(d.id))
        for b in d.batches:
            out.append(batch_group(d.id, b.id))
    return out


def division_all_batches(ds: CollegeDataset, division_id: str) -> list[str]:
    """Calendar keys that attend a whole-division event."""
    d = division_by_id(ds, division_id)
    if d is None:
        return []
    if d.batches:
        return [batch_group(d.id, b.id) for b in d.batches]
    return [div_group(division_id)]


def group_keys_for(ds: CollegeDataset, division_id: str, batch: str | None = None) -> list[str]:
    """Clash resources occupied by a core session.

    Whole-division sessions occupy the division resource AND each batch
    resource, so they clash with any batch lab. A batch session occupies
    only its batch resource.
    """
    if batch is not None:
        return [batch_group(division_id, batch)]
    d = division_by_id(ds, division_id)
    keys = [div_group(division_id)]
    if d is not None:
        keys += [batch_group(division_id, b.id) for b in d.batches]
    return keys


def assignment_student_groups(ds: CollegeDataset, a: Assignment) -> list[str]:
    """Student calendars affected by a placed assignment (for gaps)."""
    if a.source == "elective":
        return student_groups(ds)
    if a.division_id is None:
        return []
    if a.source == "core" and a.batch is not None:
        return [batch_group(a.division_id, a.batch)]
    return division_all_batches(ds, a.division_id)


def assignment_divisions(ds: CollegeDataset, a: Assignment) -> list[str]:
    """Divisions whose timetable shows this assignment."""
    if a.source == "elective":
        return [d.id for d in ds.divisions]
    return [a.division_id] if a.division_id else []


def eligible_rooms(
    ds: CollegeDataset,
    room_kind: str,
    room_tag: str | None,
    headcount: int,
) -> list[Room]:
    out: list[Room] = []
    for r in ds.rooms:
        if r.kind != room_kind:
            continue
        if r.capacity < headcount:
            continue
        if room_tag and room_tag not in r.tags:
            continue
        out.append(r)
    return out


def headcount_for(ds: CollegeDataset, division_id: str, batch: str | None) -> int:
    d = division_by_id(ds, division_id)
    if d is None:
        return 0
    if batch is None:
        return d.size
    for b in d.batches:
        if b.id == batch:
            return b.size
    return 0


def max_division_size(ds: CollegeDataset) -> int:
    return max((d.size for d in ds.divisions), default=0)


def teaching_blocks(ds: CollegeDataset) -> list[list[int]]:
    """Period groups separated by the lunch break.

    Gap analysis and consecutive-period checks operate within one block at a
    time so lunch never counts as an idle gap.
    """
    P = ds.grid.periods_per_day
    lunch = ds.grid.lunch_after
    blocks: list[list[int]] = []
    if lunch > 0:
        blocks.append(list(range(1, min(lunch, P) + 1)))
    if lunch < P:
        blocks.append(list(range(lunch + 1, P + 1)))
    return blocks


def allowed_start_times(ds: CollegeDataset, duration: int) -> list[int]:
    """Absolute start slots that fit inside a day without crossing lunch."""
    P = ds.grid.periods_per_day
    D = len(ds.grid.days)
    lunch = ds.grid.lunch_after
    out: list[int] = []
    for d in range(D):
        for start in range(1, P - duration + 2):
            end = start + duration - 1
            if start <= lunch < end:
                continue
            out.append(d * P + (start - 1))
    return out


def faculty_unavailable_abs(ds: CollegeDataset) -> dict[str, set[int]]:
    """Map faculty id to absolute slots where they are unavailable."""
    P = ds.grid.periods_per_day
    day_index = {d: i for i, d in enumerate(ds.grid.days)}
    out: dict[str, set[int]] = defaultdict(set)
    for f in ds.faculty:
        for u in f.unavailable:
            if u.day in day_index:
                out[f.id].add(day_index[u.day] * P + (u.period - 1))
    return out
