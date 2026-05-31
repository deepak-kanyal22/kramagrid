"""Tests for dataset validation and feasibility diagnostics."""

from copy import deepcopy

from app.dataset import load_seed
from app.models import Course, Division, FixedClass, Issue
from app.validation import check_feasibility, validate_dataset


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
