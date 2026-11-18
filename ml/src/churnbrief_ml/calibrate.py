"""Raw-score (log-odds) calibration and nested calibration method selection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.model_selection import StratifiedKFold

CalibrationMethod = Literal["sigmoid", "isotonic"]

# Isotonic must beat sigmoid on BOTH metrics beyond these tolerances; otherwise default to sigmoid.
MIN_LOG_LOSS_GAIN = 0.002
MIN_BRIER_GAIN = 0.0005


def sigmoid_probs(raw_scores: Any) -> np.ndarray:
    """Convert raw log-odds scores to uncalibrated probabilities."""
    raw = np.clip(np.asarray(raw_scores, dtype=float).ravel(), -50.0, 50.0)
    return 1.0 / (1.0 + np.exp(-raw))


class RawScoreCalibrator:
    """Single-input calibrator operating strictly on raw log-odds scores."""

    def __init__(self, method: CalibrationMethod = "sigmoid") -> None:
        if method not in ("sigmoid", "isotonic"):
            raise ValueError(f"Unsupported calibration method: {method!r}")
        self.method: CalibrationMethod = method
        self._estimator: LogisticRegression | IsotonicRegression | None = None

    def fit(self, raw_scores: Any, y_true: Any) -> RawScoreCalibrator:
        raw = np.asarray(raw_scores, dtype=float).ravel()
        yt = np.asarray(y_true, dtype=int).ravel()
        if self.method == "sigmoid":
            est = LogisticRegression(C=1e6, l1_ratio=0.0, max_iter=1000)
            est.fit(raw.reshape(-1, 1), yt)
            self._estimator = est
        else:
            est = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
            est.fit(raw, yt)
            self._estimator = est
        return self

    def predict_proba(self, raw_scores: Any) -> np.ndarray:
        if self._estimator is None:
            raise RuntimeError("Calibrator must be fitted before predict_proba")
        raw = np.asarray(raw_scores, dtype=float).ravel()
        if isinstance(self._estimator, LogisticRegression):
            probs = self._estimator.predict_proba(raw.reshape(-1, 1))[:, 1]
        else:
            probs = self._estimator.predict(raw)
        return np.clip(np.asarray(probs, dtype=float), 0.0, 1.0)


@dataclass(frozen=True, slots=True)
class CalibrationSelectionResult:
    """Outcome and audit trail for nested calibration method selection."""

    selected_method: CalibrationMethod
    n_splits: int
    seed: int
    sigmoid_mean_log_loss: float
    isotonic_mean_log_loss: float
    sigmoid_mean_brier: float
    isotonic_mean_brier: float
    selection_rule: str
    reason: str
    fold_results: list[dict[str, float | int]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_method": self.selected_method,
            "n_splits": self.n_splits,
            "seed": self.seed,
            "sigmoid_mean_log_loss": self.sigmoid_mean_log_loss,
            "isotonic_mean_log_loss": self.isotonic_mean_log_loss,
            "sigmoid_mean_brier": self.sigmoid_mean_brier,
            "isotonic_mean_brier": self.isotonic_mean_brier,
            "selection_rule": self.selection_rule,
            "reason": self.reason,
            "fold_results": self.fold_results,
        }


def select_calibration_method(
    oof_raw_scores: Any,
    y_dev: Any,
    *,
    n_splits: int = 5,
    seed: int = 42,
) -> CalibrationSelectionResult:
    """Compare sigmoid vs isotonic on disjoint inner CV folds of OOF raw scores."""
    raw = np.asarray(oof_raw_scores, dtype=float).ravel()
    yt = np.asarray(y_dev, dtype=int).ravel()
    inner_seed = seed + 100
    splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=inner_seed)

    fold_results: list[dict[str, float | int]] = []
    for fold_idx, (cal_idx, val_idx) in enumerate(splitter.split(raw.reshape(-1, 1), yt), start=1):
        sig = RawScoreCalibrator("sigmoid").fit(raw[cal_idx], yt[cal_idx])
        iso = RawScoreCalibrator("isotonic").fit(raw[cal_idx], yt[cal_idx])

        p_sig = np.clip(sig.predict_proba(raw[val_idx]), 1e-15, 1.0 - 1e-15)
        p_iso = np.clip(iso.predict_proba(raw[val_idx]), 1e-15, 1.0 - 1e-15)

        fold_results.append(
            {
                "fold": fold_idx,
                "sigmoid_log_loss": float(log_loss(yt[val_idx], p_sig, labels=[0, 1])),
                "isotonic_log_loss": float(log_loss(yt[val_idx], p_iso, labels=[0, 1])),
                "sigmoid_brier": float(brier_score_loss(yt[val_idx], p_sig)),
                "isotonic_brier": float(brier_score_loss(yt[val_idx], p_iso)),
            }
        )

    sig_ll = float(np.mean([float(r["sigmoid_log_loss"]) for r in fold_results]))
    iso_ll = float(np.mean([float(r["isotonic_log_loss"]) for r in fold_results]))
    sig_brier = float(np.mean([float(r["sigmoid_brier"]) for r in fold_results]))
    iso_brier = float(np.mean([float(r["isotonic_brier"]) for r in fold_results]))

    ll_gain = sig_ll - iso_ll
    brier_gain = sig_brier - iso_brier

    rule = (
        f"Select isotonic only if mean log_loss improves by > {MIN_LOG_LOSS_GAIN} "
        f"AND mean brier_score improves by > {MIN_BRIER_GAIN}; otherwise default to sigmoid."
    )
    if ll_gain > MIN_LOG_LOSS_GAIN and brier_gain > MIN_BRIER_GAIN:
        selected: CalibrationMethod = "isotonic"
        reason = (
            f"Isotonic improved inner-CV log_loss by {ll_gain:.5f} and Brier by "
            f"{brier_gain:.5f}, exceeding selection thresholds."
        )
    else:
        selected = "sigmoid"
        reason = (
            f"Comparison inconclusive or favorable to sigmoid (log_loss gain={ll_gain:.5f}, "
            f"Brier gain={brier_gain:.5f}); defaulting to sigmoid for small-dataset stability."
        )

    return CalibrationSelectionResult(
        selected_method=selected,
        n_splits=n_splits,
        seed=inner_seed,
        sigmoid_mean_log_loss=sig_ll,
        isotonic_mean_log_loss=iso_ll,
        sigmoid_mean_brier=sig_brier,
        isotonic_mean_brier=iso_brier,
        selection_rule=rule,
        reason=reason,
        fold_results=fold_results,
    )
