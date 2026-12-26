"""KramaGrid REST API."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from . import storage
from .config import default_seed, default_time_limit
from .security import (
    rate_limit_generate,
    rate_limit_move,
    require_admin_token,
    solver_slot,
    SolverBusyError,
)
from .dataset import load_active, reset_active, save_active
from .export import build_csv, build_xlsx
from .models import (
    Assignment,
    CollegeDataset,
    FeasibilityReport,
    GenerateResponse,
    StudentDivision,
    StudentTimetable,
    Timetable,
    Violation,
)
from .scorer import compute_metrics
from .substitutes import suggest_substitutes
from .suggest import candidate_rooms, find_valid_placements
from .solver import (
    PROFILE_LABELS,
    PROFILE_ORDER,
    PROFILES,
    SolverError,
    TimetableSolver,
)
from .validation import check_feasibility, validate_dataset as validate_dataset_structure
from .verifier import verify_timetable

router = APIRouter(prefix="/api")

PROFILE_DESCRIPTIONS = {
    "balanced": "Good all-round timetable: few student gaps, compact rooms and balanced faculty load.",
    "student-comfort": "Prioritises compact student days — fewest gaps and almost no late-period classes.",
    "utilization": "Concentrates classes into the fewest possible rooms for maximum room utilization.",
}


class GenerateRequest(BaseModel):
    profiles: list[str] | None = Field(default=None, max_length=3)
    time_limit: float = Field(default_factory=default_time_limit, ge=0.5, le=30.0)
    pins: dict[str, tuple[str, int, str]] | None = None
    store: bool = True
    seed: int = Field(default_factory=default_seed)

    @field_validator("profiles")
    @classmethod
    def unique_profiles(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("profiles must be unique")
        return value

    @field_validator("pins")
    @classmethod
    def bounded_pins(cls, value: dict | None) -> dict | None:
        if value is not None and len(value) > 500:
            raise ValueError("pins may contain at most 500 entries")
        return value


class MoveRequest(BaseModel):
    assignment_id: str
    day: str
    period: int = Field(ge=1)
    # Omit to let the server pick the first valid eligible room.
    room_id: str | None = None
    resolve: bool = False
    time_limit: float = Field(default=2.0, ge=0.5, le=60.0)


class StorageMaintenanceRequest(BaseModel):
    keep: int | None = Field(default=None, ge=1, le=10000)
    vacuum: bool = True


class MoveResponse(BaseModel):
    valid: bool
    violations: list[Violation] = []
    schedule: Timetable | None = None


class Placement(BaseModel):
    day: str
    period: int
    room_id: str
    room_name: str | None = None


class WhereCanThisGoResponse(BaseModel):
    assignment_id: str
    placements: list[Placement]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _get_or_404(schedule_id: str) -> Timetable:
    tt = storage.get_schedule(schedule_id)
    if tt is None:
        raise HTTPException(status_code=404, detail=f"Schedule '{schedule_id}' not found")
    return tt


def _dataset_for(tt: Timetable) -> CollegeDataset:
    """The dataset snapshot a timetable was generated/edited against.

    Legacy rows saved before snapshots existed fall back to the active dataset.
    """
    return tt.dataset if tt.dataset is not None else load_active()


def _verify_timetable_or_422(ds: CollegeDataset, tt: Timetable, action: str) -> None:
    """Refuse state-changing actions that would persist/publish an invalid timetable."""
    violations = verify_timetable(ds, tt.assignments)
    if violations:
        raise HTTPException(
            status_code=422,
            detail={
                "message": f"Cannot {action} an invalid timetable",
                "violations": [v.model_dump() for v in violations[:20]],
            },
        )


def _filter_assignments(
    ds: CollegeDataset, assignments: list[Assignment], by: str, target: str
) -> list[Assignment]:
    if by == "division":
        return [
            a
            for a in assignments
            if (a.source == "core" and a.division_id == target)
            or (a.source == "fixed" and a.division_id == target)
            or a.source == "elective"
        ]
    if by == "faculty":
        return [a for a in assignments if a.faculty_id == target]
    if by == "room":
        return [a for a in assignments if a.room_id == target]
    if by == "basket":
        return [a for a in assignments if a.basket_id == target]
    raise HTTPException(
        status_code=400,
        detail=f"Unsupported view '{by}'. Use division, faculty, room or basket.",
    )


# ---------------------------------------------------------------------------
# meta
# ---------------------------------------------------------------------------


@router.get("/meta")
def get_meta() -> dict:
    return {
        "profiles": [
            {
                "id": p,
                "label": PROFILE_LABELS[p],
                "description": PROFILE_DESCRIPTIONS.get(p, ""),
            }
            for p in PROFILE_ORDER
        ]
    }


# ---------------------------------------------------------------------------
# dataset
# ---------------------------------------------------------------------------


@router.get("/dataset", response_model=CollegeDataset)
def get_dataset() -> CollegeDataset:
    return load_active()


@router.put("/dataset", dependencies=[Depends(require_admin_token)])
def put_dataset(dataset: CollegeDataset) -> dict:
    report = check_feasibility(dataset)
    structural = [
        issue
        for issue in validate_dataset_structure(dataset)
        if issue.severity == "error"
    ]
    if structural:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Dataset has structural validation errors and was not saved",
                "errors": [issue.model_dump() for issue in structural],
                "feasibility": report.model_dump(),
            },
        )
    save_active(dataset)
    return {"saved": True, "feasibility": report.model_dump()}


@router.post("/dataset/reset", dependencies=[Depends(require_admin_token)])
def reset_dataset() -> dict:
    ds = reset_active()
    return {"dataset": ds.model_dump(), "feasibility": check_feasibility(ds).model_dump()}


@router.post("/validate", response_model=FeasibilityReport)
def validate_dataset(dataset: CollegeDataset | None = None) -> FeasibilityReport:
    ds = dataset if dataset is not None else load_active()
    return check_feasibility(ds)


# ---------------------------------------------------------------------------
# storage maintenance
# ---------------------------------------------------------------------------


@router.post("/maintenance/storage", dependencies=[Depends(require_admin_token)])
def maintain_storage(req: StorageMaintenanceRequest) -> dict:
    """Prune old snapshots, run an integrity check and compact SQLite."""
    try:
        return storage.maintain_storage(keep=req.keep, vacuum=req.vacuum)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# generation
# ---------------------------------------------------------------------------


@router.post(
    "/generate",
    response_model=GenerateResponse,
    dependencies=[Depends(require_admin_token), Depends(rate_limit_generate)],
)
def generate(req: GenerateRequest) -> GenerateResponse:
    profiles = req.profiles if req.profiles is not None else list(PROFILE_ORDER)
    if not profiles:
        raise HTTPException(
            status_code=400,
            detail="profiles must contain at least one profile id",
        )
    unknown = [p for p in profiles if p not in PROFILES]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown profile(s): {unknown}")

    ds = load_active()
    report = check_feasibility(ds)
    if not report.feasible:
        raise HTTPException(status_code=422, detail={"message": "Dataset is not feasible", "feasibility": report.model_dump()})

    variants: list[Timetable] = []
    try:
        with solver_slot():
            for i, profile in enumerate(profiles):
                solver = TimetableSolver(
                    ds,
                    profile=profile,
                    time_limit=req.time_limit,
                    random_seed=req.seed + i,
                )
                tt = solver.solve(pins=req.pins)
                violations = verify_timetable(ds, tt.assignments)
                if violations:
                    raise HTTPException(
                        status_code=500,
                        detail={
                            "message": "Solver produced an invalid timetable",
                            "violations": [v.model_dump() for v in violations[:10]],
                        },
                    )
                tt.dataset = ds.model_copy(deep=True)
                variants.append(tt)
    except SolverBusyError:
        raise HTTPException(
            status_code=429,
            detail="Solver is busy; retry shortly",
        ) from None
    except SolverError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": str(exc), "feasibility": report.model_dump()},
        ) from exc

    # Only persist once every requested variant has been solved and verified,
    # so a failed profile never leaves earlier variants partially saved.
    if req.store:
        storage.save_schedules(variants)
    return GenerateResponse(variants=variants, diagnostics=report)


# ---------------------------------------------------------------------------
# schedules
# ---------------------------------------------------------------------------


@router.get("/schedules")
def list_schedules() -> dict:
    return {"schedules": storage.list_schedules()}


# ---------------------------------------------------------------------------
# public/student view (published timetable only)
# ---------------------------------------------------------------------------


def _student_assignments(
    ds: CollegeDataset,
    assignments: list[Assignment],
    division_id: str | None,
    batch: str | None,
) -> list[Assignment]:
    if division_id is None:
        if batch is not None:
            raise HTTPException(status_code=400, detail="batch requires division_id")
        return assignments
    div = next((d for d in ds.divisions if d.id == division_id), None)
    if div is None:
        raise HTTPException(status_code=400, detail=f"Unknown division '{division_id}'")
    if batch is not None and not any(b.id == batch for b in div.batches):
        raise HTTPException(
            status_code=400,
            detail=f"Unknown batch '{batch}' for division '{division_id}'",
        )
    out: list[Assignment] = []
    for a in assignments:
        if a.source == "elective":
            out.append(a)
            continue
        if a.division_id != division_id:
            continue
        if batch is not None and a.batch is not None and a.batch != batch:
            continue
        out.append(a)
    return out


@router.get("/student/timetable", response_model=StudentTimetable)
def student_timetable(
    division_id: str | None = Query(default=None),
    batch: str | None = Query(default=None),
) -> StudentTimetable:
    """Published timetable only; drafts are never exposed here."""
    tt = storage.get_published_schedule()
    if tt is None:
        raise HTTPException(status_code=404, detail="No timetable has been published yet")
    ds = _dataset_for(tt)
    assignments = _student_assignments(ds, tt.assignments, division_id, batch)
    return StudentTimetable(
        id=tt.id,
        name=tt.name,
        profile=tt.profile,
        created_at=tt.created_at,
        version=tt.version,
        grid=ds.grid,
        divisions=[
            StudentDivision(id=d.id, name=d.name, year=d.year, batches=d.batches)
            for d in ds.divisions
        ],
        assignments=assignments,
        division_id=division_id,
        batch=batch,
    )


@router.get("/schedules/{schedule_id}", response_model=Timetable)
def get_schedule(schedule_id: str) -> Timetable:
    return _get_or_404(schedule_id)


@router.delete("/schedules/{schedule_id}", dependencies=[Depends(require_admin_token)])
def delete_schedule(schedule_id: str) -> dict:
    if not storage.delete_schedule(schedule_id):
        raise HTTPException(status_code=404, detail=f"Schedule '{schedule_id}' not found")
    return {"deleted": True}


@router.post("/schedules/{schedule_id}/publish", response_model=Timetable, dependencies=[Depends(require_admin_token)])
def publish_schedule(schedule_id: str) -> Timetable:
    tt = _get_or_404(schedule_id)
    _verify_timetable_or_422(_dataset_for(tt), tt, "publish")
    published = storage.publish_schedule(schedule_id)
    if published is None:
        raise HTTPException(status_code=404, detail=f"Schedule '{schedule_id}' not found")
    return published


@router.get("/schedules/{schedule_id}/versions")
def list_schedule_versions(schedule_id: str) -> dict:
    _get_or_404(schedule_id)
    return {"versions": storage.list_versions(schedule_id)}


@router.post("/schedules/{schedule_id}/rollback/{version}", response_model=Timetable, dependencies=[Depends(require_admin_token)])
def rollback_schedule(schedule_id: str, version: int) -> Timetable:
    current = _get_or_404(schedule_id)
    old = storage.get_version(schedule_id, version)
    if old is None:
        raise HTTPException(
            status_code=404,
            detail=f"Version {version} not found for schedule '{schedule_id}'",
        )
    ds = old.dataset if old.dataset is not None else _dataset_for(current)
    _verify_timetable_or_422(ds, old, "restore")
    restored = storage.restore_version(schedule_id, version)
    if restored is None:
        raise HTTPException(
            status_code=404,
            detail=f"Version {version} not found for schedule '{schedule_id}'",
        )
    return restored


@router.get("/schedules/{schedule_id}/substitutes")
def substitute_suggestions(
    schedule_id: str,
    faculty_id: str = Query(...),
    day: str = Query(...),
    period: int = Query(..., ge=1),
) -> dict:
    """Qualified, free colleagues who could cover a class at (day, period)."""
    tt = _get_or_404(schedule_id)
    ds = _dataset_for(tt)
    result = suggest_substitutes(ds, tt.assignments, faculty_id, day, period)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"No movable class of faculty '{faculty_id}' at {day} period {period}",
        )
    return result


@router.get("/schedules/{schedule_id}/verify")
def verify_schedule(schedule_id: str) -> dict:
    tt = _get_or_404(schedule_id)
    ds = _dataset_for(tt)
    violations = verify_timetable(ds, tt.assignments)
    return {"valid": not violations, "violations": [v.model_dump() for v in violations]}


@router.get(
    "/schedules/{schedule_id}/where-can-this-go/{assignment_id}",
    response_model=WhereCanThisGoResponse,
)
def where_can_this_go(schedule_id: str, assignment_id: str) -> WhereCanThisGoResponse:
    """Every valid (day, period, room) placement for one assignment."""
    tt = _get_or_404(schedule_id)
    ds = _dataset_for(tt)
    if not any(a.id == assignment_id for a in tt.assignments):
        raise HTTPException(status_code=404, detail=f"Assignment '{assignment_id}' not found")
    placements = find_valid_placements(ds, tt.assignments, assignment_id)
    return WhereCanThisGoResponse(
        assignment_id=assignment_id,
        placements=[Placement(**p) for p in placements],
    )


@router.get("/schedules/{schedule_id}/view")
def schedule_view(
    schedule_id: str,
    by: str = Query(default="division"),
    target: str = Query(alias="id"),
) -> dict:
    tt = _get_or_404(schedule_id)
    ds = _dataset_for(tt)
    filtered = _filter_assignments(ds, tt.assignments, by, target)
    return {"by": by, "id": target, "assignments": [a.model_dump() for a in filtered]}


# ---------------------------------------------------------------------------
# drag-and-drop move (validate or re-solve around the moved lecture)
# ---------------------------------------------------------------------------


def _apply_move(
    assignments: list[Assignment],
    target: Assignment,
    day: str,
    period: int,
    room_id: str,
    room_name: str,
) -> None:
    """Apply one validated move in place (elective options move together)."""
    if target.source == "elective":
        # all options of the basket session move to the new time together;
        # only the targeted option changes room.
        for a in assignments:
            if (
                a.source == "elective"
                and a.basket_id == target.basket_id
                and a.session_index == target.session_index
            ):
                a.day = day
                a.period = period
    else:
        target.day = day
        target.period = period
    target.room_id = room_id
    target.room_name = room_name


def _auto_room_ids(ds: CollegeDataset, target: Assignment) -> list[str]:
    """Eligible rooms for an automatic move, preferring the current room."""
    candidates = candidate_rooms(ds, target.id)
    ordered: list[str] = []
    if target.room_id and any(r.id == target.room_id for r in candidates):
        ordered.append(target.room_id)
    for room in candidates:
        if room.id not in ordered:
            ordered.append(room.id)
    return ordered


@router.post(
    "/schedules/{schedule_id}/move",
    response_model=MoveResponse,
    dependencies=[Depends(require_admin_token), Depends(rate_limit_move)],
)
def move_assignment(schedule_id: str, req: MoveRequest) -> MoveResponse:
    tt = _get_or_404(schedule_id)
    ds = _dataset_for(tt)
    snapshot = tt.dataset if tt.dataset is not None else ds.model_copy(deep=True)
    idx = next((i for i, a in enumerate(tt.assignments) if a.id == req.assignment_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail=f"Assignment '{req.assignment_id}' not found")

    if req.day not in ds.grid.days:
        raise HTTPException(status_code=400, detail=f"Unknown day '{req.day}'")
    if not (1 <= req.period <= ds.grid.periods_per_day):
        raise HTTPException(
            status_code=400,
            detail=f"Period must be between 1 and {ds.grid.periods_per_day}",
        )
    rooms_by_id = {r.id: r for r in ds.rooms}
    if req.room_id is not None and req.room_id not in rooms_by_id:
        raise HTTPException(status_code=400, detail=f"Unknown room '{req.room_id}'")

    target = tt.assignments[idx]
    if target.source == "fixed":
        raise HTTPException(
            status_code=400,
            detail="Fixed classes are pinned by the dataset and cannot be moved here.",
        )
    if target.source == "elective" and req.resolve:
        raise HTTPException(
            status_code=400,
            detail="Re-solve is only supported for core sessions; move elective options as a validated edit.",
        )

    # ---- resolve mode: pin the moved lecture and re-schedule around it ----
    if req.resolve:
        room_id = req.room_id
        if room_id is None:
            candidates = _auto_room_ids(ds, target)
            if not candidates:
                raise HTTPException(
                    status_code=400,
                    detail=f"No eligible room for '{target.subject}'",
                )
            room_id = candidates[0]
        pin = {req.assignment_id: (req.day, req.period, room_id)}
        try:
            with solver_slot():
                solver = TimetableSolver(
                    ds, profile=tt.profile, time_limit=req.time_limit, random_seed=42
                )
                resolved = solver.solve(pins=pin)
        except SolverBusyError:
            raise HTTPException(status_code=429, detail="Solver is busy; retry shortly") from None
        except SolverError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        resolved.id = tt.id
        resolved.name = tt.name
        resolved.version = tt.version + 1
        # A verified edit keeps the timetable's current publication state, so
        # editing a published timetable never silently unpublishes it.
        resolved.status = tt.status
        resolved.created_at = datetime.now(timezone.utc).isoformat()
        resolved.dataset = snapshot.model_copy(deep=True)
        violations = verify_timetable(ds, resolved.assignments)
        if violations:
            return MoveResponse(valid=False, violations=violations, schedule=None)
        storage.save_schedule(resolved)
        return MoveResponse(valid=True, violations=[], schedule=resolved)

    # ---- validate-only mode: apply the edit and verify it -----------------
    # Without an explicit room the server tries the eligible rooms itself and
    # answers with one response, so the UI never has to probe room by room.
    room_ids = [req.room_id] if req.room_id is not None else _auto_room_ids(ds, target)
    if not room_ids:
        raise HTTPException(
            status_code=400,
            detail=f"No eligible room for '{target.subject}'",
        )

    last_violations: list[Violation] = []
    for room_id in room_ids:
        assignments = [a.model_copy(deep=True) for a in tt.assignments]
        moved_target = assignments[idx]
        _apply_move(assignments, moved_target, req.day, req.period, room_id, rooms_by_id[room_id].name)
        violations = verify_timetable(ds, assignments)
        if violations:
            last_violations = violations
            continue

        updated = tt.model_copy(deep=True)
        updated.assignments = assignments
        updated.metrics = compute_metrics(ds, assignments)
        updated.dataset = snapshot.model_copy(deep=True)
        updated.version = tt.version + 1
        updated.created_at = datetime.now(timezone.utc).isoformat()
        storage.save_schedule(updated)
        return MoveResponse(valid=True, violations=[], schedule=updated)

    return MoveResponse(valid=False, violations=last_violations, schedule=None)


# ---------------------------------------------------------------------------
# exports
# ---------------------------------------------------------------------------


@router.get("/schedules/{schedule_id}/export.xlsx")
def export_xlsx(schedule_id: str) -> Response:
    tt = _get_or_404(schedule_id)
    ds = _dataset_for(tt)
    data = build_xlsx(ds, tt.assignments)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="kramagrid-{schedule_id}.xlsx"'},
    )


@router.get("/schedules/{schedule_id}/export.csv")
def export_csv(schedule_id: str) -> Response:
    tt = _get_or_404(schedule_id)
    text = build_csv(tt.assignments)
    return Response(
        content=text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="kramagrid-{schedule_id}.csv"'},
    )
