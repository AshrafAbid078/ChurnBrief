"""Tests for P9 Celery worker scoring, fencing/leases, reconciliation, and Windows solo worker."""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote_plus, urlsplit, urlunsplit

import pytest
from alembic.config import Config
from churnbrief_ml.cleaning import clean_dataframe
from churnbrief_ml.schema import read_csv_strings
from sqlalchemy import create_engine, func, select, text

from alembic import command
from app.core.config import Settings, get_settings
from app.core.db import make_session_factory, reset_db_engine
from app.core.errors import ErrorCode
from app.core.security import hash_password
from app.modules.auth.models import User, UserRole
from app.modules.batches.ingest import dataframe_to_customer_dicts
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.customers.models import Customer, Prediction
from tests.test_ml_runtime import _force_logistic_fixture_bundle

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parent.parent
CLASSIC_CSV = REPO_ROOT / "ml" / "data" / "raw" / "WA_Fn-UseC_-Telco-Customer-Churn.csv"


def _schema_database_url(base_url: str, schema_name: str) -> str:
    parts = urlsplit(base_url)
    sep = "&" if parts.query else ""
    opt = quote_plus(f"-csearch_path={schema_name}")
    new_query = f"{parts.query}{sep}options={opt}"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


def _insert_synthetic_customers(session_factory, *, batch_id: uuid.UUID, count: int) -> None:
    with session_factory() as db, db.begin():
        rows = [
            Customer(
                batch_id=batch_id,
                external_id=f"P9-{i:05d}",
                gender="Female" if i % 2 == 0 else "Male",
                senior_citizen=i % 2,
                partner="Yes",
                dependents="No",
                tenure=(i % 72) + 1,
                phone_service="Yes",
                multiple_lines="No",
                internet_service="Fiber optic" if i % 2 == 0 else "DSL",
                online_security="No",
                online_backup="Yes",
                device_protection="No",
                tech_support="No",
                streaming_tv="Yes",
                streaming_movies="No",
                contract="Month-to-month" if i % 3 == 0 else "One year",
                paperless_billing="Yes",
                payment_method="Electronic check",
                monthly_charges=Decimal("79.50"),
                total_charges=Decimal("795.00"),
                churn_label=None,
            )
            for i in range(count)
        ]
        db.add_all(rows)


@pytest.fixture()
def worker_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Create isolated PG schema, promoted v-lr model bundle, analyst, and settings."""
    base_url = get_settings().database_url
    schema_name = f"test_p9_{uuid.uuid4().hex[:12]}"
    admin_engine = create_engine(base_url, isolation_level="AUTOCOMMIT", future=True)
    with admin_engine.connect() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema_name}"'))

    schema_url = _schema_database_url(base_url, schema_name)
    monkeypatch.setenv("DATABASE_URL", schema_url)
    reset_db_engine()

    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "alembic"))
    cfg.set_main_option("version_path_separator", "os")
    command.upgrade(cfg, "head")

    models_dir, _ = _force_logistic_fixture_bundle(tmp_path)
    engine = create_engine(schema_url, future=True)
    session_factory = make_session_factory(engine)

    with session_factory() as db, db.begin():
        analyst = User(
            email="analyst@churnbrief.local",
            password_hash=hash_password("analyst-pass-123"),
            full_name="Demo Analyst",
            role=UserRole.ANALYST,
        )
        mv_old = ModelVersion(
            name="churnbrief-logistic_regression",
            version="v0-old",
            mlflow_run_id="old-run",
            artifact_path="models/versions/v0-old",
            metrics={},
            feature_schema={"feature_columns": ["gender"]},
            data_sha256="old",
            trained_at=datetime.now(UTC),
            is_current=False,
        )
        mv_cur = ModelVersion(
            name="churnbrief-logistic_regression",
            version="v-lr",
            mlflow_run_id="fixture-run",
            artifact_path="models/versions/v-lr",
            metrics={},
            feature_schema={"feature_columns": ["gender"]},
            data_sha256="fixture",
            trained_at=datetime.now(UTC),
            is_current=True,
        )
        db.add_all([analyst, mv_old, mv_cur])
        db.flush()
        ids = {
            "analyst_id": analyst.id,
            "mv_old_id": mv_old.id,
            "mv_cur_id": mv_cur.id,
        }

    settings = Settings(
        database_url=schema_url,
        redis_url=get_settings().redis_url,
        model_dir=str(models_dir),
        expected_model_version="v-lr",
        max_scoring_attempts=3,
    )
    yield session_factory, ids, settings, engine

    reset_db_engine()
    engine.dispose()
    with admin_engine.connect() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
    admin_engine.dispose()


def test_duplicate_delivery_is_idempotent_and_counts_unique_predictions(worker_env) -> None:
    from app.workers.tasks import execute_score_batch

    session_factory, ids, settings, _ = worker_env
    with session_factory() as db, db.begin():
        batch = UploadBatch(
            filename="dup.csv",
            file_sha256="dup-sha",
            uploaded_by=ids["analyst_id"],
            status="queued",
            row_count=25,
            model_version_id=ids["mv_cur_id"],
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id

    _insert_synthetic_customers(session_factory, batch_id=batch_id, count=25)

    first = execute_score_batch(batch_id, settings=settings)
    assert first.status == "completed"
    assert first.claimed is True
    assert first.scored_count == 25

    # Redelivery while already completed must cleanly no-op without changing attempt or rows.
    second = execute_score_batch(batch_id, settings=settings)
    assert second.claimed is False

    # Simulate forced re-delivery back from queued: upsert preserves exact 1 row/customer.
    with session_factory() as db, db.begin():
        row = db.get(UploadBatch, batch_id)
        assert row is not None
        row.status = "queued"

    third = execute_score_batch(batch_id, settings=settings)
    assert third.claimed is True
    assert third.status == "completed"
    assert third.scored_count == 25

    with session_factory() as db:
        total_preds = db.execute(
            select(func.count(Prediction.id))
            .join(Customer, Prediction.customer_id == Customer.id)
            .where(Customer.batch_id == batch_id)
        ).scalar_one()
        assert total_preds == 25


def test_concurrent_claims_allow_strictly_one_winner(worker_env) -> None:
    from app.workers.tasks import claim_batch_for_scoring

    session_factory, ids, _, engine = worker_env
    with session_factory() as db, db.begin():
        batch = UploadBatch(
            filename="race.csv",
            file_sha256="race-sha",
            uploaded_by=ids["analyst_id"],
            status="queued",
            row_count=10,
            model_version_id=ids["mv_cur_id"],
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id

    barrier = threading.Barrier(2)
    results: list[int | None] = []
    lock = threading.Lock()

    def _try_claim() -> None:
        sf = make_session_factory(engine)
        barrier.wait(timeout=5)
        with sf() as db, db.begin():
            claimed = claim_batch_for_scoring(db, batch_id=batch_id)
            with lock:
                results.append(claimed.scoring_attempt if claimed is not None else None)

    t1 = threading.Thread(target=_try_claim)
    t2 = threading.Thread(target=_try_claim)
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    winners = [r for r in results if r is not None]
    assert winners == [1]
    assert results.count(None) == 1


def test_simulated_mid_chunk_crash_reclaims_reuses_partial_and_completes(worker_env) -> None:
    from app.workers.reconciliation import run_reconciliation
    from app.workers.tasks import execute_score_batch

    session_factory, ids, settings, _ = worker_env
    total_rows = 1250
    with session_factory() as db, db.begin():
        batch = UploadBatch(
            filename="chunked.csv",
            file_sha256="chunked-sha",
            uploaded_by=ids["analyst_id"],
            status="queued",
            row_count=total_rows,
            model_version_id=ids["mv_cur_id"],
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id

    _insert_synthetic_customers(session_factory, batch_id=batch_id, count=total_rows)

    def _crash_on_chunk_2(chunk_index: int) -> None:
        if chunk_index == 1:
            raise RuntimeError("Simulated mid-batch worker crash on chunk 2")

    first = execute_score_batch(
        batch_id,
        settings=settings,
        on_before_chunk=_crash_on_chunk_2,
    )
    assert first.claimed is True
    assert first.status == "failed"

    with session_factory() as db:
        partial_preds = db.execute(
            select(func.count(Prediction.id))
            .join(Customer, Prediction.customer_id == Customer.id)
            .where(Customer.batch_id == batch_id)
        ).scalar_one()
        assert partial_preds == 1000

        # Simulate expired lease crash recovery (scoring expired -> reconcile -> queued)
        row = db.get(UploadBatch, batch_id)
        assert row is not None
        row.status = "scoring"
        row.lease_expires_at = datetime.now(UTC) - timedelta(seconds=30)
        db.commit()

    dispatched: list[uuid.UUID] = []
    with session_factory() as db:
        report = run_reconciliation(
            db,
            settings=settings,
            stale_queued_seconds=60,
            enqueue_fn=lambda bid, **_kw: dispatched.append(bid) or True,
        )
    assert report.expired_to_queued == 1
    assert batch_id in dispatched

    second = execute_score_batch(batch_id, settings=settings)
    assert second.status == "completed"
    assert second.scored_count == total_rows

    with session_factory() as db:
        final_preds = db.execute(
            select(func.count(Prediction.id))
            .join(Customer, Prediction.customer_id == Customer.id)
            .where(Customer.batch_id == batch_id)
        ).scalar_one()
        assert final_preds == total_rows


def test_wrong_model_version_never_rescores_and_fails_safely(worker_env) -> None:
    from app.workers.tasks import execute_score_batch

    session_factory, ids, settings, _ = worker_env
    with session_factory() as db, db.begin():
        batch = UploadBatch(
            filename="old_model.csv",
            file_sha256="old-sha",
            uploaded_by=ids["analyst_id"],
            status="queued",
            row_count=5,
            model_version_id=ids["mv_old_id"],
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id

    _insert_synthetic_customers(session_factory, batch_id=batch_id, count=5)

    res = execute_score_batch(batch_id, settings=settings)
    assert res.status == "failed"
    assert res.error_code == ErrorCode.MODEL_VERSION_MISMATCH.value

    with session_factory() as db:
        batch_row = db.get(UploadBatch, batch_id)
        assert batch_row is not None
        assert batch_row.status == "failed"
        assert batch_row.error_code == ErrorCode.MODEL_VERSION_MISMATCH.value
        assert batch_row.model_version_id == ids["mv_old_id"]
        pred_count = db.execute(
            select(func.count(Prediction.id))
            .join(Customer, Prediction.customer_id == Customer.id)
            .where(Customer.batch_id == batch_id)
        ).scalar_one()
        assert pred_count == 0


def test_expired_lease_reclaimed_up_to_attempt_limit_then_fails(worker_env) -> None:
    from app.workers.reconciliation import run_reconciliation

    session_factory, ids, settings, _ = worker_env
    with session_factory() as db, db.begin():
        reclaimable = UploadBatch(
            filename="reclaim.csv",
            file_sha256="rec1",
            uploaded_by=ids["analyst_id"],
            status="scoring",
            row_count=2,
            model_version_id=ids["mv_cur_id"],
            scoring_attempt=2,
            started_at=datetime.now(UTC) - timedelta(minutes=10),
            lease_expires_at=datetime.now(UTC) - timedelta(minutes=2),
        )
        exhausted = UploadBatch(
            filename="exhausted.csv",
            file_sha256="rec2",
            uploaded_by=ids["analyst_id"],
            status="scoring",
            row_count=2,
            model_version_id=ids["mv_cur_id"],
            scoring_attempt=3,
            started_at=datetime.now(UTC) - timedelta(minutes=10),
            lease_expires_at=datetime.now(UTC) - timedelta(minutes=2),
        )
        db.add_all([reclaimable, exhausted])
        db.flush()
        reclaimable_id = reclaimable.id
        exhausted_id = exhausted.id

    enqueued: list[uuid.UUID] = []
    with session_factory() as db:
        report = run_reconciliation(
            db,
            settings=settings,
            stale_queued_seconds=60,
            enqueue_fn=lambda bid, **_kw: enqueued.append(bid) or True,
        )

    assert report.expired_to_queued == 1
    assert report.expired_to_failed == 1
    assert enqueued == [reclaimable_id]

    with session_factory() as db:
        b_rec = db.get(UploadBatch, reclaimable_id)
        b_exh = db.get(UploadBatch, exhausted_id)
        assert b_rec is not None and b_rec.status == "queued"
        assert b_exh is not None and b_exh.status == "failed"
        assert b_exh.error_code == ErrorCode.LEASE_EXPIRED.value


def test_stale_queued_batch_dispatched_to_real_redis_broker_on_reconcile(worker_env) -> None:
    from app.workers.reconciliation import run_reconciliation

    session_factory, ids, settings, _ = worker_env
    with session_factory() as db, db.begin():
        fresh_queued = UploadBatch(
            filename="fresh.csv",
            file_sha256="fq",
            uploaded_by=ids["analyst_id"],
            status="queued",
            row_count=1,
            model_version_id=ids["mv_cur_id"],
            created_at=datetime.now(UTC) - timedelta(seconds=5),
        )
        stale_queued = UploadBatch(
            filename="stale.csv",
            file_sha256="sq",
            uploaded_by=ids["analyst_id"],
            status="queued",
            row_count=1,
            model_version_id=ids["mv_cur_id"],
            created_at=datetime.now(UTC) - timedelta(seconds=120),
        )
        db.add_all([fresh_queued, stale_queued])
        db.flush()
        fresh_id = fresh_queued.id
        stale_id = stale_queued.id

    # Exercise real Celery -> Redis dispatch during reconciliation without mocks.
    from redis import Redis

    redis_client = Redis.from_url(settings.redis_url)
    try:
        with session_factory() as db:
            report = run_reconciliation(db, settings=settings, stale_queued_seconds=60)
    finally:
        redis_client.delete("celery")
        redis_client.close()

    assert report.stale_queued_found == 1
    assert report.dispatched_count == 1
    assert report.dispatch_failures == 0

    with session_factory() as db:
        assert db.get(UploadBatch, stale_id).celery_task_id is not None  # type: ignore[union-attr]
        assert db.get(UploadBatch, fresh_id).celery_task_id is None  # type: ignore[union-attr]


def test_fenced_chunk_aborts_if_attempt_ownership_changes(worker_env) -> None:
    from app.workers.tasks import execute_score_batch

    session_factory, ids, settings, _ = worker_env
    with session_factory() as db, db.begin():
        batch = UploadBatch(
            filename="fence.csv",
            file_sha256="fence-sha",
            uploaded_by=ids["analyst_id"],
            status="queued",
            row_count=20,
            model_version_id=ids["mv_cur_id"],
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id

    _insert_synthetic_customers(session_factory, batch_id=batch_id, count=20)

    def _steal_fencing_attempt(_chunk_index: int) -> None:
        with session_factory() as db, db.begin():
            row = db.get(UploadBatch, batch_id)
            assert row is not None
            row.scoring_attempt = 99

    res = execute_score_batch(
        batch_id,
        settings=settings,
        on_before_chunk=_steal_fencing_attempt,
    )
    assert res.claimed is True
    assert res.status == "failed"
    assert res.error_code == "STALE_CLAIM"

    with session_factory() as db:
        # Stale worker did NOT write predictions OR overwrite scoring_attempt=99
        row = db.get(UploadBatch, batch_id)
        assert row is not None
        assert row.scoring_attempt == 99
        pred_count = db.execute(
            select(func.count(Prediction.id))
            .join(Customer, Prediction.customer_id == Customer.id)
            .where(Customer.batch_id == batch_id)
        ).scalar_one()
        assert pred_count == 0


def test_classic_csv_worker_scoring_completes_all_7043_rows(worker_env) -> None:
    if not CLASSIC_CSV.is_file():
        pytest.skip("Classic Telco CSV not present in ml/data/raw")

    from app.workers.tasks import execute_score_batch

    session_factory, ids, settings, _ = worker_env
    cleaned = clean_dataframe(read_csv_strings(CLASSIC_CSV))

    with session_factory() as db, db.begin():
        batch = UploadBatch(
            filename=CLASSIC_CSV.name,
            file_sha256="classic-p9",
            uploaded_by=ids["analyst_id"],
            status="queued",
            row_count=len(cleaned),
            model_version_id=ids["mv_cur_id"],
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id

        dicts = dataframe_to_customer_dicts(cleaned, batch_id=batch_id)
        for start in range(0, len(dicts), 2000):
            db.execute(Customer.__table__.insert(), dicts[start : start + 2000])

    res = execute_score_batch(batch_id, settings=settings)
    assert res.status == "completed"
    assert res.scored_count == 7043
