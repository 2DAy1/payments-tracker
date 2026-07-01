from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from config.settings import TRACKER_INPUT_FILE
from services.payment_rules import PaymentRules, parse_payment_rules
from services.text_utils import normalize_text

STUDENTS_SHEET = "Students"
PAYER_MAP_SHEET = "Payer Map"
SETTINGS_SHEET = "Settings"

STUDENT_COLUMNS = ["student_name", "price", "payment_type", "active", "notes"]
PAYER_MAP_COLUMNS = ["payer", "student", "comment"]
SETTINGS_COLUMNS = ["setting", "value", "description"]
PAYMENT_TYPES = {"per_lesson", "monthly"}


@dataclass(frozen=True)
class TrackerInput:
    """Validated data loaded from tracker_input.xlsx."""

    students: pd.DataFrame
    payer_map: pd.DataFrame
    settings: pd.DataFrame
    rules: PaymentRules
    warnings: list[str]


def load_or_create_tracker_input(path: Path = TRACKER_INPUT_FILE) -> TrackerInput:
    """Load tracker_input.xlsx, creating a safe synthetic template if it does not exist."""

    warnings: list[str] = []
    if not path.exists():
        write_tracker_input_template(path)
        warnings.append(f"Created synthetic tracker input template: {path}")

    students = normalize_students(_read_sheet(path, STUDENTS_SHEET, STUDENT_COLUMNS))
    payer_map = normalize_payer_map(_read_sheet(path, PAYER_MAP_SHEET, PAYER_MAP_COLUMNS))
    settings = normalize_settings(_read_sheet(path, SETTINGS_SHEET, SETTINGS_COLUMNS))
    rules = parse_payment_rules(settings)
    return TrackerInput(students=students, payer_map=payer_map, settings=settings, rules=rules, warnings=warnings)


def write_tracker_input_template(path: Path) -> None:
    """Create a fictional tracker input workbook suitable for demos and tests."""

    path.parent.mkdir(parents=True, exist_ok=True)
    students = pd.DataFrame(
        [
            {"student_name": "Ava Stone", "price": 600, "payment_type": "per_lesson", "active": "yes", "notes": ""},
            {"student_name": "Leo Baker", "price": 600, "payment_type": "per_lesson", "active": "yes", "notes": ""},
            {"student_name": "Mia Chen", "price": 6500, "payment_type": "monthly", "active": "yes", "notes": ""},
            {"student_name": "Math Group", "price": 200, "payment_type": "per_lesson", "active": "yes", "notes": ""},
        ],
        columns=STUDENT_COLUMNS,
    )
    payer_map = pd.DataFrame(
        [
            {"payer": "Morgan Stone", "student": "Ava Stone", "comment": "fictional parent"},
            {"payer": "Megan Baker", "student": "Leo Baker", "comment": "fictional parent"},
            {"payer": "Olivia Chen", "student": "Mia Chen", "comment": "fictional parent"},
            {"payer": "Noah Reed", "student": "Math Group", "comment": "fictional parent"},
        ],
        columns=PAYER_MAP_COLUMNS,
    )
    settings = default_settings()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        students.to_excel(writer, sheet_name=STUDENTS_SHEET, index=False)
        payer_map.to_excel(writer, sheet_name=PAYER_MAP_SHEET, index=False)
        settings.to_excel(writer, sheet_name=SETTINGS_SHEET, index=False)
    _format_tracker_workbook(path)
    _scrub_workbook_metadata(path)


def default_settings() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "setting": "lesson_multiples",
                "value": "600,250,500,200",
                "description": "Incoming amounts divisible by any value are considered lesson-like.",
            },
            {
                "setting": "exact_amounts",
                "value": "6500",
                "description": "Incoming amounts matching any value are considered lesson-like.",
            },
            {
                "setting": "ignored_keywords",
                "value": "own account transfer,internal transfer,refund,reimbursement,company",
                "description": "Lesson-like payments containing these words stay ignored unless mapped explicitly.",
            },
            {"setting": "fuzzy_threshold", "value": "85", "description": "Minimum fuzzy score for automatic matching."},
        ],
        columns=SETTINGS_COLUMNS,
    )


def normalize_students(students: pd.DataFrame) -> pd.DataFrame:
    for column in STUDENT_COLUMNS:
        if column not in students.columns:
            students[column] = ""
    frame = students[STUDENT_COLUMNS].copy()
    frame["student_name"] = frame["student_name"].fillna("").astype(str).str.strip()
    frame["price"] = pd.to_numeric(frame["price"], errors="coerce")
    frame["payment_type"] = frame["payment_type"].fillna("per_lesson").astype(str).str.strip().str.lower()
    frame["active"] = frame["active"].fillna("yes").astype(str).str.strip().str.lower()
    frame["notes"] = frame["notes"].fillna("").astype(str).str.strip()
    return frame[frame["student_name"] != ""].copy()


def normalize_payer_map(payer_map: pd.DataFrame) -> pd.DataFrame:
    for column in PAYER_MAP_COLUMNS:
        if column not in payer_map.columns:
            payer_map[column] = ""
    frame = payer_map[PAYER_MAP_COLUMNS].copy()
    frame["payer"] = frame["payer"].fillna("").astype(str).str.strip()
    frame["normalized_payer"] = frame["payer"].map(normalize_text)
    frame["student"] = frame["student"].fillna("").astype(str).str.strip()
    frame["comment"] = frame["comment"].fillna("").astype(str).str.strip()
    return frame[["payer", "normalized_payer", "student", "comment"]].copy()


def normalize_settings(settings: pd.DataFrame) -> pd.DataFrame:
    for column in SETTINGS_COLUMNS:
        if column not in settings.columns:
            settings[column] = ""
    frame = settings[SETTINGS_COLUMNS].copy()
    for column in SETTINGS_COLUMNS:
        frame[column] = frame[column].fillna("").astype(str).str.strip()
    return frame[frame["setting"] != ""].copy()


def active_students(students: pd.DataFrame) -> pd.DataFrame:
    active = students["active"].fillna("yes").astype(str).str.strip().str.lower()
    return students[~active.isin({"no", "false", "0", "inactive"})].copy()


def validate_tracker_input(path: Path) -> tuple[list[str], list[str], pd.DataFrame, pd.DataFrame]:
    """Validate tracker_input.xlsx and return (errors, warnings, students, payer_map)."""

    errors: list[str] = []
    warnings: list[str] = []
    if not path.exists():
        return [f"Missing tracker input file: {path}"], warnings, pd.DataFrame(), pd.DataFrame()

    try:
        students = normalize_students(pd.read_excel(path, sheet_name=STUDENTS_SHEET, dtype=str).fillna(""))
        payer_map = normalize_payer_map(pd.read_excel(path, sheet_name=PAYER_MAP_SHEET, dtype=str).fillna(""))
        settings = normalize_settings(pd.read_excel(path, sheet_name=SETTINGS_SHEET, dtype=str).fillna(""))
    except ValueError as exc:
        return [f"tracker_input.xlsx is missing a required sheet: {exc}"], warnings, pd.DataFrame(), pd.DataFrame()
    except Exception as exc:
        return [f"Could not read tracker_input.xlsx: {exc}"], warnings, pd.DataFrame(), pd.DataFrame()

    missing_prices = students[students["price"].isna()]["student_name"].tolist()
    for student in missing_prices:
        errors.append(f"Students sheet has missing or non-numeric price for: {student}")

    invalid_types = students[~students["payment_type"].isin(PAYMENT_TYPES)]
    for row in invalid_types.to_dict("records"):
        errors.append(f"Students sheet has invalid payment_type for {row['student_name']}: {row['payment_type']}")

    student_names = set(students["student_name"])
    mapped = payer_map[(payer_map["payer"] != "") & (payer_map["student"] != "")].copy()
    for student in sorted(set(mapped.loc[~mapped["student"].isin(student_names), "student"])):
        errors.append(f"Payer Map references unknown student: {student}")

    conflicts = mapped.groupby("normalized_payer")["student"].apply(lambda values: sorted(set(values)))
    for normalized_payer, mapped_students in conflicts.items():
        if normalized_payer and len(mapped_students) > 1:
            errors.append(f"Payer maps to multiple students: {normalized_payer} -> {', '.join(mapped_students)}")

    if settings.empty:
        warnings.append("Settings sheet is empty; built-in defaults will be used.")

    return errors, warnings, students, payer_map


def _read_sheet(path: Path, sheet_name: str, columns: list[str]) -> pd.DataFrame:
    try:
        frame = pd.read_excel(path, sheet_name=sheet_name, dtype=str).fillna("")
    except ValueError:
        frame = pd.DataFrame(columns=columns)
    for column in columns:
        if column not in frame.columns:
            frame[column] = ""
    return frame[columns].copy()


def _format_tracker_workbook(path: Path) -> None:
    workbook = load_workbook(path)
    widths = {
        STUDENTS_SHEET: {"A": 26, "B": 12, "C": 16, "D": 10, "E": 42},
        PAYER_MAP_SHEET: {"A": 30, "B": 26, "C": 44},
        SETTINGS_SHEET: {"A": 22, "B": 52, "C": 72},
    }
    fills = {STUDENTS_SHEET: "1F4E78", PAYER_MAP_SHEET: "548235", SETTINGS_SHEET: "C65911"}
    for sheet_name in workbook.sheetnames:
        sheet = workbook[sheet_name]
        sheet.freeze_panes = "A2"
        fill = PatternFill("solid", fgColor=fills.get(sheet_name, "1F4E78"))
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = fill
        for column, width in widths.get(sheet_name, {}).items():
            sheet.column_dimensions[column].width = width
        if sheet.max_row >= 1 and sheet.max_column >= 1:
            sheet.auto_filter.ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    workbook.save(path)


def _scrub_workbook_metadata(path: Path) -> None:
    workbook = load_workbook(path)
    workbook.properties.creator = "Payments Tracker Demo"
    workbook.properties.lastModifiedBy = "Payments Tracker Demo"
    workbook.properties.title = "Synthetic Payments Tracker Input"
    workbook.properties.subject = "Synthetic demo data"
    workbook.properties.keywords = "synthetic,demo,portfolio"
    workbook.save(path)
