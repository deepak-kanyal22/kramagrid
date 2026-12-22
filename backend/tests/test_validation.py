"""Tests for dataset validation and feasibility diagnostics."""

from copy import deepcopy

from app.dataset import load_seed
from app.models import Course, Division, FixedClass, Issue, Room, UnavailableSlot
from app.validation import check_feasibility, validate_dataset, validate_pins


def codes(issues: list[Issue]) -> set[str]:
    return {i.code for i in issues}


def test_seed_dataset_is_feasible():
    report = check_feasibility(load_seed())
    assert report.feasible, [e.message for e in report.errors]
    assert report.errors == []
    assert report.demand["classroom_periods"] == 76
    assert report.demand["lab_periods"] == 64
    assert report.demand["tag_periods"] == {"computer": 40, "electronics": 24}


def test_duplicate_id_detected():
    ds = load_seed()
    ds.faculty.append(deepcopy(ds.faculty[0]))
    issues = validate_dataset(ds)
    assert "duplicate_id" in codes(issues)


def test_unknown_faculty_reference_detected():
    ds = load_seed()
    ds.courses[0].faculty_id = "F999"
    issues = validate_dataset(ds)
    assert "course_unknown_faculty" in codes(issues)


def test_unknown_batch_detected():
    ds = load_seed()
    lab = next(c for c in ds.courses if c.batch)
    lab.batch = "Z"
    issues = validate_dataset(ds)
    assert "course_unknown_batch" in codes(issues)


def test_basket_faculty_clash_detected():
    ds = load_seed()
    ds.baskets[0].options[1].faculty_id = ds.baskets[0].options[0].faculty_id
    issues = validate_dataset(ds)
    assert "basket_faculty_clash" in codes(issues)


def test_faculty_overload_explains_numbers():
    ds = load_seed()
    # Give F07 (already 14 periods) a heavier course
    f07_course = next(c for c in ds.courses if c.faculty_id == "F07")
    f07_course.sessions_per_week = 9
    report = check_feasibility(ds)
    overloads = [e for e in report.errors if e.code == "faculty_overloaded"]
    assert not report.feasible
    assert overloads, "expected a faculty_overloaded diagnostic"
    msg = overloads[0].message
    assert "Dr. Vikram Rao" in msg
    assert "periods/week" in msg
    assert "Reduce by" in msg


def test_classroom_shortage_explained():
    ds = load_seed()
    # Remove all classrooms except one -> massive shortage
    ds.rooms = [r for r in ds.rooms if r.kind == "lab"]
    report = check_feasibility(ds)
    shortage = [e for e in report.errors if e.code == "classroom_shortage"]
    assert shortage, "expected a classroom_shortage diagnostic"
    assert "Classrooms need 76 period-slots/week" in shortage[0].message
    assert "Add at least" in shortage[0].message


def test_no_suitable_room_when_division_too_big():
    ds = load_seed()
    ds.divisions.append(
        Division(
            id="MEGA-1",
            name="Mega Division",
            department="CSE",
            year=1,
            size=250,
            batches=[],
        )
    )
    ds.courses.append(
        Course(
            id="MEGA-1-X-LEC",
            subject="Intro",
            division_id="MEGA-1",
            faculty_id="F21",
            kind="lecture",
            duration=1,
            sessions_per_week=1,
        )
    )
    report = check_feasibility(ds)
    no_room = [e for e in report.errors if e.code == "no_suitable_room"]
    assert no_room
    assert "250 students" in no_room[0].message


def test_fixed_class_clash_detected():
    ds = load_seed()
    ds.fixed_classes.append(
        FixedClass(
            id="FX-3",
            title="Conflicting Seminar",
            division_id="CSE-3A",
            faculty_id="F02",
            day="Mon",
            period=1,
            duration=1,
            room_id="C-101",
        )
    )
    report = check_feasibility(ds)
    clashes = [e for e in report.errors if e.code == "fixed_class_clash"]
    assert clashes
    assert "Conflicting Seminar" in clashes[0].message


def test_division_overloaded_explained():
    ds = load_seed()
    # Cram one division with 10 extra 3-period sessions
    ds.courses.append(
        Course(
            id="CSE-3A-CRASH-LEC",
            subject="Crash Course",
            division_id="CSE-3A",
            faculty_id="F19",
            kind="lecture",
            duration=3,
            sessions_per_week=10,
        )
    )
    report = check_feasibility(ds)
    over = [e for e in report.errors if e.code == "division_overloaded"]
    assert over
    assert "CSE 3rd Semester" in over[0].message
    assert "periods/week" in over[0].message


def test_assignment_id_collision_detected():
    ds = load_seed()
    ds.fixed_classes.append(
        FixedClass(
            id="CSE-3A-DM-LEC#s0",
            title="Collides with a generated session",
            division_id="CSE-3A",
            day="Wed",
            period=7,
            duration=1,
            room_id="C-101",
        )
    )
    issues = validate_dataset(ds)
    collisions = [i for i in issues if i.code == "duplicate_assignment_id"]
    assert collisions
    assert "CSE-3A-DM-LEC#s0" in collisions[0].message
    assert "course CSE-3A-DM-LEC" in collisions[0].message


def test_fixed_class_without_any_resource_warns():
    ds = load_seed()
    ds.fixed_classes.append(
        FixedClass(
            id="FX-LONELY",
            title="Unattached Event",
            day="Mon",
            period=8,
            duration=1,
        )
    )
    issues = validate_dataset(ds)
    warning = next(i for i in issues if i.code == "fixed_no_resource")
    assert warning.severity == "warning"
    assert "FX-LONELY" in warning.entity


def test_fixed_faculty_unavailable_reported():
    ds = load_seed()
    f02 = next(f for f in ds.faculty if f.id == "F02")
    f02.unavailable.append(UnavailableSlot(day="Mon", period=1))
    report = check_feasibility(ds)
    unavailable = [e for e in report.errors if e.code == "fixed_faculty_unavailable"]
    assert unavailable
    assert "FX-1" in unavailable[0].entity
    assert "Meera Iyer" in unavailable[0].message


def test_fixed_room_capacity_reported():
    ds = load_seed()
    ds.rooms.append(
        Room(id="TINY-1", name="Tiny Room", kind="classroom", capacity=10, tags=[])
    )
    ds.fixed_classes.append(
        FixedClass(
            id="FX-TINY",
            title="Large Seminar",
            division_id="CSE-3A",
            day="Wed",
            period=7,
            duration=1,
            room_id="TINY-1",
        )
    )
    report = check_feasibility(ds)
    capacity = [e for e in report.errors if e.code == "fixed_room_capacity"]
    assert capacity
    assert "TINY-1" in capacity[0].message
    assert "60 students" in capacity[0].message


def test_fixed_faculty_daily_cap_reported():
    ds = load_seed()
    for i, period in enumerate((2, 3, 5, 6)):
        ds.fixed_classes.append(
            FixedClass(
                id=f"FX-EXTRA-{i}",
                title=f"Extra Session {i}",
                faculty_id="F02",
                day="Mon",
                period=period,
                duration=1,
            )
        )
    report = check_feasibility(ds)
    caps = [e for e in report.errors if e.code == "fixed_faculty_daily_cap"]
    assert caps
    assert "Meera Iyer" in caps[0].message
    assert "daily limit of 4" in caps[0].message


def test_validate_pins_rejects_unknown_fixed_and_bad_slots():
    ds = load_seed()
    problems = validate_pins(
        ds,
        {
            "NOPE#s0": ("Mon", 1, "C-101"),
            "FX-1": ("Mon", 1, "C-101"),
            "CSE-3A-DBMS-LEC#s0": ("Funday", 0, "NOPE-ROOM"),
        },
    )
    text = " | ".join(problems)
    assert "Unknown assignment id 'NOPE#s0'" in text
    assert "Cannot pin fixed class 'FX-1'" in text
    assert "unknown day 'Funday'" in text
    assert "must be between 1 and 8" in text
    assert "unknown room 'NOPE-ROOM'" in text


def test_validate_pins_rejects_course_day_and_basket_time_conflicts():
    ds = load_seed()
    problems = validate_pins(
        ds,
        {
            "CSE-3A-DBMS-LEC#s0": ("Mon", 1, "C-101"),
            "CSE-3A-DBMS-LEC#s1": ("Mon", 2, "C-101"),
            "MDC-1#s0:MDC-AI": ("Tue", 1, "C-101"),
            "MDC-1#s0:MDC-IKS": ("Tue", 2, "C-101"),
        },
    )
    text = " | ".join(problems)
    assert "place course CSE-3A-DBMS-LEC twice on Mon" in text
    assert "Pinned options of basket session 'MDC-1#s0' disagree on time" in text


def test_validate_pins_accepts_valid_pins():
    ds = load_seed()
    assert (
        validate_pins(
            ds,
            {
                "CSE-3A-DBMS-LEC#s0": ("Mon", 1, "C-101"),
                "MDC-1#s0:MDC-AI": ("Tue", 2, "C-101"),
            },
        )
        == []
    )
    assert validate_pins(ds, None) == []
