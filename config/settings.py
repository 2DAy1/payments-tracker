from __future__ import annotations

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
INPUT_DIR = DATA_DIR / "input"
OUTPUT_DIR = DATA_DIR / "output"
BANK_REPORTS_DIR = INPUT_DIR / "bank_reports"

TRACKER_INPUT_FILE = INPUT_DIR / "tracker_input.xlsx"
FINANCE_REPORT_FILE = OUTPUT_DIR / "finance_report.xlsx"

TRANSACTION_COLUMNS = [
    "date",
    "month",
    "payer",
    "amount",
    "description",
    "source_file",
    "student",
    "confidence",
    "status",
    "comment",
]

MAPPED_STATUSES = {"auto", "manual", "auto_mapped"}
UNMATCHED_STATUSES = {"review", "unknown"}
IGNORED_STATUS = "ignored"

DEFAULT_MATCH_THRESHOLD = 85
DEFAULT_LESSON_MULTIPLES = [600, 250, 500, 200]
DEFAULT_EXACT_AMOUNTS = [6500]
DEFAULT_IGNORED_KEYWORDS = [
    "own account transfer",
    "internal transfer",
    "refund",
    "reimbursement",
    "company",
]

MONTH_NAMES = {
    1: "January",
    2: "February",
    3: "March",
    4: "April",
    5: "May",
    6: "June",
    7: "July",
    8: "August",
    9: "September",
    10: "October",
    11: "November",
    12: "December",
}
