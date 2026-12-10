"""CSV helpers shared by every export (formula-injection safe)."""

import csv
import io
from datetime import date, datetime
from typing import Any

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: Any) -> str:
    """Render a value for CSV; text that a spreadsheet would run as a formula is prefixed."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        value = "; ".join(str(v) for v in value)
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def to_csv(columns: list[tuple[str, str]], rows: list[dict]) -> str:
    """`columns` is [(key, header)]; rows are dicts keyed by those keys."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([label for _, label in columns])
    for row in rows:
        w.writerow([safe_cell(row.get(key)) for key, _ in columns])
    return buf.getvalue()
