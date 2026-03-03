import re
import unicodedata


def normalize_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = text.strip("_")
    return text


def clean_numeric(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return 0.0
    value = value.strip()
    if not value:
        return 0.0
    value = re.sub(r"[^\d.,\-]", "", value)
    value = value.replace(",", ".")
    if value.count(".") > 1:
        parts = value.rsplit(".", 1)
        value = parts[0].replace(".", "") + "." + parts[1]
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0
