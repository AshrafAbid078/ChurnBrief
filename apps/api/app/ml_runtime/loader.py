"""Startup model bundle loader with pointer, version, schema, and SHA-256 checks."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from catboost import CatBoostClassifier
from churnbrief_ml.bundle import compute_feature_schema_hash, verify_bundle_manifest
from churnbrief_ml.explain import CatBoostExplainer, LogisticExplainer
from churnbrief_ml.features import FEATURE_COLUMNS


class ModelRuntimeError(RuntimeError):
    """Base error for model bundle loading and verification failures."""


class ModelUnavailableError(ModelRuntimeError):
    """Raised when the CURRENT pointer or version directory is missing or invalid."""


class ModelVersionMismatchError(ModelRuntimeError):
    """Raised when the CURRENT pointer or manifest version disagrees with expected version."""


class ManifestVerificationError(ModelRuntimeError):
    """Raised when manifest checksums, feature schema, or calibration metadata fail checks."""


@dataclass(frozen=True, slots=True)
class LoadedModelBundle:
    """Verified, immutable in-memory model bundle for inference and SHAP explanations."""

    version: str
    model_family: str
    bundle_dir: Path
    manifest: dict[str, Any]
    metrics: dict[str, Any]
    global_shap: list[dict[str, Any]]
    feature_schema: dict[str, Any]
    model: Any
    calibrator: Any
    explainer: CatBoostExplainer | LogisticExplainer


def read_current_pointer(models_dir: Path) -> str:
    """Read plain-text models/CURRENT pointer file, rejecting symlinks and empty values."""
    pointer_path = Path(models_dir) / "CURRENT"
    if pointer_path.is_symlink():
        raise ModelUnavailableError("models/CURRENT must be a plain text file, not a symlink")
    if not pointer_path.is_file():
        raise ModelUnavailableError(f"Missing model pointer file: {pointer_path}")
    version = pointer_path.read_text(encoding="utf-8").strip()
    if not version:
        raise ModelUnavailableError("models/CURRENT pointer file is empty")
    return version


def load_model_bundle(
    *,
    models_dir: Path | str,
    expected_version: str,
) -> LoadedModelBundle:
    """Verify pointer, manifest, SHA-256 hashes, and feature parity, then load artifacts."""
    root = Path(models_dir)
    current_version = read_current_pointer(root)
    if current_version != expected_version:
        raise ModelVersionMismatchError(
            f"models/CURRENT points to {current_version!r}, expected {expected_version!r}"
        )

    return _load_version(root, expected_version)


@lru_cache(maxsize=2)
def load_retained_model_bundle(models_dir: Path, version: str) -> LoadedModelBundle:
    """Load a verified historical bundle without consulting the active pointer."""
    return _load_version(models_dir, version)


def _load_version(root: Path, expected_version: str) -> LoadedModelBundle:
    versions_dir = (root / "versions").resolve()
    bundle_dir = (versions_dir / expected_version).resolve()
    if bundle_dir.parent != versions_dir or bundle_dir.name != expected_version:
        raise ModelUnavailableError("Invalid model version directory")
    if not bundle_dir.is_dir():
        raise ModelUnavailableError(f"Model version directory not found: {bundle_dir}")

    try:
        manifest = verify_bundle_manifest(bundle_dir)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        raise ManifestVerificationError(str(exc)) from exc

    manifest_version = str(manifest.get("version", ""))
    if manifest_version != expected_version:
        raise ModelVersionMismatchError(
            f"Manifest version {manifest_version!r} does not match expected {expected_version!r}"
        )

    if manifest.get("calibration_input_type") != "raw_log_odds":
        raise ManifestVerificationError(
            f"Unsupported calibration_input_type: {manifest.get('calibration_input_type')!r}"
        )

    expected_cols = list(FEATURE_COLUMNS)
    if manifest.get("feature_columns") != expected_cols:
        raise ManifestVerificationError(
            "Bundle feature_columns do not match serving FEATURE_COLUMNS"
        )
    if manifest.get("feature_schema_hash") != compute_feature_schema_hash(expected_cols):
        raise ManifestVerificationError("Bundle feature_schema_hash mismatch")

    metrics = json.loads((bundle_dir / "metrics.json").read_text(encoding="utf-8"))
    global_shap_payload = json.loads((bundle_dir / "global_shap.json").read_text(encoding="utf-8"))
    global_shap = list(global_shap_payload.get("features", []))
    feature_schema = json.loads((bundle_dir / "feature_schema.json").read_text(encoding="utf-8"))

    calibrator = joblib.load(bundle_dir / "calibrator.joblib")
    model_family = str(manifest.get("model_family", ""))
    model_filename = str(manifest.get("model_filename", ""))

    if model_family == "catboost":
        cb = CatBoostClassifier()
        cb.load_model(str(bundle_dir / model_filename))
        model: Any = cb
        explainer: CatBoostExplainer | LogisticExplainer = CatBoostExplainer(cb)
    elif model_family == "logistic_regression":
        artifact = joblib.load(bundle_dir / model_filename)
        pipeline = artifact["pipeline"]
        background_mean = artifact["background_mean"]
        model = artifact
        empty_bg = pd.DataFrame(columns=expected_cols)
        explainer = LogisticExplainer.from_pipeline(
            pipeline,
            empty_bg,
            background_mean=background_mean,
        )
    else:
        raise ManifestVerificationError(f"Unsupported model_family: {model_family!r}")

    return LoadedModelBundle(
        version=manifest_version,
        model_family=model_family,
        bundle_dir=bundle_dir,
        manifest=manifest,
        metrics=metrics,
        global_shap=global_shap,
        feature_schema=feature_schema,
        model=model,
        calibrator=calibrator,
        explainer=explainer,
    )
