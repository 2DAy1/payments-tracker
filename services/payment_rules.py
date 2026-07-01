from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from config.settings import DEFAULT_EXACT_AMOUNTS, DEFAULT_IGNORED_KEYWORDS, DEFAULT_LESSON_MULTIPLES
from services.text_utils import normalize_text


@dataclass(frozen=True)
class PaymentRules:
    """Configurable rules for deciding which incoming payments are lesson-like."""

    lesson_multiples: tuple[int, ...] = tuple(DEFAULT_LESSON_MULTIPLES)
    exact_amounts: tuple[int, ...] = tuple(DEFAULT_EXACT_AMOUNTS)
    ignored_keywords: tuple[str, ...] = tuple(DEFAULT_IGNORED_KEYWORDS)


def is_lesson_like_amount(amount: object, rules: PaymentRules | None = None) -> bool:
    """Return True when an amount matches configured lesson payment rules."""

    rules = rules or PaymentRules()
    amount_value = pd.to_numeric(amount, errors="coerce")
    if pd.isna(amount_value) or float(amount_value) <= 0:
        return False

    cents = int(round(float(amount_value) * 100))
    for exact in rules.exact_amounts:
        if cents == int(exact) * 100:
            return True
    return any(multiple and cents % (int(multiple) * 100) == 0 for multiple in rules.lesson_multiples)


def is_ignored_by_keyword(payer: object, description: object, rules: PaymentRules | None = None) -> bool:
    """Return True for incoming transfers that should not be considered student payments."""

    rules = rules or PaymentRules()
    text = normalize_text(f"{payer} {description}")
    return any(normalize_text(keyword) in text for keyword in rules.ignored_keywords if str(keyword).strip())


def parse_payment_rules(settings: pd.DataFrame) -> PaymentRules:
    """Parse payment rules from the Settings sheet.

    Supported keys:
    - lesson_multiples: comma-separated positive numbers, e.g. "600,250,200"
    - exact_amounts: comma-separated positive numbers, e.g. "6500"
    - ignored_keywords: comma-separated keywords
    """

    values = _settings_dict(settings)
    return PaymentRules(
        lesson_multiples=tuple(_parse_int_list(values.get("lesson_multiples"), DEFAULT_LESSON_MULTIPLES)),
        exact_amounts=tuple(_parse_int_list(values.get("exact_amounts"), DEFAULT_EXACT_AMOUNTS)),
        ignored_keywords=tuple(_parse_text_list(values.get("ignored_keywords"), DEFAULT_IGNORED_KEYWORDS)),
    )


def _settings_dict(settings: pd.DataFrame) -> dict[str, str]:
    if settings.empty:
        return {}
    if {"setting", "value"}.issubset(settings.columns):
        return {
            str(row["setting"]).strip(): str(row["value"]).strip()
            for row in settings.fillna("").to_dict("records")
            if str(row.get("setting", "")).strip()
        }

    first_row = settings.iloc[0].to_dict()
    return {str(key).strip(): str(value).strip() for key, value in first_row.items() if str(key).strip()}


def _parse_int_list(value: object, default: list[int]) -> list[int]:
    text = "" if value is None else str(value).strip()
    if not text:
        return list(default)
    result: list[int] = []
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            number = int(float(part))
        except ValueError:
            continue
        if number > 0:
            result.append(number)
    return result or list(default)


def _parse_text_list(value: object, default: list[str]) -> list[str]:
    text = "" if value is None else str(value).strip()
    if not text:
        return list(default)
    return [part.strip() for part in text.replace(";", ",").split(",") if part.strip()]
