"""Shared feature engineering and canonical feature allow-list."""

from __future__ import annotations

import pandas as pd

ADDON_SERVICE_COLUMNS: tuple[str, ...] = (
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
)

RAW_FEATURE_COLUMNS: tuple[str, ...] = (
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

ENGINEERED_FEATURE_COLUMNS: tuple[str, ...] = (
    "n_addon_services",
    "is_autopay",
    "charges_per_tenure_month",
)

FEATURE_COLUMNS: tuple[str, ...] = RAW_FEATURE_COLUMNS + ENGINEERED_FEATURE_COLUMNS

CATEGORICAL_FEATURES: tuple[str, ...] = (
    "gender",
    "SeniorCitizen",
    "Partner",
    "Dependents",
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
)

NUMERIC_FEATURES: tuple[str, ...] = (
    "tenure",
    "MonthlyCharges",
    "TotalCharges",
    "n_addon_services",
    "is_autopay",
    "charges_per_tenure_month",
)

assert "customerID" not in FEATURE_COLUMNS
assert "Churn" not in FEATURE_COLUMNS


def build_features(cleaned_df: pd.DataFrame) -> pd.DataFrame:
    """Compute engineered features and return the exact ordered model input DataFrame."""
    out = cleaned_df.loc[:, list(RAW_FEATURE_COLUMNS)].copy()

    addon_frame = out.loc[:, list(ADDON_SERVICE_COLUMNS)].eq("Yes")
    out["n_addon_services"] = addon_frame.sum(axis=1).astype(int)
    out["is_autopay"] = out["PaymentMethod"].str.contains("automatic", regex=False).astype(int)
    out["charges_per_tenure_month"] = (
        out["TotalCharges"] / out["tenure"].clip(lower=1)
    ).astype(float)

    return out.loc[:, list(FEATURE_COLUMNS)]
