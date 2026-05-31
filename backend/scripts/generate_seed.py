"""Generate the seeded sample college dataset used for demos and tests.

The dataset models a realistic NEP 2020 college:
  * 6 divisions across CSE and ECE (each split into lab batches A/B)
  * 24 faculty with weekly load limits and availability windows
  * 14 rooms (8 classrooms + 3 computer labs + 3 electronics labs)
  * core courses with lectures + batch-wise lab blocks
  * 3 NEP elective baskets (MDC / AEC / VAC) whose options run concurrently
  * a couple of fixed classes (orientation, seminar)

Run:  python scripts/generate_seed.py
Output: data/seed_college.json
"""

from __future__ import annotations

import json
from pathlib import Path

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
PERIODS_PER_DAY = 8
LUNCH_AFTER = 4  # lunch break between period 4 and period 5
PERIOD_LABELS = [
    "09:00-09:50",
    "09:50-10:40",
    "10:40-11:30",
    "11:30-12:20",
    "13:10-14:00",
    "14:00-14:50",
    "14:50-15:40",
    "15:40-16:30",
]
LUNCH_LABEL = "12:20-13:10"


def build_rooms() -> list[dict]:
    rooms = []
    for i in range(1, 5):
        rooms.append(
            {
                "id": f"C-10{i}",
                "name": f"Classroom 10{i}",
                "kind": "classroom",
                "capacity": 70,
                "tags": [],
            }
        )
    for i in range(5, 9):
        rooms.append(
            {
                "id": f"C-10{i}",
                "name": f"Classroom 10{i}",
                "kind": "classroom",
                "capacity": 60,
                "tags": [],
            }
        )
    for i in range(1, 4):
        rooms.append(
            {
                "id": f"L-10{i}",
                "name": f"Computer Lab 10{i}",
                "kind": "lab",
                "capacity": 36,
                "tags": ["computer"],
            }
        )
    for i in range(4, 7):
        rooms.append(
            {
                "id": f"L-10{i}",
                "name": f"Electronics Lab 10{i}",
                "kind": "lab",
                "capacity": 36,
                "tags": ["electronics"],
            }
        )
    return rooms


def unavailable_day(day: str, periods: list[int]) -> list[dict]:
    return [{"day": day, "period": p} for p in periods]


def build_faculty() -> list[dict]:
    def f(fid, name, dept, max_week=18, max_day=4, unavailable=None, tags=None):
        return {
            "id": fid,
            "name": name,
            "department": dept,
            "max_per_week": max_week,
            "max_per_day": max_day,
            "unavailable": unavailable or [],
            "tags": tags or [],
        }

    return [
        f("F01", "Dr. Anil Sharma", "CSE", tags=["DBMS", "Databases"]),
        f("F02", "Prof. Meera Iyer", "CSE", tags=["Operating Systems"]),
        f("F03", "Dr. Rajesh Verma", "CSE", 16, tags=["DSA", "Algorithms"]),
        f("F04", "Prof. Kavita Nair", "CSE", tags=["DBMS"]),
        f("F05", "Dr. Suresh Patil", "CSE", tags=["Operating Systems"]),
        f("F06", "Prof. Neha Gupta", "CSE", tags=["Web", "Full Stack"]),
        f(
            "F07",
            "Dr. Vikram Rao",
            "CSE",
            18,
            unavailable=unavailable_day("Fri", [5, 6, 7, 8]),
            tags=["Machine Learning", "AI"],
        ),
        f("F08", "Prof. Anjali Singh", "CSE", 18, tags=["Compilers"]),
        f("F09", "Ms. Shalini Yadav", "CSE", 16, tags=["Software Engineering"]),
        f("F10", "Mr. Akash Dubey", "CSE", 16, tags=["Web", "JavaScript"]),
        f("F11", "Dr. Pooja Mehta", "ECE", tags=["Digital Electronics"]),
        f("F12", "Prof. Arun Joshi", "ECE", tags=["Digital Electronics"]),
        f("F13", "Dr. Sneha Kulkarni", "ECE", tags=["Signals", "DSP"]),
        f("F14", "Prof. Manoj Tiwari", "ECE", tags=["Signals"]),
        f(
            "F15",
            "Ms. Ritu Bansal",
            "ECE",
            16,
            unavailable=unavailable_day("Sat", [1, 2, 3, 4, 5, 6, 7, 8]),
            tags=["Microprocessors"],
        ),
        f("F16", "Mr. Farhan Khan", "ECE", 16, tags=["Microprocessors"]),
        f("F17", "Dr. Harish Chandra", "Mathematics", 16, tags=["Mathematics"]),
        f("F18", "Prof. Lata Deshmukh", "Mathematics", 16, tags=["Mathematics"]),
        f("F19", "Dr. Sameer Athavale", "Mathematics", 16, tags=["AI", "Mathematics"]),
        f("F20", "Prof. Divya Menon", "Mathematics", 16, tags=["Ethics", "Computing"]),
        f("F21", "Prof. Priya Kapoor", "Humanities", 16, tags=["Communication"]),
        f(
            "F22",
            "Dr. S. Venkatesh",
            "Humanities",
            16,
            unavailable=unavailable_day("Mon", [1, 2]),
            tags=["Indian Knowledge Systems", "Philosophy"],
        ),
        f("F23", "Prof. Nandini Rao", "Humanities", 16, tags=["Environment"]),
        f("F24", "Dr. Imran Sheikh", "Management", 16, tags=["Entrepreneurship"]),
    ]


def build_divisions() -> list[dict]:
    def d(did, name, dept, year, size):
        half_a = size // 2
        half_b = size - half_a
        return {
            "id": did,
            "name": name,
            "department": dept,
            "year": year,
            "size": size,
            "batches": [
                {"id": "A", "size": half_a},
                {"id": "B", "size": half_b},
            ],
        }

    return [
        d("CSE-3A", "CSE 3rd Semester — Section A", "CSE", 2, 60),
        d("CSE-3B", "CSE 3rd Semester — Section B", "CSE", 2, 60),
        d("CSE-5A", "CSE 5th Semester — Section A", "CSE", 3, 56),
        d("CSE-5B", "CSE 5th Semester — Section B", "CSE", 3, 56),
        d("ECE-3A", "ECE 3rd Semester — Section A", "ECE", 2, 52),
        d("ECE-3B", "ECE 3rd Semester — Section B", "ECE", 2, 52),
    ]


# Each core subject: (code, subject name, faculty, lecture sessions/week,
#                    lab sessions/week, lab room tag)
CORE_PLAN: dict[str, list[tuple[str, str, str, int, int, str | None]]] = {
    "CSE-3A": [
        ("DBMS", "Database Management Systems", "F01", 3, 1, "computer"),
        ("OS", "Operating Systems", "F02", 3, 1, "computer"),
        ("DSA", "Data Structures & Algorithms", "F03", 3, 0, None),
        ("DM", "Discrete Mathematics", "F17", 3, 0, None),
    ],
    "CSE-3B": [
        ("DBMS", "Database Management Systems", "F04", 3, 1, "computer"),
        ("OS", "Operating Systems", "F05", 3, 1, "computer"),
        ("DSA", "Data Structures & Algorithms", "F03", 3, 0, None),
        ("DM", "Discrete Mathematics", "F18", 3, 0, None),
    ],
    "CSE-5A": [
        ("ML", "Machine Learning", "F07", 3, 1, "computer"),
        ("CD", "Compiler Design", "F08", 3, 1, "computer"),
        ("WEB", "Web Technologies", "F06", 2, 1, "computer"),
        ("SE", "Software Engineering", "F09", 3, 0, None),
    ],
    "CSE-5B": [
        ("ML", "Machine Learning", "F07", 3, 1, "computer"),
        ("CD", "Compiler Design", "F08", 3, 1, "computer"),
        ("WEB", "Web Technologies", "F10", 2, 1, "computer"),
        ("SE", "Software Engineering", "F09", 3, 0, None),
    ],
    "ECE-3A": [
        ("DE", "Digital Electronics", "F11", 3, 1, "electronics"),
        ("SS", "Signals & Systems", "F13", 3, 1, "electronics"),
        ("MP", "Microprocessors & Microcontrollers", "F15", 3, 1, "electronics"),
        ("EM3", "Engineering Mathematics III", "F19", 3, 0, None),
    ],
    "ECE-3B": [
        ("DE", "Digital Electronics", "F12", 3, 1, "electronics"),
        ("SS", "Signals & Systems", "F14", 3, 1, "electronics"),
        ("MP", "Microprocessors & Microcontrollers", "F16", 3, 1, "electronics"),
        ("EM3", "Engineering Mathematics III", "F18", 3, 0, None),
    ],
}


def build_courses() -> list[dict]:
    courses: list[dict] = []
    for div_id, subjects in CORE_PLAN.items():
        for code, subject, faculty, lectures, labs, lab_tag in subjects:
            # Lecture sessions (whole division attends)
            courses.append(
                {
                    "id": f"{div_id}-{code}-LEC",
                    "subject": subject,
                    "division_id": div_id,
                    "faculty_id": faculty,
                    "kind": "lecture",
                    "duration": 1,
                    "sessions_per_week": lectures,
                    "batch": None,
                    "room_kind": "classroom",
                    "room_tag": None,
                }
            )
            # Lab blocks run separately for each batch
            if labs:
                for batch in ("A", "B"):
                    courses.append(
                        {
                            "id": f"{div_id}-{code}-LAB-{batch}",
                            "subject": f"{subject} (Lab)",
                            "division_id": div_id,
                            "faculty_id": faculty,
                            "kind": "lab",
                            "duration": 2,
                            "sessions_per_week": labs,
                            "batch": batch,
                            "room_kind": "lab",
                            "room_tag": lab_tag,
                        }
                    )
    return courses


def build_baskets() -> list[dict]:
    return [
        {
            "id": "MDC-1",
            "name": "MDC — Multidisciplinary Basket",
            "kind": "MDC",
            "sessions_per_week": 1,
            "duration": 1,
            "options": [
                {
                    "id": "MDC-AI",
                    "subject": "AI for Everyone",
                    "faculty_id": "F19",
                    "room_kind": "classroom",
                    "room_tag": None,
                },
                {
                    "id": "MDC-IKS",
                    "subject": "Indian Knowledge Systems",
                    "faculty_id": "F22",
                    "room_kind": "classroom",
                    "room_tag": None,
                },
            ],
        },
        {
            "id": "AEC-1",
            "name": "AEC — Ability Enhancement Course",
            "kind": "AEC",
            "sessions_per_week": 1,
            "duration": 1,
            "options": [
                {
                    "id": "AEC-TC",
                    "subject": "Technical Communication",
                    "faculty_id": "F21",
                    "room_kind": "classroom",
                    "room_tag": None,
                },
                {
                    "id": "AEC-ENV",
                    "subject": "Environmental Science",
                    "faculty_id": "F23",
                    "room_kind": "classroom",
                    "room_tag": None,
                },
            ],
        },
        {
            "id": "VAC-1",
            "name": "VAC — Value Added Course",
            "kind": "VAC",
            "sessions_per_week": 1,
            "duration": 1,
            "options": [
                {
                    "id": "VAC-ENT",
                    "subject": "Entrepreneurship & Startup Basics",
                    "faculty_id": "F24",
                    "room_kind": "classroom",
                    "room_tag": None,
                },
                {
                    "id": "VAC-ETH",
                    "subject": "Digital Ethics & Cyber Hygiene",
                    "faculty_id": "F20",
                    "room_kind": "classroom",
                    "room_tag": None,
                },
            ],
        },
    ]


def build_fixed_classes() -> list[dict]:
    return [
        {
            "id": "FX-1",
            "title": "Orientation — NEP Credit Framework",
            "division_id": "CSE-3A",
            "faculty_id": "F02",
            "day": "Mon",
            "period": 1,
            "duration": 1,
            "room_id": "C-101",
        },
        {
            "id": "FX-2",
            "title": "ECE Department Seminar",
            "division_id": "ECE-3B",
            "faculty_id": "F12",
            "day": "Fri",
            "period": 6,
            "duration": 1,
            "room_id": "C-105",
        },
    ]


def build_dataset() -> dict:
    return {
        "college": "Sunrise Institute of Technology",
        "semester": "Odd Semester 2025-26",
        "grid": {
            "days": DAYS,
            "periods_per_day": PERIODS_PER_DAY,
            "lunch_after": LUNCH_AFTER,
            "period_labels": PERIOD_LABELS,
            "lunch_label": LUNCH_LABEL,
        },
        "rooms": build_rooms(),
        "faculty": build_faculty(),
        "divisions": build_divisions(),
        "courses": build_courses(),
        "baskets": build_baskets(),
        "fixed_classes": build_fixed_classes(),
        "constraints": {
            "max_consecutive_periods": 3,
            "max_faculty_periods_per_day": 5,
            "elective_rooms_shared": False,
        },
    }


def main() -> None:
    out_path = Path(__file__).resolve().parent.parent / "data" / "seed_college.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dataset = build_dataset()
    out_path.write_text(json.dumps(dataset, indent=2) + "\n")
    print(f"wrote {out_path}")
    print(
        f"rooms={len(dataset['rooms'])} faculty={len(dataset['faculty'])} "
        f"divisions={len(dataset['divisions'])} courses={len(dataset['courses'])} "
        f"baskets={len(dataset['baskets'])} fixed={len(dataset['fixed_classes'])}"
    )


if __name__ == "__main__":
    main()
