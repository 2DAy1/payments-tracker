from __future__ import annotations

import pandas as pd

from config.settings import MAPPED_STATUSES, UNMATCHED_STATUSES
from services.text_utils import normalize_text

SUMMARY_COLUMNS = [
    "month",
    "student",
    "total_paid",
    "payment_count",
    "price",
    "payment_type",
    "estimated_lessons",
    "details",
]

PAYER_CANDIDATE_COLUMNS = [
    "payer",
    "normalized_payer",
    "total_paid",
    "payment_count",
    "amounts",
    "months",
    "first_date",
    "last_date",
    "matched_student",
    "status",
    "comment",
]

COVERAGE_COLUMNS = [
    "month",
    "total_incoming",
    "lesson_like_total",
    "mapped_total",
    "unmatched_lesson_like_total",
    "ignored_total",
    "mapped_percent",
    "top_unmatched_payers",
]


def build_student_summary(transactions: pd.DataFrame, students: pd.DataFrame) -> pd.DataFrame:
    """Aggregate mapped transactions by month and student."""

    frame = _prepared_transactions(transactions)
    frame = frame[(frame["student"] != "") & frame["status"].isin(MAPPED_STATUSES)].copy()
    if frame.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)

    student_meta = students.set_index("student_name")[["price", "payment_type"]].to_dict("index")
    grouped = (
        frame.groupby(["month", "student"], as_index=False)
        .agg(total_paid=("amount", "sum"), payment_count=("amount", "count"))
        .sort_values(["month", "student"])
    )
    grouped["price"] = grouped["student"].map(lambda student: student_meta.get(student, {}).get("price", ""))
    grouped["payment_type"] = grouped["student"].map(
        lambda student: student_meta.get(student, {}).get("payment_type", "per_lesson")
    )
    grouped["estimated_lessons"] = grouped.apply(
        lambda row: estimated_lessons(row["total_paid"], row["price"], row["payment_type"]),
        axis=1,
    )
    grouped["details"] = grouped.apply(_summary_details, axis=1)
    return grouped[SUMMARY_COLUMNS]


def build_monthly_summary(transactions: pd.DataFrame) -> pd.DataFrame:
    """Aggregate overall incoming, mapped, unmatched, and ignored amounts by month."""

    coverage = build_coverage(transactions)
    columns = [
        "month",
        "total_incoming",
        "mapped_total",
        "unmatched_lesson_like_total",
        "ignored_total",
        "mapped_percent",
    ]
    return coverage[columns].copy()


def build_unmatched(transactions: pd.DataFrame) -> pd.DataFrame:
    frame = _prepared_transactions(transactions)
    return frame[frame["status"].isin(UNMATCHED_STATUSES)].copy()


def build_payer_candidates(transactions: pd.DataFrame, payer_lookup: dict[str, str]) -> pd.DataFrame:
    frame = _prepared_transactions(transactions)
    frame = frame[frame["status"].isin(MAPPED_STATUSES | UNMATCHED_STATUSES)].copy()
    if frame.empty:
        return pd.DataFrame(columns=PAYER_CANDIDATE_COLUMNS)

    frame["date_value"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["normalized_payer"] = frame["payer"].map(normalize_text)
    rows: list[dict] = []
    for normalized_payer, group in frame.groupby("normalized_payer", dropna=False):
        amounts = [float(value) for value in group["amount"].tolist()]
        matched_student = payer_lookup.get(str(normalized_payer), "")
        rows.append(
            {
                "payer": _unique_join(group["payer"]),
                "normalized_payer": normalized_payer,
                "total_paid": sum(amounts),
                "payment_count": int(len(group)),
                "amounts": ", ".join(_format_number(amount) for amount in amounts),
                "months": _unique_join(group["month"]),
                "first_date": _format_date(group["date_value"].min()),
                "last_date": _format_date(group["date_value"].max()),
                "matched_student": matched_student,
                "status": "auto_mapped" if matched_student else "review",
                "comment": "",
            }
        )
    result = pd.DataFrame(rows, columns=PAYER_CANDIDATE_COLUMNS)
    return result.sort_values(["status", "total_paid"], ascending=[True, False]).reset_index(drop=True)


def build_coverage(transactions: pd.DataFrame) -> pd.DataFrame:
    frame = _prepared_transactions(transactions)
    if frame.empty:
        return pd.DataFrame(columns=COVERAGE_COLUMNS)

    rows: list[dict] = []
    for month in sorted(frame["month"].dropna().astype(str).unique()):
        month_frame = frame[frame["month"] == month]
        lesson_like = month_frame[month_frame["status"].isin(MAPPED_STATUSES | UNMATCHED_STATUSES)]
        mapped = month_frame[month_frame["status"].isin(MAPPED_STATUSES)]
        unmatched = month_frame[month_frame["status"].isin(UNMATCHED_STATUSES)]
        ignored = month_frame[month_frame["status"].eq("ignored")]
        lesson_like_total = float(lesson_like["amount"].sum())
        mapped_total = float(mapped["amount"].sum())
        rows.append(
            {
                "month": month,
                "total_incoming": float(month_frame["amount"].sum()),
                "lesson_like_total": lesson_like_total,
                "mapped_total": mapped_total,
                "unmatched_lesson_like_total": float(unmatched["amount"].sum()),
                "ignored_total": float(ignored["amount"].sum()),
                "mapped_percent": mapped_total / lesson_like_total if lesson_like_total else 0,
                "top_unmatched_payers": _top_unmatched_payers(unmatched),
            }
        )
    return pd.DataFrame(rows, columns=COVERAGE_COLUMNS)


def estimated_lessons(amount: object, price: object, payment_type: object) -> str:
    if str(payment_type).strip().lower() == "monthly":
        return "monthly"
    price_value = pd.to_numeric(price, errors="coerce")
    amount_value = pd.to_numeric(amount, errors="coerce")
    if pd.isna(price_value) or pd.isna(amount_value) or float(price_value) == 0:
        return ""
    lessons = float(amount_value) / float(price_value)
    return str(int(lessons)) if lessons.is_integer() else f"{lessons:.1f}"


def _prepared_transactions(transactions: pd.DataFrame) -> pd.DataFrame:
    frame = transactions.copy()
    for column in ["date", "month", "payer", "amount", "description", "student", "status"]:
        if column not in frame.columns:
            frame[column] = ""
    frame["amount"] = pd.to_numeric(frame["amount"], errors="coerce").fillna(0)
    for column in ["date", "month", "payer", "description", "student", "status"]:
        frame[column] = frame[column].fillna("").astype(str).str.strip()
    return frame


def _summary_details(row: pd.Series) -> str:
    amount = _format_number(row["total_paid"])
    if str(row["payment_type"]).strip().lower() == "monthly":
        return f"{row['student']} - {amount} (monthly)"
    lessons = row["estimated_lessons"]
    price = _format_number(row["price"])
    return f"{row['student']} - {amount} ({lessons} x {price})" if lessons and price else f"{row['student']} - {amount}"


def _top_unmatched_payers(unmatched: pd.DataFrame, limit: int = 5) -> str:
    if unmatched.empty:
        return ""
    grouped = unmatched.groupby("payer", dropna=False)["amount"].sum().sort_values(ascending=False).head(limit)
    return "; ".join(f"{payer}: {_format_number(amount)}" for payer, amount in grouped.items())


def _unique_join(values: pd.Series) -> str:
    seen: list[str] = []
    for value in values:
        text = "" if pd.isna(value) else str(value).strip()
        if text and text not in seen:
            seen.append(text)
    return ", ".join(seen)


def _format_number(value: object) -> str:
    number = pd.to_numeric(value, errors="coerce")
    if pd.isna(number):
        return ""
    return str(int(number)) if float(number).is_integer() else f"{float(number):.2f}"


def _format_date(value: object) -> str:
    if pd.isna(value):
        return ""
    return pd.Timestamp(value).date().isoformat()
