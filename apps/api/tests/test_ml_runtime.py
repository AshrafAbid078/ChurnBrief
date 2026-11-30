"""Tests for model runtime loader, predictor, and SHAP service (P3)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from churnbrief_ml.bundle import verify_bundle_manifest
from churnbrief_ml.cleaning import clean_dataframe
from churnbrief_ml.explain import CatBoostExplainer, LogisticExplainer
from churnbrief_ml.features import CATEGORICAL_FEATURES, FEATURE_COLUMNS, build_features
from churnbrief_ml.schema import ALL_COLUMNS
from churnbrief_ml.train import run_training

from app.ml_runtime.loader import (
    ManifestVerificationError,
    ModelUnavailableError,
    ModelVersionMismatchError,
    load_model_bundle,
)
from app.ml_runtime.predictor import ModelPredictor, predict
from app.ml_runtime.shap_service import ShapService, full_explanation, top_factors


def _write_fixture_csv(path: Path, n: int = 80) -> Path:
    rows = []
    for i in range(n):
        mtm = i % 2 == 0
        churn = "Yes" if (mtm and i % 4 == 0) or (not mtm and i % 8 == 0) else "No"
        rows.append(
            {
                "customerID": f"RT-{i:04d}",
                "gender": "Female" if i % 2 == 0 else "Male",
                "SeniorCitizen": "1" if i % 5 == 0 else "0",
                "Partner": "Yes" if i % 3 == 0 else "No",
                "Dependents": "No",
                "tenure": str((i % 36) + 1),
                "PhoneService": "Yes",
                "MultipleLines": "Yes" if i % 2 == 0 else "No",
                "InternetService": "Fiber optic" if mtm else "DSL",
                "OnlineSecurity": "No" if mtm else "Yes",
                "OnlineBackup": "No",
                "DeviceProtection": "No",
                "TechSupport": "No",
                "StreamingTV": "Yes" if i % 3 == 0 else "No",
                "StreamingMovies": "No",
                "Contract": "Month-to-month" if mtm else "Two year",
                "PaperlessBilling": "Yes",
                "PaymentMethod": (
                    "Electronic check" if mtm else "Bank transfer (automatic)"
                ),
                "MonthlyCharges": f"{35.0 + (i % 45):.2f}",
                "TotalCharges": f"{(35.0 + (i % 45)) * ((i % 36) + 1):.2f}",
                "Churn": churn,
            }
        )
    df = pd.DataFrame(rows, columns=list(ALL_COLUMNS))
    df.to_csv(path, index=False)
    return path


def _sample_inference_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "customerID": "CUST-A",
                "gender": "Female",
                "SeniorCitizen": "0",
                "Partner": "Yes",
                "Dependents": "No",
                "tenure": "1",
                "PhoneService": "Yes",
                "MultipleLines": "No",
                "InternetService": "Fiber optic",
                "OnlineSecurity": "No",
                "OnlineBackup": "No",
                "DeviceProtection": "No",
                "TechSupport": "No",
                "StreamingTV": "Yes",
                "StreamingMovies": "No",
                "Contract": "Month-to-month",
                "PaperlessBilling": "Yes",
                "PaymentMethod": "Electronic check",
                "MonthlyCharges": "79.85",
                "TotalCharges": "79.85",
            },
            {
                "customerID": "CUST-B",
                "gender": "Male",
                "SeniorCitizen": "1",
                "Partner": "Yes",
                "Dependents": "Yes",
                "tenure": "0",
                "PhoneService": "Yes",
                "MultipleLines": "Yes",
                "InternetService": "DSL",
                "OnlineSecurity": "Yes",
                "OnlineBackup": "Yes",
                "DeviceProtection": "Yes",
                "TechSupport": "Yes",
                "StreamingTV": "No",
                "StreamingMovies": "No",
                "Contract": "Two year",
                "PaperlessBilling": "No",
                "PaymentMethod": "Bank transfer (automatic)",
                "MonthlyCharges": "55.00",
                "TotalCharges": " ",
            },
        ]
    )


def _force_logistic_fixture_bundle(
    tmp_path: Path, *, version: str = "v-lr"
) -> tuple[Path, Path]:
    """Create a Logistic Regression bundle using the training code path."""
    from churnbrief_ml.bundle import build_and_verify_manifest, compute_feature_schema_hash
    from churnbrief_ml.calibrate import RawScoreCalibrator
    from churnbrief_ml.train import build_logistic_pipeline

    csv_path = _write_fixture_csv(tmp_path / "lr_data.csv", n=80)
    raw_df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    cleaned = clean_dataframe(raw_df)
    X = build_features(cleaned)
    y = cleaned["Churn"].to_numpy(dtype=int)

    pipe = build_logistic_pipeline(c_value=1.0, seed=42)
    pipe.fit(X, y)
    explainer = LogisticExplainer.from_pipeline(pipe, X)
    raw_scores = pipe.decision_function(X)
    calibrator = RawScoreCalibrator("sigmoid").fit(raw_scores, y)

    models_dir = tmp_path / "models"
    bundle_dir = models_dir / "versions" / version
    bundle_dir.mkdir(parents=True)
    joblib.dump(
        {"pipeline": pipe, "background_mean": explainer.background_mean},
        bundle_dir / "model.joblib",
    )
    joblib.dump(calibrator, bundle_dir / "calibrator.joblib")
    (bundle_dir / "metrics.json").write_text(
        json.dumps({"version": version}) + "\n", encoding="utf-8"
    )
    (bundle_dir / "global_shap.json").write_text('{"features":[]}\n', encoding="utf-8")
    (bundle_dir / "reference_stats.json").write_text('{"n_dev_rows":80}\n', encoding="utf-8")
    (bundle_dir / "feature_schema.json").write_text(
        json.dumps(
            {
                "feature_columns": list(FEATURE_COLUMNS),
                "categorical_features": list(CATEGORICAL_FEATURES),
                "feature_schema_hash": compute_feature_schema_hash(FEATURE_COLUMNS),
            }
        )
        + "\n",
        encoding="utf-8",
    )
    build_and_verify_manifest(
        bundle_dir=bundle_dir,
        version=version,
        model_family="logistic_regression",
        model_filename="model.joblib",
        artifact_filenames=[
            "model.joblib",
            "calibrator.joblib",
            "metrics.json",
            "global_shap.json",
            "reference_stats.json",
            "feature_schema.json",
        ],
        feature_columns=FEATURE_COLUMNS,
        data_sha256="fixture",
        split_hash="fixture",
        seed=42,
        mlflow_run_id="fixture",
        calibration_method="sigmoid",
    )
    (models_dir / "CURRENT").write_text(f"{version}\n", encoding="utf-8")
    return models_dir, bundle_dir


def _build_catboost_fixture_bundle(tmp_path: Path) -> tuple[Path, Path]:
    csv_path = _write_fixture_csv(tmp_path / "cb_data.csv", n=100)
    models_dir = tmp_path / "models"
    bundle_dir = run_training(
        csv_path=csv_path,
        version="v-cb",
        models_dir=models_dir,
        report_path=tmp_path / "report.md",
        n_trials=2,
        cv_folds=2,
        cv_repeats=1,
        seed=42,
        enable_mlflow=False,
    )
    # If LR happened to win on this tiny synthetic set, still verify manifest and ensure CB works
    manifest = verify_bundle_manifest(bundle_dir)
    if manifest["model_family"] != "catboost":
        from catboost import CatBoostClassifier, Pool
        from churnbrief_ml.bundle import build_and_verify_manifest
        from churnbrief_ml.calibrate import RawScoreCalibrator

        raw_df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
        cleaned = clean_dataframe(raw_df)
        X = build_features(cleaned)
        y = cleaned["Churn"].to_numpy(dtype=int)
        cb = CatBoostClassifier(
            iterations=20,
            depth=3,
            verbose=0,
            allow_writing_files=False,
            random_seed=42,
        )
        cb.fit(Pool(X, y, cat_features=list(CATEGORICAL_FEATURES)))
        raw_scores = cb.predict(
            Pool(X, cat_features=list(CATEGORICAL_FEATURES)),
            prediction_type="RawFormulaVal",
        )
        cal = RawScoreCalibrator("sigmoid").fit(raw_scores, y)
        cb.save_model(str(bundle_dir / "model.cbm"))
        joblib.dump(cal, bundle_dir / "calibrator.joblib")
        build_and_verify_manifest(
            bundle_dir=bundle_dir,
            version="v-cb",
            model_family="catboost",
            model_filename="model.cbm",
            artifact_filenames=[
                "model.cbm",
                "calibrator.joblib",
                "metrics.json",
                "global_shap.json",
                "reference_stats.json",
                "feature_schema.json",
            ],
            feature_columns=FEATURE_COLUMNS,
            data_sha256="fixture",
            split_hash="fixture",
            seed=42,
            mlflow_run_id="fixture",
            calibration_method="sigmoid",
        )
    (models_dir / "CURRENT").write_text("v-cb\n", encoding="utf-8")
    return models_dir, bundle_dir


def test_loader_rejects_missing_pointer_and_version_mismatch(tmp_path: Path) -> None:
    models_dir, _ = _force_logistic_fixture_bundle(tmp_path)
    (models_dir / "CURRENT").unlink()

    with pytest.raises(ModelUnavailableError):
        load_model_bundle(models_dir=models_dir, expected_version="v-lr")

    (models_dir / "CURRENT").write_text("v-other\n", encoding="utf-8")
    with pytest.raises(ModelVersionMismatchError):
        load_model_bundle(models_dir=models_dir, expected_version="v-lr")


def test_loader_rejects_tampered_artifact(tmp_path: Path) -> None:
    models_dir, bundle_dir = _force_logistic_fixture_bundle(tmp_path)
    (bundle_dir / "metrics.json").write_text('{"tampered":true}\n', encoding="utf-8")

    with pytest.raises(ManifestVerificationError):
        load_model_bundle(models_dir=models_dir, expected_version="v-lr")


def test_logistic_runtime_prediction_parity_and_shap_additivity(tmp_path: Path) -> None:
    models_dir, bundle_dir = _force_logistic_fixture_bundle(tmp_path)
    bundle = load_model_bundle(models_dir=models_dir, expected_version="v-lr")

    sample = _sample_inference_df()
    preds = predict(bundle, sample)
    assert list(preds.columns) == ["raw_score", "churn_probability"]
    assert len(preds) == 2
    assert ((preds["churn_probability"] >= 0.0) & (preds["churn_probability"] <= 1.0)).all()

    # Parity against direct training-time artifacts
    artifact = joblib.load(bundle_dir / "model.joblib")
    calibrator = joblib.load(bundle_dir / "calibrator.joblib")
    X = build_features(clean_dataframe(sample))
    expected_raw = artifact["pipeline"].decision_function(X)
    expected_prob = calibrator.predict_proba(expected_raw)
    assert np.allclose(preds["raw_score"].to_numpy(), expected_raw, atol=1e-12)
    assert np.allclose(preds["churn_probability"].to_numpy(), expected_prob, atol=1e-12)

    # SHAP additivity and top 5
    top5 = top_factors(bundle, sample, k=5)
    assert len(top5) == 2
    assert len(top5[0]) == 5
    assert all(
        abs(top5[0][i]["shap"]) >= abs(top5[0][i + 1]["shap"]) for i in range(4)
    )

    exp = full_explanation(bundle, sample.iloc[[0]])
    assert len(exp["factors"]) == len(FEATURE_COLUMNS)
    total = exp["base_value"] + sum(item["shap"] for item in exp["factors"])
    assert total == pytest.approx(exp["raw_score"], abs=1e-9)


def test_catboost_runtime_prediction_parity_and_shap_additivity(tmp_path: Path) -> None:
    from catboost import CatBoostClassifier, Pool

    models_dir, bundle_dir = _build_catboost_fixture_bundle(tmp_path)
    bundle = load_model_bundle(models_dir=models_dir, expected_version="v-cb")

    sample = _sample_inference_df()
    predictor = ModelPredictor(bundle)
    preds = predictor.predict(sample)
    assert ((preds["churn_probability"] >= 0.0) & (preds["churn_probability"] <= 1.0)).all()

    cb = CatBoostClassifier()
    cb.load_model(str(bundle_dir / "model.cbm"))
    calibrator = joblib.load(bundle_dir / "calibrator.joblib")
    X = build_features(clean_dataframe(sample))
    expected_raw = cb.predict(
        Pool(X, cat_features=list(CATEGORICAL_FEATURES)),
        prediction_type="RawFormulaVal",
    )
    expected_prob = calibrator.predict_proba(expected_raw)
    assert np.allclose(preds["raw_score"].to_numpy(), expected_raw, atol=1e-12)
    assert np.allclose(preds["churn_probability"].to_numpy(), expected_prob, atol=1e-12)

    shap_svc = ShapService(bundle)
    top5 = shap_svc.top_factors(sample, k=5)
    assert len(top5) == 2
    assert len(top5[0]) == 5

    exp = shap_svc.full_explanation(sample.iloc[[1]])
    assert len(exp["factors"]) == len(FEATURE_COLUMNS)
    total = exp["base_value"] + sum(item["shap"] for item in exp["factors"])
    assert total == pytest.approx(exp["raw_score"], abs=1e-6)

    # Also cross-check against CatBoostExplainer from churnbrief_ml
    direct_contribs, direct_base = CatBoostExplainer(cb).explain_raw(X)
    assert exp["base_value"] == pytest.approx(float(direct_base[1]), abs=1e-9)
    assert sum(item["shap"] for item in exp["factors"]) == pytest.approx(
        float(direct_contribs[1].sum()), abs=1e-6
    )


def test_decimal_inputs_match_string_inputs_and_empty_pointer_rejected(tmp_path: Path) -> None:
    models_dir, _ = _force_logistic_fixture_bundle(tmp_path)
    bundle = load_model_bundle(models_dir=models_dir, expected_version="v-lr")

    sample_str = _sample_inference_df().iloc[[0]].copy()
    sample_dec = sample_str.copy()
    sample_dec["SeniorCitizen"] = [0]
    sample_dec["tenure"] = [1]
    sample_dec["MonthlyCharges"] = [Decimal("79.85")]
    sample_dec["TotalCharges"] = [Decimal("79.85")]

    preds_str = predict(bundle, sample_str)
    preds_dec = predict(bundle, sample_dec)
    assert np.allclose(preds_str.to_numpy(), preds_dec.to_numpy(), atol=1e-12)

    (models_dir / "CURRENT").write_text("   \n", encoding="utf-8")
    with pytest.raises(ModelUnavailableError):
        load_model_bundle(models_dir=models_dir, expected_version="v-lr")
