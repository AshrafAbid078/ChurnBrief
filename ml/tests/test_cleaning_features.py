"""Tests for cleaning and shared feature engineering."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from churnbrief_ml.cleaning import clean_dataframe
from churnbrief_ml.features import (
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    NUMERIC_FEATURES,
    build_features,
)
from churnbrief_ml.schema import read_csv_strings

CLASSIC_CSV = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "raw"
    / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
)


def _sample_raw_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "customerID": " 0001-A ",
                "gender": " Female ",
                "SeniorCitizen": "0",
                "Partner": "Yes",
                "Dependents": "No",
                "tenure": "0",
                "PhoneService": "Yes",
                "MultipleLines": "No",
                "InternetService": "DSL",
                "OnlineSecurity": "Yes",
                "OnlineBackup": "No",
                "DeviceProtection": "Yes",
                "TechSupport": "No",
                "StreamingTV": "Yes",
                "StreamingMovies": "No",
                "Contract": "Month-to-month",
                "PaperlessBilling": "Yes",
                "PaymentMethod": "Bank transfer (automatic)",
                "MonthlyCharges": "50.00",
                "TotalCharges": "   ",
                "Churn": "Yes",
            },
            {
                "customerID": "0002-B",
                "gender": "Male",
                "SeniorCitizen": "1",
                "Partner": "No",
                "Dependents": "No",
                "tenure": "10",
                "PhoneService": "Yes",
                "MultipleLines": "Yes",
                "InternetService": "Fiber optic",
                "OnlineSecurity": "No",
                "OnlineBackup": "No",
                "DeviceProtection": "No",
                "TechSupport": "No",
                "StreamingTV": "No",
                "StreamingMovies": "No",
                "Contract": "Two year",
                "PaperlessBilling": "No",
                "PaymentMethod": "Electronic check",
                "MonthlyCharges": "80.00",
                "TotalCharges": "800.00",
                "Churn": "No",
            },
        ]
    )


def test_clean_dataframe_trims_and_converts_types() -> None:
    raw = _sample_raw_df()
    raw_copy = raw.copy(deep=True)

    cleaned = clean_dataframe(raw)

    assert raw.equals(raw_copy)
    assert cleaned.loc[0, "customerID"] == "0001-A"
    assert cleaned.loc[0, "gender"] == "Female"
    assert cleaned.loc[0, "TotalCharges"] == pytest.approx(0.0)
    assert list(cleaned["SeniorCitizen"]) == [0, 1]
    assert list(cleaned["tenure"]) == [0, 10]
    assert list(cleaned["Churn"]) == [1, 0]


def test_build_features_computes_engineered_columns_and_excludes_id_target() -> None:
    cleaned = clean_dataframe(_sample_raw_df())
    features = build_features(cleaned)

    assert list(features.columns) == list(FEATURE_COLUMNS)
    assert "customerID" not in features.columns
    assert "Churn" not in features.columns
    assert set(CATEGORICAL_FEATURES) | set(NUMERIC_FEATURES) == set(FEATURE_COLUMNS)
    assert set(CATEGORICAL_FEATURES).isdisjoint(set(NUMERIC_FEATURES))

    assert list(features["n_addon_services"]) == [3, 0]
    assert list(features["is_autopay"]) == [1, 0]
    assert features.loc[0, "charges_per_tenure_month"] == pytest.approx(0.0)
    assert features.loc[1, "charges_per_tenure_month"] == pytest.approx(80.0)


def test_clean_classic_telco_handles_11_blank_total_charges() -> None:
    if not CLASSIC_CSV.is_file():
        pytest.skip("Classic Telco CSV not present in ml/data/raw")
    raw = read_csv_strings(CLASSIC_CSV)
    blank_mask = raw["TotalCharges"].str.strip() == ""
    assert int(blank_mask.sum()) == 11
    assert set(raw.loc[blank_mask, "tenure"].str.strip()) == {"0"}

    cleaned = clean_dataframe(raw)
    assert cleaned["TotalCharges"].isna().sum() == 0
    assert (cleaned.loc[blank_mask, "TotalCharges"] == 0.0).all()
