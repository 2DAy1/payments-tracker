from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from config.settings import MONTH_NAMES
from services.text_utils import compact_text, normalize_text

DATE_CANDIDATES = ["date", "operation date", "дата"]
AMOUNT_CANDIDATES = ["amount", "credit", "income", "сума", "кредит", "зарахув"]
PAYER_CANDIDATES = ["payer", "sender", "counterparty", "контрагент", "платник", "відправник"]
DESCRIPTION_CANDIDATES = ["description", "details", "comment", "детал", "признач", "опис"]
BANK_COLUMNS = ["date", "month", "payer", "amount", "description", "source_file"]


def import_bank_files(paths: list[Path]) -> tuple[pd.DataFrame, list[dict]]:
    """Import incoming bank transactions from multiple XLS/XLSX files."""
    frames: list[pd.DataFrame] = []
    stats: list[dict] = []
    seen_keys: set[tuple[str, str, str, str]] = set()

    for path in paths:
        frame, warning = read_bank_file(path)
        rows_read = len(frame)

        if warning:
            stats.append(
                {
                    "source_file": path.name,
                    "rows_read": rows_read,
                    "rows_imported": 0,
                    "duplicates_skipped": 0,
                    "warning": warning,
                    "skipped": True,
                }
            )
            continue

        unique_rows = []
        duplicates = 0
        for row in frame.to_dict("records"):
            key = transaction_identity(row)
            if key in seen_keys:
                duplicates += 1
                continue
            seen_keys.add(key)
            unique_rows.append(row)

        imported = pd.DataFrame(unique_rows, columns=BANK_COLUMNS)
        if not imported.empty:
            frames.append(imported)

        stats.append(
            {
                "source_file": path.name,
                "rows_read": rows_read,
                "rows_imported": len(imported),
                "duplicates_skipped": duplicates,
                "warning": "",
                "skipped": False,
            }
        )

    if not frames:
        return pd.DataFrame(columns=BANK_COLUMNS), stats
    return pd.concat(frames, ignore_index=True), stats


def read_bank_file(path: Path) -> tuple[pd.DataFrame, str]:
    """Read a single bank workbook and normalize supported sheets."""
    if not path.exists():
        return pd.DataFrame(columns=BANK_COLUMNS), f"file not found: {path}"

    try:
        excel = pd.ExcelFile(path)
    except Exception as exc:
        return pd.DataFrame(columns=BANK_COLUMNS), f"cannot open Excel file: {exc}"

    frames: list[pd.DataFrame] = []
    for sheet_name in excel.sheet_names:
        try:
            raw = pd.read_excel(path, sheet_name=sheet_name, header=None, dtype=object)
            header_row = _find_header_row(raw)
            if header_row is None:
                continue

            sheet = pd.read_excel(path, sheet_name=sheet_name, header=header_row, dtype=object)
            normalized = _normalize_sheet(sheet, source_file=path.name)
            if not normalized.empty:
                frames.append(normalized)
        except Exception:
            continue

    if not frames:
        return pd.DataFrame(columns=BANK_COLUMNS), "unsupported or unrecognized bank report format"

    return pd.concat(frames, ignore_index=True), ""


def transaction_identity(row: dict | pd.Series) -> tuple[str, str, str, str]:
    amount = pd.to_numeric(row.get("amount", 0), errors="coerce")
    amount_text = "" if pd.isna(amount) else f"{float(amount):.2f}"
    return (
        str(row.get("date", ""))[:10],
        normalize_text(row.get("payer", "")),
        amount_text,
        normalize_text(row.get("description", "")),
    )


def _find_header_row(raw: pd.DataFrame) -> int | None:
    best_row: int | None = None
    best_score = 0

    for index, row in raw.head(60).iterrows():
        values = [normalize_text(value) for value in row.tolist() if not pd.isna(value)]
        text = " | ".join(values)
        score = 0
        score += 2 if any(candidate in text for candidate in DATE_CANDIDATES) else 0
        score += 2 if any(candidate in text for candidate in AMOUNT_CANDIDATES) else 0
        score += 1 if any(candidate in text for candidate in PAYER_CANDIDATES) else 0
        score += 1 if any(candidate in text for candidate in DESCRIPTION_CANDIDATES) else 0

        if score > best_score:
            best_score = score
            best_row = int(index)

    return best_row if best_score >= 4 else None


def _normalize_sheet(sheet: pd.DataFrame, source_file: str) -> pd.DataFrame:
    sheet = sheet.dropna(how="all").copy()
    sheet.columns = [compact_text(column) for column in sheet.columns]

    date_col = _pick_column(sheet.columns, DATE_CANDIDATES)
    amount_col = _pick_column(
        sheet.columns, AMOUNT_CANDIDATES, exclude=["balance", "fee", "commission", "залишок", "комісі", "кешбек"]
    )
    payer_col = _pick_column(sheet.columns, PAYER_CANDIDATES)
    description_col = _pick_column(sheet.columns, DESCRIPTION_CANDIDATES)

    if not date_col or not amount_col:
        return pd.DataFrame(columns=BANK_COLUMNS)

    result = pd.DataFrame()
    result["date"] = _parse_dates(sheet[date_col])
    result["amount"] = sheet[amount_col].map(_parse_amount)
    result["description"] = sheet[description_col].fillna("").astype(str) if description_col else ""
    if payer_col:
        result["payer"] = sheet[payer_col].fillna("").astype(str)
    else:
        result["payer"] = result["description"]

    result = result.dropna(subset=["date", "amount"])
    result = result[result["amount"] > 0].copy()
    if result.empty:
        return result

    result["payer"] = result.apply(_clean_payer, axis=1)
    result["date"] = result["date"].dt.date.astype(str)
    dates = pd.to_datetime(result["date"], errors="coerce")
    result["month"] = dates.map(lambda value: _month_label(value) if not pd.isna(value) else "")
    result["amount"] = result["amount"].round(2)
    result["source_file"] = source_file

    return result[BANK_COLUMNS]


def _pick_column(columns: object, candidates: list[str], exclude: list[str] | None = None) -> str | None:
    exclude = exclude or []
    for column in columns:
        normalized = normalize_text(column)
        if any(bad in normalized for bad in exclude):
            continue
        if any(candidate in normalized for candidate in candidates):
            return str(column)
    return None


def _parse_amount(value: object) -> float | None:
    if pd.isna(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).replace("\u00a0", " ").strip()
    if text in {"", "-", "—"}:
        return None

    text = re.sub(r"[^\d,.\-]", "", text)
    if "," in text and "." in text:
        text = text.replace(" ", "").replace(",", "")
    else:
        text = text.replace(" ", "").replace(",", ".")

    try:
        return float(text)
    except ValueError:
        return None


def _parse_dates(values: pd.Series) -> pd.Series:
    parsed = pd.to_datetime(values, errors="coerce")
    missing = parsed.isna()
    if missing.any():
        fallback = pd.to_datetime(values[missing], errors="coerce", dayfirst=True)
        parsed.loc[missing] = fallback
    return parsed


def _clean_payer(row: pd.Series) -> str:
    payer = compact_text(row.get("payer", ""))
    if payer and payer not in {"-", "—", "nan", "NaN"}:
        return payer

    description = compact_text(row.get("description", ""))
    match = re.search(r"(?:from|sender|від|Від)[:\s]+(.+)$", description, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return payer


def _month_label(value: pd.Timestamp) -> str:
    return f"{MONTH_NAMES[int(value.month)]} {int(value.year)}"
