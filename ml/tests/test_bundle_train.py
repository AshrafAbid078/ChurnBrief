"""Tests for model bundle manifest verification, test-once guard, and training CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from churnbrief_ml.bundle import (
    TestAlreadyEvaluatedError,
    build_and_verify_manifest,
    verify_bundle_manifest,
)
from churnbrief_ml.schema import ALL_COLUMNS
from churnbrief_ml.train import run_training


def _write_synthetic_csv(path: Path, n: int = 120) -> Path:
    rows = []
    for i in range(n):
        mtm = i % 2 == 0
        churn = "Yes" if (mtm and i % 4 == 0) or (not mtm and i % 10 == 0) else "No"
        rows.append(
            {
                "customerID": f"CUST-{i:04d}",
                "gender": "Female" if i % 2 == 0 else "Male",
                "SeniorCitizen": "1" if i % 5 == 0 else "0",
                "Partner": "Yes" if i % 3 == 0 else "No",
                "Dependents": "No",
                "tenure": str((i % 48) + 1),
                "PhoneService": "Yes",
                "MultipleLines": "Yes" if i % 2 == 0 else "No",
                "InternetService": "Fiber optic" if mtm else "DSL",
                "OnlineSecurity": "No" if mtm else "Yes",
                "OnlineBackup": "No",
                "DeviceProtection": "No",
                "TechSupport": "No",
                "StreamingTV": "No",
                "StreamingMovies": "No",
                "Contract": "Month-to-month" if mtm else "Two year",
                "PaperlessBilling": "Yes",
                "PaymentMethod": (
                    "Electronic check" if mtm else "Credit card (automatic)"
                ),
                "MonthlyCharges": f"{40.0 + (i % 50):.2f}",
                "TotalCharges": f"{(40.0 + (i % 50)) * ((i % 48) + 1):.2f}",
                "Churn": churn,
            }
        )
    df = pd.DataFrame(rows, columns=list(ALL_COLUMNS))
    df.to_csv(path, index=False)
    return path


def test_manifest_verification_detects_tampering(tmp_path: Path) -> None:
    bundle = tmp_path / "v1"
    bundle.mkdir()
    (bundle / "metrics.json").write_text('{"roc_auc": 0.8}\n', encoding="utf-8")
    (bundle / "feature_schema.json").write_text('{"features": ["a"]}\n', encoding="utf-8")

    manifest = build_and_verify_manifest(
        bundle_dir=bundle,
        version="v1",
        model_family="logistic_regression",
        model_filename="metrics.json",
        artifact_filenames=["metrics.json", "feature_schema.json"],
        feature_columns=["a"],
        data_sha256="deadbeef",
        split_hash="cafebabe",
        seed=42,
        mlflow_run_id="local",
        calibration_method="sigmoid",
    )
    assert manifest["version"] == "v1"
    verify_bundle_manifest(bundle)

    # Tamper with an artifact and verify hash check fails
    (bundle / "metrics.json").write_text('{"roc_auc": 0.99}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_bundle_manifest(bundle)


def test_training_writes_verifiable_bundle_and_refuses_second_test_eval(tmp_path: Path) -> None:
    csv_path = _write_synthetic_csv(tmp_path / "telco.csv", n=120)
    models_dir = tmp_path / "models"
    report_path = tmp_path / "model-report.md"

    bundle_dir = run_training(
        csv_path=csv_path,
        version="v-test",
        models_dir=models_dir,
        report_path=report_path,
        n_trials=2,
        cv_folds=2,
        cv_repeats=1,
        seed=42,
        enable_mlflow=False,
    )

    assert (bundle_dir / "manifest.json").is_file()
    assert (bundle_dir / "metrics.json").is_file()
    assert (bundle_dir / "calibrator.joblib").is_file()
    assert (bundle_dir / "feature_schema.json").is_file()
    assert (bundle_dir / "global_shap.json").is_file()
    assert (bundle_dir / "reference_stats.json").is_file()
    assert (bundle_dir / "test_evaluated").is_file()
    assert report_path.is_file()

    verify_bundle_manifest(bundle_dir)

    metrics = json.loads((bundle_dir / "metrics.json").read_text(encoding="utf-8"))
    for key in (
        "roc_auc",
        "pr_auc",
        "brier_score",
        "log_loss",
        "ece",
        "calibration_curve",
        "top_decile_lift",
        "recall_at_top_10_pct",
        "recall_at_top_20_pct",
        "cost_analysis",
    ):
        assert key in metrics["test_calibrated"]

    # Second run against same version must refuse to re-evaluate the test set
    with pytest.raises(TestAlreadyEvaluatedError):
        run_training(
            csv_path=csv_path,
            version="v-test",
            models_dir=models_dir,
            report_path=report_path,
            n_trials=2,
            cv_folds=2,
            cv_repeats=1,
            seed=42,
            enable_mlflow=False,
        )
