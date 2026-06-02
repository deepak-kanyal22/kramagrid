"""CP-SAT timetable solver.

Models hard constraints (clashes, capacity, labs, lunch, availability,
fixed classes, NEP elective baskets) and soft preferences (gaps, room
concentration, faculty balance, consecutive-period limits), then solves
with Google OR-Tools CP-SAT.

Three objective profiles produce comparable variants:
  * balanced         — good all-round schedule
  * student-comfort  — prioritises compact student days (fewest gaps)
  * utilization      — concentrates classes into the fewest rooms

Modelling notes:
  * Time is time-indexed: each session has one BoolVar per allowed absolute
    start slot (day * periods + offset). This propagates strongly, keeps
    lunch/end-of-day impossible by construction, and makes calendars cheap.
  * Weekly sessions of the same course are interchangeable, so they are
    ordered (t0 < t1 < t2) to break symmetry.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from ortools.sat.python import cp_model

from .models import (
    Assignment,
    Basket,
    CollegeDataset,
    Course,
    Timetable,
)
from .roster import (
    all_group_keys,
    division_all_batches,
    eligible_rooms,
    group_keys_for,
    headcount_for,
    max_division_size,
    student_groups,
    teaching_blocks,
)
from .scorer import compute_metrics

PROFILES: dict[str, dict[str, float]] = {
    "balanced": {
        "student_gaps": 4.0,
        "faculty_gaps": 2.0,
        "rooms_used": 6.0,
        "faculty_excess": 1.0,
        "consecutive": 1.0,
    },
    "student-comfort": {
        "student_gaps": 10.0,
        "faculty_gaps": 1.0,
        "rooms_used": 1.0,
        "faculty_excess": 1.0,
        "consecutive": 2.0,
    },
    "utilization": {
        "student_gaps": 1.0,
        "faculty_gaps": 1.0,
        "rooms_used": 14.0,
        "faculty_excess": 2.0,
        "consecutive": 0.5,
    },
}

PROFILE_ORDER = ["balanced", "student-comfort", "utilization"]

PROFILE_LABELS = {
    "balanced": "Balanced Schedule",
    "student-comfort": "Student-Comfort Schedule",
    "utilization": "Utilization-Focused Schedule",
}


class SolverError(RuntimeError):
    """Raised when no timetable can be constructed for the given input."""


def _n(text: str) -> str:
    """Sanitize an id for CP-SAT variable names."""
    return text.replace("-", "_").replace("#", "_").replace(":", "_").replace(" ", "_")


def allowed_start_times(ds: CollegeDataset, duration: int) -> list[int]:
    """Absolute start slots that fit in a day without crossing lunch."""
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
    P = ds.grid.periods_per_day
    day_index = {d: i for i, d in enumerate(ds.grid.days)}
    out: dict[str, set[int]] = defaultdict(set)
    for f in ds.faculty:
        for u in f.unavailable:
            if u.day in day_index:
                out[f.id].add(day_index[u.day] * P + (u.period - 1))
    return out


class TimetableSolver:
    """Build and solve the CP-SAT model for one objective profile."""

    def __init__(
        self,
        dataset: CollegeDataset,
        profile: str = "balanced",
        time_limit: float = 20.0,
        random_seed: int = 42,
    ) -> None:
        if profile not in PROFILES:
            raise ValueError(f"Unknown profile '{profile}'. Choose from {list(PROFILES)}")
        self.ds = dataset
        self.profile = profile
        self.weights = PROFILES[profile]
        self.time_limit = time_limit
        self.random_seed = random_seed

    # ------------------------------------------------------------------ solve
    def solve(self, pins: dict[str, tuple[str, int, str]] | None = None) -> Timetable:
        ds = self.ds
        pins = pins or {}
        P = ds.grid.periods_per_day
        days = ds.grid.days
        D = len(days)
        slots_per_week = D * P

        model = cp_model.CpModel()

        fac_by_id = {f.id: f for f in ds.faculty}
        room_by_id = {r.id: r for r in ds.rooms}
        unavailable = faculty_unavailable_abs(ds)

        # Resource interval pools for NoOverlap constraints
        faculty_intervals: dict[str, list[Any]] = defaultdict(list)
        room_intervals: dict[str, list[Any]] = defaultdict(list)
        group_intervals: dict[str, list[Any]] = defaultdict(list)
        room_choice_bools: dict[str, list[Any]] = defaultdict(list)

        # Time sources used to derive calendars (gaps, daily loads)
        faculty_sources: dict[str, list[dict]] = defaultdict(list)
        group_sources: dict[str, list[dict]] = defaultdict(list)

        # ------------------------------------------------------------ courses
        core_handles: list[dict] = []
        course_sessions: dict[str, list[dict]] = defaultdict(list)

        for course in ds.courses:
            headcount = headcount_for(ds, course.division_id, course.batch)
            eligible = eligible_rooms(ds, course.room_kind, course.room_tag, headcount)
            if not eligible:
                raise SolverError(
                    f"No {course.room_kind} fits the {headcount} students of {course.id}."
                )

            allowed = allowed_start_times(ds, course.duration)
            blocked = unavailable.get(course.faculty_id, set())
            if blocked:
                allowed = [
                    t
                    for t in allowed
                    if not any((t + o) in blocked for o in range(course.duration))
                ]
            if not allowed:
                raise SolverError(f"No valid start time available for {course.id}.")

            groups = group_keys_for(ds, course.division_id, course.batch)

            for s in range(course.sessions_per_week):
                aid = f"{course.id}#s{s}"
                bools: dict[int, Any] = {}
                for v in allowed:
                    bools[v] = model.NewBoolVar(f"b_{_n(aid)}_{v}")
                model.AddExactlyOne(list(bools.values()))
                t_var = model.NewIntVarFromDomain(
                    cp_model.Domain.FromValues(allowed), f"t_{_n(aid)}"
                )
                model.Add(t_var == sum(v * b for v, b in bools.items()))

                room_bools: dict[str, Any] = {}
                for r in eligible:
                    rb = model.NewBoolVar(f"rb_{_n(aid)}_{_n(r.id)}")
                    room_bools[r.id] = rb
                    room_choice_bools[r.id].append(rb)
                model.AddExactlyOne(list(room_bools.values()))

                iv = model.NewIntervalVar(
                    t_var, course.duration, t_var + course.duration, f"iv_{_n(aid)}"
                )
                faculty_intervals[course.faculty_id].append(iv)
                for r in eligible:
                    room_intervals[r.id].append(
                        model.NewOptionalIntervalVar(
                            t_var,
                            course.duration,
                            t_var + course.duration,
                            room_bools[r.id],
                            f"ivr_{_n(aid)}_{_n(r.id)}",
                        )
                    )
                for g in groups:
                    group_intervals[g].append(iv)

                if aid in pins:
                    pin_day, pin_period, pin_room = pins[aid]
                    t_val = self._pin_to_slot(aid, allowed, days, P, pin_day, pin_period)
                    model.Add(bools[t_val] == 1)
                    if pin_room not in room_bools:
                        raise SolverError(f"Room {pin_room} is not suitable for {aid}.")
                    model.Add(room_bools[pin_room] == 1)

                src = {"id": aid, "bools": bools, "duration": course.duration, "fixed_t": None}
                faculty_sources[course.faculty_id].append(src)
                for g in groups:
                    group_sources[g].append(src)

                handle = {
                    "id": aid,
                    "bools": bools,
                    "t": t_var,
                    "room_bools": room_bools,
                    "course": course,
                    "session_index": s,
                }
                core_handles.append(handle)
                course_sessions[course.id].append(handle)

        # Symmetry breaking: sessions of one course are interchangeable
        if not pins:
            for handles in course_sessions.values():
                for prev, nxt in zip(handles, handles[1:]):
                    model.Add(prev["t"] < nxt["t"])

        # ------------------------------------------------------------ baskets
        basket_handles: list[dict] = []
        max_head = max_division_size(ds)
        all_groups = all_group_keys(ds)

        for basket in ds.baskets:
            allowed = allowed_start_times(ds, basket.duration)
            # every option's teacher must be free at the shared basket time
            for opt in basket.options:
                blocked = unavailable.get(opt.faculty_id, set())
                if blocked:
                    allowed = [
                        t
                        for t in allowed
                        if not any((t + o) in blocked for o in range(basket.duration))
                    ]
            if not allowed:
                raise SolverError(f"No valid start time available for basket {basket.id}.")

            eligible_opts: dict[str, list] = {}
            for opt in basket.options:
                elig = eligible_rooms(ds, opt.room_kind, opt.room_tag, max_head)
                if not elig:
                    raise SolverError(
                        f"No {opt.room_kind} seats the largest division ({max_head}) "
                        f"for elective option {opt.id}."
                    )
                eligible_opts[opt.id] = elig

            for s in range(basket.sessions_per_week):
                key = f"{basket.id}#s{s}"
                bools = {}
                for v in allowed:
                    bools[v] = model.NewBoolVar(f"b_{_n(key)}_{v}")
                model.AddExactlyOne(list(bools.values()))
                t_var = model.NewIntVarFromDomain(
                    cp_model.Domain.FromValues(allowed), f"t_{_n(key)}"
                )
                model.Add(t_var == sum(v * b for v, b in bools.items()))

                src = {"id": key, "bools": bools, "duration": basket.duration, "fixed_t": None}
                slot_iv = model.NewIntervalVar(
                    t_var, basket.duration, t_var + basket.duration, f"iv_{_n(key)}"
                )
                for g in all_groups:
                    group_intervals[g].append(slot_iv)
                    group_sources[g].append(src)

                option_handles = []
                for opt in basket.options:
                    aid = f"{key}:{opt.id}"
                    elig = eligible_opts[opt.id]
                    room_bools = {}
                    for r in elig:
                        rb = model.NewBoolVar(f"rb_{_n(aid)}_{_n(r.id)}")
                        room_bools[r.id] = rb
                        room_choice_bools[r.id].append(rb)
                    model.AddExactlyOne(list(room_bools.values()))

                    fac_iv = model.NewIntervalVar(
                        t_var, basket.duration, t_var + basket.duration, f"ivf_{_n(aid)}"
                    )
                    faculty_intervals[opt.faculty_id].append(fac_iv)
                    faculty_sources[opt.faculty_id].append(src)

                    for r in elig:
                        room_intervals[r.id].append(
                            model.NewOptionalIntervalVar(
                                t_var,
                                basket.duration,
                                t_var + basket.duration,
                                room_bools[r.id],
                                f"ivr_{_n(aid)}_{_n(r.id)}",
                            )
                        )

                    if aid in pins:
                        pin_day, pin_period, pin_room = pins[aid]
                        t_val = self._pin_to_slot(aid, allowed, days, P, pin_day, pin_period)
                        model.Add(bools[t_val] == 1)
                        if pin_room not in room_bools:
                            raise SolverError(f"Room {pin_room} is not suitable for {aid}.")
                        model.Add(room_bools[pin_room] == 1)

                    option_handles.append((opt, room_bools))

                basket_handles.append(
                    {
                        "key": key,
                        "bools": bools,
                        "t": t_var,
                        "basket": basket,
                        "session_index": s,
                        "options": option_handles,
                    }
                )

        if not pins:
            for basket in ds.baskets:
                handles = [h for h in basket_handles if h["basket"].id == basket.id]
                for prev, nxt in zip(handles, handles[1:]):
                    model.Add(prev["t"] < nxt["t"])

        # ------------------------------------------------------ fixed classes
        fixed_sources: list[dict] = []
        for fx in ds.fixed_classes:
            t0 = days.index(fx.day) * P + (fx.period - 1)
            iv = model.NewFixedSizeIntervalVar(t0, fx.duration, f"iv_fx_{_n(fx.id)}")
            fixed_sources.append(
                {"id": fx.id, "bools": None, "duration": fx.duration, "fixed_t": t0}
            )
            if fx.faculty_id:
                faculty_intervals[fx.faculty_id].append(iv)
                faculty_sources[fx.faculty_id].append(fixed_sources[-1])
            if fx.room_id:
                room_intervals[fx.room_id].append(iv)
            if fx.division_id:
                for g in group_keys_for(ds, fx.division_id, None):
                    group_intervals[g].append(iv)
                for g in division_all_batches(ds, fx.division_id):
                    group_sources[g].append(fixed_sources[-1])

        # ------------------------------------------------------------- NoOverlap
        for ivs in faculty_intervals.values():
            if len(ivs) > 1:
                model.AddNoOverlap(ivs)
        for ivs in room_intervals.values():
            if len(ivs) > 1:
                model.AddNoOverlap(ivs)
        for ivs in group_intervals.values():
            if len(ivs) > 1:
                model.AddNoOverlap(ivs)

        # ------------------------------------- same course at most once per day
        for handles in course_sessions.values():
            if len(handles) <= 1:
                continue
            for d in range(D):
                terms = []
                for h in handles:
                    for v, b in h["bools"].items():
                        if v // P == d:
                            terms.append(b)
                if terms:
                    model.Add(sum(terms) <= 1)

        # basket sessions spread across days
        for basket in ds.baskets:
            if basket.sessions_per_week <= 1:
                continue
            handles = [h for h in basket_handles if h["basket"].id == basket.id]
            for d in range(D):
                terms = []
                for h in handles:
                    for v, b in h["bools"].items():
                        if v // P == d:
                            terms.append(b)
                if terms:
                    model.Add(sum(terms) <= 1)

        # ----------------------------------------------------- rooms used
        room_used_vars: dict[str, Any] = {}
        for r in ds.rooms:
            choices = room_choice_bools.get(r.id, [])
            if not choices:
                continue
            used = model.NewBoolVar(f"room_used_{_n(r.id)}")
            for rb in choices:
                model.Add(used >= rb)
            room_used_vars[r.id] = used

        # ----------------------------------------- faculty daily load limits
        target_daily = 2
        excess_vars: list[Any] = []
        for fac in ds.faculty:
            limit = min(fac.max_per_day, ds.constraints.max_faculty_periods_per_day)
            sources = faculty_sources.get(fac.id, [])
            for d in range(D):
                terms: list[Any] = []
                const = 0
                for src in sources:
                    dur = src["duration"]
                    if src.get("fixed_t") is not None:
                        if src["fixed_t"] // P == d:
                            const += dur
                    else:
                        for v, b in src["bools"].items():
                            if v // P == d:
                                terms.append(dur * b)
                if not terms:
                    if const > limit:
                        raise SolverError(
                            f"Fixed classes already exceed {fac.name}'s daily limit on "
                            f"{days[d]} ({const} > {limit})."
                        )
                    continue
                total = sum(terms) + const
                model.Add(total <= limit)
                if self.weights.get("faculty_excess", 0) > 0:
                    ex = model.NewIntVar(0, P, f"ex_{_n(fac.id)}_{d}")
                    model.Add(ex >= total - target_daily)
                    excess_vars.append(ex)

        # --------------------------------------------- calendar busy helpers
        def build_busy(sources: list[dict], prefix: str) -> dict[int, Any]:
            busy: dict[int, Any] = {}
            for u in range(slots_per_week):
                terms: list[Any] = []
                const = 0
                for src in sources:
                    dur = src["duration"]
                    for off in range(dur):
                        v = u - off
                        if src.get("fixed_t") is not None:
                            if src["fixed_t"] == v:
                                const = 1
                        elif v in src["bools"]:
                            terms.append(src["bools"][v])
                if const:
                    busy[u] = 1
                elif not terms:
                    busy[u] = 0
                elif len(terms) == 1:
                    busy[u] = terms[0]
                else:
                    b = model.NewBoolVar(f"busy_{prefix}_{u}")
                    model.Add(b == sum(terms))
                    busy[u] = b
            return busy

        def or2(a: Any, b: Any, name: str) -> Any:
            if isinstance(a, int):
                return 1 if a == 1 else b
            if isinstance(b, int):
                return 1 if b == 1 else a
            v = model.NewBoolVar(name)
            model.AddMaxEquality(v, [a, b])
            return v

        def add_gap_vars(busy: dict[int, Any], prefix: str) -> list[Any]:
            holes: list[Any] = []
            for d in range(D):
                base = d * P
                for block in teaching_blocks(ds):
                    n = len(block)
                    if n < 3:
                        continue
                    busy_block = [busy[base + (p - 1)] for p in block]
                    before: list[Any] = [0] * n
                    for i in range(1, n):
                        before[i] = or2(before[i - 1], busy_block[i - 1], f"{prefix}_bef_{d}_{i}")
                    after: list[Any] = [0] * n
                    for i in range(n - 2, -1, -1):
                        after[i] = or2(after[i + 1], busy_block[i + 1], f"{prefix}_aft_{d}_{i}")
                    for i in range(1, n - 1):
                        bf, af, bs = before[i], after[i], busy_block[i]
                        if isinstance(bf, int) and bf == 0:
                            continue
                        if isinstance(af, int) and af == 0:
                            continue
                        if isinstance(bs, int) and bs == 1:
                            continue
                        hole = model.NewBoolVar(f"{prefix}_hole_{d}_{i}")
                        model.Add(hole <= bf)
                        model.Add(hole <= af)
                        model.Add(hole <= 1 - bs)
                        model.Add(hole >= bf + af - bs - 1)
                        holes.append(hole)
            return holes

        student_busy: dict[str, dict[int, Any]] = {}
        student_holes: list[Any] = []
        for g_key in student_groups(ds):
            busy = build_busy(group_sources.get(g_key, []), f"sg_{_n(g_key)}")
            student_busy[g_key] = busy
            student_holes.extend(add_gap_vars(busy, f"sg_{_n(g_key)}"))

        faculty_busy: dict[str, dict[int, Any]] = {}
        faculty_holes: list[Any] = []
        for fac in ds.faculty:
            busy = build_busy(faculty_sources.get(fac.id, []), f"fc_{_n(fac.id)}")
            faculty_busy[fac.id] = busy
            faculty_holes.extend(add_gap_vars(busy, f"fc_{_n(fac.id)}"))

        # ---------------------------------------- soft consecutive-period cap
        consec_slacks: list[Any] = []
        window = ds.constraints.max_consecutive_periods + 1
        if self.weights.get("consecutive", 0) > 0:
            calendars = [(f"sg_{_n(g)}", student_busy[g]) for g in student_groups(ds)]
            calendars += [(f"fc_{_n(f.id)}", faculty_busy[f.id]) for f in ds.faculty]
            for prefix, busy in calendars:
                for d in range(D):
                    base = d * P
                    for block in teaching_blocks(ds):
                        if len(block) < window:
                            continue
                        slots = [base + (p - 1) for p in block]
                        for start in range(0, len(slots) - window + 1):
                            chunk = slots[start : start + window]
                            terms = [busy[u] for u in chunk]
                            if any(isinstance(x, int) and x == 0 for x in terms):
                                continue
                            slack = model.NewBoolVar(f"{prefix}_sl_{d}_{start}_{block[0]}")
                            model.Add(sum(terms) <= window - 1 + slack)
                            consec_slacks.append(slack)

        # -------------------------------------------------------------- objective
        w = self.weights
        obj_terms: list[Any] = []

        def add_weighted(vars_list: list[Any], weight: float) -> None:
            coeff = int(round(weight * 10))
            if coeff == 0:
                return
            for v in vars_list:
                obj_terms.append(coeff * v)

        add_weighted(student_holes, w["student_gaps"])
        add_weighted(faculty_holes, w["faculty_gaps"])
        add_weighted(list(room_used_vars.values()), w["rooms_used"])
        add_weighted(excess_vars, w["faculty_excess"])
        add_weighted(consec_slacks, w["consecutive"])

        if obj_terms:
            model.Minimize(sum(obj_terms))

        # ------------------------------------------------------------ run solver
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.time_limit
        solver.parameters.random_seed = self.random_seed
        solver.parameters.num_search_workers = 8
        status = solver.Solve(model)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            status_name = solver.StatusName(status)
            raise SolverError(
                "No feasible timetable found "
                f"({status_name}). The hard constraints conflict — consider relaxing "
                "fixed classes, faculty availability, or lab block requirements."
            )

        # --------------------------------------------------------- extract
        assignments: list[Assignment] = []

        for h in core_handles:
            t_val = next(v for v, b in h["bools"].items() if solver.Value(b) == 1)
            day_idx = t_val // P
            start = t_val % P + 1
            chosen = next(rid for rid, rb in h["room_bools"].items() if solver.Value(rb) == 1)
            course: Course = h["course"]
            fac = fac_by_id[course.faculty_id]
            room = room_by_id[chosen]
            assignments.append(
                Assignment(
                    id=h["id"],
                    source="core",
                    subject=course.subject,
                    kind=course.kind,
                    day=days[day_idx],
                    period=start,
                    duration=course.duration,
                    division_id=course.division_id,
                    batch=course.batch,
                    faculty_id=course.faculty_id,
                    faculty_name=fac.name,
                    room_id=chosen,
                    room_name=room.name,
                    course_id=course.id,
                    session_index=h["session_index"],
                )
            )

        for h in basket_handles:
            t_val = next(v for v, b in h["bools"].items() if solver.Value(b) == 1)
            day_idx = t_val // P
            start = t_val % P + 1
            basket: Basket = h["basket"]
            for opt, room_bools in h["options"]:
                chosen = next(rid for rid, rb in room_bools.items() if solver.Value(rb) == 1)
                fac = fac_by_id[opt.faculty_id]
                room = room_by_id[chosen]
                assignments.append(
                    Assignment(
                        id=f"{h['key']}:{opt.id}",
                        source="elective",
                        subject=opt.subject,
                        kind="elective",
                        day=days[day_idx],
                        period=start,
                        duration=basket.duration,
                        faculty_id=opt.faculty_id,
                        faculty_name=fac.name,
                        room_id=chosen,
                        room_name=room.name,
                        basket_id=basket.id,
                        option_id=opt.id,
                        session_index=h["session_index"],
                    )
                )

        for fx in ds.fixed_classes:
            assignments.append(
                Assignment(
                    id=fx.id,
                    source="fixed",
                    subject=fx.title,
                    kind="fixed",
                    day=fx.day,
                    period=fx.period,
                    duration=fx.duration,
                    division_id=fx.division_id,
                    faculty_id=fx.faculty_id,
                    faculty_name=fac_by_id[fx.faculty_id].name if fx.faculty_id else None,
                    room_id=fx.room_id,
                    room_name=room_by_id[fx.room_id].name if fx.room_id else None,
                )
            )

        metrics = compute_metrics(ds, assignments)
        return Timetable(
            id=uuid4().hex[:12],
            name=PROFILE_LABELS.get(self.profile, self.profile),
            profile=self.profile,
            created_at=datetime.now(timezone.utc).isoformat(),
            assignments=assignments,
            metrics=metrics,
        )

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _pin_to_slot(
        aid: str,
        allowed: list[int],
        days: list[str],
        P: int,
        pin_day: str,
        pin_period: int,
    ) -> int:
        if pin_day not in days:
            raise SolverError(f"Cannot lock {aid}: unknown day '{pin_day}'.")
        t_val = days.index(pin_day) * P + (pin_period - 1)
        if t_val not in allowed:
            raise SolverError(
                f"Cannot lock {aid} at {pin_day} period {pin_period}: that slot is not "
                "allowed (lunch break, end of day, or faculty unavailable)."
            )
        return t_val


def solve_variants(
    dataset: CollegeDataset,
    time_limit: float = 20.0,
    random_seed: int = 42,
    pins: dict[str, tuple[str, int, str]] | None = None,
) -> list[Timetable]:
    """Generate one timetable per profile."""
    results: list[Timetable] = []
    for i, profile in enumerate(PROFILE_ORDER):
        solver = TimetableSolver(
            dataset,
            profile=profile,
            time_limit=time_limit,
            random_seed=random_seed + i,
        )
        results.append(solver.solve(pins=pins))
    return results
