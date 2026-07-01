from __future__ import annotations

import pandas as pd

from config.settings import DEFAULT_MATCH_THRESHOLD, TRANSACTION_COLUMNS
from services.matcher import match_student
from services.payment_rules import PaymentRules, is_ignored_by_keyword, is_lesson_like_amount
from services.students import StudentAlias
from services.text_utils import normalize_text


def enrich_transactions(
    bank_transactions: pd.DataFrame,
    payer_lookup: dict[str, str],
    aliases: list[StudentAlias],
    rules: PaymentRules,
    threshold: int = DEFAULT_MATCH_THRESHOLD,
) -> pd.DataFrame:
    """Classify incoming transactions as mapped, review, or ignored."""

    rows: list[dict] = []
    for row in bank_transactions.to_dict("records"):
        payer = row.get("payer", "")
        description = row.get("description", "")
        amount = row.get("amount", 0)

        if not is_lesson_like_amount(amount, rules):
            student, confidence, status, comment = "", 0, "ignored", "not lesson-like amount"
        elif is_ignored_by_keyword(payer, description, rules):
            student, confidence, status, comment = "", 0, "ignored", "ignored keyword matched"
        else:
            student = payer_lookup.get(normalize_text(payer), "")
            if student:
                confidence, status, comment = 100, "auto_mapped", "mapped from tracker input"
            else:
                student, confidence, status = match_student(payer, description, aliases, threshold=threshold)
                comment = "fuzzy match" if student else ""

        rows.append(
            {
                "date": row.get("date", ""),
                "month": row.get("month", ""),
                "payer": payer,
                "amount": amount,
                "description": description,
                "source_file": row.get("source_file", ""),
                "student": student,
                "confidence": confidence,
                "status": status,
                "comment": comment,
            }
        )
    return pd.DataFrame(rows, columns=TRANSACTION_COLUMNS)
