"""Raw-score SHAP explanation service for CatBoost and Logistic Regression."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from churnbrief_ml.features import FEATURE_COLUMNS

from app.ml_runtime.loader import LoadedModelBundle
from app.ml_runtime.predictor import compute_raw_scores, prepare_features


def _to_python_scalar(value: Any) -> str | int | float:
    if isinstance(value, (np.integer, int)) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value)
    return str(value)


def _rank_row_factors(
    feature_row: pd.Series,
    contribs_row: np.ndarray,
    *,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    factors = [
        {
            "feature": feat,
            "value": _to_python_scalar(feature_row[feat]),
            "shap": float(shap_val),
        }
        for feat, shap_val in zip(FEATURE_COLUMNS, contribs_row, strict=True)
    ]
    factors.sort(key=lambda item: (-abs(float(item["shap"])), str(item["feature"])))
    if limit is not None:
        return factors[:limit]
    return factors


def top_factors(
    bundle: LoadedModelBundle,
    df: pd.DataFrame,
    *,
    k: int = 5,
) -> list[list[dict[str, Any]]]:
    """Compute top-k raw-score (log-odds) contributing factors for each row."""
    if len(df) == 0:
        return []
    X = prepare_features(df)
    contribs, _ = bundle.explainer.explain_raw(X)
    return [
        _rank_row_factors(X.iloc[idx], contribs[idx], limit=k)
        for idx in range(len(X))
    ]


def full_explanation(
    bundle: LoadedModelBundle,
    row: pd.DataFrame | pd.Series | dict[str, Any],
) -> dict[str, Any]:
    """Compute full 22-feature raw-score explanation plus calibrated probability for one row."""
    if isinstance(row, pd.DataFrame):
        if len(row) != 1:
            raise ValueError(f"full_explanation expects 1 row, got {len(row)}")
        df_row = row.copy()
    elif isinstance(row, pd.Series):
        df_row = row.to_frame().T
    elif isinstance(row, dict):
        df_row = pd.DataFrame([row])
    else:
        raise TypeError(f"Unsupported row type for full_explanation: {type(row).__name__}")

    X = prepare_features(df_row)
    raw_scores = compute_raw_scores(bundle, X)
    raw_score = float(raw_scores[0])
    calibrated_prob = float(
        np.clip(bundle.calibrator.predict_proba(raw_scores)[0], 0.0, 1.0)
    )
    contribs, base_values = bundle.explainer.explain_raw(X)
    factors = _rank_row_factors(X.iloc[0], contribs[0], limit=None)

    return {
        "version": bundle.version,
        "model_family": bundle.model_family,
        "base_value": float(base_values[0]),
        "raw_score": raw_score,
        "calibrated_probability": calibrated_prob,
        "factors": factors,
    }


class ShapService:
    """Stateful wrapper around LoadedModelBundle for top-k and full explanations."""

    def __init__(self, bundle: LoadedModelBundle) -> None:
        self.bundle = bundle

    def top_factors(self, df: pd.DataFrame, *, k: int = 5) -> list[list[dict[str, Any]]]:
        return top_factors(self.bundle, df, k=k)

    def full_explanation(
        self,
        row: pd.DataFrame | pd.Series | dict[str, Any],
    ) -> dict[str, Any]:
        return full_explanation(self.bundle, row)
