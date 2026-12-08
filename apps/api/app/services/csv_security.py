import csv
import io
import re
from typing import Any

_FORMULA_START_RE = re.compile(r"^[\s\t\r\n]*[=+\-@\t\r]")


def has_formula_prefix(value: str) -> bool:
    return bool(_FORMULA_START_RE.match(value))


def sanitize_import_text(value: Any, *, allow_leading_plus_phone: bool = False) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    # Remove ASCII control characters except standard space
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
    if allow_leading_plus_phone:
        return text
    if has_formula_prefix(text):
        return f"'{text}"
    return text


def sanitize_export_cell(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if has_formula_prefix(text):
        return f"'{text}"
    # Also guard multi-line cells where a subsequent line starts with a formula character
    lines = text.splitlines()
    safe_lines = [f"'{line}" if has_formula_prefix(line) else line for line in lines]
    return "\n".join(safe_lines)


def rows_to_safe_csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
    writer.writerow([sanitize_export_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_export_cell(c) for c in row])
    return buf.getvalue().encode("utf-8")
