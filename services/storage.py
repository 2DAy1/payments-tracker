from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from config.settings import TRANSACTION_COLUMNS
from services.excel_io import safe_to_excel
from services.text_utils import normalize_text


def load_transactions(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=TRANSACTION_COLUMNS)

    read_kwargs = {
        "dtype": {
            "date": str,
            "month": str,
            "payer": str,
            "description": str,
            "source_file": str,
        }
    }
    try:
        if path.name == "finance_report.xlsx":
            transactions = pd.read_excel(path, sheet_name="Transactions", **read_kwargs)
        else:
            transactions = pd.read_excel(path, **read_kwargs)
    except Exception:
        return pd.DataFrame(columns=TRANSACTION_COLUMNS)

    for column in TRANSACTION_COLUMNS:
        if column not in transactions.columns:
            transactions[column] = ""
    return transactions[TRANSACTION_COLUMNS].copy()


def merge_transactions(new_transactions: pd.DataFrame, path: Path) -> pd.DataFrame:
    existing = load_transactions(path)

    if existing.empty:
        merged = new_transactions.copy()
    else:
        existing_keys = {_transaction_key(row): index for index, row in enumerate(existing.to_dict("records"))}
        rows = existing.to_dict("records")

        for row in new_transactions.to_dict("records"):
            key = _transaction_key(row)
            if key not in existing_keys:
                rows.append(row)
            else:
                index = existing_keys[key]
                if str(rows[index].get("status", "")).strip() != "manual":
                    for column in TRANSACTION_COLUMNS:
                        rows[index][column] = row.get(column, "")

        merged = pd.DataFrame(rows)

    for column in TRANSACTION_COLUMNS:
        if column not in merged.columns:
            merged[column] = ""

    merged = merged[TRANSACTION_COLUMNS].copy()
    merged["date_sort"] = pd.to_datetime(merged["date"], errors="coerce")
    merged = merged.sort_values(["date_sort", "payer", "amount"], ascending=[False, True, False])
    merged = merged.drop(columns=["date_sort"])
    return merged


def save_transactions(transactions: pd.DataFrame, path: Path) -> Path:
    saved_path = safe_to_excel(transactions, path, index=False)
    _format_workbook(saved_path, freeze_row=1)
    return saved_path


def _transaction_key(row: dict | pd.Series) -> tuple[str, str, str, str]:
    amount = pd.to_numeric(row.get("amount", 0), errors="coerce")
    amount_text = "" if pd.isna(amount) else f"{float(amount):.2f}"
    return (
        str(row.get("date", ""))[:10],
        normalize_text(row.get("payer", "")),
        amount_text,
        normalize_text(row.get("description", "")),
    )


def _format_workbook(path: Path, freeze_row: int = 1) -> None:
    workbook = load_workbook(path)
    sheet = workbook.active
    sheet.freeze_panes = f"A{freeze_row + 1}"
    header_fill = PatternFill("solid", fgColor="1F4E78")

    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill

    widths = {
        "A": 12,
        "B": 16,
        "C": 28,
        "D": 12,
        "E": 58,
        "F": 34,
        "G": 22,
        "H": 12,
        "I": 12,
        "J": 32,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width

    status_column = TRANSACTION_COLUMNS.index("status")
    for row in sheet.iter_rows(min_row=2):
        status = row[status_column].value
        if status in {"review", "unknown"}:
            fill = PatternFill("solid", fgColor="FFF2CC")
        elif status == "ignored":
            fill = PatternFill("solid", fgColor="D9EAD3")
        else:
            fill = None
        if fill:
            for cell in row:
                cell.fill = fill

    sheet.auto_filter.ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    workbook.save(path)
