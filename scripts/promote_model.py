"""Controlled model promotion script with validation, fixture inference, and rollback.

Rollback & recovery for pointer / DB mismatch:
- Filesystem pointer `models/CURRENT` and PostgreSQL `model_versions.is_current` cannot share
  one atomic transaction. `/ready` detects any disagreement and returns HTTP 503.
- If promotion fails after updating `models/CURRENT`, this script automatically restores the
  previous `models/CURRENT` value.
- If a manual mismatch occurs later (e.g. `models/CURRENT` points to v2 while DB `is_current`
  is v1), restore `models/CURRENT` to the desired version, restart API and Celery worker with
  matching `EXPECTED_MODEL_VERSION`, and re-run `python scripts/run.py promote --version <v>`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import select, update

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.db import init_db  # noqa: E402
from app.ml_runtime.loader import load_model_bundle  # noqa: E402
from app.ml_runtime.predictor import predict  # noqa: E402
from app.ml_runtime.shap_service import top_factors  # noqa: E402
from app.modules.batches.models import ModelVersion  # noqa: E402
from churnbrief_ml.bundle import verify_bundle_manifest  # noqa: E402
from churnbrief_ml.features import FEATURE_COLUMNS  # noqa: E402


def _fixture_customer_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "customerID": "FIXTURE-0001",
                "gender": "Female",
                "SeniorCitizen": "0",
                "Partner": "Yes",
                "Dependents": "No",
                "tenure": "12",
                "PhoneService": "Yes",
                "MultipleLines": "No",
                "InternetService": "Fiber optic",
                "OnlineSecurity": "No",
                "OnlineBackup": "Yes",
                "DeviceProtection": "No",
                "TechSupport": "No",
                "StreamingTV": "Yes",
                "StreamingMovies": "No",
                "Contract": "Month-to-month",
                "PaperlessBilling": "Yes",
                "PaymentMethod": "Electronic check",
                "MonthlyCharges": "79.85",
                "TotalCharges": "958.20",
            }
        ]
    )


def _atomic_write_pointer(pointer_path: Path, version: str) -> None:
    if pointer_path.is_symlink():
        raise RuntimeError("models/CURRENT must be a plain text file, not a symlink")
    pointer_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = pointer_path.with_name("CURRENT.tmp")
    tmp_path.write_text(f"{version}\n", encoding="utf-8")
    os.replace(tmp_path, pointer_path)


def _restore_pointer(pointer_path: Path, previous_content: str | None) -> None:
    if previous_content is None:
        pointer_path.unlink(missing_ok=True)
        return
    tmp_path = pointer_path.with_name("CURRENT.tmp")
    tmp_path.write_text(previous_content, encoding="utf-8")
    os.replace(tmp_path, pointer_path)


def _verify_live_api_ready(api_url: str, version: str) -> None:
    """Verify the staged bundle while full readiness still checks the old DB pointer."""
    url = f"{api_url.rstrip('/')}/ready"
    try:
        response = urllib.request.urlopen(url, timeout=5)
    except urllib.error.HTTPError as exc:
        if exc.code != 503:
            raise
        response = exc
    with response as resp:
        payload = json.loads(resp.read().decode("utf-8"))
        status = resp.status
    checks = payload.get("checks", {})
    model = checks.get("model", {})
    loaded = model.get("loaded_version")
    # /ready only includes db_current_version in the model check after hash and pointer
    # verification pass and the remaining failure is the DB's current-version disagreement.
    bundle_verified = (status == 200 and model.get("ok") is True) or (
        status == 503 and "db_current_version" in model
    )
    if not (
        loaded == version
        and model.get("expected_version") == version
        and checks.get("database", {}).get("ok") is True
        and bundle_verified
    ):
        raise RuntimeError(
            f"Live API readiness check failed: status={status}, loaded={loaded!r}"
        )


def promote_model(
    *,
    version: str,
    models_dir: Path,
    api_url: str | None = None,
    settings: Settings | None = None,
) -> ModelVersion:
    """Validate bundle, run fixture inference, update CURRENT, verify readiness, update DB."""
    bundle_dir = Path(models_dir) / "versions" / version
    if not bundle_dir.is_dir():
        raise FileNotFoundError(f"Model version directory does not exist: {bundle_dir}")

    # Step 1: Verify manifest, SHA-256 hashes, and feature schema parity
    manifest = verify_bundle_manifest(bundle_dir)
    if str(manifest.get("version")) != version:
        raise ValueError(f"Manifest version {manifest.get('version')!r} != {version!r}")
    if manifest.get("feature_columns") != list(FEATURE_COLUMNS):
        raise ValueError("Manifest feature_columns do not match serving FEATURE_COLUMNS")
    if manifest.get("calibration_input_type") != "raw_log_odds":
        raise ValueError("Manifest calibration_input_type must be raw_log_odds")

    pointer_path = Path(models_dir) / "CURRENT"
    previous_pointer = (
        pointer_path.read_text(encoding="utf-8") if pointer_path.is_file() else None
    )

    # Step 2: Atomically update pointer, load bundle, and run fixture inference
    _atomic_write_pointer(pointer_path, version)
    try:
        bundle = load_model_bundle(models_dir=models_dir, expected_version=version)
        fixture_df = _fixture_customer_df()
        preds = predict(bundle, fixture_df)
        prob = float(preds["churn_probability"].iloc[0])
        if not (0.0 <= prob <= 1.0):
            raise RuntimeError(f"Fixture prediction probability out of [0, 1]: {prob}")
        factors = top_factors(bundle, fixture_df, k=5)
        if len(factors) != 1 or len(factors[0]) != 5:
            raise RuntimeError("Fixture SHAP top_factors check failed")
        if api_url:
            _verify_live_api_ready(api_url, version)
    except Exception:
        _restore_pointer(pointer_path, previous_pointer)
        raise

    # Step 3: Update DB model_versions in one explicit transaction
    metrics = json.loads((bundle_dir / "metrics.json").read_text(encoding="utf-8"))
    feature_schema = json.loads((bundle_dir / "feature_schema.json").read_text(encoding="utf-8"))
    trained_at_raw = str(manifest.get("trained_at", ""))
    trained_at = (
        datetime.fromisoformat(trained_at_raw) if trained_at_raw else datetime.now(UTC)
    )
    rel_artifact_path = f"models/versions/{version}"
    model_name = f"churnbrief-{manifest['model_family']}"

    cfg = settings or get_settings()
    session_factory = init_db(cfg)
    try:
        with session_factory() as db:
            with db.begin():
                db.execute(update(ModelVersion).values(is_current=False))
                existing = db.execute(
                    select(ModelVersion).where(ModelVersion.version == version)
                ).scalar_one_or_none()
                if existing is None:
                    row = ModelVersion(
                        name=model_name,
                        version=version,
                        mlflow_run_id=manifest.get("mlflow_run_id"),
                        artifact_path=rel_artifact_path,
                        metrics=metrics,
                        feature_schema=feature_schema,
                        data_sha256=str(manifest["data_sha256"]),
                        trained_at=trained_at,
                        is_current=True,
                    )
                    db.add(row)
                else:
                    existing.name = model_name
                    existing.mlflow_run_id = manifest.get("mlflow_run_id")
                    existing.artifact_path = rel_artifact_path
                    existing.metrics = metrics
                    existing.feature_schema = feature_schema
                    existing.data_sha256 = str(manifest["data_sha256"])
                    existing.trained_at = trained_at
                    existing.is_current = True
                    row = existing
                db.flush()
                db.expunge(row)
    except Exception:
        _restore_pointer(pointer_path, previous_pointer)
        raise

    return row


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Validate, stage, and promote a ChurnBrief model bundle.",
        epilog=(
            "Rollback: if API/worker restart fails after promotion, restore models/CURRENT "
            "to the previous version, restart services, and re-run promote_model.py."
        ),
    )
    parser.add_argument("--version", default=settings.expected_model_version)
    parser.add_argument("--models-dir", type=Path, default=settings.resolved_model_dir)
    parser.add_argument(
        "--api-url",
        default=None,
        help="Optional live API base URL to verify /ready after updating models/CURRENT",
    )
    args = parser.parse_args(argv)

    row: ModelVersion = promote_model(
        version=args.version,
        models_dir=args.models_dir,
        api_url=args.api_url,
    )
    print(
        f"Promoted model version={row.version} name={row.name} "
        f"is_current={row.is_current} artifact_path={row.artifact_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
