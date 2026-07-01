from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from services.reports import (
    build_coverage,
    build_monthly_summary,
    build_payer_candidates,
    build_student_summary,
    build_unmatched,
)

SHEET_DASHBOARD = "Dashboard"
SHEET_MONTHLY_SUMMARY = "Monthly Summary"
SHEET_STUDENT_SUMMARY = "Student Summary"
SHEET_TRANSACTIONS = "Transactions"
SHEET_UNMATCHED = "Unmatched"
SHEET_PAYER_CANDIDATES = "Payer Candidates"
SHEET_IMPORT_LOG = "Import Log"
SHEET_SETTINGS = "Settings"


def save_finance_report(
    path: Path,
    *,
    students: pd.DataFrame,
    payer_lookup: dict[str, str],
    transactions: pd.DataFrame,
    import_log: pd.DataFrame,
    settings: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Write the single generated Excel report and return the report tables."""

    monthly_summary = build_monthly_summary(transactions)
    student_summary = build_student_summary(transactions, students)
    unmatched = build_unmatched(transactions)
    payer_candidates = build_payer_candidates(transactions, payer_lookup)
    coverage = build_coverage(transactions)

    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            monthly_summary.to_excel(writer, sheet_name=SHEET_MONTHLY_SUMMARY, index=False)
            student_summary.to_excel(writer, sheet_name=SHEET_STUDENT_SUMMARY, index=False)
            transactions.to_excel(writer, sheet_name=SHEET_TRANSACTIONS, index=False)
            unmatched.to_excel(writer, sheet_name=SHEET_UNMATCHED, index=False)
            payer_candidates.to_excel(writer, sheet_name=SHEET_PAYER_CANDIDATES, index=False)
            import_log.to_excel(writer, sheet_name=SHEET_IMPORT_LOG, index=False)
            settings.to_excel(writer, sheet_name=SHEET_SETTINGS, index=False)
    except PermissionError:
        raise RuntimeError(f"Close Excel files in data/output and rerun. Locked file: {path}") from None

    workbook = load_workbook(path)
    dashboard = workbook.create_sheet(SHEET_DASHBOARD, 0)
    _build_dashboard(dashboard, coverage)
    for sheet_name in workbook.sheetnames:
        if sheet_name != SHEET_DASHBOARD:
            _format_table_sheet(workbook[sheet_name])
    _scrub_workbook_metadata(workbook)
    workbook.active = 0
    try:
        workbook.save(path)
    except PermissionError:
        raise RuntimeError(f"Close Excel files in data/output and rerun. Locked file: {path}") from None

    return {
        "monthly_summary": monthly_summary,
        "student_summary": student_summary,
        "unmatched": unmatched,
        "payer_candidates": payer_candidates,
        "coverage": coverage,
    }


def _build_dashboard(sheet, coverage: pd.DataFrame) -> None:
    sheet.sheet_view.showGridLines = False
    sheet["A1"] = "Payments Tracker Dashboard"
    sheet["A1"].font = Font(bold=True, size=16, color="1F2937")
    sheet["A2"] = f"Generated at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    sheet["A4"] = "Month"
    sheet["B4"] = "Total Incoming"
    sheet["C4"] = "Mapped Student Payments"
    sheet["D4"] = "Unmatched Lesson-like"
    sheet["E4"] = "Ignored"
    sheet["F4"] = "Mapped %"

    rows = []
    for row in coverage.to_dict("records"):
        rows.append(
            [
                row.get("month", ""),
                row.get("total_incoming", 0),
                row.get("mapped_total", 0),
                row.get("unmatched_lesson_like_total", 0),
                row.get("ignored_total", 0),
                row.get("mapped_percent", 0),
            ]
        )
    for row_index, row in enumerate(rows, start=5):
        for col_index, value in enumerate(row, start=1):
            sheet.cell(row_index, col_index).value = value

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
    for column, width in {"A": 18, "B": 18, "C": 24, "D": 24, "E": 14, "F": 12}.items():
        sheet.column_dimensions[column].width = width
    for column in ["B", "C", "D", "E"]:
        for cell in sheet[column][4:]:
            cell.number_format = "#,##0.00"
    for cell in sheet["F"][4:]:
        cell.number_format = "0.0%"
    if sheet.max_row >= 4:
        sheet.auto_filter.ref = f"A4:F{sheet.max_row}"
    sheet.freeze_panes = "A5"


def _format_table_sheet(sheet) -> None:
    sheet.freeze_panes = "A2"
    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
    widths = {
        "A": 18,
        "B": 24,
        "C": 28,
        "D": 14,
        "E": 48,
        "F": 28,
        "G": 24,
        "H": 14,
        "I": 16,
        "J": 34,
        "K": 34,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width
    if sheet.max_row >= 1 and sheet.max_column >= 1:
        sheet.auto_filter.ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0.00"


def _scrub_workbook_metadata(workbook) -> None:
    workbook.properties.creator = "Payments Tracker Demo"
    workbook.properties.lastModifiedBy = "Payments Tracker Demo"
    workbook.properties.title = "Synthetic Payments Tracker Report"
    workbook.properties.subject = "Synthetic demo output"
    workbook.properties.keywords = "synthetic,demo,portfolio"
