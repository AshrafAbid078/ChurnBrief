"""Model bundle manifest generation, SHA-256 verification, and test-once guard."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class TestAlreadyEvaluatedError(RuntimeError):
    """Raised when attempting a second test-set evaluation on an existing model bundle."""

    __test__ = False


def sha256_file(path: Path) -> str:
    """Return lowercase SHA-256 hex digest for a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_feature_schema_hash(feature_columns: list[str] | tuple[str, ...]) -> str:
    """Hash ordered feature names to assert training/serving parity."""
    payload = json.dumps(list(feature_columns), separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def current_git_sha(repo_root: Path | None = None) -> str:
    """Return current git HEAD SHA or 'unknown' if git metadata is unavailable."""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repo_root) if repo_root else None,
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return "unknown"


def assert_test_not_evaluated(bundle_dir: Path) -> None:
    """Refuse re-running test evaluation on a bundle that already has test_evaluated."""
    marker = Path(bundle_dir) / "test_evaluated"
    if marker.exists():
        raise TestAlreadyEvaluatedError(
            f"Test set has already been evaluated for bundle {bundle_dir}; "
            "refusing a second evaluation to prevent test-set reuse."
        )


def write_test_evaluated_marker(bundle_dir: Path, *, version: str) -> Path:
    """Persist immutable marker indicating the untouched test split was evaluated once."""
    marker = Path(bundle_dir) / "test_evaluated"
    payload = {
        "version": version,
        "evaluated_at": datetime.now(UTC).isoformat(),
    }
    marker.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return marker


def build_and_verify_manifest(
    *,
    bundle_dir: Path,
    version: str,
    model_family: str,
    model_filename: str,
    artifact_filenames: list[str],
    feature_columns: list[str] | tuple[str, ...],
    data_sha256: str,
    split_hash: str,
    seed: int,
    mlflow_run_id: str,
    calibration_method: str,
    git_sha: str | None = None,
) -> dict[str, Any]:
    """Hash every artifact in bundle_dir, write manifest.json, and verify it."""
    bundle = Path(bundle_dir)
    artifacts: dict[str, str] = {}
    for filename in sorted(set(artifact_filenames)):
        file_path = bundle / filename
        if not file_path.is_file():
            raise FileNotFoundError(f"Missing bundle artifact: {file_path}")
        artifacts[filename] = sha256_file(file_path)

    manifest: dict[str, Any] = {
        "version": version,
        "model_family": model_family,
        "model_filename": model_filename,
        "feature_columns": list(feature_columns),
        "feature_schema_hash": compute_feature_schema_hash(feature_columns),
        "artifacts": artifacts,
        "data_sha256": data_sha256,
        "split_hash": split_hash,
        "git_sha": git_sha if git_sha is not None else current_git_sha(),
        "seed": seed,
        "mlflow_run_id": mlflow_run_id,
        "trained_at": datetime.now(UTC).isoformat(),
        "calibration_input_type": "raw_log_odds",
        "calibration_method": calibration_method,
        "test_evaluated": (bundle / "test_evaluated").is_file(),
    }

    manifest_path = bundle / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return verify_bundle_manifest(bundle)


def verify_bundle_manifest(bundle_dir: Path) -> dict[str, Any]:
    """Verify manifest.json structure and SHA-256 checksums for every artifact."""
    bundle = Path(bundle_dir)
    manifest_path = bundle / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest.json in {bundle}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        raise ValueError("manifest.json must list non-empty artifacts checksums")

    for filename, expected_hash in artifacts.items():
        artifact_path = bundle / filename
        if not artifact_path.is_file():
            raise FileNotFoundError(f"Missing artifact listed in manifest: {filename}")
        actual_hash = sha256_file(artifact_path)
        if actual_hash != expected_hash:
            raise ValueError(
                f"SHA-256 mismatch for {filename}: expected {expected_hash}, got {actual_hash}"
            )

    schema_path = bundle / "feature_schema.json"
    if schema_path.is_file():
        schema_data = json.loads(schema_path.read_text(encoding="utf-8"))
        cols = schema_data.get("feature_columns")
        if cols is not None and (
            cols != manifest.get("feature_columns")
            or compute_feature_schema_hash(cols) != manifest.get("feature_schema_hash")
        ):
            raise ValueError("feature_schema.json does not match manifest feature_schema_hash")

    return manifest
