import re
import unicodedata


def normalize_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().replace("ё", "е").replace("і", "i").replace("ї", "i")
    text = re.sub(r"[^0-9a-zа-яєґіїё]+", " ", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def compact_text(value: object) -> str:
    return re.sub(r"\s+", " ", "" if value is None else str(value)).strip()
