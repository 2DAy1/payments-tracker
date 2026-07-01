from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from config.settings import FINANCE_REPORT_FILE

IMPORT_LOG_COLUMNS = ["import_time", "source_file", "rows_read", "rows_imported", "duplicates_skipped"]


def load_import_log(path: Path = FINANCE_REPORT_FILE) -> pd.DataFrame:
    """Load import history from the generated finance report, if present."""

    if not path.exists():
        return pd.DataFrame(columns=IMPORT_LOG_COLUMNS)
    try:
        log = pd.read_excel(path, sheet_name="Import Log", dtype={"source_file": str})
    except Exception:
        return pd.DataFrame(columns=IMPORT_LOG_COLUMNS)
    return normalize_import_log(log)


def imported_source_files(path: Path = FINANCE_REPORT_FILE) -> set[str]:
    log = load_import_log(path)
    successful = log[pd.to_numeric(log["rows_read"], errors="coerce").fillna(0) > 0]
    return set(successful["source_file"].dropna().astype(str))


def append_import_log(stats: list[dict], existing: pd.DataFrame | None = None) -> pd.DataFrame:
    existing = normalize_import_log(existing) if existing is not None else pd.DataFrame(columns=IMPORT_LOG_COLUMNS)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = [
        {
            "import_time": timestamp,
            "source_file": item.get("source_file", ""),
            "rows_read": int(item.get("rows_read", 0)),
            "rows_imported": int(item.get("rows_imported", 0)),
            "duplicates_skipped": int(item.get("duplicates_skipped", 0)),
        }
        for item in stats
        if not item.get("skipped") and not item.get("warning")
    ]
    if not rows:
        return existing[IMPORT_LOG_COLUMNS].copy()
    return pd.concat([existing, pd.DataFrame(rows)], ignore_index=True)[IMPORT_LOG_COLUMNS]


def normalize_import_log(log: pd.DataFrame | None) -> pd.DataFrame:
    if log is None or log.empty:
        return pd.DataFrame(columns=IMPORT_LOG_COLUMNS)
    frame = log.copy()
    for column in IMPORT_LOG_COLUMNS:
        if column not in frame.columns:
            frame[column] = ""
    return frame[IMPORT_LOG_COLUMNS].copy()
