# KramaGrid — API Reference

Base URL: `http://localhost:8000/api` — interactive Swagger UI at `/docs`.

All request and response bodies are JSON unless noted. Error responses use
`{"detail": "..."}` or `{"detail": {"message": ..., "feasibility": ...}}`.

## Security, access and limits

- **Request body limit** — default 2 MB (`KRAMAGRID_MAX_BODY_BYTES`); oversized requests return
  `413`.
- **CORS** — same-origin only by default (`KRAMAGRID_CORS_ORIGINS` empty). Set an explicit
  comma-separated allowlist to permit another frontend origin; a wildcard `*` is ignored.
- **Optional app-wide HTTP Basic Auth** — enabled when both `KRAMAGRID_BASIC_AUTH_USER` and
  `KRAMAGRID_BASIC_AUTH_PASSWORD` are set. Every route except `GET /api/health` (and CORS
  preflights) then requires `Authorization: Basic ...`; failures return `401` with
  `WWW-Authenticate: Basic realm="KramaGrid"`.
- **Optional API token** — when `KRAMAGRID_API_TOKEN` is set, state-changing routes require
  `X-API-Key: <token>` and return `401` on a missing/wrong token. Protected routes:
  `PUT /api/dataset`, `POST /api/dataset/reset`, `POST /api/maintenance/storage`,
  `POST /api/generate`, `DELETE /api/schedules/{id}`, `POST /api/schedules/{id}/publish`,
  `POST /api/schedules/{id}/rollback/{version}` and `POST /api/schedules/{id}/move`.
- **Rate limits** (per client IP, in-memory per process): `POST /api/generate` defaults to 6/minute
  (`KRAMAGRID_RATE_LIMIT_GENERATE`) and `POST /api/schedules/{id}/move` to 30/minute
  (`KRAMAGRID_RATE_LIMIT_MOVE`). Exceeding a limit returns `429` with a `Retry-After` header.
- **Security headers** — responses include `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy` and a restrictive CSP; HSTS is opt-in over HTTPS
  (`KRAMAGRID_ENABLE_HSTS=true`).

Schedules persist an internal dataset snapshot alongside their assignments. The internal
`dataset` field is never serialized in API responses, including schedule lists and generation
responses.

## Meta & health

### `GET /api/health`

Public liveness check (exempt from Basic Auth and API token).

```json
{ "status": "ok", "service": "kramagrid", "version": "0.1.0" }
```

### `GET /api/meta`

Profiles with labels and descriptions:

```json
{
  "profiles": [
    { "id": "balanced", "label": "Balanced Schedule", "description": "Good all-round timetable: …" },
    { "id": "student-comfort", "label": "Student-Comfort Schedule", "description": "Prioritises compact student days …" },
    { "id": "utilization", "label": "Utilization-Focused Schedule", "description": "Concentrates classes into the fewest possible rooms …" }
  ]
}
```

## Dataset

### `GET /api/dataset`

Returns the active `CollegeDataset` (the seed sample college unless edited via `PUT`).

### `PUT /api/dataset`

Body: full `CollegeDataset`. Structurally valid datasets are saved, even if the feasibility report
shows capacity/load errors:

```json
{ "saved": true, "feasibility": { "feasible": true, "errors": [], "warnings": [], "demand": {…}, "capacity": {…} } }
```

Structurally invalid datasets (for example unknown references, duplicate ids, colliding assignment
ids, invalid grid/fixed-class bounds) are rejected with `422` and the previously active dataset is
left unchanged:

```json
{
  "detail": {
    "message": "Dataset has structural validation errors and was not saved",
    "errors": [
      { "severity": "error", "code": "course_unknown_faculty", "entity": "CSE-3A-DBMS-LEC",
        "message": "Course CSE-3A-DBMS-LEC references unknown faculty 'F999'." }
    ],
    "feasibility": { "feasible": false, "errors": [ … ], "warnings": [ … ], "demand": {…}, "capacity": {…} }
  }
}
```

### `POST /api/dataset/reset`

Restores the seeded sample college. Returns `{"dataset": {…}, "feasibility": {…}}`.

### `POST /api/validate`

Body: optional `CollegeDataset` (omit to validate the active one). Returns `FeasibilityReport`
without saving anything:

```json
{
  "feasible": false,
  "errors": [
    { "severity": "error", "code": "faculty_overloaded", "entity": "F07",
      "message": "Dr. Vikram Rao needs 22 periods/week but the weekly limit is 18. Reduce by 4 periods or raise the limit to 22." }
  ],
  "warnings": [],
  "demand": { "classroom_periods": 76, "lab_periods": 64, "tag_periods": { "computer": 40, "electronics": 24 }, "slots_per_week": 48 },
  "capacity": { "classrooms": 8, "labs": 6, "classroom_slots": 384, "lab_slots": 288, "rooms_total": 14 }
}
```

Structural diagnostics include duplicate ids, assignment-id collisions across courses/baskets/fixed
classes, fixed-class clashes/lunch crossing/faculty unavailability/room capacity/daily load, and
invalid references. Fixed classes without any division/faculty/room emit a `fixed_no_resource`
warning.

## Generation

### `POST /api/generate`

Request body:

```json
{
  "profiles": ["balanced", "student-comfort", "utilization"],
  "time_limit": 2.0,
  "pins": { "CSE-3A-DM-LEC#s0": ["Mon", 3, "C-102"] },
  "store": true,
  "seed": 42
}
```

- `profiles` — optional subset of at most 3 unique profile ids (default all three). An empty list
  returns `400`; unknown ids return `400` before feasibility is checked; duplicates or more than 3
  fail request validation with `422`.
- `time_limit` — CP-SAT seconds per variant (`0.5–30.0`, default from `KRAMAGRID_TIME_LIMIT`,
  clamped; invalid env values fall back to `2.0`).
- `pins` — optional assignment-id → `[day, period, room_id]` locks (max 500 entries). Pins are
  validated before solving: unknown assignment ids, attempts to pin a fixed class, unknown day or
  room, period outside `1..periods_per_day`, two sessions of the same course pinned to the same
  day, or basket options of one session pinned to different times return `422` and save nothing.
- `store` — save all variants in one transaction after every variant solves and verifies
  (default `true`). A failure in a later profile leaves no partial schedules saved.
- `seed` — solver random seed (default from `KRAMAGRID_SEED`, fallback `42`).

Response `GenerateResponse`:

```json
{
  "variants": [
    {
      "id": "e854983873ea",
      "name": "Student-Comfort Schedule",
      "profile": "student-comfort",
      "created_at": "2026-12-16T10:51:12+00:00",
      "assignments": [
        {
          "id": "CSE-3A-DBMS-LEC#s0", "source": "core", "subject": "Database Management Systems",
          "kind": "lecture", "day": "Mon", "period": 2, "duration": 1,
          "division_id": "CSE-3A", "batch": null,
          "faculty_id": "F01", "faculty_name": "Dr. Anil Sharma",
          "room_id": "C-102", "room_name": "Classroom 102",
          "course_id": "CSE-3A-DBMS-LEC", "basket_id": null, "option_id": null, "session_index": 0
        }
      ],
      "metrics": {
        "total_blocks": 110, "teaching_periods": 142,
        "room_utilization_pct": 49.3, "campus_utilization_pct": 21.1,
        "classroom_utilization_pct": 19.8, "lab_utilization_pct": 22.2,
        "student_gaps": 0, "late_periods": 0, "faculty_gaps": 0,
        "rooms_used": 6, "active_days_avg": 6.0, "faculty_load_spread": 13,
        "consecutive_breaches": 2, "score": 75.0
      },
      "status": "draft", "version": 1
    }
  ],
  "diagnostics": { "feasible": true, "errors": [], "warnings": [], "demand": {…}, "capacity": {…} }
}
```

Errors: `400` for empty/unknown profiles; `422` for request validation, an infeasible dataset, an
invalid pin, `429` for rate limiting, or a solver failure (`detail.message` explains why).

## Student timetable (published only)

### `GET /api/student/timetable?division_id=CSE-3A&batch=A`

Returns the currently published timetable only. Drafts and unpublished schedules are never exposed
here; returns `404` until a timetable has been published.

- `division_id` — optional filter to one division (core + fixed classes for that division plus all
  elective options, since every division attends baskets).
- `batch` — optional filter within `division_id`; `batch` without `division_id` returns `400`.
  Unknown division/batch returns `400`.

Response contains only student-safe fields:

```json
{
  "id": "e854983873ea", "name": "Student-Comfort Schedule", "profile": "student-comfort",
  "created_at": "…", "version": 1, "status": "published",
  "grid": { "days": ["Mon", "…"], "periods_per_day": 8, "lunch_after": 4, … },
  "divisions": [ { "id": "CSE-3A", "name": "CSE 3rd Semester — Section A", "year": 2,
                   "batches": [ { "id": "A", "size": 30 }, { "id": "B", "size": 30 } ] } ],
  "division_id": "CSE-3A", "batch": "A",
  "assignments": [ … ]
}
```

It deliberately omits the dataset snapshot, faculty/room/course lists, feasibility data and
metrics.

## Schedules

### `GET /api/schedules`

```json
{ "schedules": [ { "id": "…", "name": "Balanced Schedule", "profile": "balanced", "created_at": "…", "status": "draft", "version": 1, "score": 73.4, "metrics": {…} } ] }
```

### `GET /api/schedules/{id}` → full `Timetable` (404 if missing)

### `DELETE /api/schedules/{id}` → `{ "deleted": true }` (also removes its versions)

### `POST /api/schedules/{id}/publish` → `Timetable` with `status: "published"`

The schedule is verified against its dataset snapshot before publishing; invalid schedules return
`422` and remain unpublished. Any previously published schedule is reset to `draft`.

### `GET /api/schedules/{id}/verify`

Verifies the stored timetable against its dataset snapshot:

```json
{ "valid": true, "violations": [] }
```

### `GET /api/schedules/{id}/view?by=division&id=CSE-3A`

`by` ∈ `division | faculty | room | basket`. A division view includes its core + fixed classes plus
all elective options (every division attends baskets).

```json
{ "by": "division", "id": "CSE-3A", "assignments": [ … ] }
```

## Editing

### `GET /api/schedules/{id}/where-can-this-go/{assignment_id}`

URL-encode the assignment id (`#` → `%23`). Returns every placement that passes the verifier:

```json
{
  "assignment_id": "CSE-3A-DM-LEC#s0",
  "placements": [
    { "day": "Tue", "period": 1, "room_id": "C-101", "room_name": "Classroom 101" }
  ]
}
```

Fixed classes return an empty placement list.

### `POST /api/schedules/{id}/move`

```json
{
  "assignment_id": "CSE-3A-DM-LEC#s0",
  "day": "Tue",
  "period": 1,
  "room_id": "C-101",
  "resolve": false,
  "time_limit": 2.0
}
```

- `room_id` — optional. When omitted, the server tries every eligible room (preferring the
  current one) and saves the first placement that passes the verifier, all in one request.
- `resolve: false` — validate the edit; if valid, saved as a new version with the previous state
  snapshotted. The timetable keeps its current `status` (a published timetable stays live), so
  `draft`/`published` never flips on edit.
- `resolve: true` — pin the moved core session and re-solve the rest with CP-SAT (schedule name
  and publication status are preserved).

Response:

```json
{
  "valid": true,
  "violations": [],
  "schedule": { "id": "…", "version": 2, "assignments": [ … ], "metrics": {…}, … }
}
```

An invalid move returns `valid: false`, the violation list and `schedule: null`; the stored
schedule is unchanged. Moving fixed classes returns `400`. Rate limited (30/min default).

### `GET /api/schedules/{id}/versions`

```json
{ "versions": [ { "schedule_id": "…", "version": 1, "name": "Balanced Schedule", "profile": "balanced",
                  "created_at": "…", "status": "draft", "score": 73.4, "saved_at": "…" } ] }
```

Snapshots exclude the live row and are newest first. Each snapshot includes the dataset snapshot;
older snapshots beyond `KRAMAGRID_VERSION_RETENTION` (default 20) are pruned automatically.

### `POST /api/schedules/{id}/rollback/{version}`

Restores a snapshot as a new version (`version = current + 1`) after verifying the snapshot
against its own dataset snapshot, keeping the timetable's current `status` (draft stays draft,
published stays live). Returns the updated `Timetable`. `404` if the version does not exist; `422`
if the restored timetable is invalid.

## Substitutes

### `GET /api/schedules/{id}/substitutes?faculty_id=F01&day=Mon&period=2`

```json
{
  "assignment_id": "CSE-3A-DBMS-LEC#s0",
  "subject": "Database Management Systems",
  "day": "Mon",
  "period": 2,
  "faculty_id": "F01",
  "faculty_name": "Dr. Anil Sharma",
  "candidates": [
    {
      "faculty_id": "F04", "name": "Prof. Kavita Nair", "department": "CSE",
      "reasons": ["same department", "expertise: DBMS"],
      "weekly_load": 7, "max_per_week": 18, "daily_load": 2, "daily_limit": 4
    }
  ]
}
```

Only free, qualified, in-limit colleagues are returned, sorted by qualification strength then
lowest weekly load. `404` when the faculty has no movable class at that slot.

## Storage maintenance

### `POST /api/maintenance/storage`

Token-protected (`X-API-Key` when `KRAMAGRID_API_TOKEN` is set). Prunes old and orphaned snapshots
per schedule, runs `PRAGMA integrity_check`, checkpoints/truncates the WAL and optionally runs
`VACUUM` to reclaim disk space. Request body (all fields optional):

```json
{ "keep": 20, "vacuum": true }
```

- `keep` — snapshots to keep per schedule (`1–10000`, defaults to `KRAMAGRID_VERSION_RETENTION`).
- `vacuum` — default `true`; set `false` for prune + integrity check + WAL checkpoint only.

Example response:

```json
{
  "integrity": "ok",
  "vacuumed": true,
  "keep": 20,
  "wal_checkpoint_busy": false,
  "orphaned_versions_removed": 0,
  "stale_versions_removed": 3,
  "schedules": 2,
  "versions": 20,
  "orphaned_versions": 0,
  "database_bytes": 184320,
  "wal_bytes": 0
}
```

Returns `422` for invalid limits, and `500` if SQLite's integrity check fails (no vacuum is
performed on a damaged database). The same operation is available offline via
`backend/scripts/maintain_db.py`.

## Exports

### `GET /api/schedules/{id}/export.xlsx`

`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` workbook with sheets:

- `All Blocks` — one row per assignment
- one sheet per division — week grid with merged 2-period labs, elective basket options and lunch row
- `Faculty Loads` — weekly periods, limit, load % and block count per teacher

### `GET /api/schedules/{id}/export.csv`

Columns: `id,day,period,duration,subject,kind,division,batch,faculty,room,source,basket_id,option_id`.
