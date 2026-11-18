"""Evaluation metrics, calibration curves, top-k lift, and cost threshold analysis."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score


def _as_1d_arrays(y_true: Any, y_prob: Any) -> tuple[np.ndarray, np.ndarray]:
    yt = np.asarray(y_true, dtype=int).ravel()
    yp = np.clip(np.asarray(y_prob, dtype=float).ravel(), 1e-15, 1.0 - 1e-15)
    if yt.shape[0] != yp.shape[0] or yt.shape[0] == 0:
        raise ValueError("y_true and y_prob must be non-empty arrays of equal length")
    return yt, yp


def compute_binary_metrics(y_true: Any, y_prob: Any) -> dict[str, float]:
    """Compute ROC-AUC, PR-AUC, Brier score, and log-loss."""
    yt, yp = _as_1d_arrays(y_true, y_prob)
    return {
        "roc_auc": float(roc_auc_score(yt, yp)),
        "pr_auc": float(average_precision_score(yt, yp)),
        "brier_score": float(brier_score_loss(yt, yp)),
        "log_loss": float(log_loss(yt, yp, labels=[0, 1])),
    }


def compute_calibration_curve(
    y_true: Any,
    y_prob: Any,
    *,
    n_bins: int = 10,
) -> dict[str, list[float] | list[int]]:
    """Compute uniform-width calibration curve bins and counts."""
    yt, yp = _as_1d_arrays(y_true, y_prob)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    prob_pred: list[float] = []
    prob_true: list[float] = []
    bin_counts: list[int] = []
    bin_lowers: list[float] = []
    bin_uppers: list[float] = []

    for idx in range(n_bins):
        lo = float(edges[idx])
        hi = float(edges[idx + 1])
        if idx == n_bins - 1:
            mask = (yp >= lo) & (yp <= hi)
        else:
            mask = (yp >= lo) & (yp < hi)
        count = int(np.sum(mask))
        if count > 0:
            prob_pred.append(float(np.mean(yp[mask])))
            prob_true.append(float(np.mean(yt[mask])))
            bin_counts.append(count)
            bin_lowers.append(round(lo, 4))
            bin_uppers.append(round(hi, 4))

    return {
        "prob_pred": prob_pred,
        "prob_true": prob_true,
        "bin_counts": bin_counts,
        "bin_lowers": bin_lowers,
        "bin_uppers": bin_uppers,
    }


def compute_ece(y_true: Any, y_prob: Any, *, n_bins: int = 10) -> float:
    """Compute Expected Calibration Error using uniform probability bins."""
    yt, yp = _as_1d_arrays(y_true, y_prob)
    curve = compute_calibration_curve(yt, yp, n_bins=n_bins)
    total = float(len(yt))
    ece = 0.0
    for p_pred, p_true, count in zip(
        curve["prob_pred"],
        curve["prob_true"],
        curve["bin_counts"],
        strict=True,
    ):
        ece += (int(count) / total) * abs(float(p_true) - float(p_pred))
    return float(ece)


def compute_top_k_metrics(y_true: Any, y_prob: Any) -> dict[str, float]:
    """Compute top-decile lift and recall at top 10% and top 20%."""
    yt, yp = _as_1d_arrays(y_true, y_prob)
    order = np.argsort(-yp, kind="mergesort")
    y_sorted = yt[order]
    n = len(yt)
    base_rate = float(np.mean(yt))
    total_positives = int(np.sum(yt))

    k10 = max(1, int(round(0.10 * n)))
    k20 = max(1, int(round(0.20 * n)))

    top10_pos = int(np.sum(y_sorted[:k10]))
    top20_pos = int(np.sum(y_sorted[:k20]))
    top10_rate = top10_pos / float(k10)

    return {
        "top_decile_lift": float(top10_rate / base_rate) if base_rate > 0.0 else 0.0,
        "recall_at_top_10_pct": (
            float(top10_pos / total_positives) if total_positives > 0 else 0.0
        ),
        "recall_at_top_20_pct": (
            float(top20_pos / total_positives) if total_positives > 0 else 0.0
        ),
    }


def compute_cost_analysis(
    y_true: Any,
    y_prob: Any,
    *,
    fp_cost: float = 1.0,
    fn_cost: float = 5.0,
    thresholds: list[float] | None = None,
) -> dict[str, Any]:
    """Evaluate classification cost across thresholds with configurable FP/FN costs."""
    yt, yp = _as_1d_arrays(y_true, y_prob)
    if fp_cost < 0 or fn_cost < 0:
        raise ValueError("fp_cost and fn_cost must be nonnegative")

    grid = thresholds if thresholds is not None else [round(0.05 * i, 2) for i in range(1, 20)]
    rows: list[dict[str, float | int]] = []
    n = len(yt)

    for thresh in grid:
        pred = (yp >= float(thresh)).astype(int)
        tp = int(np.sum((pred == 1) & (yt == 1)))
        fp = int(np.sum((pred == 1) & (yt == 0)))
        tn = int(np.sum((pred == 0) & (yt == 0)))
        fn = int(np.sum((pred == 0) & (yt == 1)))
        total_cost = float(fp * fp_cost + fn * fn_cost)
        precision = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        recall = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
        rows.append(
            {
                "threshold": float(thresh),
                "tp": tp,
                "fp": fp,
                "tn": tn,
                "fn": fn,
                "total_cost": total_cost,
                "cost_per_customer": total_cost / float(n),
                "precision": precision,
                "recall": recall,
            }
        )

    best = min(rows, key=lambda r: (float(r["total_cost"]), float(r["threshold"])))
    return {
        "fp_cost": float(fp_cost),
        "fn_cost": float(fn_cost),
        "optimal_threshold": float(best["threshold"]),
        "min_total_cost": float(best["total_cost"]),
        "min_cost_per_customer": float(best["cost_per_customer"]),
        "curve": rows,
    }


def evaluate_predictions(
    y_true: Any,
    y_prob: Any,
    *,
    fp_cost: float = 1.0,
    fn_cost: float = 5.0,
) -> dict[str, Any]:
    """Compute the full V1 metric suite for binary probability predictions."""
    metrics: dict[str, Any] = {}
    metrics.update(compute_binary_metrics(y_true, y_prob))
    metrics["ece"] = compute_ece(y_true, y_prob)
    metrics.update(compute_top_k_metrics(y_true, y_prob))
    metrics["calibration_curve"] = compute_calibration_curve(y_true, y_prob)
    metrics["cost_analysis"] = compute_cost_analysis(
        y_true, y_prob, fp_cost=fp_cost, fn_cost=fn_cost
    )
    return metrics


def summarize_cv_folds(fold_metrics: list[dict[str, float]]) -> dict[str, dict[str, float]]:
    """Compute mean and sample/population std across CV fold metric dictionaries."""
    if not fold_metrics:
        raise ValueError("fold_metrics must not be empty")
    keys = list(fold_metrics[0].keys())
    summary: dict[str, dict[str, float]] = {}
    for key in keys:
        vals = np.asarray([float(m[key]) for m in fold_metrics], dtype=float)
        summary[key] = {
            "mean": float(np.mean(vals)),
            "std": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0,
        }
    return summary


def logit_from_prob(prob: float) -> float:
    """Convert a scalar probability into clipped log-odds."""
    p = min(max(float(prob), 1e-12), 1.0 - 1e-12)
    return float(math.log(p / (1.0 - p)))
