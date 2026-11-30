"""Strict DataFrame and CSV validation for ChurnBrief."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

from churnbrief_ml.schema import (
    ALL_COLUMNS,
    ALLOWED_VALUES,
    CUSTOMER_ID_MAX_LEN,
    CUSTOMER_ID_MIN_LEN,
    MAX_VALIDATION_ERRORS,
    MONTHLY_CHARGES_MAX,
    MONTHLY_CHARGES_MIN,
    REQUIRED_COLUMNS,
    TENURE_MAX,
    TENURE_MIN,
    TOTAL_CHARGES_MAX,
    TOTAL_CHARGES_MIN,
    CSVParseError,
    parse_csv_bytes,
)

# Require plain integer/decimal notation so "007" or "1e3" cannot slip through as numbers.
_INT_RE = re.compile(r"^(?:0|[1-9][0-9]*)$")
_DECIMAL_RE = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")

_STRING_CATEGORICAL_COLS = tuple(
    col for col in ALLOWED_VALUES if col not in {"SeniorCitizen", "Churn"}
)


@dataclass(frozen=True, slots=True)
class ValidationErrorItem:
    """Single validation error entry (1-based data row, or None for file/schema errors)."""

    row: int | None
    column: str
    message: str

    def to_dict(self) -> dict[str, int | str | None]:
        return {"row": self.row, "column": self.column, "message": self.message}


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """Outcome of strict validation with at most MAX_VALIDATION_ERRORS reported items."""

    is_valid: bool
    row_count: int
    total_errors: int
    errors: list[ValidationErrorItem]

    def to_dict(self) -> dict[str, object]:
        return {
            "is_valid": self.is_valid,
            "row_count": self.row_count,
            "total_errors": self.total_errors,
            "errors": [err.to_dict() for err in self.errors],
        }


class _ErrorCollector:
    def __init__(self, max_items: int = MAX_VALIDATION_ERRORS) -> None:
        self.max_items = max_items
        self.total_errors = 0
        self.items: list[ValidationErrorItem] = []

    def add(self, row: int | None, column: str, message: str) -> None:
        self.total_errors += 1
        if len(self.items) < self.max_items:
            self.items.append(ValidationErrorItem(row=row, column=column, message=message))


def _cell_str(value: object) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if pd.isna(value):
        return ""
    return str(value).strip()


def validate_dataframe(df: pd.DataFrame) -> ValidationResult:
    """Validate columns, uniqueness, allowed sets, types, and ranges on a string DataFrame."""
    collector = _ErrorCollector()
    columns = [str(c) for c in df.columns]

    if len(columns) != len(set(columns)):
        seen_cols: set[str] = set()
        for col in columns:
            if col in seen_cols:
                collector.add(None, col, f"Duplicate column header: {col}")
            seen_cols.add(col)

    col_set = set(columns)
    for req in REQUIRED_COLUMNS:
        if req not in col_set:
            collector.add(None, req, f"Missing required column: {req}")

    allowed_cols = set(ALL_COLUMNS)
    for col in columns:
        if col not in allowed_cols:
            collector.add(None, col, f"Unknown column: {col}")

    if collector.total_errors > 0:
        return ValidationResult(
            is_valid=False,
            row_count=len(df),
            total_errors=collector.total_errors,
            errors=collector.items,
        )

    if len(df) == 0:
        collector.add(None, "__file__", "CSV contains zero data rows")
        return ValidationResult(
            is_valid=False,
            row_count=0,
            total_errors=collector.total_errors,
            errors=collector.items,
        )

    has_churn = "Churn" in col_set
    seen_ids: set[str] = set()
    col_positions = {col: idx for idx, col in enumerate(columns)}

    for row_num, row_tuple in enumerate(df.itertuples(index=False, name=None), start=1):
        cid = _cell_str(row_tuple[col_positions["customerID"]])
        if not (CUSTOMER_ID_MIN_LEN <= len(cid) <= CUSTOMER_ID_MAX_LEN):
            collector.add(
                row_num,
                "customerID",
                f"customerID length must be {CUSTOMER_ID_MIN_LEN}-{CUSTOMER_ID_MAX_LEN}",
            )
        elif cid in seen_ids:
            collector.add(row_num, "customerID", f"Duplicate customerID: {cid}")
        else:
            seen_ids.add(cid)

        senior = _cell_str(row_tuple[col_positions["SeniorCitizen"]])
        if senior not in ALLOWED_VALUES["SeniorCitizen"]:
            collector.add(row_num, "SeniorCitizen", "SeniorCitizen must be 0 or 1")

        tenure_raw = _cell_str(row_tuple[col_positions["tenure"]])
        tenure_val: int | None = None
        if not _INT_RE.match(tenure_raw):
            collector.add(row_num, "tenure", "tenure must be a plain integer in 0-120")
        else:
            parsed_tenure = int(tenure_raw)
            if not (TENURE_MIN <= parsed_tenure <= TENURE_MAX):
                collector.add(
                    row_num,
                    "tenure",
                    f"tenure must be between {TENURE_MIN} and {TENURE_MAX}",
                )
            else:
                tenure_val = parsed_tenure

        monthly_raw = _cell_str(row_tuple[col_positions["MonthlyCharges"]])
        if not _DECIMAL_RE.match(monthly_raw):
            collector.add(
                row_num,
                "MonthlyCharges",
                "MonthlyCharges must be a plain decimal number in 0-500",
            )
        else:
            monthly_val = float(monthly_raw)
            if not math.isfinite(monthly_val) or not (
                MONTHLY_CHARGES_MIN <= monthly_val <= MONTHLY_CHARGES_MAX
            ):
                collector.add(
                    row_num,
                    "MonthlyCharges",
                    f"MonthlyCharges must be between {MONTHLY_CHARGES_MIN} and "
                    f"{MONTHLY_CHARGES_MAX}",
                )

        total_raw = _cell_str(row_tuple[col_positions["TotalCharges"]])
        if total_raw == "":
            if tenure_val != 0:
                collector.add(
                    row_num,
                    "TotalCharges",
                    "TotalCharges may be blank only when tenure is 0",
                )
        elif not _DECIMAL_RE.match(total_raw):
            collector.add(
                row_num,
                "TotalCharges",
                "TotalCharges must be a plain nonnegative decimal number",
            )
        else:
            total_val = Decimal(total_raw)
            if not TOTAL_CHARGES_MIN <= total_val <= TOTAL_CHARGES_MAX:
                collector.add(
                    row_num,
                    "TotalCharges",
                    f"TotalCharges must be between {TOTAL_CHARGES_MIN} and {TOTAL_CHARGES_MAX}",
                )

        for cat_col in _STRING_CATEGORICAL_COLS:
            val = _cell_str(row_tuple[col_positions[cat_col]])
            if val not in ALLOWED_VALUES[cat_col]:
                collector.add(row_num, cat_col, f"Invalid value for {cat_col}: {val!r}")

        if has_churn:
            churn_val = _cell_str(row_tuple[col_positions["Churn"]])
            if churn_val not in ALLOWED_VALUES["Churn"]:
                collector.add(row_num, "Churn", f"Churn must be Yes or No, got {churn_val!r}")

    return ValidationResult(
        is_valid=collector.total_errors == 0,
        row_count=len(df),
        total_errors=collector.total_errors,
        errors=collector.items,
    )


def validate_csv_bytes(data: bytes, *, max_rows: int | None = None) -> ValidationResult:
    """Strictly parse raw CSV bytes as strings and validate all rules."""
    try:
        df = parse_csv_bytes(data, max_rows=max_rows)
    except CSVParseError as exc:
        return ValidationResult(
            is_valid=False,
            row_count=0,
            total_errors=1,
            errors=[ValidationErrorItem(row=exc.row, column=exc.column, message=exc.message)],
        )
    return validate_dataframe(df)


def validate_csv_file(path: Path) -> ValidationResult:
    """Read and strictly validate a CSV file on disk."""
    return validate_csv_bytes(Path(path).read_bytes())
