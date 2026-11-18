"""Deterministic cleaning rules shared by training and serving."""

from __future__ import annotations

import pandas as pd


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Trim whitespace, normalize blank TotalCharges when tenure=0, and encode Churn if present."""
    cleaned = df.copy()

    for col in cleaned.columns:
        cleaned[col] = cleaned[col].map(lambda v: "" if pd.isna(v) else str(v).strip())

    cleaned["SeniorCitizen"] = cleaned["SeniorCitizen"].astype(int)
    cleaned["tenure"] = cleaned["tenure"].astype(int)
    cleaned["MonthlyCharges"] = cleaned["MonthlyCharges"].astype(float)

    blank_total = cleaned["TotalCharges"] == ""
    if (blank_total & (cleaned["tenure"] != 0)).any():
        raise ValueError("Blank TotalCharges encountered with non-zero tenure")

    cleaned.loc[blank_total, "TotalCharges"] = "0.0"
    cleaned["TotalCharges"] = cleaned["TotalCharges"].astype(float)

    if "Churn" in cleaned.columns:
        mapped = cleaned["Churn"].map({"Yes": 1, "No": 0})
        if mapped.isna().any():
            raise ValueError("Churn values must be 'Yes' or 'No'")
        cleaned["Churn"] = mapped.astype(int)

    return cleaned
