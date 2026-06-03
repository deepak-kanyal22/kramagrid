"""Independent timetable verifier.

Re-checks a timetable from scratch against every hard constraint and
returns human-readable violations. It never trusts the solver: if the
solver — or a manual drag-and-drop edit — breaks a rule, this module
catches it.

Checks:
  * every required session is present exactly once (no missing/extra/dupes)
  * assignments match their course / basket option / fixed class definition
  * day, period and duration bounds; no block spans the lunch break
  * room exists, matches kind/tag and seats the headcount
  * faculty exists, is available, and has no double-booking
  * rooms have no double-booking
  * student cohorts (batches) have no clashes; elective options of one
    basket run concurrently (same day/period) in separate rooms
  * faculty weekly and daily load limits
  * a course meets at most once per day; basket sessions spread across days
"""

from __future__ import annotations

from collections import defaultdict

from .models import Assignment, CollegeDataset, Violation
from .roster import assignment_student_groups, headcount_for, max_division_size


def _group_label(key: str) -> str:
    if key.startswith("BATCH:"):
        parts = key.split(":")
        return f"{parts[1]} batch {parts[2]}"
    if key.startswith("DIV:"):
        return key.split(":", 1)[1]
    return key


def expected_blocks(ds: CollegeDataset) -> dict[str, dict]:
    """Every block the timetable must contain, keyed by assignment id."""
    exp: dict[str, dict] = {}

    for course in ds.courses:
        headcount = headcount_for(ds, course.division_id, course.batch)
        for s in range(course.sessions_per_week):
            exp[f"{course.id}#s{s}"] = {
                "source": "core",
                "subject": course.subject,
                "kind": course.kind,
                "duration": course.duration,
                "division_id": course.division_id,
                "batch": course.batch,
                "faculty_id": course.faculty_id,
                "room_kind": course.room_kind,
                "room_tag": course.room_tag,
                "headcount": headcount,
                "course_id": course.id,
                "basket_id": None,
                "option_id": None,
                "session_index": s,
            }

    max_div = max_division_size(ds)
    for basket in ds.baskets:
        for s in range(basket.sessions_per_week):
            for opt in basket.options:
                aid = f"{basket.id}#s{s}:{opt.id}"
                exp[aid] = {
                    "source": "elective",
                    "subject": opt.subject,
                    "kind": "elective",
                    "duration": basket.duration,
                    "division_id": None,
                    "batch": None,
                    "faculty_id": opt.faculty_id,
                    "room_kind": opt.room_kind,
                    "room_tag": opt.room_tag,
                    "headcount": max_div,
                    "course_id": None,
                    "basket_id": basket.id,
                    "option_id": opt.id,
                    "session_index": s,
                }

    for fx in ds.fixed_classes:
        exp[fx.id] = {
            "source": "fixed",
            "subject": fx.title,
            "kind": "fixed",
            "duration": fx.duration,
            "division_id": fx.division_id,
            "batch": None,
            "faculty_id": fx.faculty_id,
            "room_kind": None,
            "room_tag": None,
            "headcount": None,
            "course_id": None,
            "basket_id": None,
            "option_id": None,
            "session_index": 0,
            "fixed_day": fx.day,
            "fixed_period": fx.period,
            "fixed_room_id": fx.room_id,
        }

    return exp


def verify_timetable(ds: CollegeDataset, assignments: list[Assignment]) -> list[Violation]:
    violations: list[Violation] = []
    P = ds.grid.periods_per_day
    days = ds.grid.days
    lunch = ds.grid.lunch_after
    rooms_by_id = {r.id: r for r in ds.rooms}
    fac_by_id = {f.id: f for f in ds.faculty}
    exp = expected_blocks(ds)

    def add(code: str, message: str, aid: str | None = None, day: str | None = None, period: int | None = None) -> None:
        violations.append(
            Violation(
                severity="error",
                code=code,
                message=message,
                assignment_id=aid,
                day=day,
                period=period,
            )
        )

    # ---- presence / duplicates -------------------------------------------
    seen: dict[str, int] = defaultdict(int)
    for a in assignments:
        seen[a.id] += 1
    for aid, count in seen.items():
        if count > 1:
            add("duplicate_assignment", f"Assignment '{aid}' appears {count} times.", aid)
    for aid in exp:
        if aid not in seen:
            add("missing_assignment", f"Required session '{aid}' ({exp[aid]['subject']}) is missing.", aid)
    for aid in seen:
        if aid not in exp:
            add("unknown_assignment", f"Assignment '{aid}' does not belong to the dataset.", aid)

    # ---- per-assignment checks -------------------------------------------
    faculty_unavail = {
        f.id: {(u.day, u.period) for u in f.unavailable} for f in ds.faculty
    }
    faculty_slots: dict[tuple[str, str, int], tuple[str, str]] = {}
    room_slots: dict[tuple[str, str, int], tuple[str, str]] = {}
    reported_fac: set[frozenset] = set()
    reported_room: set[frozenset] = set()

    for a in assignments:
        spec = exp.get(a.id)
        if spec is None:
            continue  # unknown already reported
        if a.source != spec["source"]:
            add(
                "assignment_mismatch",
                f"'{a.id}' is marked as {a.source} but should be {spec['source']}.",
                a.id,
            )
            continue
        if a.source == "fixed":
            if (
                a.day != spec["fixed_day"]
                or a.period != spec["fixed_period"]
                or a.room_id != spec["fixed_room_id"]
                or a.faculty_id != spec["faculty_id"]
                or a.division_id != spec["division_id"]
            ):
                add(
                    "fixed_mismatch",
                    f"Fixed class '{a.id}' was moved from its dataset definition.",
                    a.id,
                )
        else:
            if (
                a.duration != spec["duration"]
                or a.faculty_id != spec["faculty_id"]
                or a.subject != spec["subject"]
            ):
                add(
                    "assignment_mismatch",
                    f"'{a.id}' does not match its definition (subject/faculty/duration).",
                    a.id,
                )

        # bounds
        if a.day not in days:
            add("bad_day", f"'{a.id}' is on unknown day '{a.day}'.", a.id, a.day, a.period)
            continue
        if a.period < 1 or a.period > P:
            add(
                "bad_period",
                f"'{a.id}' starts at period {a.period}, outside 1-{P}.",
                a.id,
                a.day,
                a.period,
            )
            continue
        if a.period + a.duration - 1 > P:
            add(
                "bad_period",
                f"'{a.id}' runs past the end of the day on {a.day}.",
                a.id,
                a.day,
                a.period,
            )
            continue
        if a.duration > 1 and a.period <= lunch < a.period + a.duration - 1:
            add(
                "spans_lunch",
                f"'{a.id}' spans across the lunch break on {a.day} period {a.period}.",
                a.id,
                a.day,
                a.period,
            )

        # faculty existence and availability
        if a.faculty_id:
            fac = fac_by_id.get(a.faculty_id)
            if fac is None:
                add("faculty_not_found", f"'{a.id}' references unknown faculty '{a.faculty_id}'.", a.id)
            else:
                for offset in range(a.duration):
                    slot = (a.day, a.period + offset)
                    if slot in faculty_unavail.get(a.faculty_id, set()):
                        add(
                            "faculty_unavailable",
                            f"{fac.name} is marked unavailable on {slot[0]} period {slot[1]} "
                            f"but '{a.id}' is scheduled there.",
                            a.id,
                            slot[0],
                            slot[1],
                        )

        # room existence / suitability
        room = None
        if a.room_id:
            room = rooms_by_id.get(a.room_id)
            if room is None:
                add("room_not_found", f"'{a.id}' references unknown room '{a.room_id}'.", a.id)
        elif a.source != "fixed":
            add("room_not_found", f"'{a.id}' has no room assigned.", a.id)

        if room is not None and spec["room_kind"] is not None:
            if room.kind != spec["room_kind"]:
                add(
                    "room_kind_mismatch",
                    f"'{a.id}' needs a {spec['room_kind']} but room {room.id} is a {room.kind}.",
                    a.id,
                    a.day,
                    a.period,
                )
            elif room.capacity < spec["headcount"]:
                add(
                    "room_capacity",
                    f"Room {room.id} seats {room.capacity} but '{a.id}' has "
                    f"{spec['headcount']} students.",
                    a.id,
                    a.day,
                    a.period,
                )
            if spec["room_tag"] and spec["room_tag"] not in room.tags:
                add(
                    "room_tag_mismatch",
                    f"'{a.id}' needs a room tagged '{spec['room_tag']}' — room {room.id} is not.",
                    a.id,
                    a.day,
                    a.period,
                )

        # resource clash occupancy (for every covered period)
        for offset in range(a.duration):
            day = a.day
            period = a.period + offset
            if a.faculty_id and a.faculty_id in fac_by_id:
                key = (a.faculty_id, day, period)
                if key in faculty_slots:
                    other_id, other_subject = faculty_slots[key]
                    pair = frozenset((a.id, other_id))
                    if pair not in reported_fac:
                        reported_fac.add(pair)
                        add(
                            "faculty_clash",
                            f"{fac_by_id[a.faculty_id].name} is double-booked on {day} "
                            f"period {period}: '{other_subject}' and '{a.subject}'.",
                            a.id,
                            day,
                            period,
                        )
                else:
                    faculty_slots[key] = (a.id, a.subject)

            if a.room_id and a.room_id in rooms_by_id:
                key = (a.room_id, day, period)
                if key in room_slots:
                    other_id, other_subject = room_slots[key]
                    pair = frozenset((a.id, other_id))
                    if pair not in reported_room:
                        reported_room.add(pair)
                        add(
                            "room_clash",
                            f"Room {a.room_id} is double-booked on {day} period {period}: "
                            f"'{other_subject}' and '{a.subject}'.",
                            a.id,
                            day,
                            period,
                        )
                else:
                    room_slots[key] = (a.id, a.subject)

    # ---- student cohort clashes -----------------------------------------
    student_slots: dict[tuple[str, str, int], list[tuple[str, str, str]]] = defaultdict(list)
    for a in assignments:
        if a.id not in exp or a.day not in days or not (1 <= a.period <= P):
            continue
        if a.period + a.duration - 1 > P:
            continue
        if a.source == "elective":
            tag = f"B:{a.basket_id}#{a.session_index}"
        else:
            tag = f"C:{a.id}"
        for g in assignment_student_groups(ds, a):
            for offset in range(a.duration):
                student_slots[(g, a.day, a.period + offset)].append((tag, a.id, a.subject))

    reported_student: set[frozenset] = set()
    for (g, day, period), events in student_slots.items():
        if len(events) < 2:
            continue
        tags = {e[0] for e in events}
        if len(tags) == 1 and next(iter(tags)).startswith("B:"):
            continue  # concurrent options of the same basket slot are expected
        # find a pair with different tags
        first = events[0]
        clash = next((e for e in events[1:] if e[0] != first[0]), None)
        if clash is None:
            continue
        pair = frozenset((first[1], clash[1]))
        if pair in reported_student:
            continue
        reported_student.add(pair)
        add(
            "student_clash",
            f"Students of {_group_label(g)} have a clash on {day} period {period}: "
            f"'{first[2]}' vs '{clash[2]}'.",
            first[1],
            day,
            period,
        )

    # ---- NEP basket concurrency -----------------------------------------
    basket_times: dict[tuple[str, int], set[tuple[str, int]]] = defaultdict(set)
    for a in assignments:
        if a.source == "elective" and a.basket_id and 1 <= a.period <= P and a.day in days:
            basket_times[(a.basket_id, a.session_index)].add((a.day, a.period))
    for (basket_id, s_idx), times in basket_times.items():
        if len(times) > 1:
            formatted = ", ".join(f"{d} P{p}" for d, p in sorted(times))
            add(
                "basket_not_concurrent",
                f"Options of elective basket {basket_id} session {s_idx} must run together, "
                f"but were scheduled at: {formatted}.",
            )

    # ---- faculty load limits ---------------------------------------------
    fac_weekly: dict[str, int] = defaultdict(int)
    fac_daily: dict[tuple[str, str], int] = defaultdict(int)
    for a in assignments:
        if not a.faculty_id:
            continue
        fac_weekly[a.faculty_id] += a.duration
        fac_daily[(a.faculty_id, a.day)] += a.duration

    for fac in ds.faculty:
        weekly = fac_weekly.get(fac.id, 0)
        if weekly > fac.max_per_week:
            add(
                "faculty_weekly_limit",
                f"{fac.name} has {weekly} periods/week but the limit is {fac.max_per_week}.",
                day=None,
            )
        daily_limit = min(fac.max_per_day, ds.constraints.max_faculty_periods_per_day)
        for day in days:
            load = fac_daily.get((fac.id, day), 0)
            if load > daily_limit:
                add(
                    "faculty_daily_limit",
                    f"{fac.name} has {load} periods on {day} but the daily limit is "
                    f"{daily_limit}.",
                    day=day,
                )

    # ---- course once per day / basket spread -----------------------------
    course_day_count: dict[tuple[str, str], int] = defaultdict(int)
    course_subject: dict[str, str] = {}
    for a in assignments:
        if a.source == "core" and a.course_id:
            course_day_count[(a.course_id, a.day)] += 1
            course_subject[a.course_id] = a.subject
    for (course_id, day), count in course_day_count.items():
        if count > 1:
            add(
                "course_same_day",
                f"'{course_subject.get(course_id, course_id)}' meets {count} times on {day}; "
                "a course may meet at most once per day.",
                day=day,
            )

    basket_per_week = {b.id: b.sessions_per_week for b in ds.baskets}
    basket_day_sessions: dict[tuple[str, str], set[int]] = defaultdict(set)
    for a in assignments:
        if a.source == "elective" and a.basket_id:
            basket_day_sessions[(a.basket_id, a.day)].add(a.session_index)
    for (basket_id, day), sess in basket_day_sessions.items():
        if len(sess) > 1 and basket_per_week.get(basket_id, 1) > 1:
            add(
                "basket_same_day",
                f"Basket {basket_id} has {len(sess)} sessions on {day}; sessions should be "
                "spread across different days.",
                day=day,
            )

    return violations
