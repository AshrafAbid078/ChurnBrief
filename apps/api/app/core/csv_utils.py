"""CSV rendering and spreadsheet formula-injection escaping utilities."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_STRIPPED_FORMULA_PREFIXES = ("=", "+", "-", "@")


def escape_csv_cell(value: object) -> str:
    """Escape cells that spreadsheets could evaluate as formulas."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if text.startswith(_FORMULA_PREFIXES) or text.lstrip(" \t\r").startswith(
        _STRIPPED_FORMULA_PREFIXES
    ):
        return f"'{text}"
    return text


def render_csv_rows(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Serialize headers and rows into RFC-4180 CSV with formula escaping."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([escape_csv_cell(col) for col in headers])
    for row in rows:
        writer.writerow([escape_csv_cell(cell) for cell in row])
    return buf.getvalue()
