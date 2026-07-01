from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill

from services.text_utils import normalize_text

MAP_COLUMNS = ["payer", "normalized_payer", "student", "comment"]


def load_or_create_payer_map(path: Path, legacy_path: Path | None = None) -> pd.DataFrame:
    _ensure_payer_map_file(path)

    payer_map = pd.read_excel(path, dtype=str).fillna("")
    return _normalize_payer_map(payer_map)


def build_mapping_lookup(payer_map: pd.DataFrame) -> dict[str, str]:
    mapped = payer_map[
        (payer_map["normalized_payer"].astype(str).str.strip() != "")
        & (payer_map["student"].astype(str).str.strip() != "")
    ].copy()
    return dict(zip(mapped["normalized_payer"], mapped["student"], strict=False))


def lookup_student(payer: object, payer_lookup: dict[str, str]) -> str:
    return payer_lookup.get(normalize_text(payer), "")


def _ensure_payer_map_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    if not path.exists():
        _write_mapping_file(pd.DataFrame(columns=MAP_COLUMNS), path)


def _normalize_payer_map(payer_map: pd.DataFrame) -> pd.DataFrame:
    for column in MAP_COLUMNS:
        if column not in payer_map.columns:
            payer_map[column] = ""

    payer_map = payer_map[MAP_COLUMNS].copy()
    payer_map["payer"] = payer_map["payer"].astype(str).str.strip()
    payer_map["normalized_payer"] = [
        str(normalized).strip() or normalize_text(payer)
        for payer, normalized in zip(payer_map["payer"], payer_map["normalized_payer"], strict=False)
    ]
    payer_map["student"] = payer_map["student"].astype(str).str.strip()
    payer_map["comment"] = payer_map["comment"].astype(str).str.strip()
    return payer_map


def _write_mapping_file(payer_map: pd.DataFrame, path: Path) -> None:
    payer_map[MAP_COLUMNS].to_excel(path, index=False)
    _format_mapping_file(path)


def _format_mapping_file(path: Path) -> None:
    workbook = load_workbook(path)
    sheet = workbook.active
    sheet.freeze_panes = "A2"

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill

    widths = {"A": 32, "B": 32, "C": 28, "D": 40}
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width

    workbook.save(path)
