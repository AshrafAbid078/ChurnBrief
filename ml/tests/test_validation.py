"""Tests for strict CSV/DataFrame validation rules."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from churnbrief_ml.schema import MAX_VALIDATION_ERRORS, REQUIRED_COLUMNS
from churnbrief_ml.validation import validate_csv_bytes, validate_csv_file, validate_dataframe

CLASSIC_CSV = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "raw"
    / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
)


def _valid_row(**overrides: str) -> dict[str, str]:
    row = {
        "customerID": "7590-VHVEG",
        "gender": "Female",
        "SeniorCitizen": "0",
        "Partner": "Yes",
        "Dependents": "No",
        "tenure": "1",
        "PhoneService": "No",
        "MultipleLines": "No phone service",
        "InternetService": "DSL",
        "OnlineSecurity": "No",
        "OnlineBackup": "Yes",
        "DeviceProtection": "No",
        "TechSupport": "No",
        "StreamingTV": "No",
        "StreamingMovies": "No",
        "Contract": "Month-to-month",
        "PaperlessBilling": "Yes",
        "PaymentMethod": "Electronic check",
        "MonthlyCharges": "29.85",
        "TotalCharges": "29.85",
        "Churn": "No",
    }
    row.update(overrides)
    return row


def test_valid_row_with_and_without_churn() -> None:
    df_with_churn = pd.DataFrame([_valid_row()])
    res1 = validate_dataframe(df_with_churn)
    assert res1.is_valid is True
    assert res1.row_count == 1
    assert res1.total_errors == 0
    assert res1.errors == []

    row_no_churn = _valid_row()
    del row_no_churn["Churn"]
    res2 = validate_dataframe(pd.DataFrame([row_no_churn]))
    assert res2.is_valid is True
    assert res2.row_count == 1
    assert res2.errors == []


def test_blank_total_charges_allowed_only_when_tenure_zero() -> None:
    df_ok = pd.DataFrame([_valid_row(tenure="0", TotalCharges="   ")])
    res_ok = validate_dataframe(df_ok)
    assert res_ok.is_valid is True

    df_bad = pd.DataFrame([_valid_row(tenure="1", TotalCharges=" ")])
    res_bad = validate_dataframe(df_bad)
    assert res_bad.is_valid is False
    assert any(err.column == "TotalCharges" and err.row == 1 for err in res_bad.errors)


def test_total_charges_must_fit_database_precision() -> None:
    result = validate_dataframe(pd.DataFrame([
        _valid_row(TotalCharges="99999999.99"),
        _valid_row(customerID="large-charge", TotalCharges="100000000.00"),
    ]))
    assert [(item.row, item.column) for item in result.errors] == [(2, "TotalCharges")]


def test_rejects_missing_and_unknown_columns() -> None:
    row_missing = _valid_row()
    del row_missing["Contract"]
    res_missing = validate_dataframe(pd.DataFrame([row_missing]))
    assert res_missing.is_valid is False
    assert any(err.column == "Contract" for err in res_missing.errors)

    row_unknown = _valid_row(extra_col="unexpected")
    res_unknown = validate_dataframe(pd.DataFrame([row_unknown]))
    assert res_unknown.is_valid is False
    assert any(err.column == "extra_col" for err in res_unknown.errors)


def test_rejects_empty_and_zero_row_csv() -> None:
    res_empty = validate_csv_bytes(b"")
    assert res_empty.is_valid is False

    header = ",".join(REQUIRED_COLUMNS) + "\n"
    res_zero_rows = validate_csv_bytes(header.encode("utf-8"))
    assert res_zero_rows.is_valid is False
    assert res_zero_rows.row_count == 0


def test_rejects_invalid_utf8_and_accepts_bom() -> None:
    res_bad_utf8 = validate_csv_bytes(b"\xff\xfe\x00\x00")
    assert res_bad_utf8.is_valid is False

    row = _valid_row()
    cols = list(row.keys())
    csv_text = ",".join(cols) + "\n" + ",".join(row[c] for c in cols) + "\n"
    res_bom = validate_csv_bytes(("\ufeff" + csv_text).encode("utf-8"))
    assert res_bom.is_valid is True
    assert res_bom.row_count == 1


def test_rejects_duplicate_and_invalid_customer_id() -> None:
    df_dup = pd.DataFrame(
        [
            _valid_row(customerID="007"),
            _valid_row(customerID=" 007 "),
        ]
    )
    res_dup = validate_dataframe(df_dup)
    assert res_dup.is_valid is False
    assert any(err.column == "customerID" and err.row == 2 for err in res_dup.errors)

    df_blank = pd.DataFrame([_valid_row(customerID="   ")])
    assert validate_dataframe(df_blank).is_valid is False

    df_long = pd.DataFrame([_valid_row(customerID="x" * 65)])
    assert validate_dataframe(df_long).is_valid is False


@pytest.mark.parametrize(
    ("column", "bad_value"),
    [
        ("SeniorCitizen", "2"),
        ("SeniorCitizen", "01"),
        ("SeniorCitizen", "1.0"),
        ("tenure", "-1"),
        ("tenure", "121"),
        ("tenure", "007"),
        ("tenure", "1.0"),
        ("tenure", "1e1"),
        ("MonthlyCharges", "-0.01"),
        ("MonthlyCharges", "500.01"),
        ("MonthlyCharges", "1e2"),
        ("MonthlyCharges", "007"),
        ("MonthlyCharges", "NaN"),
        ("TotalCharges", "-1"),
        ("TotalCharges", "1e3"),
        ("TotalCharges", "007"),
        ("gender", "Other"),
        ("Partner", "Maybe"),
        ("Dependents", ""),
        ("PhoneService", "N"),
        ("MultipleLines", "Unknown"),
        ("InternetService", "Cable"),
        ("OnlineSecurity", "True"),
        ("OnlineBackup", "invalid"),
        ("DeviceProtection", "invalid"),
        ("TechSupport", "invalid"),
        ("StreamingTV", "invalid"),
        ("StreamingMovies", "invalid"),
        ("Contract", "Weekly"),
        ("PaperlessBilling", "1"),
        ("PaymentMethod", "Cash"),
        ("Churn", "Maybe"),
    ],
)
def test_rejects_invalid_field_values(column: str, bad_value: str) -> None:
    df = pd.DataFrame([_valid_row(**{column: bad_value})])
    res = validate_dataframe(df)
    assert res.is_valid is False
    assert any(err.column == column and err.row == 1 for err in res.errors)


def test_caps_reported_errors_at_100() -> None:
    rows = [_valid_row(customerID=f"cust-{i}", gender="Invalid") for i in range(150)]
    res = validate_dataframe(pd.DataFrame(rows))
    assert res.is_valid is False
    assert res.total_errors == 150
    assert len(res.errors) == MAX_VALIDATION_ERRORS


def test_classic_telco_csv_validates_cleanly() -> None:
    if not CLASSIC_CSV.is_file():
        pytest.skip("Classic Telco CSV not present in ml/data/raw")
    res = validate_csv_file(CLASSIC_CSV)
    assert res.is_valid is True
    assert res.row_count == 7043
    assert res.total_errors == 0
    assert res.errors == []


def test_validate_csv_bytes_enforces_max_rows() -> None:
    rows = [_valid_row(customerID=f"ROW-{i}") for i in range(4)]
    raw_csv = pd.DataFrame(rows).to_csv(index=False).encode("utf-8")
    ok_res = validate_csv_bytes(raw_csv, max_rows=4)
    assert ok_res.is_valid is True
    assert ok_res.row_count == 4

    too_many = validate_csv_bytes(raw_csv, max_rows=3)
    assert too_many.is_valid is False
    assert too_many.errors[0].column == "__file__"
    assert "3" in too_many.errors[0].message

