"""Structural validation and feasibility pre-check.

Two layers:
  * validate_dataset: structural integrity (references, duplicates, bounds).
  * check_feasibility: demand-vs-capacity analysis with plain-English
    diagnostics that tell the admin exactly what to change.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Callable

from .models import (
    CollegeDataset,
    Course,
    FeasibilityReport,
    Issue,
    Room,
)

Slot = tuple[str, int]


def slots_for(day: str, start: int, duration: int) -> list[Slot]:
    return [(day, p) for p in range(start, start + duration)]


def crosses_lunch(ds: CollegeDataset, start: int, duration: int) -> bool:
    """True when a block would be interrupted by the lunch break."""
    lunch = ds.grid.lunch_after
    end = start + duration - 1
    return start <= lunch < end


def available_slots(ds: CollegeDataset) -> int:
    return len(ds.grid.days) * ds.grid.periods_per_day


def division_size(ds: CollegeDataset, division_id: str) -> int:
    for d in ds.divisions:
        if d.id == division_id:
            return d.size
    return 0


def batch_size(ds: CollegeDataset, division_id: str, batch: str | None) -> int:
    for d in ds.divisions:
        if d.id != division_id:
            continue
        if batch is None:
            return d.size
        for b in d.batches:
            if b.id == batch:
                return b.size
    return 0


def course_headcount(ds: CollegeDataset, course: Course) -> int:
    return batch_size(ds, course.division_id, course.batch)


def room_matches(
    room_kind: str,
    room_tag: str | None,
    headcount: int,
) -> Callable[[Room], bool]:
    """Return a predicate over rooms for a requirement."""

    def _ok(room: Room) -> bool:
        if room.kind != room_kind:
            return False
        if room.capacity < headcount:
            return False
        if room_tag and room_tag not in room.tags:
            return False
        return True

    return _ok


def validate_pins(
    ds: CollegeDataset,
    pins: dict[str, tuple[str, int, str]] | None,
) -> list[str]:
    """Return human-readable problems with a set of generation pins.

    Pins are checked against the dataset before the solver tries to honour
    them, so unknown ids, fixed classes, out-of-range periods and conflicting
    basket-option pins are rejected instead of being silently ignored or
    wrapping into a neighbouring day.
    """
    if not pins:
        return []

    problems: list[str] = []
    days = set(ds.grid.days)
    periods = ds.grid.periods_per_day
    room_ids = {r.id for r in ds.rooms}
    fixed_ids = {fx.id for fx in ds.fixed_classes}

    core_sessions: dict[str, str] = {}
    for course in ds.courses:
        for s in range(course.sessions_per_week):
            core_sessions[f"{course.id}#s{s}"] = course.id

    basket_sessions: dict[str, str] = {}
    for basket in ds.baskets:
        for s in range(basket.sessions_per_week):
            for opt in basket.options:
                basket_sessions[f"{basket.id}#s{s}:{opt.id}"] = f"{basket.id}#s{s}"

    core_days: dict[tuple[str, str], str] = {}
    basket_times: dict[str, tuple[str, int, str]] = {}

    for aid, (day, period, room_id) in pins.items():
        if aid in fixed_ids and aid not in core_sessions and aid not in basket_sessions:
            problems.append(
                f"Cannot pin fixed class '{aid}'; fixed classes are defined by the dataset."
            )
            continue
        if aid not in core_sessions and aid not in basket_sessions:
            problems.append(f"Unknown assignment id '{aid}' in pins.")
            continue
        if day not in days:
            problems.append(f"Pin for '{aid}' uses unknown day '{day}'.")
        if not (1 <= period <= periods):
            problems.append(
                f"Pin for '{aid}' uses period {period}; it must be between 1 and {periods}."
            )
        if room_id not in room_ids:
            problems.append(f"Pin for '{aid}' uses unknown room '{room_id}'.")

        if aid in core_sessions and day in days:
            course_id = core_sessions[aid]
            key = (course_id, day)
            if key in core_days:
                problems.append(
                    f"Pins '{core_days[key]}' and '{aid}' place course {course_id} twice on {day}."
                )
            else:
                core_days[key] = aid

        if aid in basket_sessions and day in days and 1 <= period <= periods:
            session_key = basket_sessions[aid]
            previous = basket_times.get(session_key)
            if previous is not None and (previous[0], previous[1]) != (day, period):
                problems.append(
                    f"Pinned options of basket session '{session_key}' disagree on time: "
                    f"'{previous[2]}' is on {previous[0]} period {previous[1]} but "
                    f"'{aid}' is on {day} period {period}."
                )
            else:
                basket_times.setdefault(session_key, (day, period, aid))

    return problems


# ---------------------------------------------------------------------------
# Structural validation
# ---------------------------------------------------------------------------


def validate_dataset(ds: CollegeDataset) -> list[Issue]:
    issues: list[Issue] = []

    def err(code: str, message: str, entity: str | None = None) -> None:
        issues.append(Issue(severity="error", code=code, message=message, entity=entity))

    def warn(code: str, message: str, entity: str | None = None) -> None:
        issues.append(Issue(severity="warning", code=code, message=message, entity=entity))

    # -- grid -------------------------------------------------------------
    if not ds.grid.days:
        err("grid_empty", "The timetable grid needs at least one teaching day.")
    if len(set(ds.grid.days)) != len(ds.grid.days):
        err("grid_duplicate_day", "The timetable grid contains duplicate day names.")
    if ds.grid.lunch_after >= ds.grid.periods_per_day:
        err(
            "grid_lunch_out_of_range",
            f"Lunch break is set after period {ds.grid.lunch_after} but the day only has "
            f"{ds.grid.periods_per_day} periods.",
        )

    # -- duplicate ids ----------------------------------------------------
    all_rooms = {r.id for r in ds.rooms}
    all_faculty = {f.id for f in ds.faculty}
    all_divisions = {d.id for d in ds.divisions}

    for label, ids in (
        ("room", [r.id for r in ds.rooms]),
        ("faculty", [f.id for f in ds.faculty]),
        ("division", [d.id for d in ds.divisions]),
        ("course", [c.id for c in ds.courses]),
        ("basket", [b.id for b in ds.baskets]),
        ("fixed class", [f.id for f in ds.fixed_classes]),
    ):
        counts = Counter(ids)
        dupes = sorted(i for i, count in counts.items() if count > 1)
        for dupe in dupes:
            err("duplicate_id", f"Duplicate {label} id '{dupe}'.", dupe)

    # -- rooms ------------------------------------------------------------
    if not ds.rooms:
        err("no_rooms", "No rooms defined — add classrooms and labs before scheduling.")

    # -- faculty ----------------------------------------------------------
    for fac in ds.faculty:
        for slot in fac.unavailable:
            if slot.day not in ds.grid.days:
                err(
                    "faculty_bad_day",
                    f"{fac.name} is marked unavailable on unknown day '{slot.day}'.",
                    fac.id,
                )
            if not (1 <= slot.period <= ds.grid.periods_per_day):
                err(
                    "faculty_bad_period",
                    f"{fac.name} has an unavailable slot outside periods 1-{ds.grid.periods_per_day}.",
                    fac.id,
                )

    # -- divisions --------------------------------------------------------
    for div in ds.divisions:
        batch_ids = [b.id for b in div.batches]
        if len(set(batch_ids)) != len(batch_ids):
            err("batch_duplicate", f"Division {div.id} has duplicate batch ids.", div.id)
        if div.batches and sum(b.size for b in div.batches) != div.size:
            warn(
                "batch_size_mismatch",
                f"Batches of {div.id} add up to {sum(b.size for b in div.batches)} "
                f"but division size is {div.size}.",
                div.id,
            )

    # -- courses ----------------------------------------------------------
    division_batch_ids = {d.id: {b.id for b in d.batches} for d in ds.divisions}
    for course in ds.courses:
        if course.division_id not in all_divisions:
            err(
                "course_unknown_division",
                f"Course {course.id} references unknown division '{course.division_id}'.",
                course.id,
            )
        elif course.batch is not None and course.batch not in division_batch_ids[course.division_id]:
            err(
                "course_unknown_batch",
                f"Course {course.id} is for batch '{course.batch}' which does not exist in "
                f"{course.division_id}.",
                course.id,
            )
        if course.faculty_id not in all_faculty:
            err(
                "course_unknown_faculty",
                f"Course {course.id} references unknown faculty '{course.faculty_id}'.",
                course.id,
            )
        if course.duration > ds.grid.periods_per_day:
            err(
                "course_duration_too_long",
                f"Course {course.id} lasts {course.duration} periods — longer than a day.",
                course.id,
            )
        if course.kind == "lecture" and course.batch is not None:
            warn(
                "lecture_with_batch",
                f"Lecture {course.id} is restricted to batch '{course.batch}' — "
                "did you mean a lab session?",
                course.id,
            )

    # -- assignment id collisions ----------------------------------------
    # Assignment ids are derived from course, basket and fixed-class ids, so
    # two definitions can collide even when each collection is unique on its
    # own (for example a fixed class named like a generated session id).
    assignment_owners: dict[str, str] = {}

    def register_assignment(aid: str, owner: str) -> None:
        previous = assignment_owners.get(aid)
        if previous is not None:
            err(
                "duplicate_assignment_id",
                f"Assignment id '{aid}' is produced by both {previous} and {owner}. "
                "Rename one of them.",
                aid,
            )
        else:
            assignment_owners[aid] = owner

    for course in ds.courses:
        for s in range(course.sessions_per_week):
            register_assignment(f"{course.id}#s{s}", f"course {course.id}")
    for basket in ds.baskets:
        for s in range(basket.sessions_per_week):
            for opt in basket.options:
                register_assignment(
                    f"{basket.id}#s{s}:{opt.id}",
                    f"basket {basket.id} option {opt.id}",
                )
    for fx in ds.fixed_classes:
        register_assignment(fx.id, f"fixed class '{fx.title}'")

    # -- baskets ----------------------------------------------------------
    for basket in ds.baskets:
        option_ids = [o.id for o in basket.options]
        if len(set(option_ids)) != len(option_ids):
            err("basket_duplicate_option", f"Basket {basket.id} has duplicate option ids.", basket.id)
        option_faculty = [o.faculty_id for o in basket.options]
        if len(set(option_faculty)) != len(option_faculty):
            err(
                "basket_faculty_clash",
                f"Basket {basket.id} assigns two options to the same faculty member. "
                "Options run at the same time, so each option needs its own teacher.",
                basket.id,
            )
        for opt in basket.options:
            if opt.faculty_id not in all_faculty:
                err(
                    "basket_unknown_faculty",
                    f"Basket {basket.id} option {opt.id} references unknown faculty "
                    f"'{opt.faculty_id}'.",
                    opt.id,
                )
        if len(basket.options) > len(ds.rooms):
            err(
                "basket_too_many_options",
                f"Basket {basket.id} has {len(basket.options)} parallel options but the "
                "college has fewer rooms.",
                basket.id,
            )
        if basket.duration > ds.grid.periods_per_day:
            err(
                "basket_duration_too_long",
                f"Basket {basket.id} lasts {basket.duration} periods — longer than a day.",
                basket.id,
            )

    # -- fixed classes ----------------------------------------------------
    for fx in ds.fixed_classes:
        if fx.day not in ds.grid.days:
            err("fixed_bad_day", f"Fixed class {fx.title} is on unknown day '{fx.day}'.", fx.id)
        if not (1 <= fx.period <= ds.grid.periods_per_day):
            err(
                "fixed_bad_period",
                f"Fixed class {fx.title} is outside periods 1-{ds.grid.periods_per_day}.",
                fx.id,
            )
        elif fx.period + fx.duration - 1 > ds.grid.periods_per_day:
            err(
                "fixed_out_of_day",
                f"Fixed class {fx.title} runs past the end of the day.",
                fx.id,
            )
        if fx.division_id and fx.division_id not in all_divisions:
            err(
                "fixed_unknown_division",
                f"Fixed class {fx.title} references unknown division '{fx.division_id}'.",
                fx.id,
            )
        if fx.faculty_id and fx.faculty_id not in all_faculty:
            err(
                "fixed_unknown_faculty",
                f"Fixed class {fx.title} references unknown faculty '{fx.faculty_id}'.",
                fx.id,
            )
        if fx.room_id and fx.room_id not in all_rooms:
            err(
                "fixed_unknown_room",
                f"Fixed class {fx.title} references unknown room '{fx.room_id}'.",
                fx.id,
            )
        if not (fx.division_id or fx.faculty_id or fx.room_id):
            warn(
                "fixed_no_resource",
                f"Fixed class '{fx.title}' is not attached to a division, faculty member "
                "or room, so it blocks no timetable resources.",
                fx.id,
            )

    return issues


# ---------------------------------------------------------------------------
# Feasibility pre-check
# ---------------------------------------------------------------------------


def _faculty_demand(ds: CollegeDataset) -> dict[str, int]:
    demand: dict[str, int] = defaultdict(int)
    for c in ds.courses:
        demand[c.faculty_id] += c.duration * c.sessions_per_week
    for b in ds.baskets:
        for o in b.options:
            demand[o.faculty_id] += b.duration * b.sessions_per_week
    for fx in ds.fixed_classes:
        if fx.faculty_id:
            demand[fx.faculty_id] += fx.duration
    return demand


def _division_demand(ds: CollegeDataset) -> dict[str, int]:
    demand: dict[str, int] = defaultdict(int)
    for c in ds.courses:
        demand[c.division_id] += c.duration * c.sessions_per_week
    basket_periods = sum(b.duration * b.sessions_per_week for b in ds.baskets)
    for d in ds.divisions:
        demand[d.id] += basket_periods
    for fx in ds.fixed_classes:
        if fx.division_id:
            demand[fx.division_id] += fx.duration
    return demand


def check_feasibility(ds: CollegeDataset) -> FeasibilityReport:
    """Run structural checks plus demand/capacity analysis."""
    issues = validate_dataset(ds)
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]

    slots = available_slots(ds)
    week_days = len(ds.grid.days)

    # ---------- division demand vs week slots ---------------------------
    div_demand = _division_demand(ds)
    for div in ds.divisions:
        need = div_demand.get(div.id, 0)
        if need > slots:
            errors.append(
                Issue(
                    severity="error",
                    code="division_overloaded",
                    entity=div.id,
                    message=(
                        f"{div.name} needs {need} periods/week but only {slots} are "
                        f"available ({week_days} days × {ds.grid.periods_per_day} periods). "
                        f"Reduce {need - slots} periods of coursework."
                    ),
                )
            )

    # ---------- room demand vs room capacity ----------------------------
    classroom_demand = 0
    lab_demand = 0
    tag_demand: dict[str, int] = defaultdict(int)
    for c in ds.courses:
        need = c.duration * c.sessions_per_week
        if c.room_kind == "classroom":
            classroom_demand += need
        else:
            lab_demand += need
        if c.room_tag:
            tag_demand[c.room_tag] += need

    for b in ds.baskets:
        need_each = b.duration * b.sessions_per_week
        for o in b.options:
            if o.room_kind == "classroom":
                classroom_demand += need_each
            else:
                lab_demand += need_each
            if o.room_tag:
                tag_demand[o.room_tag] += need_each

    classrooms = [r for r in ds.rooms if r.kind == "classroom"]
    labs = [r for r in ds.rooms if r.kind == "lab"]
    classroom_capacity = len(classrooms) * slots
    lab_capacity = len(labs) * slots

    def add_shortage(code: str, label: str, need: int, cap: int, unit: str) -> None:
        if need > cap:
            deficit = need - cap
            extra = math.ceil(deficit / slots) if slots else 0
            errors.append(
                Issue(
                    severity="error",
                    code=code,
                    message=(
                        f"{label} need {need} period-slots/week but only {cap} are "
                        f"available. Add at least {extra} more {unit}(s) or reduce "
                        f"load by {deficit} periods."
                    ),
                )
            )

    add_shortage("classroom_shortage", "Classrooms", classroom_demand, classroom_capacity, "classroom")
    add_shortage("lab_shortage", "Labs", lab_demand, lab_capacity, "lab")

    for tag, need in tag_demand.items():
        tag_rooms = [r for r in ds.rooms if tag in r.tags]
        cap = len(tag_rooms) * slots
        if need > cap:
            deficit = need - cap
            extra = math.ceil(deficit / slots) if slots else 0
            errors.append(
                Issue(
                    severity="error",
                    code="lab_tag_shortage",
                    message=(
                        f"Rooms tagged '{tag}' need {need} period-slots/week but only "
                        f"{cap} are available. Add {extra} more '{tag}' room(s) or reduce "
                        f"{deficit} periods of {tag} work."
                    ),
                )
            )

    # ---------- room fits (kind + capacity + tag) -----------------------
    for c in ds.courses:
        headcount = course_headcount(ds, c)
        if not any(room_matches(c.room_kind, c.room_tag, headcount)(r) for r in ds.rooms):
            errors.append(
                Issue(
                    severity="error",
                    code="no_suitable_room",
                    entity=c.id,
                    message=(
                        f"No {c.room_kind}{' tagged ' + repr(c.room_tag) if c.room_tag else ''} "
                        f"seats the {headcount} students of {c.id}. Add a bigger room or "
                        "reduce the batch size."
                    ),
                )
            )

    max_div_size = max((d.size for d in ds.divisions), default=0)
    for b in ds.baskets:
        for o in b.options:
            if not any(room_matches(o.room_kind, o.room_tag, max_div_size)(r) for r in ds.rooms):
                errors.append(
                    Issue(
                        severity="error",
                        code="no_suitable_room",
                        entity=o.id,
                        message=(
                            f"Elective option {o.id} needs a {o.room_kind} that seats "
                            f"{max_div_size} students (largest division), but none exists."
                        ),
                    )
                )

    # ---------- faculty workload ----------------------------------------
    fac_by_id = {f.id: f for f in ds.faculty}
    fac_demand = _faculty_demand(ds)
    for fac in ds.faculty:
        need = fac_demand.get(fac.id, 0)
        if need > fac.max_per_week:
            errors.append(
                Issue(
                    severity="error",
                    code="faculty_overloaded",
                    entity=fac.id,
                    message=(
                        f"{fac.name} needs {need} periods/week but the weekly limit is "
                        f"{fac.max_per_week}. Reduce by {need - fac.max_per_week} periods "
                        f"or raise the limit to {need}."
                    ),
                )
            )
        day_capacity = fac.max_per_day * week_days
        if need > day_capacity:
            errors.append(
                Issue(
                    severity="error",
                    code="faculty_daily_cap",
                    entity=fac.id,
                    message=(
                        f"{fac.name} needs {need} periods/week but {fac.max_per_day} "
                        f"periods/day × {week_days} days only allows {day_capacity}."
                    ),
                )
            )
        unavailable_valid = len({(u.day, u.period) for u in fac.unavailable})
        free_slots = slots - unavailable_valid
        if need > free_slots:
            errors.append(
                Issue(
                    severity="error",
                    code="faculty_unavailable_overload",
                    entity=fac.id,
                    message=(
                        f"{fac.name} needs {need} periods/week but only {free_slots} "
                        "slots are free after their unavailable windows."
                    ),
                )
            )

    # ---------- fixed class clashes -------------------------------------
    periods_per_day = ds.grid.periods_per_day
    day_index = {d: i for i, d in enumerate(ds.grid.days)}
    rooms_by_id = {r.id: r for r in ds.rooms}
    divisions_by_id = {d.id: d for d in ds.divisions}
    fixed_faculty_day_load: dict[tuple[str, str], int] = defaultdict(int)
    fixed_occupancy: dict[tuple[str, int, str], str] = {}
    for fx in ds.fixed_classes:
        for day, period in slots_for(fx.day, fx.period, fx.duration):
            keys = []
            if fx.room_id:
                keys.append((f"room:{fx.room_id}", day, period))
            if fx.faculty_id:
                keys.append((f"faculty:{fx.faculty_id}", day, period))
            if fx.division_id:
                keys.append((f"division:{fx.division_id}", day, period))
            for key in keys:
                if key in fixed_occupancy:
                    errors.append(
                        Issue(
                            severity="error",
                            code="fixed_class_clash",
                            entity=fx.id,
                            message=(
                                f"Fixed class '{fx.title}' clashes with "
                                f"'{fixed_occupancy[key]}' on {day} period {period}."
                            ),
                        )
                    )
                else:
                    fixed_occupancy[key] = fx.title
        if crosses_lunch(ds, fx.period, fx.duration):
            errors.append(
                Issue(
                    severity="error",
                    code="fixed_crosses_lunch",
                    entity=fx.id,
                    message=f"Fixed class '{fx.title}' spans across the lunch break.",
                )
            )

        day_known = fx.day in day_index
        period_known = 1 <= fx.period <= periods_per_day
        if day_known and period_known and fx.faculty_id in fac_by_id:
            fac = fac_by_id[fx.faculty_id]
            unavailable = {(u.day, u.period) for u in fac.unavailable}
            conflict = next(
                (
                    (day, period)
                    for day, period in slots_for(fx.day, fx.period, fx.duration)
                    if day in day_index
                    and 1 <= period <= periods_per_day
                    and (day, period) in unavailable
                ),
                None,
            )
            if conflict is not None:
                errors.append(
                    Issue(
                        severity="error",
                        code="fixed_faculty_unavailable",
                        entity=fx.id,
                        message=(
                            f"Fixed class '{fx.title}' is on {conflict[0]} period "
                            f"{conflict[1]} when {fac.name} is marked unavailable."
                        ),
                    )
                )
        if day_known and fx.faculty_id in fac_by_id:
            fixed_faculty_day_load[(fx.faculty_id, fx.day)] += fx.duration

        if fx.division_id in divisions_by_id and fx.room_id in rooms_by_id:
            div = divisions_by_id[fx.division_id]
            room = rooms_by_id[fx.room_id]
            if room.capacity < div.size:
                errors.append(
                    Issue(
                        severity="error",
                        code="fixed_room_capacity",
                        entity=fx.id,
                        message=(
                            f"Fixed class '{fx.title}' is in room {room.id} which seats "
                            f"{room.capacity}, but {div.name} has {div.size} students."
                        ),
                    )
                )

    for (faculty_id, day), load in fixed_faculty_day_load.items():
        fac = fac_by_id[faculty_id]
        if load > fac.max_per_day:
            errors.append(
                Issue(
                    severity="error",
                    code="fixed_faculty_daily_cap",
                    entity=faculty_id,
                    message=(
                        f"{fac.name} already has {load} periods of fixed classes on {day}, "
                        f"above the daily limit of {fac.max_per_day}."
                    ),
                )
            )

    # ---------- tiny warnings -------------------------------------------
    if len(ds.faculty) == 0:
        warnings.append(Issue(severity="warning", code="no_faculty", message="No faculty defined."))

    demand = {
        "division_periods_per_week": div_demand,
        "classroom_periods": classroom_demand,
        "lab_periods": lab_demand,
        "tag_periods": dict(tag_demand),
        "faculty_periods": {k: v for k, v in fac_demand.items() if v},
        "slots_per_week": slots,
    }
    capacity = {
        "classrooms": len(classrooms),
        "labs": len(labs),
        "classroom_slots": classroom_capacity,
        "lab_slots": lab_capacity,
        "rooms_total": len(ds.rooms),
    }

    return FeasibilityReport(
        feasible=not errors,
        errors=errors,
        warnings=warnings,
        demand=demand,
        capacity=capacity,
    )
