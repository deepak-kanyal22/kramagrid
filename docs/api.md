# KramaGrid — API Reference

Base URL: `http://localhost:8000/api` — interactive Swagger UI at `/docs`.

All request and response bodies are JSON unless noted. Error responses use
`{"detail": "..."}` or `{"detail": {"message": ..., "feasibility": ...}}`.

Security defaults: request bodies are limited to 2 MB (`KRAMAGRID_MAX_BODY_BYTES`),
CORS is same-origin only unless `KRAMAGRID_CORS_ORIGINS` lists explicit origins, and
if `KRAMAGRID_API_TOKEN` is set, mutating routes require an `X-API-Key` header.

## Meta & health

### `GET /api/health`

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

Returns the active `CollegeDataset` (seed sample college unless edited via `PUT`).

### `PUT /api/dataset`

Body: full `CollegeDataset`. Saves it as the active dataset and returns the feasibility report:

```json
{ "saved": true, "feasibility": { "feasible": true, "errors": [], "warnings": [], "demand": {…}, "capacity": {…} } }
```

### `POST /api/dataset/reset`

Restores the seeded sample college. Returns `{ "dataset": {…}, "feasibility": {…} }`.

### `POST /api/validate`

Body: optional `CollegeDataset` (omit to validate the active one). Returns `FeasibilityReport`:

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

- `profiles` — optional subset of at most 3 unique profile ids (default all three)
- `time_limit` — CP-SAT seconds per variant (0.5–30, default 2.0)
- `pins` — optional assignment-id → `[day, period, room_id]` locks (max 500 entries)
- `store` — save variants to the schedule store (default true)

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

Errors: `422` when the dataset is infeasible or the solver cannot satisfy constraints; `400` for an
unknown profile.

## Schedules

### `GET /api/schedules`

```json
{ "schedules": [ { "id": "…", "name": "Balanced Schedule", "profile": "balanced", "created_at": "…", "status": "draft", "version": 1, "score": 73.4, "metrics": {…} } ] }
```

### `GET /api/schedules/{id}` → full `Timetable` (404 if missing)

### `DELETE /api/schedules/{id}` → `{ "deleted": true }` (also removes its versions)

### `POST /api/schedules/{id}/publish` → `Timetable` with `status: "published"`

Any previously published schedule is reset to `draft`.

### `GET /api/schedules/{id}/verify`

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

- `resolve: false` — validate the edit; if valid, saved as a new version.
- `resolve: true` — pin the moved core session and re-solve the rest with CP-SAT.

Response:

```json
{
  "valid": true,
  "violations": [],
  "schedule": { "id": "…", "version": 2, "assignments": [ … ], "metrics": {…}, … }
}
```

An invalid move returns `valid: false`, the violation list and `schedule: null`; the stored
schedule is unchanged. Moving fixed classes returns `400`.

### `GET /api/schedules/{id}/versions`

```json
{ "versions": [ { "schedule_id": "…", "version": 1, "name": "Balanced Schedule", "profile": "balanced",
                  "created_at": "…", "status": "draft", "score": 73.4, "saved_at": "…" } ] }
```

Snapshots exclude the live row. Newest first.

### `POST /api/schedules/{id}/rollback/{version}`

Restores a snapshot as a new draft version (`version = current + 1`). Returns the updated
`Timetable`. `404` if the version does not exist.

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

## Exports

### `GET /api/schedules/{id}/export.xlsx`

`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` workbook with sheets:

- `All Blocks` — one row per assignment
- one sheet per division — week grid with merged 2-period labs, elective basket options and lunch row
- `Faculty Loads` — weekly periods, limit, load % and block count per teacher

### `GET /api/schedules/{id}/export.csv`

Columns: `id,day,period,duration,subject,kind,division,batch,faculty,room,source,basket_id,option_id`.
