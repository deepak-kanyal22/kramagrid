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
![License](https://img.shields.io/badge/License-MIT-green)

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
- **Dashboard** — dataset stats, feasibility pre-check, published timetable, pipeline overview.
- **Generate** — one click produces 3 scored variants with a side-by-side comparison table.
- **Timetable viewer** — week grid filterable by Division, Faculty, Room or Elective basket;
  colour-coded lectures, 2-period labs, elective baskets and fixed classes.
- **Drag-and-drop editor** — drop a class onto an empty slot, or click a class to highlight every
  valid placement in green ("Where can this go?"). Enable *Re-solve* to pin the moved class and
  let CP-SAT rebuild the rest around it.
- **Substitute suggestions** — pick any class on a faculty timetable to see qualified, free
  colleagues who can cover it.
- **Version history** — every edit snapshots the previous version; restore any snapshot.
- **Publish** — one live timetable; students get a mobile-friendly view.
- **Exports** — Excel workbook (division sheets, faculty loads, all blocks), CSV, print/PDF layout.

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
