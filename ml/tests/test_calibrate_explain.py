"""Tests for raw-score calibration selection and model-family explanations."""

from __future__ import annotations

import numpy as np
import pandas as pd

from churnbrief_ml.calibrate import RawScoreCalibrator, select_calibration_method
from churnbrief_ml.cleaning import clean_dataframe
from churnbrief_ml.explain import (
    CatBoostExplainer,
    LogisticExplainer,
    compute_global_importance,
)
from churnbrief_ml.features import CATEGORICAL_FEATURES, FEATURE_COLUMNS, build_features


def _synthetic_feature_data(n: int = 80, seed: int = 7) -> tuple[pd.DataFrame, np.ndarray]:
    rng = np.random.default_rng(seed)
    rows = []
    targets = []
    for i in range(n):
        is_mtm = i % 2 == 0
        tenure = int(rng.integers(1, 60))
        monthly = float(round(rng.uniform(20.0, 110.0), 2))
        churn = 1 if (is_mtm and tenure < 25) else 0
        rows.append(
            {
                "customerID": f"id-{i:04d}",
                "gender": "Female" if i % 3 == 0 else "Male",
                "SeniorCitizen": "1" if i % 4 == 0 else "0",
                "Partner": "Yes" if i % 2 == 1 else "No",
                "Dependents": "No",
                "tenure": str(tenure),
                "PhoneService": "Yes",
                "MultipleLines": "Yes" if i % 3 == 0 else "No",
                "InternetService": "Fiber optic" if is_mtm else "DSL",
                "OnlineSecurity": "No" if is_mtm else "Yes",
                "OnlineBackup": "No",
                "DeviceProtection": "No",
                "TechSupport": "No",
                "StreamingTV": "Yes" if i % 5 == 0 else "No",
                "StreamingMovies": "No",
                "Contract": "Month-to-month" if is_mtm else "Two year",
                "PaperlessBilling": "Yes",
                "PaymentMethod": (
                    "Electronic check" if is_mtm else "Bank transfer (automatic)"
                ),
                "MonthlyCharges": f"{monthly:.2f}",
                "TotalCharges": f"{monthly * tenure:.2f}",
                "Churn": "Yes" if churn == 1 else "No",
            }
        )
        targets.append(churn)
    cleaned = clean_dataframe(pd.DataFrame(rows))
    return build_features(cleaned), np.asarray(targets, dtype=int)


def test_raw_score_calibrator_bounds() -> None:
    rng = np.random.default_rng(42)
    raw = rng.normal(0.0, 1.5, size=200)
    probs_true = 1.0 / (1.0 + np.exp(-raw))
    y = rng.binomial(1, probs_true)

    for method in ("sigmoid", "isotonic"):
        cal = RawScoreCalibrator(method=method).fit(raw, y)
        preds = cal.predict_proba(np.array([-10.0, 0.0, 10.0]))
        assert preds.shape == (3,)
        assert np.all((preds >= 0.0) & (preds <= 1.0))
        assert preds[0] < preds[1] < preds[2]


def test_select_calibration_defaults_to_sigmoid_when_inconclusive() -> None:
    rng = np.random.default_rng(42)
    raw = rng.normal(0.0, 1.2, size=150)
    y = rng.binomial(1, 1.0 / (1.0 + np.exp(-raw)))

    selection = select_calibration_method(raw, y, n_splits=5, seed=42)
    assert selection.selected_method == "sigmoid"
    assert len(selection.fold_results) == 5


def test_logistic_explainer_additivity_and_global_importance() -> None:
    from churnbrief_ml.train import build_logistic_pipeline

    X, y = _synthetic_feature_data(80)
    pipe = build_logistic_pipeline(c_value=1.0, seed=42)
    pipe.fit(X, y)

    explainer = LogisticExplainer.from_pipeline(pipe, X)
    raw_scores = pipe.decision_function(X)
    contribs, base_values = explainer.explain_raw(X)

    assert contribs.shape == (len(X), len(FEATURE_COLUMNS))
    assert np.allclose(contribs.sum(axis=1) + base_values, raw_scores, atol=1e-9)

    global_imp = compute_global_importance(contribs, list(FEATURE_COLUMNS))
    assert len(global_imp) == len(FEATURE_COLUMNS)
    assert global_imp[0]["mean_abs_shap"] >= global_imp[-1]["mean_abs_shap"]


def test_catboost_explainer_additivity() -> None:
    from catboost import CatBoostClassifier, Pool

    X, y = _synthetic_feature_data(80)
    pool = Pool(X, y, cat_features=list(CATEGORICAL_FEATURES))
    model = CatBoostClassifier(
        iterations=20,
        depth=3,
        verbose=0,
        allow_writing_files=False,
        random_seed=42,
    )
    model.fit(pool)

    explainer = CatBoostExplainer(model)
    raw_scores = model.predict(X, prediction_type="RawFormulaVal")
    contribs, base_values = explainer.explain_raw(X)

    assert contribs.shape == (len(X), len(FEATURE_COLUMNS))
    assert np.allclose(contribs.sum(axis=1) + base_values, raw_scores, atol=1e-6)
