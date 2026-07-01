from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import pandas as pd

from config.settings import BANK_REPORTS_DIR, FINANCE_REPORT_FILE, TRACKER_INPUT_FILE
from services.bank_importer import import_bank_files
from services.finance_report import save_finance_report
from services.import_history import append_import_log, imported_source_files, load_import_log
from services.payer_mapping import build_mapping_lookup
from services.processor import enrich_transactions
from services.storage import load_transactions, merge_transactions
from services.students import build_aliases_from_tracker
from services.tracker_input import load_or_create_tracker_input, write_tracker_input_template
from services.validation import get_bank_report_files, print_validation_result, validate_input_files


def main() -> int:
    _configure_stdout()
    args = parse_args()

    try:
        if args.command == "demo-data":
            create_demo_data(Path(args.base_dir), overwrite=args.overwrite)
            return 0
        if args.command == "validate-input":
            return run_validate(args)
        return run_import(args)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import bank XLS/XLSX statements, match student payments, and generate Excel reports."
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="rebuild",
        choices=["validate-input", "import-new", "rebuild", "demo-data"],
        help="Command to run. Default: rebuild.",
    )
    parser.add_argument("--tracker-input", default=str(TRACKER_INPUT_FILE), help="Path to tracker_input.xlsx.")
    parser.add_argument("--bank-dir", default=str(BANK_REPORTS_DIR), help="Folder containing bank XLS/XLSX files.")
    parser.add_argument("--bank", nargs="*", default=None, help="Explicit bank report file(s).")
    parser.add_argument("--finance-report", default=str(FINANCE_REPORT_FILE), help="Output finance_report.xlsx path.")
    parser.add_argument("--threshold", type=int, default=None, help="Fuzzy matching threshold. Defaults to Settings.")
    parser.add_argument("--base-dir", default="demo_workspace", help="Target folder for demo-data command.")
    parser.add_argument("--overwrite", action="store_true", help="Allow demo-data to overwrite its target folder.")
    return parser.parse_args()


def run_validate(args: argparse.Namespace) -> int:
    tracker_input = Path(args.tracker_input)
    bank_dir = Path(args.bank_dir)
    result = validate_input_files(tracker_input, tracker_input.parent, bank_dir)
    print_validation_result(result, tracker_input, bank_dir)
    return 1 if result.has_errors else 0


def run_import(args: argparse.Namespace) -> int:
    tracker_input_path = Path(args.tracker_input)
    finance_report_path = Path(args.finance_report)
    bank_dir = Path(args.bank_dir)
    command = args.command

    validation = validate_input_files(tracker_input_path, tracker_input_path.parent, bank_dir)
    if validation.has_errors:
        print_validation_result(validation, tracker_input_path, bank_dir)
        return 1

    tracker = load_or_create_tracker_input(tracker_input_path)
    threshold = args.threshold if args.threshold is not None else _threshold_from_settings(tracker.settings)
    payer_lookup = build_mapping_lookup(tracker.payer_map)
    aliases = build_aliases_from_tracker(tracker.students, tracker.payer_map)

    all_bank_files = [Path(path) for path in args.bank] if args.bank else find_default_bank_files(bank_dir)
    if command == "import-new":
        previously_imported = imported_source_files(finance_report_path)
        bank_files = [path for path in all_bank_files if path.name not in previously_imported]
        skipped_already_imported = [path for path in all_bank_files if path.name in previously_imported]
        existing_transactions = load_transactions(finance_report_path)
        existing_log = load_import_log(finance_report_path)
    else:
        bank_files = all_bank_files
        skipped_already_imported = []
        existing_transactions = pd.DataFrame()
        existing_log = pd.DataFrame()

    print("Bank reports to import:")
    if bank_files:
        for path in bank_files:
            print(f"  - {path.name}")
    else:
        print("  - none")

    bank_transactions, import_stats = import_bank_files(bank_files)
    enriched = enrich_transactions(bank_transactions, payer_lookup, aliases, tracker.rules, threshold)
    if command == "import-new":
        transactions = merge_transactions(enriched, finance_report_path)
        new_transactions = max(0, len(transactions) - len(existing_transactions))
    else:
        transactions = sort_transactions(enriched)
        new_transactions = len(transactions)

    import_log = append_import_log(import_stats, existing_log)
    tables = save_finance_report(
        finance_report_path,
        students=tracker.students,
        payer_lookup=payer_lookup,
        transactions=transactions,
        import_log=import_log,
        settings=tracker.settings,
    )

    print_run_summary(
        command=command,
        bank_files=bank_files,
        skipped_already_imported=skipped_already_imported,
        import_stats=import_stats,
        transactions=transactions,
        new_transactions=new_transactions,
        report_path=finance_report_path,
        tables=tables,
        warnings=[*validation.warnings, *tracker.warnings],
    )
    return 0


def find_default_bank_files(bank_dir: Path = BANK_REPORTS_DIR) -> list[Path]:
    bank_files, _ = get_bank_report_files(bank_dir)
    return bank_files


def sort_transactions(transactions: pd.DataFrame) -> pd.DataFrame:
    if transactions.empty:
        return transactions.copy()
    frame = transactions.copy()
    frame["date_sort"] = pd.to_datetime(frame["date"], errors="coerce")
    return frame.sort_values(["date_sort", "payer", "amount"], ascending=[False, True, False]).drop(
        columns=["date_sort"]
    )


def print_run_summary(
    *,
    command: str,
    bank_files: list[Path],
    skipped_already_imported: list[Path],
    import_stats: list[dict],
    transactions: pd.DataFrame,
    new_transactions: int,
    report_path: Path,
    tables: dict[str, pd.DataFrame],
    warnings: list[str],
) -> None:
    print(f"Command: {command}")
    print(f"Imported files: {len(bank_files)}")
    for item in import_stats:
        if item.get("warning"):
            print(f"  WARNING {item.get('source_file')}: {item.get('warning')}")
        else:
            print(
                f"  {item.get('source_file')}: rows_read={item.get('rows_read', 0)}, "
                f"rows_imported={item.get('rows_imported', 0)}, "
                f"duplicates_skipped={item.get('duplicates_skipped', 0)}"
            )
    if skipped_already_imported:
        print("Skipped already imported files:")
        for path in skipped_already_imported:
            print(f"  - {path.name}")
    print(f"New transactions: {new_transactions}")
    print(f"Total transactions in report: {len(transactions)}")
    print(f"Status counts: {transactions['status'].value_counts().to_dict() if not transactions.empty else {}}")
    print(f"Student summary rows: {len(tables['student_summary'])}")
    print(f"Unmatched rows: {len(tables['unmatched'])}")
    print("Amount by source file:")
    for source_file, amount in amount_by_source_file(transactions).items():
        print(f"  {source_file}: {amount:.2f}")
    if warnings:
        print("Warnings:")
        for warning in warnings:
            print(f"  WARNING: {warning}")
    print(f"Output workbook: {report_path}")


def amount_by_source_file(transactions: pd.DataFrame) -> dict[str, float]:
    if transactions.empty or "source_file" not in transactions.columns:
        return {}
    frame = transactions.copy()
    frame["source_file"] = frame["source_file"].fillna("").astype(str).str.strip()
    frame["amount"] = pd.to_numeric(frame["amount"], errors="coerce").fillna(0)
    return frame[frame["source_file"] != ""].groupby("source_file")["amount"].sum().sort_index().to_dict()


def create_demo_data(base_dir: Path, *, overwrite: bool = False) -> None:
    """Create a fully synthetic input workspace with fictional transactions."""

    if base_dir.exists() and overwrite:
        shutil.rmtree(base_dir)
    elif base_dir.exists():
        raise RuntimeError(f"Demo folder already exists: {base_dir}. Use --overwrite to replace it.")

    input_dir = base_dir / "data" / "input"
    bank_dir = input_dir / "bank_reports"
    output_dir = base_dir / "data" / "output"
    bank_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_tracker_input_template(input_dir / "tracker_input.xlsx")
    _write_demo_bank_report(bank_dir / "synthetic_bank_report.xlsx")
    print(f"Created synthetic demo workspace: {base_dir}")
    print("Run:")
    print(
        "  python main.py rebuild "
        f"--tracker-input {input_dir / 'tracker_input.xlsx'} "
        f"--bank-dir {bank_dir} "
        f"--finance-report {output_dir / 'finance_report.xlsx'}"
    )


def _write_demo_bank_report(path: Path) -> None:
    rows = [
        ["Date", "Payer", "Amount", "Description"],
        ["2026-01-05", "Morgan Stone", 1200, "Lesson payment for Ava"],
        ["2026-01-12", "MORGAN  STONE", 600, "Lesson payment - normalized payer example"],
        ["2026-01-15", "Megann Baker", 1800, "Lesson payment for Leo - fuzzy payer example"],
        ["2026-01-18", "Olivia Chen", 6500, "Monthly tuition for Mia"],
        ["2026-01-20", "Noah Reed", 400, "Math group payment"],
        ["2026-01-22", "Taylor Unknown", 1200, "Unmapped lesson-like payment"],
        ["2026-01-23", "Demo Savings", 3000, "Own account transfer"],
        ["2026-01-24", "Coffee Shop", -18.5, "Expense ignored by importer"],
        ["2026-02-04", "Morgan Stone", 2400, "Four lessons"],
        ["2026-02-07", "Megan Baker", 1200, "Two lessons"],
        ["2026-02-14", "Olivia Chen", 6500, "Monthly tuition for Mia"],
        ["2026-02-18", "Riley New", 755, "Non lesson-like incoming transfer"],
    ]
    frame = pd.DataFrame(rows[1:], columns=rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False)
    from openpyxl import load_workbook

    workbook = load_workbook(path)
    workbook.properties.creator = "Payments Tracker Demo"
    workbook.properties.lastModifiedBy = "Payments Tracker Demo"
    workbook.properties.title = "Synthetic Bank Report"
    workbook.save(path)


def _threshold_from_settings(settings: pd.DataFrame) -> int:
    if settings.empty or "setting" not in settings.columns or "value" not in settings.columns:
        return 85
    values = {str(row["setting"]).strip(): str(row["value"]).strip() for row in settings.fillna("").to_dict("records")}
    try:
        return int(values.get("fuzzy_threshold", 85))
    except ValueError:
        return 85


def _configure_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
