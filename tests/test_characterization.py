from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd

from services.bank_importer import import_bank_files
from services.matcher import match_student
from services.payment_rules import PaymentRules, is_lesson_like_amount
from services.processor import enrich_transactions
from services.storage import merge_transactions
from services.students import StudentAlias, build_aliases_from_tracker
from services.text_utils import normalize_text
from services.tracker_input import write_tracker_input_template


def test_normalize_text_removes_case_accents_and_extra_symbols() -> None:
    assert normalize_text("  José   O'Connor!!! ") == "jose o connor"


def test_match_student_exact_alias() -> None:
    aliases = [StudentAlias("Ava Stone", "Morgan Stone", normalize_text("Morgan Stone"))]

    student, confidence, status = match_student("Morgan Stone", "", aliases)

    assert (student, confidence, status) == ("Ava Stone", 100, "auto")


def test_match_student_fuzzy_alias_above_threshold() -> None:
    aliases = [StudentAlias("Leo Baker", "Megan Baker", normalize_text("Megan Baker"))]

    student, confidence, status = match_student("Megann Baker", "", aliases, threshold=80)

    assert student == "Leo Baker"
    assert confidence >= 80
    assert status == "auto"


def test_match_student_unknown_alias_goes_to_review() -> None:
    aliases = [StudentAlias("Leo Baker", "Megan Baker", normalize_text("Megan Baker"))]

    student, confidence, status = match_student("Unknown Sender", "", aliases, threshold=90)

    assert student == ""
    assert confidence < 90
    assert status == "review"


def test_bank_import_keeps_incoming_and_skips_outgoing(tmp_path: Path) -> None:
    bank_file = tmp_path / "bank.xlsx"
    pd.DataFrame(
        [
            {"Date": "2026-05-01", "Payer": "Morgan Stone", "Amount": 1200, "Description": "Lesson payment"},
            {"Date": "2026-05-02", "Payer": "Shop", "Amount": -50, "Description": "Expense"},
        ]
    ).to_excel(bank_file, index=False)

    transactions, stats = import_bank_files([bank_file])

    assert len(transactions) == 1
    assert transactions.iloc[0]["payer"] == "Morgan Stone"
    assert stats[0]["rows_read"] == 1


def test_lesson_like_amount_uses_configurable_rules() -> None:
    rules = PaymentRules(lesson_multiples=(600, 200), exact_amounts=(6500,), ignored_keywords=())

    assert is_lesson_like_amount(1200, rules)
    assert is_lesson_like_amount(6500, rules)
    assert is_lesson_like_amount(400, rules)
    assert not is_lesson_like_amount(755, rules)


def test_enrich_transactions_maps_known_payer_and_ignores_non_lesson_amount() -> None:
    bank_transactions = pd.DataFrame(
        [
            {
                "date": "2026-05-01",
                "month": "May 2026",
                "payer": "Morgan Stone",
                "amount": 1200,
                "description": "Lesson payment",
                "source_file": "bank.xlsx",
            },
            {
                "date": "2026-05-02",
                "month": "May 2026",
                "payer": "Unknown Sender",
                "amount": 755,
                "description": "Other transfer",
                "source_file": "bank.xlsx",
            },
        ]
    )

    enriched = enrich_transactions(
        bank_transactions,
        {normalize_text("Morgan Stone"): "Ava Stone"},
        [],
        PaymentRules(lesson_multiples=(600,), exact_amounts=(6500,), ignored_keywords=()),
    )

    assert enriched.loc[0, "student"] == "Ava Stone"
    assert enriched.loc[0, "status"] == "auto_mapped"
    assert enriched.loc[1, "status"] == "ignored"
    assert enriched.loc[1, "comment"] == "not lesson-like amount"


def test_enrich_transactions_fuzzy_matches_when_payer_is_not_mapped() -> None:
    students = pd.DataFrame([{"student_name": "Leo Baker"}])
    payer_map = pd.DataFrame(
        [{"payer": "Megan Baker", "normalized_payer": normalize_text("Megan Baker"), "student": "Leo Baker"}]
    )
    aliases = build_aliases_from_tracker(students, payer_map)
    bank_transactions = pd.DataFrame(
        [
            {
                "date": "2026-05-01",
                "month": "May 2026",
                "payer": "Megann Baker",
                "amount": 1200,
                "description": "Lesson payment",
                "source_file": "bank.xlsx",
            }
        ]
    )

    enriched = enrich_transactions(
        bank_transactions,
        {},
        aliases,
        PaymentRules(lesson_multiples=(600,), exact_amounts=(), ignored_keywords=()),
        threshold=80,
    )

    assert enriched.loc[0, "student"] == "Leo Baker"
    assert enriched.loc[0, "status"] == "auto"


def test_merge_transactions_preserves_manual_corrections(tmp_path: Path) -> None:
    output = tmp_path / "finance_report.xlsx"
    existing = pd.DataFrame(
        [
            {
                "date": "2026-05-01",
                "month": "May 2026",
                "payer": "Morgan Stone",
                "amount": 1200,
                "description": "Lesson payment",
                "source_file": "old.xlsx",
                "student": "Manual Student",
                "confidence": 100,
                "status": "manual",
                "comment": "edited by user",
            }
        ]
    )
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        existing.to_excel(writer, sheet_name="Transactions", index=False)

    new = existing.copy()
    new.loc[0, "student"] = "Auto Student"
    new.loc[0, "status"] = "auto_mapped"

    merged = merge_transactions(new, output)

    assert len(merged) == 1
    assert merged.loc[0, "student"] == "Manual Student"
    assert merged.loc[0, "status"] == "manual"


def test_synthetic_end_to_end_rebuild(tmp_path: Path) -> None:
    tracker_input = tmp_path / "data" / "input" / "tracker_input.xlsx"
    bank_dir = tmp_path / "data" / "input" / "bank_reports"
    output = tmp_path / "data" / "output" / "finance_report.xlsx"
    bank_dir.mkdir(parents=True)
    output.parent.mkdir(parents=True)
    write_tracker_input_template(tracker_input)
    pd.DataFrame(
        [
            {"Date": "2026-01-05", "Payer": "Morgan Stone", "Amount": 1200, "Description": "Lesson payment"},
            {"Date": "2026-01-15", "Payer": "Megann Baker", "Amount": 1800, "Description": "Lesson payment"},
            {"Date": "2026-01-18", "Payer": "Olivia Chen", "Amount": 6500, "Description": "Monthly tuition"},
            {"Date": "2026-01-22", "Payer": "Taylor Unknown", "Amount": 1200, "Description": "Unmapped lesson-like"},
            {"Date": "2026-01-23", "Payer": "Demo Savings", "Amount": 3000, "Description": "Own account transfer"},
        ]
    ).to_excel(bank_dir / "synthetic_bank_report.xlsx", index=False)

    result = subprocess.run(
        [
            sys.executable,
            "main.py",
            "rebuild",
            "--tracker-input",
            str(tracker_input),
            "--bank-dir",
            str(bank_dir),
            "--finance-report",
            str(output),
            "--threshold",
            "80",
        ],
        cwd=Path(__file__).resolve().parents[1],
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr + result.stdout
    transactions = pd.read_excel(output, sheet_name="Transactions")
    summary = pd.read_excel(output, sheet_name="Student Summary")
    unmatched = pd.read_excel(output, sheet_name="Unmatched")

    assert output.exists()
    assert set(transactions["status"]) >= {"auto_mapped", "auto", "review", "ignored"}
    assert "Ava Stone" in set(summary["student"])
    assert "Taylor Unknown" in set(unmatched["payer"])
