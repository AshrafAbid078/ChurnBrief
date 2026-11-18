"""Tests for evaluation metrics, lift, calibration curve, and cost threshold analysis."""

from __future__ import annotations

import numpy as np
import pytest

from churnbrief_ml.evaluate import (
    compute_binary_metrics,
    compute_calibration_curve,
    compute_cost_analysis,
    compute_ece,
    compute_top_k_metrics,
)


def test_compute_binary_metrics_against_hand_computed_values() -> None:
    y_true = np.array([1, 1, 0, 0])
    y_prob = np.array([0.9, 0.8, 0.2, 0.1])

    metrics = compute_binary_metrics(y_true, y_prob)

    assert metrics["roc_auc"] == pytest.approx(1.0)
    assert metrics["pr_auc"] == pytest.approx(1.0)
    # Brier: ((0.1)^2 + (0.2)^2 + (0.2)^2 + (0.1)^2) / 4 = 0.10 / 4 = 0.025
    assert metrics["brier_score"] == pytest.approx(0.025)
    # Log-loss: -(ln(0.9) + ln(0.8) + ln(0.8) + ln(0.9)) / 4
    expected_ll = -(np.log(0.9) + np.log(0.8) + np.log(0.8) + np.log(0.9)) / 4.0
    assert metrics["log_loss"] == pytest.approx(expected_ll)


def test_compute_ece_and_calibration_curve() -> None:
    # Two samples in [0.0, 0.1) with true=0, prob=0.05 -> gap 0.05
    # Two samples in [0.9, 1.0] with true=1, prob=0.95 -> gap 0.05
    y_true = np.array([0, 0, 1, 1])
    y_prob = np.array([0.05, 0.05, 0.95, 0.95])

    ece = compute_ece(y_true, y_prob, n_bins=10)
    assert ece == pytest.approx(0.05)

    curve = compute_calibration_curve(y_true, y_prob, n_bins=10)
    assert len(curve["prob_pred"]) == len(curve["prob_true"]) == len(curve["bin_counts"])
    assert sum(curve["bin_counts"]) == 4


def test_compute_top_k_metrics_hand_computed() -> None:
    # 10 samples, 2 positives at the very top probabilities
    y_true = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 1])
    y_prob = np.array([0.95, 0.85, 0.70, 0.60, 0.50, 0.40, 0.30, 0.20, 0.10, 0.90])

    top = compute_top_k_metrics(y_true, y_prob)
    # Top 10% (1 sample): prob 0.95 -> true 1 -> precision 1.0 vs base rate 0.2 -> lift 5.0
    assert top["top_decile_lift"] == pytest.approx(5.0)
    assert top["recall_at_top_10_pct"] == pytest.approx(0.5)
    # Top 20% (2 samples): probs 0.95, 0.90 -> both true=1 -> recall 1.0
    assert top["recall_at_top_20_pct"] == pytest.approx(1.0)


def test_compute_cost_analysis_editable_fp_fn_costs() -> None:
    y_true = np.array([1, 1, 0, 0])
    y_prob = np.array([0.9, 0.6, 0.4, 0.1])

    analysis = compute_cost_analysis(
        y_true,
        y_prob,
        fp_cost=10.0,
        fn_cost=50.0,
        thresholds=[0.2, 0.5, 0.8],
    )
    assert analysis["fp_cost"] == pytest.approx(10.0)
    assert analysis["fn_cost"] == pytest.approx(50.0)
    # At threshold 0.5: preds [1, 1, 0, 0] -> tp=2, fp=0, fn=0, total_cost=0.0
    assert analysis["optimal_threshold"] == pytest.approx(0.5)
    assert analysis["min_total_cost"] == pytest.approx(0.0)
