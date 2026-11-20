"""Benchmark the active model with the same inference functions used by the API and worker."""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from churnbrief_ml.bundle import sha256_file
from churnbrief_ml.schema import read_csv_strings
from churnbrief_ml.validation import validate_csv_file

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.core.config import get_settings  # noqa: E402
from app.ml_runtime.loader import load_model_bundle  # noqa: E402
from app.ml_runtime.predictor import predict  # noqa: E402
from app.ml_runtime.shap_service import full_explanation, top_factors  # noqa: E402
from app.workers.tasks import CHUNK_SIZE  # noqa: E402

DEFAULT_CSV = ROOT / "ml" / "data" / "raw" / "WA_Fn-UseC_-Telco-Customer-Churn.csv"


def hardware() -> dict[str, object]:
    result: dict[str, object] = {
        "os": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
    }
    if os.name == "nt":
        query = """
        $cpus = Get-CimInstance Win32_Processor
        $memory = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
        @{
          cpu = ($cpus.Name -join ', ')
          cores = ($cpus.NumberOfCores | Measure-Object -Sum).Sum
          memory_gib = [Math]::Round($memory / 1GB, 1)
        } | ConvertTo-Json -Compress
        """
        result.update(
            json.loads(
                subprocess.check_output(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query],
                    text=True,
                )
            )
        )
    return result


def timed_ms(operation: Callable[[], object]) -> float:
    start = perf_counter_ns()
    operation()
    return (perf_counter_ns() - start) / 1_000_000


def percentiles(samples: list[float]) -> dict[str, float]:
    p50, p95 = np.percentile(samples, (50, 95))
    return {"p50_ms": round(float(p50), 3), "p95_ms": round(float(p95), 3)}


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("Use a positive integer.")
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--iterations", type=positive_int, default=100)
    parser.add_argument("--batch-runs", type=positive_int, default=5)
    args = parser.parse_args()

    if not args.csv.is_file():
        parser.error(f"CSV not found at {args.csv}. See the README for dataset setup.")
    validation = validate_csv_file(args.csv)
    if not validation.is_valid:
        parser.error(f"CSV failed validation ({validation.total_errors} errors).")
    settings = get_settings()
    bundle = load_model_bundle(
        models_dir=settings.resolved_model_dir, expected_version=settings.expected_model_version
    )
    rows = read_csv_strings(args.csv)
    single_rows = [rows.iloc[[idx % len(rows)]] for idx in range(args.iterations)]
    chunks = [rows.iloc[idx : idx + CHUNK_SIZE] for idx in range(0, len(rows), CHUNK_SIZE)]

    def score_batch() -> None:
        for chunk in chunks:
            predict(bundle, chunk)
            top_factors(bundle, chunk)

    for sample in single_rows[:5]:
        predict(bundle, sample)
        full_explanation(bundle, sample)
    prediction_ms = [timed_ms(partial(predict, bundle, row)) for row in single_rows]
    explanation_ms = [timed_ms(partial(full_explanation, bundle, row)) for row in single_rows]
    score_batch()
    batch_ms = [timed_ms(score_batch) for _ in range(args.batch_runs)]
    batch_percentiles = percentiles(batch_ms)

    print(
        json.dumps(
            {
                "hardware": hardware(),
                "model": {"version": bundle.version, "family": bundle.model_family},
                "dataset": {
                    "filename": args.csv.name,
                    "sha256": sha256_file(args.csv),
                    "rows": len(rows),
                },
                "single_prediction": {"samples": len(prediction_ms), **percentiles(prediction_ms)},
                "single_explanation": {
                    "samples": len(explanation_ms),
                    **percentiles(explanation_ms),
                },
                "batch_prediction_and_top_five_shap": {
                    "runs": len(batch_ms),
                    "chunk_rows": CHUNK_SIZE,
                    **batch_percentiles,
                    "median_rows_per_second": round(len(rows) * 1000 / float(np.median(batch_ms))),
                },
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
