from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from config.settings import BANK_REPORTS_DIR, INPUT_DIR, TRACKER_INPUT_FILE
from services.tracker_input import validate_tracker_input

SKIP_BANK_NAME_MARKERS = ("sample", "example", "test", "demo-output")


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    students_count: int = 0
    payer_mappings_count: int = 0
    bank_reports: list[Path] = field(default_factory=list)
    skipped_bank_files: list[Path] = field(default_factory=list)
    misplaced_root_excel_files: list[Path] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)


def validate_input_files(
    tracker_input_path: Path = TRACKER_INPUT_FILE,
    input_dir: Path = INPUT_DIR,
    bank_reports_dir: Path = BANK_REPORTS_DIR,
) -> ValidationResult:
    """Validate tracker input and discover bank reports without importing data."""

    result = ValidationResult()
    errors, warnings, students, payer_map = validate_tracker_input(tracker_input_path)
    result.errors.extend(errors)
    result.warnings.extend(warnings)
    result.students_count = len(students)
    result.payer_mappings_count = len(payer_map[(payer_map["payer"] != "") & (payer_map["student"] != "")])

    bank_files, skipped = get_bank_report_files(bank_reports_dir)
    result.bank_reports = bank_files
    result.skipped_bank_files = skipped
    if not bank_reports_dir.exists():
        result.warnings.append(f"Bank reports folder does not exist: {bank_reports_dir}")
    elif not bank_files:
        result.warnings.append(f"Bank reports folder is empty: {bank_reports_dir}")

    result.misplaced_root_excel_files = _root_excel_files(input_dir, tracker_input_path)
    if result.misplaced_root_excel_files:
        names = ", ".join(path.name for path in result.misplaced_root_excel_files)
        result.warnings.append(
            f"Excel files found in data/input root: {names}. " "Move bank statements to data/input/bank_reports/."
        )
    return result


def get_bank_report_files(bank_reports_dir: Path = BANK_REPORTS_DIR) -> tuple[list[Path], list[Path]]:
    """Return importable bank reports and skipped temporary/sample files."""

    bank_files: list[Path] = []
    skipped: list[Path] = []
    if not bank_reports_dir.exists():
        return bank_files, skipped

    for path in sorted([*bank_reports_dir.glob("*.xls"), *bank_reports_dir.glob("*.xlsx")]):
        if path.name.startswith("~$") or _is_sample_like(path):
            skipped.append(path)
        else:
            bank_files.append(path)
    return bank_files, skipped


def print_validation_result(result: ValidationResult, tracker_input_path: Path, bank_reports_dir: Path) -> None:
    print("Input files:")
    print(f"  tracker_input.xlsx: {tracker_input_path}")
    print(f"  bank_reports folder: {bank_reports_dir}")
    print("Bank reports to import:")
    if result.bank_reports:
        for path in result.bank_reports:
            print(f"  - {path.name}")
    else:
        print("  - none")
    print(f"Bank report count: {len(result.bank_reports)}")
    print(f"Students count: {result.students_count}")
    print(f"Payer mappings count: {result.payer_mappings_count}")

    if result.skipped_bank_files:
        print("Skipped bank-like files:")
        for path in result.skipped_bank_files:
            print(f"  - {path.name}")
    if result.misplaced_root_excel_files:
        print("Excel files misplaced in data/input root:")
        for path in result.misplaced_root_excel_files:
            print(f"  - {path.name}")

    print("Warnings:")
    if result.warnings:
        for warning in result.warnings:
            print(f"  WARNING: {warning}")
    else:
        print("  none")

    print("Errors:")
    if result.errors:
        for error in result.errors:
            print(f"  ERROR: {error}")
    else:
        print("  none")


def _root_excel_files(input_dir: Path, tracker_input_path: Path) -> list[Path]:
    if not input_dir.exists():
        return []
    return sorted(
        path
        for pattern in ("*.xls", "*.xlsx", "*.xlsm")
        for path in input_dir.glob(pattern)
        if path.resolve() != tracker_input_path.resolve() and not path.name.startswith("~$")
    )


def _is_sample_like(path: Path) -> bool:
    stem = path.stem.lower()
    return any(marker in stem for marker in SKIP_BANK_NAME_MARKERS)
