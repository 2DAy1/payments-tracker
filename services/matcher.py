from __future__ import annotations

from rapidfuzz import fuzz, process

from services.students import StudentAlias
from services.text_utils import normalize_text


def match_student(
    payer: object,
    description: object,
    aliases: list[StudentAlias],
    threshold: int = 85,
) -> tuple[str, int, str]:
    normalized_payer = normalize_text(payer)
    normalized_description = normalize_text(description)
    search_text = " ".join(part for part in [normalized_payer, normalized_description] if part)

    if not search_text:
        return "", 0, "unknown"
    if not aliases:
        return "", 0, "review"

    for alias in aliases:
        if normalized_payer == alias.normalized_alias:
            return alias.student_name, 100, "auto"

    choices = {alias.normalized_alias: alias for alias in aliases}
    match = process.extractOne(
        normalized_payer or search_text,
        choices.keys(),
        scorer=fuzz.token_set_ratio,
    )

    if normalized_description:
        description_match = process.extractOne(
            search_text,
            choices.keys(),
            scorer=fuzz.partial_token_set_ratio,
        )
        if description_match and (not match or description_match[1] > match[1]):
            match = description_match

    if not match:
        return "", 0, "review"

    alias_key, score, _ = match
    confidence = int(round(score))
    if confidence < threshold:
        return "", confidence, "review"

    return choices[alias_key].student_name, confidence, "auto"
