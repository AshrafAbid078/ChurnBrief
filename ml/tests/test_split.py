"""Tests for stratified 80/20 split reproducibility and persistence."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from churnbrief_ml.split import load_split, make_stratified_split, save_split


def _synthetic_labeled_df(n: int = 100) -> pd.DataFrame:
    rows = []
    for i in range(n):
        rows.append(
            {
                "customerID": f"id-{i:04d}",
                "Churn": 1 if i < 27 else 0,
            }
        )
    return pd.DataFrame(rows)


def test_split_reproducibility_and_stratification(tmp_path: Path) -> None:
    df = _synthetic_labeled_df(100)

    split_a = make_stratified_split(df, seed=42)
    split_b = make_stratified_split(df, seed=42)

    assert split_a.split_hash == split_b.split_hash
    assert split_a.train_indices == split_b.train_indices
    assert split_a.test_indices == split_b.test_indices

    assert len(split_a.train_indices) == 80
    assert len(split_a.test_indices) == 20
    assert set(split_a.train_indices).isdisjoint(set(split_a.test_indices))
    assert set(split_a.train_indices) | set(split_a.test_indices) == set(range(100))

    train_rate = df.iloc[split_a.train_indices]["Churn"].mean()
    test_rate = df.iloc[split_a.test_indices]["Churn"].mean()
    assert train_rate == pytest.approx(0.27, abs=0.03)
    assert test_rate == pytest.approx(0.27, abs=0.03)

    out_file = tmp_path / "split.json"
    save_split(split_a, out_file)
    loaded = load_split(out_file)
    assert loaded == split_a


def test_classic_telco_split_is_reproducible() -> None:
    classic_csv = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "raw"
        / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    )
    if not classic_csv.is_file():
        pytest.skip("Classic Telco CSV not present in ml/data/raw")

    from churnbrief_ml.cleaning import clean_dataframe
    from churnbrief_ml.schema import read_csv_strings

    cleaned = clean_dataframe(read_csv_strings(classic_csv))
    split_1 = make_stratified_split(cleaned, seed=42)
    split_2 = make_stratified_split(cleaned, seed=42)

    assert len(split_1.train_indices) == 5634
    assert len(split_1.test_indices) == 1409
    assert split_1.split_hash == split_2.split_hash
