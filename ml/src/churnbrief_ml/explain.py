"""Model-family explanation utilities in raw log-odds space."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.pipeline import Pipeline

from churnbrief_ml.features import CATEGORICAL_FEATURES, FEATURE_COLUMNS


class CatBoostExplainer:
    """Native CatBoost TreeSHAP explainer in raw formula (log-odds) space."""

    def __init__(self, model: CatBoostClassifier) -> None:
        self.model = model

    def explain_raw(self, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        pool = Pool(X.loc[:, list(FEATURE_COLUMNS)], cat_features=list(CATEGORICAL_FEATURES))
        shap_values = np.asarray(
            self.model.get_feature_importance(pool, type="ShapValues"),
            dtype=float,
        )
        return shap_values[:, :-1], shap_values[:, -1]


class LogisticExplainer:
    """Exact additive linear explainer grouped by original input feature in log-odds space."""

    def __init__(
        self,
        *,
        preprocessor: Any,
        weights: np.ndarray,
        intercept: float,
        background_mean: np.ndarray,
        feature_groups: list[tuple[str, list[int]]],
    ) -> None:
        self.preprocessor = preprocessor
        self.weights = weights
        self.intercept = intercept
        self.background_mean = background_mean
        self.feature_groups = feature_groups
        self.base_value = float(intercept + np.dot(weights, background_mean))

    @classmethod
    def from_pipeline(
        cls,
        pipeline: Pipeline,
        X_background: pd.DataFrame,
        *,
        background_mean: np.ndarray | None = None,
    ) -> LogisticExplainer:
        preprocessor = pipeline.named_steps["preprocessor"]
        classifier = pipeline.named_steps["classifier"]

        X_bg = X_background.loc[:, list(FEATURE_COLUMNS)]
        if background_mean is None:
            Z_bg = np.asarray(preprocessor.transform(X_bg), dtype=float)
            bg_mean = np.mean(Z_bg, axis=0)
        else:
            bg_mean = np.asarray(background_mean, dtype=float)

        ohe = preprocessor.named_transformers_["cat"]
        cat_counts = [len(cats) for cats in ohe.categories_]
        cat_map: dict[str, list[int]] = {}
        offset = 0
        for col, width in zip(CATEGORICAL_FEATURES, cat_counts, strict=True):
            cat_map[col] = list(range(offset, offset + width))
            offset += width

        num_features = list(preprocessor.transformers_[1][2])
        num_map: dict[str, list[int]] = {}
        for idx, col in enumerate(num_features):
            num_map[col] = [offset + idx]

        feature_groups: list[tuple[str, list[int]]] = []
        for col in FEATURE_COLUMNS:
            indices = cat_map.get(col) or num_map.get(col)
            if indices is None:
                raise ValueError(f"Feature {col!r} missing from fitted preprocessor")
            feature_groups.append((col, indices))

        return cls(
            preprocessor=preprocessor,
            weights=np.asarray(classifier.coef_[0], dtype=float),
            intercept=float(classifier.intercept_[0]),
            background_mean=bg_mean,
            feature_groups=feature_groups,
        )

    def explain_raw(self, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        Z = np.asarray(self.preprocessor.transform(X.loc[:, list(FEATURE_COLUMNS)]), dtype=float)
        col_contribs = (Z - self.background_mean) * self.weights
        grouped = np.zeros((Z.shape[0], len(self.feature_groups)), dtype=float)
        for feat_idx, (_, col_indices) in enumerate(self.feature_groups):
            grouped[:, feat_idx] = np.sum(col_contribs[:, col_indices], axis=1)
        base_values = np.full(Z.shape[0], self.base_value, dtype=float)
        return grouped, base_values


def compute_global_importance(
    contribs: np.ndarray,
    feature_names: list[str] | tuple[str, ...],
) -> list[dict[str, float | str]]:
    """Compute mean absolute raw-score contribution over a reference dataset."""
    arr = np.asarray(contribs, dtype=float)
    if arr.shape[1] != len(feature_names):
        raise ValueError("contribs column count must match feature_names")

    mean_abs = np.mean(np.abs(arr), axis=0)
    mean_signed = np.mean(arr, axis=0)
    items = [
        {
            "feature": str(name),
            "mean_abs_shap": float(abs_val),
            "mean_shap": float(signed_val),
        }
        for name, abs_val, signed_val in zip(feature_names, mean_abs, mean_signed, strict=True)
    ]
    items.sort(key=lambda item: (-float(item["mean_abs_shap"]), str(item["feature"])))
    return items
