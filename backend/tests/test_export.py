"""Tests for Excel and CSV export builders."""

import io

from openpyxl import load_workbook

from app.export import build_csv, build_xlsx


def test_xlsx_is_valid_workbook_with_expected_sheets(seed_ds, solved_balanced):
    data = build_xlsx(seed_ds, solved_balanced.assignments)
    assert data[:2] == b"PK"
    wb = load_workbook(io.BytesIO(data))
    names = wb.sheetnames
    assert "All Blocks" in names
    assert "Faculty Loads" in names
    for div in seed_ds.divisions:
        assert div.id in names


def test_xlsx_all_blocks_row_count(seed_ds, solved_balanced):
    wb = load_workbook(io.BytesIO(build_xlsx(seed_ds, solved_balanced.assignments)))
    sheet = wb["All Blocks"]
    assert sheet.max_row == 1 + len(solved_balanced.assignments)
    header = [c.value for c in sheet[1]]
    assert header[:4] == ["ID", "Day", "Period", "Time"]


def test_xlsx_division_sheet_contains_classes(seed_ds, solved_balanced):
    wb = load_workbook(io.BytesIO(build_xlsx(seed_ds, solved_balanced.assignments)))
    sheet = wb["CSE-3A"]
    texts = [
        str(cell.value)
        for row in sheet.iter_rows()
        for cell in row
        if cell.value is not None
    ]
    joined = "\n".join(texts)
    assert "CSE 3rd Semester" in joined
    assert "Database Management Systems" in joined
    assert "Elective" in joined
    assert "Lunch" in joined


def test_xlsx_faculty_sheet_lists_everyone(seed_ds, solved_balanced):
    wb = load_workbook(io.BytesIO(build_xlsx(seed_ds, solved_balanced.assignments)))
    sheet = wb["Faculty Loads"]
    assert sheet.max_row == 1 + len(seed_ds.faculty)
    names = [sheet.cell(row=r, column=1).value for r in range(2, sheet.max_row + 1)]
    assert "Dr. Anil Sharma" in names


def test_csv_has_header_and_all_rows(solved_balanced):
    text = build_csv(solved_balanced.assignments)
    lines = text.strip().splitlines()
    assert lines[0] == (
        "id,day,period,duration,subject,kind,division,batch,faculty,room,source,basket_id,option_id"
    )
    assert len(lines) == 1 + len(solved_balanced.assignments)
    assert any("CSE-3A-DBMS-LEC#s0" in line for line in lines[1:])


def test_exports_neutralize_formula_prefixes(seed_ds, solved_balanced):
    assignments = [a.model_copy(deep=True) for a in solved_balanced.assignments]
    assignments[0].subject = "=1+1"
    assignments[0].faculty_name = " @SUM(A1:A2)"

    workbook = load_workbook(io.BytesIO(build_xlsx(seed_ds, assignments)))
    values = []
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                values.append(cell.value)
                assert cell.data_type != "f"
    assert any(str(v).startswith("'=1+1") for v in values if v is not None)
    assert any("' @SUM(A1:A2)" in str(v) for v in values if v is not None)

    text = build_csv(assignments)
    assert "'=1+1" in text
    assert "' @SUM(A1:A2)" in text
