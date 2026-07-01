from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from services.text_utils import normalize_text

REQUIRED_COLUMNS = ["student_name", "payer_names", "price", "payment_type", "notes"]


@dataclass(frozen=True)
class StudentAlias:
    student_name: str
    alias: str
    normalized_alias: str


def load_students(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"Не знайдено {path}. Створіть файл students.xlsx або запустіть: " "python create_example_data.py"
        )

    students = pd.read_excel(path, dtype={"student_name": str, "payer_names": str})
    missing = [column for column in REQUIRED_COLUMNS if column not in students.columns]
    if missing:
        raise ValueError(f"У students.xlsx бракує колонок: {', '.join(missing)}")

    students["student_name"] = students["student_name"].fillna("").astype(str).str.strip()
    students["payer_names"] = students["payer_names"].fillna("").astype(str).str.strip()
    students["payment_type"] = students["payment_type"].fillna("per_lesson").astype(str).str.strip()
    students["price"] = pd.to_numeric(students["price"], errors="coerce")
    return students[students["student_name"] != ""].copy()


def build_aliases(students: pd.DataFrame) -> list[StudentAlias]:
    aliases: list[StudentAlias] = []

    for row in students.to_dict("records"):
        student_name = str(row["student_name"]).strip()
        raw_aliases = [student_name]
        raw_aliases.extend(
            item.strip() for item in re.split(r"[;,|/]+", str(row.get("payer_names", ""))) if item.strip()
        )

        seen: set[str] = set()
        for alias in raw_aliases:
            normalized = normalize_text(alias)
            if normalized and normalized not in seen:
                aliases.append(
                    StudentAlias(
                        student_name=student_name,
                        alias=alias,
                        normalized_alias=normalized,
                    )
                )
                seen.add(normalized)

    return aliases


def build_aliases_from_tracker(students: pd.DataFrame, payer_map: pd.DataFrame) -> list[StudentAlias]:
    """Build fuzzy-match aliases from tracker students and configured payers."""

    rows: list[dict[str, str]] = []
    for row in students.to_dict("records"):
        student = str(row.get("student_name", "")).strip()
        if student:
            rows.append({"student": student, "alias": student})
    for row in payer_map.to_dict("records"):
        student = str(row.get("student", "")).strip()
        payer = str(row.get("payer", "")).strip()
        if student and payer:
            rows.append({"student": student, "alias": payer})

    aliases: list[StudentAlias] = []
    seen: set[tuple[str, str]] = set()
    for row in rows:
        normalized = normalize_text(row["alias"])
        key = (row["student"], normalized)
        if normalized and key not in seen:
            aliases.append(StudentAlias(row["student"], row["alias"], normalized))
            seen.add(key)
    return aliases
