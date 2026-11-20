"""CSV rendering and spreadsheet formula-injection escaping utilities."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence

_FORMULA_PREFIXES = ("=", "+", "-", "@")
_LEADING_CONTROLS = ("\t", "\r", "\n", "\v", "\f")


def escape_csv_cell(value: object) -> str:
    """Escape cells that spreadsheets could evaluate as formulas."""
    if value is None:
        return ""
    text = str(value)
    if text.startswith(_LEADING_CONTROLS) or text.lstrip(" \t\r\n\v\f\ufeff").startswith(
        _FORMULA_PREFIXES
    ):
        return f"'{text}"
    return text


def render_csv_rows(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Serialize headers and rows into RFC-4180 CSV with formula escaping."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([escape_csv_cell(col) for col in headers])
    for row in rows:
        writer.writerow([escape_csv_cell(cell) for cell in row])
    return buf.getvalue()
