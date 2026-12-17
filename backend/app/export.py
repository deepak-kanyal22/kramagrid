"""Export timetables to Excel (.xlsx) and CSV."""

from __future__ import annotations

import csv
import io
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import Assignment, CollegeDataset

KIND_FILL = {
    "lecture": "DCE9F7",
    "lab": "D8F0DC",
    "elective": "FCE8C8",
    "fixed": "E8E8E8",
}

HEADER_FILL = PatternFill("solid", fgColor="1F2A44")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=13)
THIN = Side(style="thin", color="C9D2E0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
FORMULA_CHARS = ("=", "+", "-", "@")


def _safe_cell(value):
    """Neutralize spreadsheet formula prefixes in dataset-derived text."""
    if isinstance(value, str):
        trimmed = value.lstrip(" \t\r\n")
        if value[:1] in ("\t", "\r") or (trimmed and trimmed[0] in FORMULA_CHARS):
            return "'" + value
    return value


def _safe_row(values):
    return [_safe_cell(v) for v in values]


def _period_label(ds: CollegeDataset, period: int) -> str:
    labels = ds.grid.period_labels
    if 0 < period <= len(labels):
        return labels[period - 1]
    return f"P{period}"


def _block_text(a: Assignment) -> str:
    lines = [a.subject]
    meta = []
    if a.batch:
        meta.append(f"Batch {a.batch}")
    if a.faculty_name:
        meta.append(a.faculty_name)
    if a.room_id:
        meta.append(a.room_id)
    if meta:
        lines.append(" · ".join(meta))
    return "\n".join(lines)


def _style_header(sheet, row: int, ncols: int) -> None:
    for c in range(1, ncols + 1):
        cell = sheet.cell(row=row, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = BORDER


def _all_blocks_sheet(wb: Workbook, ds: CollegeDataset, assignments: list[Assignment]) -> None:
    sheet = wb.create_sheet("All Blocks")
    headers = [
        "ID", "Day", "Period", "Time", "Duration", "Subject", "Kind",
        "Division", "Batch", "Faculty", "Room", "Source",
    ]
    sheet.append(headers)
    _style_header(sheet, 1, len(headers))
    for a in sorted(assignments, key=lambda x: (x.day, x.period, x.room_id or "")):
        sheet.append(
            _safe_row(
                [
                    a.id,
                    a.day,
                    a.period,
                    _period_label(ds, a.period),
                    a.duration,
                    a.subject,
                    a.kind,
                    a.division_id or "",
                    a.batch or "",
                    a.faculty_name or "",
                    a.room_id or "",
                    a.source,
                ]
            )
        )
    widths = [24, 7, 7, 13, 9, 34, 10, 10, 7, 22, 9, 9]
    for i, w in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(i)].width = w
    sheet.freeze_panes = "A2"


def _division_sheet(wb: Workbook, ds: CollegeDataset, assignments: list[Assignment], div) -> None:
    sheet = wb.create_sheet(div.id[:31])
    days = ds.grid.days
    P = ds.grid.periods_per_day
    ncols = 2 + len(days)

    # rows for the division: core + fixed + electives (all divisions attend baskets)
    div_assigns = [
        a
        for a in assignments
        if (a.source == "core" and a.division_id == div.id)
        or (a.source == "fixed" and a.division_id == div.id)
        or a.source == "elective"
    ]

    # map (day, period) -> all blocks starting there. A division can have
    # concurrent batch labs in the same slot, so never overwrite earlier ones.
    cell_blocks: dict[tuple[str, int], list[tuple[str, str, int]]] = defaultdict(list)
    elective_groups: dict[tuple[str, int], list[Assignment]] = defaultdict(list)
    for a in div_assigns:
        if a.source == "elective":
            elective_groups[(a.day, a.period)].append(a)
        else:
            cell_blocks[(a.day, a.period)].append((a.kind, _block_text(a), a.duration))

    for (day, period), group in elective_groups.items():
        group = sorted(group, key=lambda x: x.option_id or "")
        lines = ["Elective — choose one:"]
        for a in group:
            lines.append(f"• {a.subject} ({a.room_id or '?'}, {a.faculty_name or '?'})")
        cell_blocks[(day, period)].append(
            ("elective", "\n".join(lines), max(a.duration for a in group))
        )

    # title row
    sheet.cell(
        row=1,
        column=1,
        value=_safe_cell(f"{div.name} — {ds.college} ({ds.semester})"),
    ).font = TITLE_FONT
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)

    header_row = 2
    sheet.cell(row=header_row, column=1, value="Period")
    sheet.cell(row=header_row, column=2, value="Time")
    for i, day in enumerate(days):
        sheet.cell(row=header_row, column=3 + i, value=_safe_cell(day))
    _style_header(sheet, header_row, ncols)

    # row layout including a lunch break row after lunch_after
    row_of_period: dict[int, int] = {}
    current = header_row + 1
    for p in range(1, P + 1):
        if p == ds.grid.lunch_after + 1:
            sheet.cell(row=current, column=1, value="Lunch")
            sheet.cell(row=current, column=2, value=_safe_cell(ds.grid.lunch_label))
            sheet.cell(row=current, column=3, value="Break")
            sheet.merge_cells(start_row=current, start_column=3, end_row=current, end_column=ncols)
            for c in range(1, ncols + 1):
                cell = sheet.cell(row=current, column=c)
                cell.fill = PatternFill("solid", fgColor="FFF4D6")
                cell.border = BORDER
                cell.alignment = Alignment(horizontal="center", vertical="center")
            current += 1
        row_of_period[p] = current
        current += 1

    for p in range(1, P + 1):
        row = row_of_period[p]
        sheet.cell(row=row, column=1, value=p)
        sheet.cell(row=row, column=2, value=_safe_cell(_period_label(ds, p)))
        for c in (1, 2):
            cell = sheet.cell(row=row, column=c)
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center")

    merged_cells: set[tuple[str, int]] = set()
    for i, day in enumerate(days):
        col = 3 + i
        for p in range(1, P + 1):
            if (day, p) in merged_cells:
                continue
            blocks = cell_blocks.get((day, p))
            if not blocks:
                cell = sheet.cell(row=row_of_period[p], column=col, value="")
                cell.border = BORDER
                continue
            ordered = sorted(blocks, key=lambda b: (b[0], b[1]))
            kinds = {b[0] for b in ordered}
            kind = ordered[0][0] if len(kinds) == 1 else "mixed"
            text = "\n\n".join(b[1] for b in ordered)
            duration = max(b[2] for b in ordered)
            start_row = row_of_period[p]
            end_period = min(P, p + duration - 1)
            end_row = row_of_period.get(end_period, start_row)
            # Merge only when no other block starts inside the span (or was
            # already merged from an overlapping block); otherwise show the
            # combined text in the start cell and render later blocks normally.
            can_merge = end_row > start_row and all(
                (day, q) not in merged_cells and (day, q) not in cell_blocks
                for q in range(p + 1, end_period + 1)
            )
            cell = sheet.cell(row=start_row, column=col, value=_safe_cell(text))
            cell.fill = PatternFill("solid", fgColor=KIND_FILL.get(kind, "FFFFFF"))
            cell.font = Font(size=9)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.border = BORDER
            if can_merge:
                sheet.merge_cells(
                    start_row=start_row, start_column=col, end_row=end_row, end_column=col
                )
                for r in range(start_row, end_row + 1):
                    sheet.cell(row=r, column=col).border = BORDER
                for q in range(p + 1, end_period + 1):
                    merged_cells.add((day, q))

    sheet.column_dimensions["A"].width = 8
    sheet.column_dimensions["B"].width = 14
    for i in range(len(days)):
        sheet.column_dimensions[get_column_letter(3 + i)].width = 30
    for p in range(1, P + 1):
        sheet.row_dimensions[row_of_period[p]].height = 48
    sheet.freeze_panes = sheet.cell(row=header_row + 1, column=3)


def _faculty_sheet(wb: Workbook, ds: CollegeDataset, assignments: list[Assignment]) -> None:
    sheet = wb.create_sheet("Faculty Loads")
    headers = ["Faculty", "Department", "Weekly Periods", "Max/Week", "Load %", "Blocks"]
    sheet.append(headers)
    _style_header(sheet, 1, len(headers))

    weekly: dict[str, int] = defaultdict(int)
    blocks: dict[str, int] = defaultdict(int)
    for a in assignments:
        if a.faculty_id:
            weekly[a.faculty_id] += a.duration
            blocks[a.faculty_id] += 1

    for fac in ds.faculty:
        periods = weekly.get(fac.id, 0)
        load = round(100.0 * periods / fac.max_per_week, 1) if fac.max_per_week else 0
        sheet.append(
            _safe_row([fac.name, fac.department, periods, fac.max_per_week, load, blocks.get(fac.id, 0)])
        )

    for col, width in zip("ABCDEF", [26, 16, 16, 11, 9, 8]):
        sheet.column_dimensions[col].width = width
    sheet.freeze_panes = "A2"


def build_xlsx(ds: CollegeDataset, assignments: list[Assignment]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    _all_blocks_sheet(wb, ds, assignments)
    for div in ds.divisions:
        _division_sheet(wb, ds, assignments, div)
    _faculty_sheet(wb, ds, assignments)
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def build_csv(assignments: list[Assignment]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "day", "period", "duration", "subject", "kind", "division", "batch",
         "faculty", "room", "source", "basket_id", "option_id"]
    )
    for a in sorted(assignments, key=lambda x: (x.day, x.period, x.room_id or "")):
        writer.writerow(
            _safe_row(
                [
                    a.id, a.day, a.period, a.duration, a.subject, a.kind,
                    a.division_id or "", a.batch or "", a.faculty_name or "",
                    a.room_id or "", a.source, a.basket_id or "", a.option_id or "",
                ]
            )
        )
    return buf.getvalue()
