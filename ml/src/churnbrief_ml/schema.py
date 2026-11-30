"""Strict column contract and CSV string reader for ChurnBrief."""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from pathlib import Path

import pandas as pd

MAX_VALIDATION_ERRORS = 100
CUSTOMER_ID_MIN_LEN = 1
CUSTOMER_ID_MAX_LEN = 64
TENURE_MIN = 0
TENURE_MAX = 120
MONTHLY_CHARGES_MIN = 0.0
MONTHLY_CHARGES_MAX = 500.0
TOTAL_CHARGES_MIN = 0.0
TOTAL_CHARGES_MAX = Decimal("99999999.99")

REQUIRED_COLUMNS: tuple[str, ...] = (
    "customerID",
    "gender",
    "SeniorCitizen",
    "Partner",
    "Dependents",
    "tenure",
    "PhoneService",
    "MultipleLines",
    "InternetService",
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
    "Contract",
    "PaperlessBilling",
    "PaymentMethod",
    "MonthlyCharges",
    "TotalCharges",
)

OPTIONAL_COLUMNS: tuple[str, ...] = ("Churn",)
ALL_COLUMNS: tuple[str, ...] = REQUIRED_COLUMNS + OPTIONAL_COLUMNS

COLUMN_TO_DB: dict[str, str] = {
    "customerID": "external_id",
    "gender": "gender",
    "SeniorCitizen": "senior_citizen",
    "Partner": "partner",
    "Dependents": "dependents",
    "tenure": "tenure",
    "PhoneService": "phone_service",
    "MultipleLines": "multiple_lines",
    "InternetService": "internet_service",
    "OnlineSecurity": "online_security",
    "OnlineBackup": "online_backup",
    "DeviceProtection": "device_protection",
    "TechSupport": "tech_support",
    "StreamingTV": "streaming_tv",
    "StreamingMovies": "streaming_movies",
    "Contract": "contract",
    "PaperlessBilling": "paperless_billing",
    "PaymentMethod": "payment_method",
    "MonthlyCharges": "monthly_charges",
    "TotalCharges": "total_charges",
    "Churn": "churn_label",
}

_YES_NO = frozenset({"Yes", "No"})
_INTERNET_ADDON = frozenset({"Yes", "No", "No internet service"})

ALLOWED_VALUES: dict[str, frozenset[str]] = {
    "gender": frozenset({"Male", "Female"}),
    "SeniorCitizen": frozenset({"0", "1"}),
    "Partner": _YES_NO,
    "Dependents": _YES_NO,
    "PhoneService": _YES_NO,
    "MultipleLines": frozenset({"Yes", "No", "No phone service"}),
    "InternetService": frozenset({"DSL", "Fiber optic", "No"}),
    "OnlineSecurity": _INTERNET_ADDON,
    "OnlineBackup": _INTERNET_ADDON,
    "DeviceProtection": _INTERNET_ADDON,
    "TechSupport": _INTERNET_ADDON,
    "StreamingTV": _INTERNET_ADDON,
    "StreamingMovies": _INTERNET_ADDON,
    "Contract": frozenset({"Month-to-month", "One year", "Two year"}),
    "PaperlessBilling": _YES_NO,
    "PaymentMethod": frozenset(
        {
            "Electronic check",
            "Mailed check",
            "Bank transfer (automatic)",
            "Credit card (automatic)",
        }
    ),
    "Churn": _YES_NO,
}


class CSVParseError(ValueError):
    """Raised when raw CSV bytes cannot be parsed into a uniform string table."""

    def __init__(self, message: str, row: int | None = None, column: str = "__file__") -> None:
        super().__init__(message)
        self.message = message
        self.row = row
        self.column = column


def parse_csv_bytes(data: bytes, *, max_rows: int | None = None) -> pd.DataFrame:
    """Decode UTF-8 (with optional BOM) CSV bytes with every cell preserved as str."""
    if not data or not data.strip():
        raise CSVParseError("CSV file is empty")

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CSVParseError("File must be valid UTF-8 encoded text") from exc

    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise CSVParseError("CSV file has no header row") from exc

    header = [col.strip() for col in header]
    if len(header) != len(set(header)):
        seen: set[str] = set()
        for col in header:
            if col in seen:
                raise CSVParseError(f"Duplicate column header: {col}", column=col)
            seen.add(col)

    expected_width = len(header)
    rows: list[list[str]] = []
    for row_idx, row in enumerate(reader, start=1):
        if max_rows is not None and row_idx > max_rows:
            raise CSVParseError(
                f"CSV exceeds maximum limit of {max_rows} data rows",
                row=row_idx,
                column="__file__",
            )
        if len(row) != expected_width:
            raise CSVParseError(
                f"Expected {expected_width} columns, found {len(row)}",
                row=row_idx,
                column="__row__",
            )
        rows.append(row)

    return pd.DataFrame(rows, columns=header, dtype=object)


def read_csv_strings(path: Path) -> pd.DataFrame:
    """Read a CSV file from disk as an all-string DataFrame."""
    return parse_csv_bytes(Path(path).read_bytes())
