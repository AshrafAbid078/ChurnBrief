"""Batch inference predictor using the verified model bundle and shared features."""

from __future__ import annotations

from decimal import Decimal

import numpy as np
import pandas as pd
from catboost import Pool
from churnbrief_ml.cleaning import clean_dataframe
from churnbrief_ml.features import CATEGORICAL_FEATURES, FEATURE_COLUMNS, build_features

from app.ml_runtime.loader import LoadedModelBundle


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """Clean raw inputs if needed and build the canonical 22-feature DataFrame."""
    if len(df) == 0:
        return pd.DataFrame(columns=list(FEATURE_COLUMNS))

    if all(col in df.columns for col in FEATURE_COLUMNS):
        return df.loc[:, list(FEATURE_COLUMNS)].copy()

    working = df.copy()
    for col in working.columns:
        working[col] = working[col].map(
            lambda v: float(v) if isinstance(v, Decimal) else v
        )
    cleaned = clean_dataframe(working)
    return build_features(cleaned)


def compute_raw_scores(bundle: LoadedModelBundle, X: pd.DataFrame) -> np.ndarray:
    """Compute raw log-odds scores from the loaded CatBoost or Logistic Regression model."""
    if bundle.model_family == "catboost":
        pool = Pool(X.loc[:, list(FEATURE_COLUMNS)], cat_features=list(CATEGORICAL_FEATURES))
        raw = bundle.model.predict(pool, prediction_type="RawFormulaVal")
        return np.asarray(raw, dtype=float).ravel()

    pipeline = bundle.model["pipeline"]
    raw = pipeline.decision_function(X.loc[:, list(FEATURE_COLUMNS)])
    return np.asarray(raw, dtype=float).ravel()


def predict(bundle: LoadedModelBundle, df: pd.DataFrame) -> pd.DataFrame:
    """Predict raw log-odds scores and calibrated churn probabilities in [0, 1]."""
    if len(df) == 0:
        return pd.DataFrame(columns=["raw_score", "churn_probability"])

    X = prepare_features(df)
    raw_scores = compute_raw_scores(bundle, X)
    probabilities = np.clip(
        np.asarray(bundle.calibrator.predict_proba(raw_scores), dtype=float).ravel(),
        0.0,
        1.0,
    )
    return pd.DataFrame(
        {
            "raw_score": raw_scores,
            "churn_probability": probabilities,
        },
        index=df.index,
    )


class ModelPredictor:
    """Stateful wrapper around LoadedModelBundle for batch predictions."""

    def __init__(self, bundle: LoadedModelBundle) -> None:
        self.bundle = bundle

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        return predict(self.bundle, df)
