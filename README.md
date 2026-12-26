<div align="center">

# KramaGrid

### Smart Classroom & Timetable Scheduler — NEP 2020 aligned

**Krama (क्रम) = order.** KramaGrid turns a college's faculty, rooms, subjects, batches and NEP 2020
elective baskets into conflict-free timetables — solved with Google OR-Tools CP-SAT, verified by an
independent checker, and published in one click.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009688?logo=fastapi&logoColor=white)
![OR-Tools](https://img.shields.io/badge/OR--Tools-CP--SAT-4285F4)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.5-3178C6?logo=typescript&logoColor=white)

</div>

---

## Overview

Building a college timetable by hand takes days, still leaves clashes, and leaves rooms half empty.
KramaGrid replaces that with a real constraint-optimisation engine:

- **Feasibility first** — demand vs. capacity is checked before solving; problems are explained in
  plain English ("Computer labs need 160 period-slots but only 144 are available…").
- **Three optimised variants** — balanced, student-comfort and utilization-focused schedules are
  generated side by side and scored.
- **Independent verification** — a separate verifier re-checks every clash, room fit, faculty load
  and NEP basket rule; the solver's own word is never trusted.
- **Interactive editor** — drag a class to another slot, or click it to highlight every valid slot
  in green; *re-solve* pins the moved class and rebuilds everything else around it.
- **Version history** — every edit snapshots the previous state and can be rolled back.
- **Publish & export** — one published timetable for students, Excel workbook (division / faculty
  sheets), CSV and A4 print-ready sheets.

## Problem statement

Built for **Smart India Hackathon 2025** problem statements:

| | |
|---|---|
| **SIH25028** | Smart Classroom & Timetable Scheduler — Government of Jharkhand · Smart Education |
| **SIH25091** | AI-Based Timetable Generation System aligned with NEP 2020 for Multidisciplinary Education Structures — Higher Education Department, Government of Jammu & Kashmir |

Both statements share the same goal: replace manual, conflict-prone scheduling with a scalable,
NEP-2020-aligned timetable platform. KramaGrid addresses both with one product.

### What NEP 2020 changes

- **Elective baskets (MDC / AEC / VAC)** run concurrently: students from every division pick one
  option, each option has its own teacher and room. A timetable must schedule every option at the
  same time slot without clashes.
- **Labs by batch** — a division's practicals run separately for batch A and B, as 2-period blocks
  that never cross the lunch break and need a lab of the right type and capacity.
- **Flexibility with order** — credit-based, multidisciplinary structures need a scheduler that
  guarantees order without sacrificing choice.

## Features

### Scheduling engine
- Hard constraints: faculty clashes, room clashes, student/batch clashes, room kind + capacity +
  tag fit, faculty availability windows, weekly & daily load limits, fixed classes, lab continuity,
  lunch protection, one session per course per day.
- Soft objectives: student gaps, late periods (last two periods of the day), room concentration,
  faculty daily balance, consecutive-period caps — combined per profile.
- **Three profiles**: `balanced`, `student-comfort`, `utilization` — solved in parallel-ready runs
  and compared on measurable metrics.
- **Warm start**: a fast greedy heuristic respects all hard constraints and seeds CP-SAT with a
  complete feasible hint, so every run has a valid timetable in under a second.
- **Independent verifier** checks every output (and any manual move) against all hard rules.

### Web app
- **App shell** — icon sidebar navigation (hamburger menu on mobile), skip link, API-token dialog,
  toast notifications, skeleton loaders, keyboard-accessible controls, reduced-motion support and
  print-friendly layouts.
- **Dashboard** — hero panel with the live timetable and score ring, dataset/feasibility stat cards,
  demand-vs-capacity bars, quick actions and pipeline overview.
- **Generate** — one click produces 3 scored variants; a live progress panel shows elapsed time
  while CP-SAT solves, followed by ranked variant cards and a comparison table that highlights the
  best value in every metric row.
- **Schedules** — summary strip and searchable, status-filterable list with counts; publish and
  delete actions report through toasts.
- **Dataset** — feasibility banner, summary stat cards and tabbed tables for the dataset with
  per-tab search, row counts and reset/revalidate actions.
- **Timetable viewer & editor** — week grid filterable by Division, Faculty, Room or Elective basket;
  colour-coded lectures, 2-period labs, elective baskets and fixed classes; drag-and-drop or
  keyboard moves, *where can this go?* placement highlighting and a *Re-solve* switch that pins the
  moved class and lets CP-SAT rebuild the rest around it.
- **Substitute suggestions** — pick any class on a faculty timetable to see qualified, free
  colleagues who can cover it.
- **Version history** — every edit snapshots the previous version; restore any snapshot from the
  history panel. Restoring or editing a published timetable keeps it live.
- **Student view** — mobile-first timetable with day chips and class counts, day cards with time,
  faculty and room details, elective option cards and a clear draft-preview notice.
- **Publish & exports** — one live timetable; Excel workbook (division sheets, faculty loads, all
  blocks), CSV and print/PDF layout.

## How it works

```
Dataset  ──▶  Feasibility pre-check  ──▶  Greedy warm start  ──▶  CP-SAT solver
                                                                        │
        Publish / Export  ◀──  Version history  ◀──  Independent verifier
              │
              ▼
   Drag & drop editor  ──▶  where-can-this-go / re-solve
```

1. **Input dataset** — divisions (with lab batches), faculty (load limits, availability), rooms
   (kind, capacity, tags), courses (lecture/lab, duration, sessions per week), NEP elective baskets,
   fixed classes and the week grid.
2. **Feasibility pre-check** — validates references and compares demand against capacity with
   plain-language diagnostics and concrete fixes.
3. **Greedy warm start** — profile-aware greedy scheduler places the hardest blocks first (baskets,
   then labs, then lectures), minimising gaps, late periods and new rooms.
4. **CP-SAT** — Google OR-Tools solves the full model with the greedy schedule as a complete hint,
   then improves it within the time budget.
5. **Independent verifier** — recomputes all hard rules from scratch; a timetable is only stored
   and shown if it passes with zero violations.
6. **Edit, publish, export** — moves are validated (or re-solved around) by the same verifier;
   every change is versioned.

## Tech stack

| Layer | Technology |
|---|---|
| Solver | Python 3.11, **Google OR-Tools CP-SAT** |
| API | FastAPI, Pydantic v2, Uvicorn |
| Storage | SQLite (WAL, dataset snapshots, retention + maintenance) |
| Exports | openpyxl (Excel), CSV, print CSS |
| Frontend | React 18, TypeScript, Vite, React Router |
| Tests | pytest + FastAPI TestClient (177 tests, including security and deployment regressions) |

## Architecture

```
kramagrid/
├── backend/
│   ├── app/
│   │   ├── models.py        # Pydantic domain models (dataset + timetable)
│   │   ├── dataset.py       # load / save / reset the active dataset
│   │   ├── validation.py    # structural validation + feasibility pre-check
│   │   ├── roster.py        # shared student-group, room and time-grid helpers
│   │   ├── heuristic.py     # profile-aware greedy warm-start scheduler
│   │   ├── solver.py        # CP-SAT model, profiles, extraction, pins
│   │   ├── verifier.py      # independent hard-constraint checker
│   │   ├── scorer.py        # metrics + composite score (recomputed independently)
│   │   ├── suggest.py       # "where can this go?" feasible placement finder
│   │   ├── substitutes.py   # faculty leave / substitution suggestions
│   │   ├── storage.py       # SQLite schedules, snapshots, retention + maintenance
│   │   ├── export.py        # Excel workbook + CSV builders
│   │   ├── config.py        # environment-driven runtime config
│   │   ├── security.py      # API token, optional Basic Auth, headers, limits
│   │   ├── api.py           # REST endpoints
│   │   └── main.py          # app entrypoint + built frontend hosting
│   ├── data/seed_college.json
│   ├── scripts/generate_seed.py
│   ├── scripts/maintain_db.py
│   └── tests/               # pytest suite
├── frontend/
│   └── src/
│       ├── api.ts / types.ts / helpers.ts / hooks.ts
│       ├── components/      # Icons, Toast, PageHeader, StatCard, Skeleton, TimetableGrid, MetricsGrid
│       └── pages/           # Dashboard, Generate, Schedule, Schedules, Data, Student
└── docs/                    # architecture, API reference, demo script
```

### The CP-SAT model

- **Time representation** — time-indexed booleans: each session has one `BoolVar` per allowed
  absolute start slot (`day × periods + offset`). Lunch crossing and end-of-day are impossible by
  construction.
- **Clashes** — `NoOverlap` on interval variables per faculty, per room (optional intervals gated
  by room choice) and per student group (division + batch resources, so a batch lab clashes with
  its division's lectures and with basket time).
- **Room choice** — one `BoolVar` per eligible room for every session; eligibility = kind, capacity
  and tag (`computer` / `electronics` labs).
- **Elective baskets** — one shared time variable per basket session; every option runs then, in
  its own room, with its own teacher. All division/batch resources are blocked for the basket slot.
- **Fixed classes** — fixed intervals inserted into the faculty, room and group `NoOverlap` pools.
- **Symmetry breaking** — weekly sessions of the same course are interchangeable and ordered
  `t0 < t1 < t2`, which cuts the search space enormously.
- **Soft objectives** — exact gap indicators (maximal free intervals between busy periods inside a
  morning/afternoon block), late-period counts, boolean room-used indicators, faculty daily-load
  excess variables and consecutive-period slack variables. Weights differ per profile.
- **Warm start** — the greedy heuristic produces a complete feasible hint (including derived
  calendar/gap variables), so CP-SAT starts from a valid incumbent instead of searching cold.
- **Extraction** — the solved assignment is turned into `Assignment` records with human-readable
  faculty/room names, then scored by `scorer.py` and checked by `verifier.py`.

### Profiles

| Profile | Emphasis | Typical result on the sample college |
|---|---|---|
| `balanced` | all-round: gaps, rooms, fairness | 6 rooms, 0 student gaps, ~49% used-room utilization |
| `student-comfort` | fewest gaps and almost no late classes | 0 gaps, 0 late periods |
| `utilization` | concentrate classes into the fewest rooms | 5 rooms, ~59% used-room utilization |

### Scoring

`score = 0.40 × utilization + 0.25 × student compactness + 0.15 × late-period comfort
+ 0.10 × faculty compactness + 0.05 × load balance + 0.05 × consecutive-period compliance`

All metrics are recomputed from the final assignments — the scorer never relies on the solver's
internal objective.

## Quick start

**Requirements:** Python 3.11+ and Node 20+ (no database server needed).

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs · health: http://localhost:8000/api/health

### Frontend (development)

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 — proxies /api to :8000
```

### Single-server mode

```bash
cd frontend && npm run build   # outputs frontend/dist
# restart the backend — it serves the built app at http://localhost:8000
```

The backend automatically mounts `frontend/dist` (with SPA fallback) when it exists, so one
process serves both the API and the web app.

### Production container

```bash
cp .env.example .env          # set credentials / deployment options
docker compose up --build -d
docker compose ps
curl http://127.0.0.1:8000/api/health
```

The image is multi-stage (Node builds the frontend; Python slim serves API + static UI) and runs
as the non-root `appuser` with a read-only root filesystem, only `/tmp` writable as tmpfs, all
Linux capabilities dropped, `no-new-privileges`, a container healthcheck and
`restart: unless-stopped`. Compose publishes the port on `127.0.0.1` only; put TLS/reverse-proxy
termination in front of it. If that proxy sets `X-Forwarded-For`, set `FORWARDED_ALLOW_IPS` to the
proxy's IP/CIDR so client IPs are trusted correctly.

A named volume (`kramagrid-data`) persists `/app/backend/data` — `schedules.db` and any saved
active `dataset.json`. Set secrets in `.env` (ignored by git and Docker builds), not in the image.
For any shared deployment, enable at least one access gate in `.env`:
`KRAMAGRID_BASIC_AUTH_USER` + `KRAMAGRID_BASIC_AUTH_PASSWORD` for the whole app (health stays
public), and/or `KRAMAGRID_API_TOKEN` for mutating API routes via `X-API-Key`. Leave CORS empty
unless a separate frontend origin is used, and consider `KRAMAGRID_ENABLE_HSTS=true` and
`KRAMAGRID_DISABLE_DOCS=true` once served over HTTPS.

In the browser UI, click **API token** (top right) when the server has `KRAMAGRID_API_TOKEN`
configured; the token is kept in `sessionStorage` and sent as `X-API-Key` on mutating requests.

### Storage maintenance

Snapshots are retained per schedule according to `KRAMAGRID_VERSION_RETENTION` (default 20) and
older snapshots are pruned automatically. For operator maintenance — pruning orphaned/old
snapshots, checking SQLite integrity, truncating the WAL and reclaiming disk with `VACUUM` — run:

```bash
cd backend
.venv/bin/python scripts/maintain_db.py --keep 20
.venv/bin/python scripts/maintain_db.py --no-vacuum   # skip disk compaction
```

The same operation is available as the token-protected `POST /api/maintenance/storage` admin
endpoint. It returns the integrity result, rows pruned, remaining counts and database/WAL sizes.
Take a filesystem backup before maintenance if the database is important; `VACUUM` rewrites the
database file.

### Run the solver from the terminal

```bash
cd backend
.venv/bin/python scripts/generate_seed.py   # regenerate the sample college
.venv/bin/python -c "
from app.dataset import load_seed
from app.solver import solve_variants
from app.verifier import verify_timetable

ds = load_seed()
for tt in solve_variants(ds, time_limit=2.0):
    print(tt.profile, tt.metrics.score, 'violations:', len(verify_timetable(ds, tt.assignments)))
"
```

## API reference

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Liveness check |
| GET | `/api/meta` | Profiles with labels and descriptions |
| GET | `/api/dataset` | Active college dataset |
| PUT | `/api/dataset` | Save a structurally valid dataset (returns feasibility report; 422 if malformed) |
| POST | `/api/dataset/reset` | Restore the seeded sample college |
| POST | `/api/validate` | Feasibility pre-check (active or supplied dataset) |
| POST | `/api/generate` | Solve variants (`profiles`, `time_limit`, `pins`, `store`) |
| GET | `/api/student/timetable?division_id=&batch=` | Published-only student view (404 until published) |
| GET | `/api/schedules` | List saved schedules (summaries) |
| GET | `/api/schedules/{id}` | Full timetable |
| DELETE | `/api/schedules/{id}` | Delete schedule + its versions |
| POST | `/api/schedules/{id}/publish` | Publish after verification (others return to draft) |
| GET | `/api/schedules/{id}/verify` | Re-run the independent verifier |
| GET | `/api/schedules/{id}/view?by=&id=` | Filter by `division`, `faculty`, `room`, `basket` |
| GET | `/api/schedules/{id}/where-can-this-go/{assignment}` | All valid placements for one class |
| GET | `/api/schedules/{id}/substitutes?faculty_id=&day=&period=` | Free qualified substitutes |
| GET | `/api/schedules/{id}/versions` | Retained version snapshots (newest first) |
| POST | `/api/schedules/{id}/rollback/{version}` | Restore a verified snapshot as a new version (keeps draft/published state) |
| POST | `/api/schedules/{id}/move` | Validate a move (auto-picks a valid room when `room_id` is omitted) or `resolve: true` to re-solve around it |
| POST | `/api/maintenance/storage` | Prune snapshots, check integrity, checkpoint/VACUUM SQLite |
| GET | `/api/schedules/{id}/export.xlsx` | Excel workbook |
| GET | `/api/schedules/{id}/export.csv` | CSV export |

Routes that mutate state require `X-API-Key` when `KRAMAGRID_API_TOKEN` is configured. Interactive
documentation with schemas is available at `/docs` (Swagger UI).

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `KRAMAGRID_DB` | `backend/data/schedules.db` | SQLite database path |
| `KRAMAGRID_TIME_LIMIT` | `2.0` | Default CP-SAT seconds per variant, clamped to `0.5–30.0` (invalid values fall back to `2.0`) |
| `KRAMAGRID_SEED` | `42` | Default solver random seed |
| `KRAMAGRID_CORS_ORIGINS` | _(empty)_ | Comma-separated explicit trusted origins; empty = same-origin only; `*` ignored |
| `KRAMAGRID_API_TOKEN` | _(empty)_ | Optional operator token required via `X-API-Key` on state-changing routes |
| `KRAMAGRID_BASIC_AUTH_USER` | _(empty)_ | Optional app-wide HTTP Basic Auth username (must be paired with password) |
| `KRAMAGRID_BASIC_AUTH_PASSWORD` | _(empty)_ | Optional app-wide HTTP Basic Auth password; `/api/health` stays public |
| `KRAMAGRID_RATE_LIMIT_GENERATE` | `6` | Max `POST /api/generate` requests per client per minute |
| `KRAMAGRID_RATE_LIMIT_MOVE` | `30` | Max `POST /api/schedules/{id}/move` requests per client per minute |
| `KRAMAGRID_MAX_BODY_BYTES` | `2000000` | Maximum accepted HTTP request body size |
| `KRAMAGRID_SOLVER_CONCURRENCY` | `1` | Maximum concurrent CP-SAT solver runs per process (`1–8`) |
| `KRAMAGRID_VERSION_RETENTION` | `20` | Historical snapshots kept per schedule (minimum `1`; older snapshots pruned) |
| `KRAMAGRID_ENABLE_HSTS` | `false` | Emit HSTS header when serving over HTTPS |
| `KRAMAGRID_DISABLE_DOCS` | `false` | Disable `/docs`, `/redoc` and `/openapi.json` |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Trusted reverse-proxy IPs/CIDRs for `X-Forwarded-*` when running behind a proxy |

## Sample dataset

The seeded sample college (`backend/data/seed_college.json`, regenerable with
`scripts/generate_seed.py`):

- **6 divisions** across CSE and ECE, each split into lab batches A/B
- **24 faculty** with weekly/daily load limits, availability windows and subject tags
- **14 rooms** — 8 classrooms, 3 computer labs, 3 electronics labs
- **56 course offerings** → **110 weekly sessions** (lectures, 32 batch lab blocks, 6 elective options,
  2 fixed classes)
- **3 NEP elective baskets** (MDC, AEC, VAC) with two options each

## Testing

```bash
cd backend
.venv/bin/pytest -q        # 177 tests: solver, verifier, scorer, exports, API, storage, security, deployment
```

The suite covers:

- **validation** — structural errors, assignment-id collisions, fixed-class checks and every
  plain-language feasibility diagnostic
- **solver** — every required block present, zero verifier violations across all three profiles,
  lab continuity/lunch, basket concurrency, pins (including invalid pin rejection), infeasible inputs
- **verifier** — 15 adversarial tests planting each kind of violation (clashes, room fit, lunch,
  availability, load limits, basket desync, fixed-class moves)
- **heuristic** — greedy validity, determinism, pins, profile sensitivity
- **scorer** — gap counting, lunch semantics, consecutive breaches, metric bounds
- **exports** — workbook structure, sheets, concurrent lab rows, CSV format
- **API** — generation → view → edit → resolve → publish → export, student published-only view,
  dataset snapshots and verified rollback, auto-room moves, preserved names and publication state,
  atomic generation failure handling
- **storage** — snapshots, restore, delete, retention pruning, orphan cleanup, WAL/integrity/VACUUM
  maintenance and maintenance CLI
- **security** — API token, optional Basic Auth, rate limits, body-size limits, headers, CORS
- **deployment** — Dockerfile/Compose hardening, healthcheck, ignored secrets/runtime state, SPA
  fallback (client routes serve the app; missing API paths and assets return real 404s)

Frontend production build is type-checked with `npm run build` (`tsc --noEmit && vite build`).

## Roadmap

- [ ] Faculty leave import & automatic substitution plan
- [ ] Multi-shift / multi-campus datasets
- [ ] Substitution swaps accepted from the faculty portal
- [ ] Room capacity soft goals per subject type
- [ ] Frontend unit tests (Vitest) and end-to-end tests
- [ ] Google OR-Tools parameter tuning for very large datasets

## Credits

Built by **Deepak Kanyal** as a Smart India Hackathon 2025 project.

- **Problem statements:** SIH25028 & SIH25091 — Smart Education / NEP 2020 aligned timetable
  generation
- **Solver:** Google OR-Tools CP-SAT
- **Name:** *Krama* (क्रम) is Sanskrit for order, sequence, method — the literal meaning of a
  timetable.
