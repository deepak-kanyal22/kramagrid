# KramaGrid — SIH Demo Script (5 minutes)

A ready-made walkthrough for a Smart India Hackathon pitch (SIH25028 / SIH25091). It uses only the
seeded sample college — no setup beyond `uvicorn` + `npm run build`.

## Before you start

```bash
cd backend && .venv/bin/uvicorn app.main:app --port 8000 &
cd ../frontend && npm run build
# restart the backend so it serves frontend/dist at http://localhost:8000
```

Open http://localhost:8000 in a browser. Have a second tab open on the dataset page.

If the backend is started with `KRAMAGRID_API_TOKEN=…`, click **API token** (top right) and enter
it before generating or editing; the UI sends `X-API-Key` automatically. Setting
`KRAMAGRID_BASIC_AUTH_USER` and `KRAMAGRID_BASIC_AUTH_PASSWORD` optionally gates the whole app
(except `/api/health`) behind HTTP Basic Auth.

## The pitch (30 seconds)

> "Colleges spend 3–5 days building timetables manually and still end up with 10–20 clashes.
> KramaGrid is a CP-SAT scheduling engine built for NEP 2020's multidisciplinary structure:
> elective baskets, lab batches, faculty load limits and fixed classes — solved in seconds,
> verified independently, and editable with drag-and-drop. *Krama* means order."

## Walkthrough

### 1. Dashboard — the hospital board (30 s)

- Point at the stat cards: **6 divisions, 24 faculty, 14 rooms, 110 weekly sessions, 3 elective
  baskets**.
- Point at **Feasibility pre-check**: green *Feasible*, classroom demand 76 / 384 slots, lab
  demand 64 / 288 slots.
- Say: "Before any solver runs, demand vs. capacity is checked and explained in plain English."

### 2. Dataset — model the NEP reality (45 s)

Open **Dataset**. Tabs:

- **Elective baskets** — show MDC / AEC / VAC: two options each, running at the same time, each
  with its own teacher and room. "This is what breaks naive timetable generators."
- **Courses** — labs by batch A/B, 2 periods, room tags (`computer`, `electronics`).
- **Faculty** — weekly/daily limits and availability windows (e.g. Ritu Bansal unavailable on
  Saturdays).

Optional: show `POST /api/validate` failure in Swagger — set a teacher's limit to 4 and the report
explains exactly how many periods to remove. (A structurally malformed `PUT /api/dataset` returns
422 without replacing the active dataset.)

### 3. Generate — three optimised variants (60 s)

Open **Generate** → *Generate 3 variants* (2 s per variant, ~7 s total).

- Cards are ranked by composite score with a **Best score** badge: **Balanced**,
  **Student-Comfort** (best score, 0 gaps, 0 late periods) and **Utilization-Focused** (5 rooms,
  ~59% used-room utilization).
- Point at the comparison table: same dataset, three different trade-offs, and the best value in
  each metric row is highlighted. "The admin picks the timetable that fits their priorities."
- Say: "Each variant is solved with Google OR-Tools CP-SAT, warm-started with a fast greedy
  heuristic, and checked by an independent verifier — zero violations before it is even shown."

### 4. Timetable — the grid (45 s)

Click **Open timetable** on the best variant.

- Show the week grid: colour-coded lectures, 2-period labs spanning two slots, the amber elective
  basket cell listing both options, fixed classes, lunch row.
- Switch filters: **Division CSE-3A → Faculty Dr. Anil Sharma → Room C-101 → Basket MDC-1**.
- Click **Verify** → "Independent verifier: 0 violations — schedule is valid."

### 5. Edit like a HOD (60 s)

- Click any lecture block → *"Where can this go?"* — valid slots highlight in green with ✓.
- Click a green slot → moved, saved as version 2, verifier confirms valid. If several rooms fit
  that slot, a room chooser appears in the green banner before the move is sent.
- Drag another class onto a bad slot → conflicts listed in red with names and periods; the stored
  schedule is untouched. A valid drag lets the server pick a free eligible room in one request.
- Switch on **Re-solve around move**, drag a lecture to a valid slot → CP-SAT pins the lecture
  and rebuilds everything else around it.
- Click **History** → show version 1 snapshot → **Restore** → confirm → saved as a new version
  (a published timetable stays published through edits and restores).

### 6. Faculty leave & substitutes (30 s)

- On a faculty view, scroll to **Substitute suggestions** → *Find substitute* on a class → list of
  qualified, free colleagues with expertise reasons and current load.
- Say: "When a teacher takes leave, the HOD sees who can cover the class at that exact period."

### 7. Publish & export (30 s)

- **Publish** → badge turns green; only one timetable is live. Editing or restoring a published
  timetable keeps it live for students.
- Open **Student** (or resize to 390 px) → phone view for CSE-3A with **All days** and per-day
  chips showing class counts, day cards, and elective option cards.
- Back on the timetable: **Excel** (division sheets + faculty loads), **CSV**, **Print / PDF**
  (A4 landscape sheet).

### 8. Close (20 s)

- "Hard constraints guaranteed by CP-SAT, verified by an independent checker; soft metrics scored
  transparently; editing and rollback are versioned; exports ready for notice boards and ERP."
- Mention test suite: **177 backend tests** including adversarial verifier tests, security
  regression tests, storage/retention maintenance and deployment checks.

## Technical Q&A cheat sheet

| Question | Answer |
|---|---|
| Is this just a greedy script? | No — greedy is only the warm start; the model is CP-SAT with exact gap variables, symmetry breaking and `NoOverlap` resources. |
| Why NEP 2020? | Elective baskets (MDC/AEC/VAC) are modeled as concurrent option sets blocking all student cohorts; labs by batch; flexible loads. |
| How fast? | Greedy feasible schedule in ~0.02 s; 3 optimised variants in ~6 s (2 s each). |
| What if constraints conflict? | Feasibility pre-check explains demand/supply gaps; solver errors return a human-readable message. |
| How do you trust the output? | `verifier.py` independently re-checks all hard rules; every stored schedule passes with 0 violations. |
| Where is data stored? | SQLite (`schedules` + `schedule_versions` snapshots, WAL mode, bounded retention via `KRAMAGRID_VERSION_RETENTION`; prune/vacuum with `scripts/maintain_db.py`). |
| Does it scale? | Time-indexed model, symmetry breaking, warm start; multi-department/multi-shift is data-only — add divisions/rooms. |
| Can I plug my college? | Yes — edit `dataset` JSON via `PUT /api/dataset` or regenerate the seed script. |
