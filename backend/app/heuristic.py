"""Greedy warm-start scheduler.

Finds a feasible timetable using only hard constraints, in milliseconds.
The CP-SAT solver receives it as a hint so it starts from an incumbent
instead of searching cold; the timetable is also a safety net if the
solver is interrupted before finding a solution.

Strategy: most-constrained-first (elective baskets, then labs, then
lectures). Each block is placed in the slot that adds the fewest gaps to
affected calendars, with random tie-breaking; failed attempts restart with
a different seed.
"""

from __future__ import annotations

import random
from collections import defaultdict

from .models import CollegeDataset
from .roster import (
    all_group_keys,
    allowed_start_times,
    eligible_rooms,
    faculty_unavailable_abs,
    group_keys_for,
    headcount_for,
    max_division_size,
    teaching_blocks,
)

Placement = tuple[int, int, str]  # day index, start period (1-based), room id


def _holes_in_day(occupied: set[int], day: int, P: int, blocks: list[list[int]]) -> int:
    base = day * P
    total = 0
    for block in blocks:
        busy = [base + (p - 1) for p in block if base + (p - 1) in occupied]
        if len(busy) >= 2:
            total += (busy[-1] - busy[0] + 1) - len(busy)
    return total


DEFAULT_WEIGHTS: dict[str, float] = {
    "student_gaps": 4.0,
    "late_classes": 1.0,
    "rooms_used": 6.0,
}


class _GreedyAttempt:
    def __init__(
        self,
        ds: CollegeDataset,
        rng: random.Random,
        weights: dict[str, float] | None = None,
    ) -> None:
        self.ds = ds
        self.rng = rng
        self.weights = {**DEFAULT_WEIGHTS, **(weights or {})}
        self.P = ds.grid.periods_per_day
        self.days = ds.grid.days
        self.D = len(self.days)
        self.day_idx = {d: i for i, d in enumerate(self.days)}
        self.blocks_of_day = teaching_blocks(ds)
        self.unavail = faculty_unavailable_abs(ds)
        self.fac_day_limit = {
            f.id: min(f.max_per_day, ds.constraints.max_faculty_periods_per_day)
            for f in ds.faculty
        }

        self.fac_occ: dict[str, set[int]] = defaultdict(set)
        self.room_occ: dict[str, set[int]] = defaultdict(set)
        self.group_occ: dict[str, set[int]] = defaultdict(set)
        self.fac_day_load: dict[tuple[str, int], int] = defaultdict(int)
        self.course_day: set[tuple[str, int]] = set()
        self.basket_day: set[tuple[str, int]] = set()
        self.used_rooms: set[str] = set()

    # ---------------------------------------------------------------- blocks
    def _build_blocks(self) -> list[dict]:
        ds = self.ds
        blocks: list[dict] = []

        # 1) elective baskets: hardest (all groups + every option room/faculty)
        max_head = max_division_size(ds)
        all_groups = all_group_keys(ds)
        for basket in ds.baskets:
            allowed = allowed_start_times(ds, basket.duration)
            for opt in basket.options:
                blocked = self.unavail.get(opt.faculty_id, set())
                if blocked:
                    allowed = [
                        t
                        for t in allowed
                        if not any((t + o) in blocked for o in range(basket.duration))
                    ]
            if not allowed:
                return []
            options = []
            for opt in basket.options:
                elig = [
                    r.id
                    for r in eligible_rooms(ds, opt.room_kind, opt.room_tag, max_head)
                ]
                if not elig:
                    return []
                options.append({"id": opt.id, "faculty_id": opt.faculty_id, "rooms": elig})
            for s in range(basket.sessions_per_week):
                blocks.append(
                    {
                        "kind": "basket",
                        "aid": f"{basket.id}#s{s}",
                        "basket_id": basket.id,
                        "duration": basket.duration,
                        "allowed": allowed,
                        "groups": all_groups,
                        "options": options,
                        "priority": 0,
                    }
                )

        # 2) labs (2-period blocks), then 3) lectures
        for course in ds.courses:
            headcount = headcount_for(ds, course.division_id, course.batch)
            elig = [
                r.id
                for r in eligible_rooms(ds, course.room_kind, course.room_tag, headcount)
            ]
            allowed = allowed_start_times(ds, course.duration)
            blocked = self.unavail.get(course.faculty_id, set())
            if blocked:
                allowed = [
                    t
                    for t in allowed
                    if not any((t + o) in blocked for o in range(course.duration))
                ]
            if not allowed or not elig:
                return []
            groups = group_keys_for(ds, course.division_id, course.batch)
            for s in range(course.sessions_per_week):
                blocks.append(
                    {
                        "kind": "core",
                        "aid": f"{course.id}#s{s}",
                        "course_id": course.id,
                        "faculty_id": course.faculty_id,
                        "duration": course.duration,
                        "allowed": allowed,
                        "groups": groups,
                        "rooms": elig,
                        "priority": 1 if course.kind == "lab" else 2,
                    }
                )

        blocks.sort(key=lambda b: (b["priority"], self.rng.random()))
        return blocks

    # ------------------------------------------------------------ occupancy
    def _mark_fixed(self) -> None:
        for fx in self.ds.fixed_classes:
            d = self.day_idx[fx.day]
            t0 = d * self.P + (fx.period - 1)
            slots = [t0 + o for o in range(fx.duration)]
            if fx.faculty_id:
                self.fac_occ[fx.faculty_id].update(slots)
                self.fac_day_load[(fx.faculty_id, d)] += fx.duration
            if fx.room_id:
                self.room_occ[fx.room_id].update(slots)
                self.used_rooms.add(fx.room_id)
            if fx.division_id:
                for g in group_keys_for(self.ds, fx.division_id, None):
                    self.group_occ[g].update(slots)

    def _free(self, occ: set[int], slots: list[int]) -> bool:
        return not any(s in occ for s in slots)

    def _late_count(self, groups: list[str], slots: list[int]) -> int:
        """Weighted number of student calendar-periods in the last two periods."""
        P = self.P
        last_slots = sum(1 for s in slots if (s % P) + 1 >= P - 1)
        if not last_slots:
            return 0
        batch_count = sum(1 for g in groups if g.startswith("BATCH:"))
        cal_count = batch_count if batch_count else len(groups)
        return last_slots * cal_count

    def _placement_cost(
        self,
        groups: list[str],
        faculties: list[str],
        slots: list[int],
        day: int,
        new_rooms: int,
    ) -> float:
        w = self.weights
        dh = self._delta_holes(groups, faculties, set(slots), day)
        late = self._late_count(groups, slots)
        cost = (
            w.get("student_gaps", 0.0) * dh
            + w.get("late_classes", 0.0) * late
            + w.get("rooms_used", 0.0) * new_rooms
        )
        return cost + self.rng.random() * 2.0

    def _delta_holes(self, groups: list[str], faculties: list[str], new_slots: set[int], day: int) -> int:
        delta = 0
        for g in groups:
            occ = self.group_occ[g]
            delta += _holes_in_day(occ | new_slots, day, self.P, self.blocks_of_day) - _holes_in_day(
                occ, day, self.P, self.blocks_of_day
            )
        for f in faculties:
            occ = self.fac_occ[f]
            delta += _holes_in_day(occ | new_slots, day, self.P, self.blocks_of_day) - _holes_in_day(
                occ, day, self.P, self.blocks_of_day
            )
        return delta

    # -------------------------------------------------------------- placing
    def _place_core(self, block: dict) -> tuple[int, str] | None:
        dur = block["duration"]
        fid = block["faculty_id"]
        cid = block["course_id"]
        groups = block["groups"]
        best: tuple[float, int, str] | None = None

        for t in block["allowed"]:
            day = t // self.P
            if (cid, day) in self.course_day:
                continue
            if self.fac_day_load[(fid, day)] + dur > self.fac_day_limit[fid]:
                continue
            slots = [t + o for o in range(dur)]
            if not self._free(self.fac_occ[fid], slots):
                continue
            if any(not self._free(self.group_occ[g], slots) for g in groups):
                continue
            free_rooms = [r for r in block["rooms"] if self._free(self.room_occ[r], slots)]
            if not free_rooms:
                continue
            room = next((r for r in free_rooms if r in self.used_rooms), free_rooms[0])
            new_rooms = 0 if room in self.used_rooms else 1
            cost = self._placement_cost(groups, [fid], slots, day, new_rooms)
            if best is None or cost < best[0]:
                best = (cost, t, room)
        if best is None:
            return None
        return best[1], best[2]

    def _place_basket(self, block: dict) -> tuple[int, dict[str, str]] | None:
        dur = block["duration"]
        options = block["options"]
        groups = block["groups"]
        basket_id = block["basket_id"]
        best: tuple[float, int, dict[str, str]] | None = None

        for t in block["allowed"]:
            day = t // self.P
            if (basket_id, day) in self.basket_day:
                continue
            slots = [t + o for o in range(dur)]
            if any(not self._free(self.group_occ[g], slots) for g in groups):
                continue
            ok = True
            for o in options:
                fid = o["faculty_id"]
                if not self._free(self.fac_occ[fid], slots):
                    ok = False
                    break
                if self.fac_day_load[(fid, day)] + dur > self.fac_day_limit[fid]:
                    ok = False
                    break
            if not ok:
                continue

            # distinct rooms for concurrent options (fewest-options-first)
            taken: set[str] = set()
            chosen: dict[str, str] = {}
            new_rooms = 0
            order = sorted(
                options,
                key=lambda o: sum(
                    1
                    for r in o["rooms"]
                    if r not in taken and self._free(self.room_occ[r], slots)
                ),
            )
            for o in order:
                avail = [
                    r
                    for r in o["rooms"]
                    if r not in taken and self._free(self.room_occ[r], slots)
                ]
                if not avail:
                    ok = False
                    break
                pick = next((r for r in avail if r in self.used_rooms), avail[0])
                chosen[o["id"]] = pick
                taken.add(pick)
                if pick not in self.used_rooms:
                    new_rooms += 1
            if not ok:
                continue

            cost = self._placement_cost(
                groups, [o["faculty_id"] for o in options], slots, day, new_rooms
            )
            if best is None or cost < best[0]:
                best = (cost, t, chosen)
        if best is None:
            return None
        return best[1], best[2]

    # ------------------------------------------------------------------ run
    def run(self) -> dict[str, Placement] | None:
        self._mark_fixed()
        blocks = self._build_blocks()
        if not blocks:
            return None
        placements: dict[str, Placement] = {}

        for block in blocks:
            dur = block["duration"]
            if block["kind"] == "core":
                res = self._place_core(block)
                if res is None:
                    return None
                t, room = res
                day = t // self.P
                slots = [t + o for o in range(dur)]
                fid = block["faculty_id"]
                self.fac_occ[fid].update(slots)
                self.fac_day_load[(fid, day)] += dur
                self.room_occ[room].update(slots)
                self.used_rooms.add(room)
                for g in block["groups"]:
                    self.group_occ[g].update(slots)
                self.course_day.add((block["course_id"], day))
                placements[block["aid"]] = (day, t % self.P + 1, room)
            else:
                res = self._place_basket(block)
                if res is None:
                    return None
                t, chosen = res
                day = t // self.P
                slots = [t + o for o in range(dur)]
                for g in block["groups"]:
                    self.group_occ[g].update(slots)
                for o in block["options"]:
                    fid = o["faculty_id"]
                    self.fac_occ[fid].update(slots)
                    self.fac_day_load[(fid, day)] += dur
                    room = chosen[o["id"]]
                    self.room_occ[room].update(slots)
                    self.used_rooms.add(room)
                    placements[f"{block['aid']}:{o['id']}"] = (day, t % self.P + 1, room)
                self.basket_day.add((block["basket_id"], day))

        return placements


def greedy_schedule(
    ds: CollegeDataset,
    seeds: range | list[int] | None = None,
    weights: dict[str, float] | None = None,
) -> dict[str, Placement]:
    """Run randomized greedy attempts until one places every block."""
    attempts = list(seeds) if seeds is not None else list(range(60))
    for seed in attempts:
        rng = random.Random(seed)
        result = _GreedyAttempt(ds, rng, weights=weights).run()
        if result is not None:
            return result
    raise RuntimeError("Greedy heuristic could not find a feasible schedule.")
