"""Training, repeated CV comparison, calibration, test evaluation, and bundle export."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import joblib
import mlflow
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from churnbrief_ml.bundle import (
    assert_test_not_evaluated,
    build_and_verify_manifest,
    compute_feature_schema_hash,
    write_test_evaluated_marker,
)
from churnbrief_ml.calibrate import RawScoreCalibrator, select_calibration_method, sigmoid_probs
from churnbrief_ml.cleaning import clean_dataframe
from churnbrief_ml.evaluate import (
    compute_binary_metrics,
    evaluate_predictions,
    logit_from_prob,
    summarize_cv_folds,
)
from churnbrief_ml.explain import CatBoostExplainer, LogisticExplainer, compute_global_importance
from churnbrief_ml.features import (
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    NUMERIC_FEATURES,
    build_features,
)
from churnbrief_ml.schema import read_csv_strings
from churnbrief_ml.split import DEFAULT_SEED, make_stratified_split, sha256_file
from churnbrief_ml.validation import validate_csv_file

# Prefer Logistic Regression unless CatBoost beats repeated-CV PR-AUC without calibration harm.
MIN_CB_PR_AUC_GAIN = 0.005
MAX_CB_BRIER_DEGRADATION = 0.003
MAX_CB_LOG_LOSS_DEGRADATION = 0.010


def build_logistic_pipeline(*, c_value: float = 1.0, seed: int = DEFAULT_SEED) -> Pipeline:
    """Create the L2-regularized Logistic Regression preprocessing and model pipeline."""
    preprocessor = ColumnTransformer(
        transformers=[
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                list(CATEGORICAL_FEATURES),
            ),
            ("num", StandardScaler(), list(NUMERIC_FEATURES)),
        ],
        remainder="drop",
    )
    classifier = LogisticRegression(
        C=c_value,
        l1_ratio=0.0,
        max_iter=1000,
        random_state=seed,
    )
    return Pipeline(steps=[("preprocessor", preprocessor), ("classifier", classifier)])


def _sample_catboost_configs(n_trials: int, seed: int) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    depths = [3, 4, 5, 6]
    lrs = [0.02, 0.03, 0.05, 0.08, 0.12]
    l2_regs = [1.0, 3.0, 5.0, 10.0, 15.0]
    subsamples = [0.75, 0.85, 1.0]
    random_strengths = [0.5, 1.0, 2.0]

    configs: list[dict[str, Any]] = []
    for idx in range(n_trials):
        configs.append(
            {
                "depth": int(rng.choice(depths)),
                "learning_rate": float(rng.choice(lrs)),
                "l2_leaf_reg": float(rng.choice(l2_regs)),
                "subsample": float(rng.choice(subsamples)),
                "random_strength": float(rng.choice(random_strengths)),
                "iterations": 500,
                "early_stopping_rounds": 30,
                "random_seed": seed + idx,
            }
        )
    return configs


def _tune_logistic_c(
    X_dev: pd.DataFrame,
    y_dev: np.ndarray,
    *,
    n_splits: int,
    seed: int,
) -> float:
    splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    best_c = 1.0
    best_pr_auc = -1.0
    for c_val in (0.05, 0.1, 0.5, 1.0, 5.0, 10.0):
        fold_scores: list[float] = []
        for tr_idx, va_idx in splitter.split(X_dev, y_dev):
            pipe = build_logistic_pipeline(c_value=c_val, seed=seed)
            pipe.fit(X_dev.iloc[tr_idx], y_dev[tr_idx])
            probs = pipe.predict_proba(X_dev.iloc[va_idx])[:, 1]
            fold_scores.append(compute_binary_metrics(y_dev[va_idx], probs)["pr_auc"])
        mean_score = float(np.mean(fold_scores))
        if mean_score > best_pr_auc:
            best_pr_auc = mean_score
            best_c = c_val
    return best_c


def _tune_catboost(
    X_dev: pd.DataFrame,
    y_dev: np.ndarray,
    *,
    n_trials: int,
    n_splits: int,
    seed: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    folds = list(splitter.split(X_dev, y_dev))
    configs = _sample_catboost_configs(n_trials=n_trials, seed=seed)

    trials_summary: list[dict[str, Any]] = []
    best_cfg = configs[0]
    best_score = -1.0

    for trial_idx, cfg in enumerate(configs, start=1):
        fold_pr: list[float] = []
        fold_ll: list[float] = []
        best_iters: list[int] = []
        for tr_idx, va_idx in folds:
            tr_pool = Pool(
                X_dev.iloc[tr_idx], y_dev[tr_idx], cat_features=list(CATEGORICAL_FEATURES)
            )
            va_pool = Pool(
                X_dev.iloc[va_idx], y_dev[va_idx], cat_features=list(CATEGORICAL_FEATURES)
            )
            model = CatBoostClassifier(
                depth=cfg["depth"],
                learning_rate=cfg["learning_rate"],
                l2_leaf_reg=cfg["l2_leaf_reg"],
                subsample=cfg["subsample"],
                random_strength=cfg["random_strength"],
                iterations=cfg["iterations"],
                max_ctr_complexity=2,
                one_hot_max_size=10,
                allow_writing_files=False,
                random_seed=cfg["random_seed"],
                verbose=0,
            )
            model.fit(tr_pool, eval_set=va_pool, early_stopping_rounds=cfg["early_stopping_rounds"])
            probs = model.predict_proba(va_pool)[:, 1]
            m = compute_binary_metrics(y_dev[va_idx], probs)
            fold_pr.append(m["pr_auc"])
            fold_ll.append(m["log_loss"])
            best_iters.append(max(20, int(model.get_best_iteration() or cfg["iterations"])))

        mean_pr = float(np.mean(fold_pr))
        mean_ll = float(np.mean(fold_ll))
        median_iter = int(np.median(best_iters))
        record = {
            "trial": trial_idx,
            "mean_pr_auc": mean_pr,
            "mean_log_loss": mean_ll,
            "median_best_iteration": median_iter,
            **cfg,
        }
        trials_summary.append(record)
        if mean_pr > best_score:
            best_score = mean_pr
            best_cfg = {**cfg, "iterations": median_iter}
        if trial_idx % 10 == 0 or trial_idx == len(configs):
            print(
                f"CatBoost tuning progress: {trial_idx}/{len(configs)} "
                f"(best CV PR-AUC={best_score:.4f})",
                flush=True,
            )

    return best_cfg, trials_summary


def _evaluate_repeated_cv(
    X_dev: pd.DataFrame,
    y_dev: np.ndarray,
    *,
    lr_c: float,
    cb_cfg: dict[str, Any],
    cv_folds: int,
    cv_repeats: int,
    seed: int,
) -> dict[str, dict[str, Any]]:
    rskf = RepeatedStratifiedKFold(n_splits=cv_folds, n_repeats=cv_repeats, random_state=seed)
    splits = list(rskf.split(X_dev, y_dev))

    results: dict[str, dict[str, Any]] = {}
    for family in ("dummy", "logistic_regression", "catboost"):
        fold_rows: list[dict[str, float]] = []
        infer_ms: list[float] = []
        for tr_idx, va_idx in splits:
            X_tr, y_tr = X_dev.iloc[tr_idx], y_dev[tr_idx]
            X_va, y_va = X_dev.iloc[va_idx], y_dev[va_idx]

            if family == "dummy":
                clf = DummyClassifier(strategy="prior")
                clf.fit(X_tr, y_tr)
                t0 = time.perf_counter()
                probs = clf.predict_proba(X_va)[:, 1]
                infer_ms.append((time.perf_counter() - t0) * 1000.0)
            elif family == "logistic_regression":
                pipe = build_logistic_pipeline(c_value=lr_c, seed=seed)
                pipe.fit(X_tr, y_tr)
                t0 = time.perf_counter()
                probs = pipe.predict_proba(X_va)[:, 1]
                infer_ms.append((time.perf_counter() - t0) * 1000.0)
            else:
                tr_pool = Pool(X_tr, y_tr, cat_features=list(CATEGORICAL_FEATURES))
                va_pool = Pool(X_va, y_va, cat_features=list(CATEGORICAL_FEATURES))
                cb = CatBoostClassifier(
                    depth=cb_cfg["depth"],
                    learning_rate=cb_cfg["learning_rate"],
                    l2_leaf_reg=cb_cfg["l2_leaf_reg"],
                    subsample=cb_cfg["subsample"],
                    random_strength=cb_cfg["random_strength"],
                    iterations=cb_cfg["iterations"],
                    max_ctr_complexity=2,
                    one_hot_max_size=10,
                    allow_writing_files=False,
                    random_seed=seed,
                    verbose=0,
                )
                cb.fit(tr_pool)
                t0 = time.perf_counter()
                probs = cb.predict_proba(va_pool)[:, 1]
                infer_ms.append((time.perf_counter() - t0) * 1000.0)

            fold_rows.append(compute_binary_metrics(y_va, probs))

        results[family] = {
            "fold_metrics": fold_rows,
            "summary": summarize_cv_folds(fold_rows),
            "mean_inference_ms": float(np.mean(infer_ms)),
            "std_inference_ms": float(np.std(infer_ms, ddof=1)) if len(infer_ms) > 1 else 0.0,
        }
    return results


def select_winner(cv_results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Apply DESIGN 3.3 selection rule between Logistic Regression and CatBoost."""
    lr_sum = cv_results["logistic_regression"]["summary"]
    cb_sum = cv_results["catboost"]["summary"]

    pr_gain = cb_sum["pr_auc"]["mean"] - lr_sum["pr_auc"]["mean"]
    brier_delta = cb_sum["brier_score"]["mean"] - lr_sum["brier_score"]["mean"]
    ll_delta = cb_sum["log_loss"]["mean"] - lr_sum["log_loss"]["mean"]

    cb_wins = (
        pr_gain >= MIN_CB_PR_AUC_GAIN
        and brier_delta <= MAX_CB_BRIER_DEGRADATION
        and ll_delta <= MAX_CB_LOG_LOSS_DEGRADATION
    )
    selected_family = "catboost" if cb_wins else "logistic_regression"

    rationale = (
        f"Repeated CV PR-AUC delta (CatBoost - LR) = {pr_gain:+.5f} "
        f"(LR={lr_sum['pr_auc']['mean']:.5f}±{lr_sum['pr_auc']['std']:.5f}, "
        f"CB={cb_sum['pr_auc']['mean']:.5f}±{cb_sum['pr_auc']['std']:.5f}); "
        f"Brier delta = {brier_delta:+.5f}; log-loss delta = {ll_delta:+.5f}; "
        f"mean fold inference ms LR={cv_results['logistic_regression']['mean_inference_ms']:.2f} "
        f"vs CB={cv_results['catboost']['mean_inference_ms']:.2f}. "
    )
    if cb_wins:
        rationale += (
            "Selected CatBoost because repeated-CV PR-AUC gain met threshold without "
            "unacceptable Brier or log-loss calibration degradation."
        )
    else:
        rationale += (
            "Selected Logistic Regression baseline because CatBoost did not achieve a "
            "convincing repeated-CV PR-AUC improvement without calibration degradation."
        )

    return {
        "selected_family": selected_family,
        "pr_auc_delta": float(pr_gain),
        "brier_delta": float(brier_delta),
        "log_loss_delta": float(ll_delta),
        "rationale": rationale,
    }


def _compute_oof_raw_scores(
    X_dev: pd.DataFrame,
    y_dev: np.ndarray,
    *,
    family: str,
    lr_c: float,
    cb_cfg: dict[str, Any],
    n_splits: int,
    seed: int,
) -> np.ndarray:
    splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    oof_raw = np.zeros(len(X_dev), dtype=float)
    for tr_idx, va_idx in splitter.split(X_dev, y_dev):
        X_tr, y_tr = X_dev.iloc[tr_idx], y_dev[tr_idx]
        X_va = X_dev.iloc[va_idx]
        if family == "logistic_regression":
            pipe = build_logistic_pipeline(c_value=lr_c, seed=seed)
            pipe.fit(X_tr, y_tr)
            oof_raw[va_idx] = pipe.decision_function(X_va)
        else:
            tr_pool = Pool(X_tr, y_tr, cat_features=list(CATEGORICAL_FEATURES))
            va_pool = Pool(X_va, cat_features=list(CATEGORICAL_FEATURES))
            cb = CatBoostClassifier(
                depth=cb_cfg["depth"],
                learning_rate=cb_cfg["learning_rate"],
                l2_leaf_reg=cb_cfg["l2_leaf_reg"],
                subsample=cb_cfg["subsample"],
                random_strength=cb_cfg["random_strength"],
                iterations=cb_cfg["iterations"],
                max_ctr_complexity=2,
                one_hot_max_size=10,
                allow_writing_files=False,
                random_seed=seed,
                verbose=0,
            )
            cb.fit(tr_pool)
            oof_raw[va_idx] = cb.predict(va_pool, prediction_type="RawFormulaVal")
    return oof_raw


def _compute_reference_stats(X_dev: pd.DataFrame) -> dict[str, Any]:
    numeric_stats: dict[str, dict[str, float]] = {}
    for col in NUMERIC_FEATURES:
        series = X_dev[col].astype(float)
        numeric_stats[col] = {
            "mean": float(series.mean()),
            "std": float(series.std(ddof=1)) if len(series) > 1 else 0.0,
            "min": float(series.min()),
            "p25": float(series.quantile(0.25)),
            "p50": float(series.quantile(0.50)),
            "p75": float(series.quantile(0.75)),
            "max": float(series.max()),
        }

    categorical_stats: dict[str, dict[str, float]] = {}
    for col in CATEGORICAL_FEATURES:
        probs = X_dev[col].astype(str).value_counts(normalize=True).to_dict()
        categorical_stats[col] = {str(k): float(v) for k, v in sorted(probs.items())}

    return {
        "n_dev_rows": int(len(X_dev)),
        "numeric": numeric_stats,
        "categorical": categorical_stats,
    }


def _render_model_report(
    *,
    version: str,
    selection: dict[str, Any],
    cv_results: dict[str, dict[str, Any]],
    cal_selection: dict[str, Any],
    test_uncalibrated: dict[str, Any],
    test_calibrated: dict[str, Any],
    global_shap: list[dict[str, Any]],
    data_sha256: str,
    split_hash: str,
    mlflow_run_id: str,
) -> str:
    def _fmt_cv(family: str) -> str:
        s = cv_results[family]["summary"]
        return (
            f"| {family} | {s['roc_auc']['mean']:.4f} ± {s['roc_auc']['std']:.4f} | "
            f"{s['pr_auc']['mean']:.4f} ± {s['pr_auc']['std']:.4f} | "
            f"{s['brier_score']['mean']:.4f} ± {s['brier_score']['std']:.4f} | "
            f"{s['log_loss']['mean']:.4f} ± {s['log_loss']['std']:.4f} | "
            f"{cv_results[family]['mean_inference_ms']:.2f} ms |"
        )

    top_feats = "\n".join(
        f"| {idx} | `{row['feature']}` | {row['mean_abs_shap']:.4f} | {row['mean_shap']:+.4f} |"
        for idx, row in enumerate(global_shap[:10], start=1)
    )

    cost = test_calibrated["cost_analysis"]
    sig_ll = cal_selection["sigmoid_mean_log_loss"]
    sig_br = cal_selection["sigmoid_mean_brier"]
    iso_ll = cal_selection["isotonic_mean_log_loss"]
    iso_br = cal_selection["isotonic_mean_brier"]

    return "\n".join(
        [
            f"# ChurnBrief Model Report ({version})",
            "",
            f"- **Selected model family:** `{selection['selected_family']}`",
            (
                f"- **Calibration method:** `{cal_selection['selected_method']}` "
                "(input: `raw_log_odds`)"
            ),
            f"- **Dataset SHA-256:** `{data_sha256}`",
            f"- **Split SHA-256:** `{split_hash}`",
            f"- **MLflow run ID:** `{mlflow_run_id}`",
            "",
            "## 1. Repeated Stratified CV Comparison (Development Split Only)",
            "",
            "| Model | ROC-AUC | PR-AUC | Brier Score | Log-Loss | Mean Fold Inference |",
            "|---|---|---|---|---|---|",
            _fmt_cv("dummy"),
            _fmt_cv("logistic_regression"),
            _fmt_cv("catboost"),
            "",
            f"**Selection rationale:** {selection['rationale']}",
            "",
            "## 2. Nested Calibration Method Selection (Development OOF Raw Scores)",
            "",
            f"- **Rule:** {cal_selection['selection_rule']}",
            f"- **Result:** {cal_selection['reason']}",
            f"- **Sigmoid inner-CV mean:** log-loss={sig_ll:.5f}, Brier={sig_br:.5f}",
            f"- **Isotonic inner-CV mean:** log-loss={iso_ll:.5f}, Brier={iso_br:.5f}",
            "",
            "## 3. Untouched Test Split Evaluation (Evaluated Once)",
            "",
            (
                "| Metric | Uncalibrated `sigmoid(raw)` | "
                f"Calibrated (`{cal_selection['selected_method']}`) |"
            ),
            "|---|---:|---:|",
            (
                f"| ROC-AUC | {test_uncalibrated['roc_auc']:.5f} | "
                f"{test_calibrated['roc_auc']:.5f} |"
            ),
            (
                f"| PR-AUC | {test_uncalibrated['pr_auc']:.5f} | "
                f"{test_calibrated['pr_auc']:.5f} |"
            ),
            (
                f"| Brier Score | {test_uncalibrated['brier_score']:.5f} | "
                f"{test_calibrated['brier_score']:.5f} |"
            ),
            (
                f"| Log-Loss | {test_uncalibrated['log_loss']:.5f} | "
                f"{test_calibrated['log_loss']:.5f} |"
            ),
            (
                f"| ECE (10 bins) | {test_uncalibrated['ece']:.5f} | "
                f"{test_calibrated['ece']:.5f} |"
            ),
            (
                f"| Top-Decile Lift | {test_uncalibrated['top_decile_lift']:.3f} | "
                f"{test_calibrated['top_decile_lift']:.3f} |"
            ),
            (
                "| Recall @ Top 10% | "
                f"{test_uncalibrated['recall_at_top_10_pct']:.4f} | "
                f"{test_calibrated['recall_at_top_10_pct']:.4f} |"
            ),
            (
                "| Recall @ Top 20% | "
                f"{test_uncalibrated['recall_at_top_20_pct']:.4f} | "
                f"{test_calibrated['recall_at_top_20_pct']:.4f} |"
            ),
            "",
            (
                f"Default cost analysis (`fp_cost=1.0`, `fn_cost=5.0`): optimal calibrated "
                f"threshold = **{cost['optimal_threshold']:.2f}** "
                f"(min total cost = {cost['min_total_cost']:.2f})."
            ),
            "",
            "## 4. Top 10 Global Feature Importances (Raw Log-Odds Space, Development Split)",
            "",
            "| Rank | Feature | Mean |SHAP| | Mean SHAP |",
            "|---:|---|---:|---:|",
            top_feats,
            "",
            "## 5. Known Limitations",
            "",
            (
                "- Built on a single static snapshot (7,043 rows in the classic IBM Telco "
                "benchmark) with no timestamps; evaluation uses a random stratified 80/20 "
                "split, not temporal validation."
            ),
            (
                "- Predicted probabilities estimate observational churn risk on this "
                "benchmark and **do not** estimate causal treatment effects of retention offers."
            ),
            (
                "- SHAP values explain contributions to the raw model score (log-odds), "
                "not percentage-point changes in calibrated probability."
            ),
            "",
        ]
    )


def run_training(
    *,
    csv_path: Path,
    version: str,
    models_dir: Path,
    report_path: Path,
    n_trials: int = 30,
    cv_folds: int = 5,
    cv_repeats: int = 3,
    seed: int = DEFAULT_SEED,
    enable_mlflow: bool = True,
) -> Path:
    """Execute the full P2 training, calibration, once-only test eval, and bundle export."""
    bundle_dir = Path(models_dir) / "versions" / version
    assert_test_not_evaluated(bundle_dir)

    validation = validate_csv_file(csv_path)
    if not validation.is_valid:
        raise ValueError(f"Dataset validation failed with {validation.total_errors} errors")

    data_sha = sha256_file(csv_path)
    raw_df = read_csv_strings(csv_path)
    cleaned_df = clean_dataframe(raw_df)
    split = make_stratified_split(cleaned_df, seed=seed, data_sha256=data_sha)

    dev_df = cleaned_df.iloc[split.train_indices].reset_index(drop=True)
    test_df = cleaned_df.iloc[split.test_indices].reset_index(drop=True)

    X_dev = build_features(dev_df)
    y_dev = dev_df["Churn"].to_numpy(dtype=int)
    X_test = build_features(test_df)
    y_test = test_df["Churn"].to_numpy(dtype=int)

    lr_c = _tune_logistic_c(X_dev, y_dev, n_splits=cv_folds, seed=seed)
    cb_cfg, cb_trials = _tune_catboost(
        X_dev, y_dev, n_trials=n_trials, n_splits=cv_folds, seed=seed
    )
    cv_results = _evaluate_repeated_cv(
        X_dev,
        y_dev,
        lr_c=lr_c,
        cb_cfg=cb_cfg,
        cv_folds=cv_folds,
        cv_repeats=cv_repeats,
        seed=seed,
    )
    selection = select_winner(cv_results)
    selected_family = str(selection["selected_family"])

    oof_raw = _compute_oof_raw_scores(
        X_dev,
        y_dev,
        family=selected_family,
        lr_c=lr_c,
        cb_cfg=cb_cfg,
        n_splits=cv_folds,
        seed=seed,
    )
    cal_selection = select_calibration_method(oof_raw, y_dev, n_splits=cv_folds, seed=seed)
    calibrator = RawScoreCalibrator(method=cal_selection.selected_method).fit(oof_raw, y_dev)

    bundle_dir.mkdir(parents=True, exist_ok=True)
    artifact_filenames = [
        "calibrator.joblib",
        "feature_schema.json",
        "metrics.json",
        "global_shap.json",
        "reference_stats.json",
    ]

    if selected_family == "logistic_regression":
        final_pipe = build_logistic_pipeline(c_value=lr_c, seed=seed)
        final_pipe.fit(X_dev, y_dev)
        explainer = LogisticExplainer.from_pipeline(final_pipe, X_dev)
        dev_contribs, _ = explainer.explain_raw(X_dev)

        model_filename = "model.joblib"
        joblib.dump(
            {"pipeline": final_pipe, "background_mean": explainer.background_mean},
            bundle_dir / model_filename,
        )
        test_raw = final_pipe.decision_function(X_test)
    else:
        dev_pool = Pool(X_dev, y_dev, cat_features=list(CATEGORICAL_FEATURES))
        final_cb = CatBoostClassifier(
            depth=cb_cfg["depth"],
            learning_rate=cb_cfg["learning_rate"],
            l2_leaf_reg=cb_cfg["l2_leaf_reg"],
            subsample=cb_cfg["subsample"],
            random_strength=cb_cfg["random_strength"],
            iterations=cb_cfg["iterations"],
            max_ctr_complexity=2,
            one_hot_max_size=10,
            allow_writing_files=False,
            random_seed=seed,
            verbose=0,
        )
        final_cb.fit(dev_pool)
        explainer_cb = CatBoostExplainer(final_cb)
        dev_contribs, _ = explainer_cb.explain_raw(X_dev)

        model_filename = "model.cbm"
        final_cb.save_model(str(bundle_dir / model_filename))
        test_raw = final_cb.predict(
            Pool(X_test, cat_features=list(CATEGORICAL_FEATURES)),
            prediction_type="RawFormulaVal",
        )

    artifact_filenames.append(model_filename)
    joblib.dump(calibrator, bundle_dir / "calibrator.joblib")

    # Touch the 20% test set strictly once
    write_test_evaluated_marker(bundle_dir, version=version)
    test_probs_uncal = sigmoid_probs(test_raw)
    test_probs_cal = calibrator.predict_proba(test_raw)

    test_uncalibrated = evaluate_predictions(y_test, test_probs_uncal)
    test_calibrated = evaluate_predictions(y_test, test_probs_cal)

    global_shap = compute_global_importance(dev_contribs, FEATURE_COLUMNS)
    reference_stats = _compute_reference_stats(X_dev)

    feature_schema = {
        "feature_columns": list(FEATURE_COLUMNS),
        "categorical_features": list(CATEGORICAL_FEATURES),
        "numeric_features": list(NUMERIC_FEATURES),
        "feature_schema_hash": compute_feature_schema_hash(FEATURE_COLUMNS),
    }
    (bundle_dir / "feature_schema.json").write_text(
        json.dumps(feature_schema, indent=2) + "\n", encoding="utf-8"
    )
    (bundle_dir / "global_shap.json").write_text(
        json.dumps({"features": global_shap}, indent=2) + "\n", encoding="utf-8"
    )
    (bundle_dir / "reference_stats.json").write_text(
        json.dumps(reference_stats, indent=2) + "\n", encoding="utf-8"
    )

    metrics_payload: dict[str, Any] = {
        "version": version,
        "selected_family": selected_family,
        "lr_c": lr_c,
        "catboost_best_params": cb_cfg,
        "catboost_search_trials": cb_trials,
        "cv": {
            family: {
                "summary": data["summary"],
                "mean_inference_ms": data["mean_inference_ms"],
                "std_inference_ms": data["std_inference_ms"],
                "fold_metrics": data["fold_metrics"],
            }
            for family, data in cv_results.items()
        },
        "selection": selection,
        "calibration_selection": cal_selection.to_dict(),
        "test_uncalibrated": test_uncalibrated,
        "test_calibrated": test_calibrated,
        "dummy_prior_logit": logit_from_prob(float(np.mean(y_dev))),
    }
    (bundle_dir / "metrics.json").write_text(
        json.dumps(metrics_payload, indent=2) + "\n", encoding="utf-8"
    )

    mlflow_run_id = "disabled"
    if enable_mlflow:
        tracking_uri = os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment("churnbrief")

        for family in ("dummy", "logistic_regression", "catboost"):
            with mlflow.start_run(run_name=f"{version}-{family}-cv"):
                mlflow.log_param("version", version)
                mlflow.log_param("family", family)
                mlflow.log_param("seed", seed)
                mlflow.log_param("cv_folds", cv_folds)
                mlflow.log_param("cv_repeats", cv_repeats)
                for fold_idx, fm in enumerate(cv_results[family]["fold_metrics"], start=1):
                    for k, v in fm.items():
                        mlflow.log_metric(f"cv_{k}", float(v), step=fold_idx)
                for k, stats in cv_results[family]["summary"].items():
                    mlflow.log_metric(f"cv_{k}_mean", float(stats["mean"]))
                    mlflow.log_metric(f"cv_{k}_std", float(stats["std"]))

        with mlflow.start_run(run_name=f"{version}-final-{selected_family}") as run:
            mlflow_run_id = run.info.run_id
            mlflow.log_params(
                {
                    "version": version,
                    "selected_family": selected_family,
                    "calibration_method": cal_selection.selected_method,
                    "seed": seed,
                    "data_sha256": data_sha,
                    "split_hash": split.split_hash,
                    "lr_c": lr_c,
                    "n_trials": n_trials,
                }
            )
            for k in ("roc_auc", "pr_auc", "brier_score", "log_loss", "ece", "top_decile_lift"):
                mlflow.log_metric(f"test_{k}", float(test_calibrated[k]))

    build_and_verify_manifest(
        bundle_dir=bundle_dir,
        version=version,
        model_family=selected_family,
        model_filename=model_filename,
        artifact_filenames=artifact_filenames,
        feature_columns=FEATURE_COLUMNS,
        data_sha256=data_sha,
        split_hash=split.split_hash,
        seed=seed,
        mlflow_run_id=mlflow_run_id,
        calibration_method=cal_selection.selected_method,
    )

    report_text = _render_model_report(
        version=version,
        selection=selection,
        cv_results=cv_results,
        cal_selection=cal_selection.to_dict(),
        test_uncalibrated=test_uncalibrated,
        test_calibrated=test_calibrated,
        global_shap=global_shap,
        data_sha256=data_sha,
        split_hash=split.split_hash,
        mlflow_run_id=mlflow_run_id,
    )
    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    Path(report_path).write_text(report_text, encoding="utf-8")

    return bundle_dir


def main(argv: list[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description="Train and evaluate ChurnBrief model bundle.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=repo_root / "ml" / "data" / "raw" / "WA_Fn-UseC_-Telco-Customer-Churn.csv",
    )
    parser.add_argument(
        "--version",
        default=os.environ.get("EXPECTED_MODEL_VERSION", "v1"),
    )
    parser.add_argument(
        "--models-dir",
        type=Path,
        default=repo_root / os.environ.get("MODEL_DIR", "models"),
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        default=repo_root / "docs" / "model-report.md",
    )
    parser.add_argument("--n-trials", type=int, default=30)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--no-mlflow", action="store_true")
    args = parser.parse_args(argv)

    bundle_dir = run_training(
        csv_path=args.csv,
        version=args.version,
        models_dir=args.models_dir,
        report_path=args.report_path,
        n_trials=args.n_trials,
        seed=args.seed,
        enable_mlflow=not args.no_mlflow,
    )
    print(f"Model bundle created and verified at {bundle_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
