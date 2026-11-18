# ChurnBrief Model Report (v1)

- **Selected model family:** `catboost`
- **Calibration method:** `sigmoid` (input: `raw_log_odds`)
- **Dataset SHA-256:** `88be4b93fbe0cc83421af1c503794c97c342eca914c1576db7c276e61d61358a`
- **Split SHA-256:** `902c3aa0af603e7619a204c57beada3622ee05c79bb36c62bc5c33c72c76567f`
- **MLflow run ID:** `13ee2da52e844b69a2a603650b0a1478`

## 1. Repeated Stratified CV Comparison (Development Split Only)

| Model | ROC-AUC | PR-AUC | Brier Score | Log-Loss | Mean Fold Inference |
|---|---|---|---|---|---|
| dummy | 0.5000 ± 0.0000 | 0.2654 ± 0.0001 | 0.1949 ± 0.0000 | 0.5786 ± 0.0001 | 0.06 ms |
| logistic_regression | 0.8455 ± 0.0085 | 0.6612 ± 0.0190 | 0.1351 ± 0.0033 | 0.4171 ± 0.0091 | 9.52 ms |
| catboost | 0.8495 ± 0.0083 | 0.6719 ± 0.0224 | 0.1333 ± 0.0032 | 0.4116 ± 0.0089 | 0.79 ms |

**Selection rationale:** Repeated CV PR-AUC delta (CatBoost - LR) = +0.01075 (LR=0.66117±0.01895, CB=0.67192±0.02235); Brier delta = -0.00180; log-loss delta = -0.00549; mean fold inference ms LR=9.52 vs CB=0.79. Selected CatBoost because repeated-CV PR-AUC gain met threshold without unacceptable Brier or log-loss calibration degradation.

## 2. Nested Calibration Method Selection (Development OOF Raw Scores)

- **Rule:** Select isotonic only if mean log_loss improves by > 0.002 AND mean brier_score improves by > 0.0005; otherwise default to sigmoid.
- **Result:** Comparison inconclusive or favorable to sigmoid (log_loss gain=-0.00986, Brier gain=0.00049); defaulting to sigmoid for small-dataset stability.
- **Sigmoid inner-CV mean:** log-loss=0.41095, Brier=0.13313
- **Isotonic inner-CV mean:** log-loss=0.42081, Brier=0.13264

## 3. Untouched Test Split Evaluation (Evaluated Once)

| Metric | Uncalibrated `sigmoid(raw)` | Calibrated (`sigmoid`) |
|---|---:|---:|
| ROC-AUC | 0.84641 | 0.84641 |
| PR-AUC | 0.66460 | 0.66460 |
| Brier Score | 0.13487 | 0.13489 |
| Log-Loss | 0.41395 | 0.41398 |
| ECE (10 bins) | 0.01978 | 0.01685 |
| Top-Decile Lift | 2.859 | 2.859 |
| Recall @ Top 10% | 0.2861 | 0.2861 |
| Recall @ Top 20% | 0.5134 | 0.5134 |

Default cost analysis (`fp_cost=1.0`, `fn_cost=5.0`): optimal calibrated threshold = **0.15** (min total cost = 616.00).

## 4. Top 10 Global Feature Importances (Raw Log-Odds Space, Development Split)

| Rank | Feature | Mean |SHAP| | Mean SHAP |
|---:|---|---:|---:|
| 1 | `Contract` | 0.6281 | -0.0090 |
| 2 | `tenure` | 0.3710 | +0.0054 |
| 3 | `InternetService` | 0.3437 | -0.0043 |
| 4 | `OnlineSecurity` | 0.2469 | +0.0060 |
| 5 | `TotalCharges` | 0.1674 | +0.0022 |
| 6 | `PaymentMethod` | 0.1522 | -0.0051 |
| 7 | `TechSupport` | 0.1447 | -0.0101 |
| 8 | `PaperlessBilling` | 0.1040 | -0.0005 |
| 9 | `StreamingMovies` | 0.1028 | +0.0092 |
| 10 | `StreamingTV` | 0.1026 | -0.0008 |

## 5. Known Limitations

- Built on a single static snapshot (7,043 rows in the classic IBM Telco benchmark) with no timestamps; evaluation uses a random stratified 80/20 split, not temporal validation.
- Predicted probabilities estimate observational churn risk on this benchmark and **do not** estimate causal treatment effects of retention offers.
- SHAP values explain contributions to the raw model score (log-odds), not percentage-point changes in calibrated probability.
