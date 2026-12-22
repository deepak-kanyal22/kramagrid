"""Pydantic domain models for KramaGrid.

Input: CollegeDataset — the college's resources and requirements.
Output: Timetable — a generated schedule with assignments and metrics.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RoomKind = Literal["classroom", "lab"]
CourseKind = Literal["lecture", "lab"]
BasketKind = Literal["MDC", "AEC", "VAC"]
AssignmentSource = Literal["core", "elective", "fixed"]
Severity = Literal["error", "warning", "info"]


# ---------------------------------------------------------------------------
# Input models
# ---------------------------------------------------------------------------


class UnavailableSlot(BaseModel):
    day: str = Field(max_length=64)
    period: int = Field(ge=1)


class Batch(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    size: int = Field(gt=0)


class Room(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(max_length=200)
    kind: RoomKind
    capacity: int = Field(gt=0)
    tags: list[str] = Field(default=[], max_length=20)


class Faculty(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(max_length=200)
    department: str = Field(max_length=200)
    max_per_week: int = Field(default=18, gt=0)
    max_per_day: int = Field(default=4, gt=0)
    unavailable: list[UnavailableSlot] = Field(default=[], max_length=100)
    tags: list[str] = Field(default=[], max_length=20)


class Division(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(max_length=200)
    department: str = Field(max_length=200)
    year: int = Field(ge=1)
    size: int = Field(gt=0)
    batches: list[Batch] = Field(default=[], max_length=50)


class Course(BaseModel):
    """One recurring teaching requirement for a division.

    A lecture course with sessions_per_week=3 becomes three 1-period sessions.
    A lab course (duration=2, batch='A') becomes one 2-period block for batch A.
    """

    id: str = Field(min_length=1, max_length=100)
    subject: str = Field(max_length=200)
    division_id: str = Field(max_length=100)
    faculty_id: str = Field(max_length=100)
    kind: CourseKind
    duration: int = Field(default=1, ge=1, le=4)
    sessions_per_week: int = Field(default=1, ge=1, le=12)
    batch: str | None = Field(default=None, max_length=100)
    room_kind: RoomKind = "classroom"
    room_tag: str | None = Field(default=None, max_length=100)


class BasketOption(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    subject: str = Field(max_length=200)
    faculty_id: str = Field(max_length=100)
    room_kind: RoomKind = "classroom"
    room_tag: str | None = Field(default=None, max_length=100)


class Basket(BaseModel):
    """NEP elective basket: all options run at the same time, in separate rooms.

    Students of every division pick one option from each basket.
    """

    id: str = Field(min_length=1, max_length=100)
    name: str = Field(max_length=200)
    kind: BasketKind
    sessions_per_week: int = Field(default=1, ge=1, le=6)
    duration: int = Field(default=1, ge=1, le=4)
    options: list[BasketOption] = Field(min_length=1, max_length=50)


class FixedClass(BaseModel):
    """A pinned class (orientation, seminar, HOD special class)."""

    id: str = Field(min_length=1, max_length=100)
    title: str = Field(max_length=200)
    division_id: str | None = Field(default=None, max_length=100)
    faculty_id: str | None = Field(default=None, max_length=100)
    day: str = Field(max_length=64)
    period: int = Field(ge=1)
    duration: int = Field(default=1, ge=1, le=4)
    room_id: str | None = Field(default=None, max_length=100)


class TimeGrid(BaseModel):
    days: list[str] = Field(max_length=14)
    periods_per_day: int = Field(default=8, ge=4, le=12)
    lunch_after: int = Field(default=4, ge=1)
    period_labels: list[str] = Field(default=[], max_length=14)
    lunch_label: str = Field(default="Lunch", max_length=100)


class Constraints(BaseModel):
    max_consecutive_periods: int = Field(default=3, ge=1, le=12)
    max_faculty_periods_per_day: int = Field(default=5, ge=1, le=12)
    elective_rooms_shared: bool = False


class CollegeDataset(BaseModel):
    college: str = Field(max_length=200)
    semester: str = Field(default="", max_length=100)
    grid: TimeGrid
    rooms: list[Room] = Field(max_length=200)
    faculty: list[Faculty] = Field(max_length=500)
    divisions: list[Division] = Field(max_length=200)
    courses: list[Course] = Field(max_length=2000)
    baskets: list[Basket] = Field(default=[], max_length=100)
    fixed_classes: list[FixedClass] = Field(default=[], max_length=200)
    constraints: Constraints = Constraints()


# ---------------------------------------------------------------------------
# Output models
# ---------------------------------------------------------------------------


class Issue(BaseModel):
    severity: Severity = "error"
    code: str
    message: str
    entity: str | None = None


class FeasibilityReport(BaseModel):
    feasible: bool
    errors: list[Issue] = []
    warnings: list[Issue] = []
    demand: dict = {}
    capacity: dict = {}


class Assignment(BaseModel):
    id: str
    source: AssignmentSource
    subject: str
    kind: str
    day: str
    period: int = Field(ge=1)
    duration: int = Field(ge=1)
    division_id: str | None = None
    batch: str | None = None
    faculty_id: str | None = None
    faculty_name: str | None = None
    room_id: str | None = None
    room_name: str | None = None
    course_id: str | None = None
    basket_id: str | None = None
    option_id: str | None = None
    session_index: int = 0


class Violation(BaseModel):
    severity: Severity = "error"
    code: str
    message: str
    assignment_id: str | None = None
    day: str | None = None
    period: int | None = None


class ScheduleMetrics(BaseModel):
    total_blocks: int = 0
    teaching_periods: int = 0
    room_utilization_pct: float = 0.0
    campus_utilization_pct: float = 0.0
    classroom_utilization_pct: float = 0.0
    lab_utilization_pct: float = 0.0
    student_gaps: int = 0
    late_periods: int = 0
    faculty_gaps: int = 0
    rooms_used: int = 0
    active_days_avg: float = 0.0
    faculty_load_spread: int = 0
    consecutive_breaches: int = 0
    score: float = 0.0


class Timetable(BaseModel):
    id: str
    name: str
    profile: str
    created_at: str
    assignments: list[Assignment]
    metrics: ScheduleMetrics | None = None
    status: Literal["draft", "published", "archived"] = "draft"
    version: int = 1
    # Immutable snapshot of the dataset this timetable was generated/edited
    # against. Excluded from API responses (it is internal server state and
    # would otherwise duplicate the whole dataset in every response).
    dataset: CollegeDataset | None = Field(default=None, exclude=True)


class VariantSummary(BaseModel):
    id: str
    name: str
    profile: str
    metrics: ScheduleMetrics
    created_at: str


class StudentDivision(BaseModel):
    """Minimal division metadata needed to render a student timetable."""

    id: str
    name: str
    year: int
    batches: list[Batch]


class StudentTimetable(BaseModel):
    """Published-only timetable payload for students/public view."""

    id: str
    name: str
    profile: str
    created_at: str
    version: int
    status: Literal["published"] = "published"
    grid: TimeGrid
    divisions: list[StudentDivision]
    assignments: list[Assignment]
    division_id: str | None = None
    batch: str | None = None


class GenerateResponse(BaseModel):
    variants: list[Timetable]
    diagnostics: FeasibilityReport
