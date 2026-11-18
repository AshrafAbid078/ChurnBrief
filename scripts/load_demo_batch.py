"""Validate, insert, and score the classic IBM Telco demo batch in-process."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.db import init_db  # noqa: E402
from app.ml_runtime.loader import load_model_bundle  # noqa: E402
from app.modules.auth.models import User  # noqa: E402
from app.modules.batches.models import ModelVersion, UploadBatch  # noqa: E402
from app.modules.customers.models import Customer  # noqa: E402
from app.modules.scoring.service import count_batch_predictions, score_batch_chunk  # noqa: E402
from churnbrief_ml.cleaning import clean_dataframe  # noqa: E402
from churnbrief_ml.schema import read_csv_strings  # noqa: E402
from churnbrief_ml.split import sha256_file  # noqa: E402
from churnbrief_ml.validation import validate_csv_file  # noqa: E402

DEFAULT_CSV = REPO_ROOT / "ml" / "data" / "raw" / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
CHUNK_SIZE = 1000


def load_demo_batch(
    *,
    csv_path: Path = DEFAULT_CSV,
    settings: Settings | None = None,
    force: bool = False,
) -> UploadBatch:
    """Validate dataset, create queued batch + customers, and score in chunks of 1,000."""
    cfg = settings or get_settings()
    if not csv_path.is_file():
        raise FileNotFoundError(
            f"Demo dataset not found at {csv_path}. Place the classic Telco CSV there first."
        )

    validation = validate_csv_file(csv_path)
    if not validation.is_valid:
        raise ValueError(f"Demo dataset validation failed with {validation.total_errors} errors")

    file_sha = sha256_file(csv_path)
    cleaned = clean_dataframe(read_csv_strings(csv_path))

    bundle = load_model_bundle(
        models_dir=cfg.resolved_model_dir,
        expected_version=cfg.expected_model_version,
    )

    session_factory = init_db(cfg)
    with session_factory() as db:
        current_mv = db.execute(
            select(ModelVersion).where(ModelVersion.is_current.is_(True))
        ).scalar_one_or_none()
        if current_mv is None or current_mv.version != bundle.version:
            raise RuntimeError(
                "Active DB model_versions row is missing or disagrees with loaded model bundle"
            )

        analyst = db.execute(
            select(User).where(User.email == "analyst@churnbrief.local")
        ).scalar_one_or_none()
        if analyst is None:
            raise RuntimeError(
                "Demo analyst user not found. Run 'python scripts/run.py seed' first."
            )

        if not force:
            existing = db.execute(
                select(UploadBatch)
                .where(
                    UploadBatch.file_sha256 == file_sha,
                    UploadBatch.model_version_id == current_mv.id,
                    UploadBatch.status == "completed",
                )
                .order_by(UploadBatch.created_at.desc())
            ).scalars().first()
            if existing is not None:
                db.expunge(existing)
                return existing

        model_version_id = current_mv.id
        analyst_id = analyst.id

    # Transaction 1: persist queued batch + all validated customer rows atomically
    with session_factory() as db, db.begin():
        batch = UploadBatch(
            filename=csv_path.name,
            file_sha256=file_sha,
            uploaded_by=analyst_id,
            status="queued",
            row_count=len(cleaned),
            error_count=0,
            model_version_id=model_version_id,
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id

        has_churn = "Churn" in cleaned.columns
        customer_rows: list[Customer] = []
        for row in cleaned.itertuples(index=False):
            customer_rows.append(
                Customer(
                    batch_id=batch_id,
                    external_id=str(row.customerID),
                    gender=str(row.gender),
                    senior_citizen=int(row.SeniorCitizen),
                    partner=str(row.Partner),
                    dependents=str(row.Dependents),
                    tenure=int(row.tenure),
                    phone_service=str(row.PhoneService),
                    multiple_lines=str(row.MultipleLines),
                    internet_service=str(row.InternetService),
                    online_security=str(row.OnlineSecurity),
                    online_backup=str(row.OnlineBackup),
                    device_protection=str(row.DeviceProtection),
                    tech_support=str(row.TechSupport),
                    streaming_tv=str(row.StreamingTV),
                    streaming_movies=str(row.StreamingMovies),
                    contract=str(row.Contract),
                    paperless_billing=str(row.PaperlessBilling),
                    payment_method=str(row.PaymentMethod),
                    monthly_charges=Decimal(f"{float(row.MonthlyCharges):.2f}"),
                    total_charges=Decimal(f"{float(row.TotalCharges):.2f}"),
                    churn_label=bool(int(row.Churn)) if has_churn else None,
                )
            )
        db.add_all(customer_rows)

    # Transaction 2: claim batch in scoring state
    with session_factory() as db, db.begin():
        batch_row = db.get(UploadBatch, batch_id)
        assert batch_row is not None
        batch_row.status = "scoring"
        batch_row.scoring_attempt = 1
        batch_row.started_at = datetime.now(UTC)

    # Chunked scoring transactions via shared scoring.service.score_batch_chunk
    with session_factory() as db:
        ordered_customers = list(
            db.execute(
                select(Customer)
                .where(Customer.batch_id == batch_id)
                .order_by(Customer.external_id.asc())
            ).scalars()
        )
        for cust in ordered_customers:
            db.expunge(cust)

    for start in range(0, len(ordered_customers), CHUNK_SIZE):
        chunk = ordered_customers[start : start + CHUNK_SIZE]
        with session_factory() as db, db.begin():
            score_batch_chunk(
                db,
                bundle=bundle,
                model_version_id=model_version_id,
                customers=chunk,
            )

    # Finalize completion by authoritative distinct prediction count
    with session_factory() as db, db.begin():
        batch_row = db.get(UploadBatch, batch_id)
        assert batch_row is not None
        scored_count = count_batch_predictions(
            db, batch_id=batch_id, model_version_id=model_version_id
        )
        if scored_count != batch_row.row_count:
            batch_row.status = "failed"
            batch_row.error_code = "SCORING_INCOMPLETE"
            batch_row.error_message = (
                f"Expected {batch_row.row_count} predictions, scored {scored_count}"
            )
            raise RuntimeError(batch_row.error_message)

        batch_row.status = "completed"
        batch_row.completed_at = datetime.now(UTC)
        db.flush()
        db.expunge(batch_row)
        return batch_row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load and score the demo Telco batch.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    batch = load_demo_batch(csv_path=args.csv, force=args.force)
    print(
        f"Demo batch ready: id={batch.id} status={batch.status} "
        f"rows={batch.row_count} model_version_id={batch.model_version_id}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
