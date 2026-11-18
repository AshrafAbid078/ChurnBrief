"""Reproducible stratified 80/20 train/test split utilities."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sklearn.model_selection import StratifiedShuffleSplit

from churnbrief_ml.cleaning import clean_dataframe
from churnbrief_ml.schema import read_csv_strings
from churnbrief_ml.validation import validate_csv_file

DEFAULT_SEED = 42
DEFAULT_TEST_SIZE = 0.2


@dataclass(frozen=True, slots=True)
class SplitResult:
    """Stratified split indices and deterministic SHA-256 fingerprint."""

    seed: int
    test_size: float
    train_indices: list[int]
    test_indices: list[int]
    split_hash: str
    data_sha256: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "seed": self.seed,
            "test_size": self.test_size,
            "train_indices": self.train_indices,
            "test_indices": self.test_indices,
            "split_hash": self.split_hash,
            "data_sha256": self.data_sha256,
        }


def sha256_file(path: Path) -> str:
    """Compute lowercase SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_split_hash(
    *,
    seed: int,
    test_size: float,
    train_indices: list[int],
    test_indices: list[int],
) -> str:
    """Hash canonical split parameters and indices for reproducibility checks."""
    payload = json.dumps(
        {
            "seed": seed,
            "test_size": test_size,
            "train_indices": train_indices,
            "test_indices": test_indices,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def make_stratified_split(
    df: pd.DataFrame,
    *,
    target_col: str = "Churn",
    test_size: float = DEFAULT_TEST_SIZE,
    seed: int = DEFAULT_SEED,
    data_sha256: str | None = None,
) -> SplitResult:
    """Create a deterministic stratified train/test split."""
    if target_col not in df.columns:
        raise ValueError(f"Target column {target_col!r} is required for stratified splitting")

    splitter = StratifiedShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx_arr, test_idx_arr = next(splitter.split(df, df[target_col]))
    train_indices = sorted(int(i) for i in train_idx_arr)
    test_indices = sorted(int(i) for i in test_idx_arr)
    split_hash = compute_split_hash(
        seed=seed,
        test_size=test_size,
        train_indices=train_indices,
        test_indices=test_indices,
    )
    return SplitResult(
        seed=seed,
        test_size=test_size,
        train_indices=train_indices,
        test_indices=test_indices,
        split_hash=split_hash,
        data_sha256=data_sha256,
    )


def save_split(split: SplitResult, path: Path) -> Path:
    """Write split indices and metadata to JSON."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(split.to_dict(), indent=2) + "\n", encoding="utf-8")
    return out


def load_split(path: Path) -> SplitResult:
    """Load split indices and verify its deterministic split hash."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    split = SplitResult(
        seed=int(raw["seed"]),
        test_size=float(raw["test_size"]),
        train_indices=[int(i) for i in raw["train_indices"]],
        test_indices=[int(i) for i in raw["test_indices"]],
        split_hash=str(raw["split_hash"]),
        data_sha256=raw.get("data_sha256"),
    )
    expected = compute_split_hash(
        seed=split.seed,
        test_size=split.test_size,
        train_indices=split.train_indices,
        test_indices=split.test_indices,
    )
    if split.split_hash != expected:
        raise ValueError("Split file hash mismatch")
    return split


def main() -> int:
    parser = argparse.ArgumentParser(description="Create and save stratified 80/20 split.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path(__file__).resolve().parents[2]
        / "data"
        / "raw"
        / "WA_Fn-UseC_-Telco-Customer-Churn.csv",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "data" / "processed" / "split_seed42.json",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    validation = validate_csv_file(args.csv)
    if not validation.is_valid:
        raise SystemExit(f"Validation failed with {validation.total_errors} errors")

    cleaned = clean_dataframe(read_csv_strings(args.csv))
    split = make_stratified_split(cleaned, seed=args.seed, data_sha256=sha256_file(args.csv))
    save_split(split, args.out)
    print(
        f"rows={len(cleaned)} train={len(split.train_indices)} "
        f"test={len(split.test_indices)} split_hash={split.split_hash}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
