# KramaGrid — Architecture

This document explains how the scheduling engine works in detail: the data model, the feasibility
pre-check, the CP-SAT formulation, the greedy warm start, the independent verifier, the scoring
metrics and the edit flows.

## 1. Data model

The whole system is built around one `CollegeDataset` (Pydantic model in `backend/app/models.py`):

| Entity | Key fields | Notes |
|---|---|---|
| `TimeGrid` | `days`, `periods_per_day`, `lunch_after`, `period_labels` | Lunch is a break between `lunch_after` and `lunch_after + 1` |
| `Division` | `id`, `name`, `department`, `size`, `batches[{id,size}]` | Lab batches (A/B) are subsets of a division |
| `Faculty` | `id`, `name`, `department`, `max_per_week`, `max_per_day`, `unavailable[{day,period}]`, `tags` | Tags describe expertise (used for substitution) |
| `Room` | `id`, `name`, `kind` (`classroom`/`lab`), `capacity`, `tags` | e.g. `["computer"]`, `["electronics"]` |
| `Course` | `id`, `subject`, `division_id`, `faculty_id`, `kind` (`lecture`/`lab`), `duration`, `sessions_per_week`, `batch`, `room_kind`, `room_tag` | One record = one recurring requirement. A 3-lecture course has `sessions_per_week=3`. Batch labs have `batch="A"` and `duration=2` |
| `Basket` | `id`, `name`, `kind` (`MDC`/`AEC`/`VAC`), `sessions_per_week`, `duration`, `options[]` | NEP elective basket. Every option runs at the same time; students choose one |
| `FixedClass` | `id`, `title`, `day`, `period`, `duration`, `division_id`, `faculty_id`, `room_id` | Pinned events (orientation, seminars) |
| `Constraints` | `max_consecutive_periods`, `max_faculty_periods_per_day` | Global soft/hard tuning |

A timetable is a `Timetable` with a list of `Assignment`s. Every assignment has a deterministic id:

- core session → `"{course.id}#s{k}"` (e.g. `CSE-3A-DBMS-LEC#s0`)
- elective option session → `"{basket.id}#s{k}:{option.id}"` (e.g. `MDC-1#s0:MDC-AI`)
- fixed class → the fixed class id (e.g. `FX-1`)

The expected assignment set is derived independently by `verifier.expected_blocks(ds)`.

Each stored timetable also carries an internal snapshot of the `CollegeDataset` it was generated
against. That snapshot is used for subsequent edits, verification and rollback, and is excluded
from every API response.

## 2. Feasibility pre-check (`validation.py`)

Before solving, `check_feasibility(ds)` runs structural validation plus demand-vs-capacity checks and
returns plain-English issues with actionable fixes:

| Check | Example message |
|---|---|
| Division weekly load ≤ week slots | "CSE 3rd Semester — Section A needs 52 periods/week but only 48 are available… Reduce 4 periods." |
| Classroom demand ≤ classroom slots | "Classrooms need 160 period-slots/week but only 144 are available. Add at least 1 more classroom(s) or reduce load by 16 periods." |
| Lab demand ≤ lab slots | "Labs need … Add at least … lab(s)…" |
| Tagged rooms (e.g. `computer`) | "Rooms tagged 'computer' need … but only … available." |
| Every requirement has a fitting room | "No classroom tagged 'computer' seats the 60 students of …" |
| Faculty weekly limit / daily cap / unavailable capacity | "Dr. Vikram Rao needs 19 periods/week but the weekly limit is 18. Reduce by 1 period or raise the limit to 19." |
| Fixed class clashes & lunch crossing | "Fixed class 'Orientation' clashes with 'ECE Seminar' on Mon period 1." |
| Fixed class resources | Faculty availability conflict, room capacity below division size, fixed load above daily cap, and a warning when no division/faculty/room is attached |
| Assignment-id collisions | Two generated/fixed definitions producing the same assignment id are rejected with both owners named |

`/api/dataset` (`PUT`) rejects structural errors with HTTP 422 and leaves the active dataset
unchanged; structurally valid but infeasible datasets can still be saved so admins can inspect
the report. `/api/generate` refuses to run when the dataset is infeasible and returns the report
(HTTP 422). Generation pins are also validated up front: unknown assignment ids, attempts to pin
fixed classes, out-of-range day/period/room values, two sessions of one course on the same day, and
basket options pinned to conflicting times are rejected with HTTP 422.

## 3. CP-SAT formulation (`solver.py`)

### Variables

- **Time-indexed booleans** `b[session, t]` for each allowed absolute start slot
  `t = day * P + (start - 1)`. Allowed slots already exclude blocks crossing lunch and running past
  the end of the day (and slots blocked by faculty unavailability). `AddExactlyOne` per session.
- A start `IntVar t_session ∈ allowed` linked by `t_session == Σ t·b` for interval variables.
- **Room choice** `rb[session, room]` for every eligible room (kind, capacity, tag) with
  `AddExactlyOne`.
- Optional interval variables per (session, eligible room) gated by `rb`; mandatory intervals for
  faculty/group resources.

### Hard constraints

- **No overlap** (`AddNoOverlap`) per faculty, per room (optional intervals), and per student
  resource (`DIV:{id}` for whole-division sessions; every batch resource `BATCH:{id}:{batch}` is
  occupied by division-level sessions, electives and fixed classes; a batch lab occupies only its
  batch resource → labs clash with division lectures and basket slots but not with the other batch).
- **Elective baskets**: one shared start variable per basket session; every option runs there, in
  its own room (room `NoOverlap` guarantees distinct rooms), with its own teacher.
- **Fixed classes**: fixed intervals inserted into the faculty, room and group pools.
- **Teacher limits**: per faculty per day `Σ duration·day_bool ≤ min(max_per_day, global cap)`;
  weekly demand is validated up front.
- **Course spread**: a course meets at most once per day (basket sessions likewise).

### Symmetry breaking

Weekly sessions of one course are interchangeable, so `t_s0 < t_s1 < t_s2` is enforced. This is a
large search-space reduction. Heuristic hints are canonicalized (sorted) to respect it; when pins are
present the symmetry constraints are dropped.

### Soft objectives

| Term | Variables | Meaning |
|---|---|---|
| Student gaps | exact gap indicators per student calendar | a maximal free interval strictly between two busy periods inside one morning/afternoon block; weight = interval length |
| Late classes | last two periods of the day | counts student occupancy in periods `P-1` and `P` |
| Rooms used | boolean `room_used[r]` | `room_used ≥ rb[session, r]`; fixed rooms forced to 1 |
| Faculty daily excess | `ex ≥ daily_load − 2` | balances teaching across the week |
| Consecutive breaches | slack bool per window of `max_consecutive + 1` periods | soft cap on back-to-back classes |

### Profiles

| Profile | student_gaps | late_classes | rooms_used | faculty_excess | consecutive |
|---|---|---|---|---|---|
| `balanced` | 4.0 | 1.0 | 6.0 | 1.0 | 1.0 |
| `student-comfort` | 8.0 | 4.0 | 2.0 | 1.0 | 2.0 |
| `utilization` | 1.0 | 0.2 | 30.0 | 2.0 | 0.5 |

Weights are scaled ×10 into integer objective coefficients.

### Warm start (`heuristic.py`)

`greedy_schedule(ds, weights, pins, seeds)` builds feasible timetables without CP-SAT:

1. Pre-place fixed classes and any pinned assignments.
2. Order blocks most-constrained-first: basket slots → labs (2 periods) → lectures.
3. For each block try every allowed start and free eligible room; score placements by profile
   weights: `gap_delta × w_gaps + late_count × w_late + new_rooms × w_rooms + random jitter`.
4. Random restarts with different seeds until a complete placement succeeds (typically first try,
   ~20 ms).

The resulting placement is converted to assignments and used to hint **every** solver variable —
start booleans, room choices, calendars, gap indicators, slacks, room-use and excess variables —
so CP-SAT accepts it as a complete feasible solution at the start of search. If the solver hits the
time limit without a solution (rare), the heuristic timetable is returned instead.

### Pins

`TimetableSolver.solve(pins={assignment_id: (day, period, room_id)})` locks one or more sessions
(time allowed check, room eligibility check) and re-solves the rest around them. Elective pins
move the whole basket session together. Pinned solves skip symmetry breaking and use a pin-aware
greedy hint.

## 4. Independent verifier (`verifier.py`)

Completely separate from the solver; recomputes every hard rule from the raw assignment list:

- presence: missing, duplicate, unknown assignment ids
- assignment matches its course/option/fixed definition (subject, faculty, duration, fixed slot)
- bounds: valid day, period range, does not run past the end of day, does not cross lunch
- room: exists, kind, capacity ≥ headcount, required tag
- faculty: exists, unavailable windows respected
- double-booking: faculty, rooms, student cohorts (batch calendars; concurrent options of the same
  basket slot are allowed, anything else is a clash)
- basket concurrency: all options of a basket session share one (day, period)
- faculty weekly and daily load limits
- one session per course per day; basket sessions spread across days

Every generated timetable must return zero violations before it is stored, and every manual move
is validated with the same function.

## 5. Scoring (`scorer.py`)

Independently recomputed from the final assignments:

- `room_utilization_pct` = teaching periods ÷ (rooms used × week slots) — optimisable by packing
  into fewer rooms
- `campus_utilization_pct`, `classroom_utilization_pct`, `lab_utilization_pct`
- `student_gaps`, `faculty_gaps` (idle periods inside teaching blocks, lunch is never a gap)
- `late_periods` (student occupancy in last two periods, summed over batch calendars)
- `rooms_used`, `active_days_avg`, `faculty_load_spread`, `consecutive_breaches`

```
score = 0.40·min(100, room_utilization_pct)
      + 0.25·student_compactness
      + 0.15·late_comfort
      + 0.10·faculty_compactness
      + 0.05·load_balance
      + 0.05·consecutive_compliance
```

## 6. Edit flows

### Where can this go? (`suggest.py`)

For one assignment, brute-force over all `(day, period, eligible room)` candidates (elective moves
move the whole basket session), keep those yielding zero verifier violations. Used by the UI to
highlight legal cells in green and by the tests to generate valid moves.

### Move (`POST /api/schedules/{id}/move`)

- `resolve: false` — mutate a copy of the assignments and run the verifier. Valid → save as new
  version (old version snapshotted). Invalid → return violations, schedule unchanged.
- `resolve: true` (core sessions) — pin the moved session at the requested time and room (or let
  the server pick the first eligible room when the request omits it), re-solve with CP-SAT
  (profile, name and publication status preserved), verify, save as a new version. Verified
  validate-mode edits also keep the timetable's existing draft/published status, so editing a live
  timetable never unpublishes it.

### Version history and storage (`storage.py`)

`schedules` holds the live timetable plus an internal `dataset_json` snapshot;
`schedule_versions` holds immutable snapshots keyed by `(schedule_id, version)`, including the
matching dataset snapshot. Every `save_schedule` call first snapshots the previous row if absent.
`restore_version` snapshots the current row, then copies the old content back as a new version
(`version = current + 1`) while keeping the current draft/published state, so no state is ever
lost and a live timetable stays live. Publishing and rollback verify the target timetable against
its own snapshot before changing stored state. Deleting a schedule removes its versions too.

SQLite opens in WAL mode with a 5-second busy timeout and a schema version (`user_version = 2`,
with migration for older databases). Generation saves all variants in one transaction. Snapshot
history is bounded per schedule by `KRAMAGRID_VERSION_RETENTION` (default 20); older snapshots are
pruned automatically after saves/restores. `prune_versions()` also removes orphaned snapshots,
and `maintain_storage()` (CLI `scripts/maintain_db.py` or token-protected
`POST /api/maintenance/storage`) verifies integrity, checkpoints/truncates the WAL and optionally
runs `VACUUM`.

## 7. Substitutes (`substitutes.py`)

Given a faculty, day and period, the engine finds the class that faculty teaches then returns
qualified colleagues who are:

- in the same department or sharing an expertise tag
- not unavailable at that period
- not already teaching (or in a fixed class) at that time
- within weekly and daily load limits after taking the class

Sorted by qualification strength, then lightest weekly load.
