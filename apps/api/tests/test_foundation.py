"""Tests for P4 database migrations, constraints, /health, /ready, and seed/promote."""

from __future__ import annotations

import urllib.error
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from urllib.parse import quote_plus, urlsplit, urlunsplit

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.core.config import Settings, get_settings
from app.core.db import make_session_factory, reset_db_engine
from app.core.errors import AppError, ErrorCode
from app.core.security import hash_password
from app.main import create_app
from app.modules.auth.models import User, UserRole
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.campaigns.models import ActionCatalog, Campaign
from app.modules.customers.models import Customer, Prediction
from tests.test_ml_runtime import _force_logistic_fixture_bundle

API_ROOT = Path(__file__).resolve().parents[1]


def _schema_database_url(base_url: str, schema_name: str) -> str:
    parts = urlsplit(base_url)
    sep = "&" if parts.query else ""
    opt = quote_plus(f"-csearch_path={schema_name}")
    new_query = f"{parts.query}{sep}options={opt}"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


@pytest.fixture()
def isolated_pg_schema(monkeypatch: pytest.MonkeyPatch):
    """Create an isolated PostgreSQL schema, run migrations up, and drop it on teardown."""
    base_url = get_settings().database_url
    schema_name = f"test_p4_{uuid.uuid4().hex[:12]}"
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

    try:
        yield schema_url, schema_name, cfg
    finally:
        reset_db_engine()
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        admin_engine.dispose()


def test_alembic_upgrade_and_downgrade_on_empty_schema(isolated_pg_schema) -> None:
    schema_url, schema_name, cfg = isolated_pg_schema
    engine = create_engine(schema_url, future=True)
    inspector = inspect(engine)
    expected_tables = {
        "users",
        "sessions",
        "model_versions",
        "upload_batches",
        "customers",
        "predictions",
        "action_catalog",
        "campaigns",
        "campaign_actions",
        "campaign_assignments",
        "audit_log",
    }
    assert expected_tables.issubset(set(inspector.get_table_names(schema=schema_name)))

    command.downgrade(cfg, "base")
    inspector = inspect(engine)
    assert set(inspector.get_table_names(schema=schema_name)) - {"alembic_version"} == set()

    command.upgrade(cfg, "head")
    inspector = inspect(engine)
    assert expected_tables.issubset(set(inspector.get_table_names(schema=schema_name)))
    engine.dispose()


def test_database_check_and_unique_constraints_reject_invalid_rows(isolated_pg_schema) -> None:
    schema_url, _, _ = isolated_pg_schema
    engine = create_engine(schema_url, future=True)
    session_factory = make_session_factory(engine)

    with session_factory() as db:
        user = User(
            email="analyst@test.local",
            password_hash=hash_password("secret"),
            full_name="Test Analyst",
            role=UserRole.ANALYST,
        )
        m1 = ModelVersion(
            name="churnbrief-lr",
            version="v1",
            artifact_path="models/versions/v1",
            metrics={},
            feature_schema={},
            data_sha256="abc",
            trained_at=datetime.now(UTC),
            is_current=True,
        )
        db.add_all([user, m1])
        db.commit()

        # Partial unique index: only one is_current=True allowed
        m2 = ModelVersion(
            name="churnbrief-lr",
            version="v2",
            artifact_path="models/versions/v2",
            metrics={},
            feature_schema={},
            data_sha256="def",
            trained_at=datetime.now(UTC),
            is_current=True,
        )
        db.add(m2)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Invalid batch status and queued batch without row_count > 0 rejected
        bad_status = UploadBatch(
            filename="bad.csv",
            file_sha256="123",
            uploaded_by=user.id,
            status="blocked",
            row_count=10,
            model_version_id=m1.id,
        )
        db.add(bad_status)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        bad_queued = UploadBatch(
            filename="bad.csv",
            file_sha256="123",
            uploaded_by=user.id,
            status="queued",
            row_count=0,
            model_version_id=m1.id,
        )
        db.add(bad_queued)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        valid_batch = UploadBatch(
            filename="good.csv",
            file_sha256="123",
            uploaded_by=user.id,
            status="completed",
            row_count=1,
            model_version_id=m1.id,
        )
        db.add(valid_batch)
        db.flush()

        cust = Customer(
            batch_id=valid_batch.id,
            external_id="C-1",
            tenure=12,
            monthly_charges=Decimal("50.00"),
            total_charges=Decimal("600.00"),
        )
        db.add(cust)
        db.flush()

        # Probability outside [0, 1] rejected
        bad_pred = Prediction(
            customer_id=cust.id,
            model_version_id=m1.id,
            churn_probability=Decimal("1.25000"),
            raw_score=1.0,
            top_factors=[],
        )
        db.add(bad_pred)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Re-insert valid batch for campaign check tests
        db.add_all([valid_batch])
        db.commit()

        bad_campaign = Campaign(
            name="Bad Budget",
            batch_id=valid_batch.id,
            created_by=user.id,
            budget=Decimal("-10.00"),
            margin=Decimal("0.300"),
            horizon_months=12,
        )
        db.add(bad_campaign)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    engine.dispose()


def test_health_and_ready_failure_cases_and_error_envelope(
    isolated_pg_schema, tmp_path: Path
) -> None:
    schema_url, _, _ = isolated_pg_schema
    models_dir, bundle_dir = _force_logistic_fixture_bundle(tmp_path)

    # Insert matching is_current model row into isolated DB
    engine = create_engine(schema_url, future=True)
    with make_session_factory(engine)() as db:
        db.add(
            ModelVersion(
                name="churnbrief-logistic_regression",
                version="v-lr",
                artifact_path="models/versions/v-lr",
                metrics={},
                feature_schema={},
                data_sha256="fixture",
                trained_at=datetime.now(UTC),
                is_current=True,
            )
        )
        db.commit()

    # 1) All ready (even if Redis port is unreachable, reported separately without failing 200)
    settings_ok = Settings(
        database_url=schema_url,
        redis_url="redis://127.0.0.1:63999/0",
        model_dir=str(models_dir),
        expected_model_version="v-lr",
    )
    app_ok = create_app(settings_override=settings_ok)

    @app_ok.get("/_test-error")
    def _raise_app_error() -> None:
        raise AppError(status_code=409, code=ErrorCode.CONFLICT, message="conflict test")

    with TestClient(app_ok) as client:
        assert client.get("/health").status_code == 200
        ready_resp = client.get("/ready")
        assert ready_resp.status_code == 200
        body = ready_resp.json()
        assert body["status"] == "ready"
        assert body["checks"]["database"]["ok"] is True
        assert body["checks"]["model"]["ok"] is True
        assert body["checks"]["redis"]["ok"] is False

        err_resp = client.get("/_test-error")
        assert err_resp.status_code == 409
        assert err_resp.json() == {
            "error": {"code": "CONFLICT", "message": "conflict test", "details": None}
        }
        assert "X-Request-ID" in err_resp.headers

        # 2) Tampered artifact after startup triggers 503 on /ready
        (bundle_dir / "metrics.json").write_text('{"tampered":true}\n', encoding="utf-8")
        assert client.get("/ready").status_code == 503

    # 3) Missing CURRENT pointer fails /ready with 503 while /health remains 200
    (models_dir / "CURRENT").unlink()
    app_no_model = create_app(settings_override=settings_ok)
    with TestClient(app_no_model) as client:
        assert client.get("/health").status_code == 200
        r = client.get("/ready")
        assert r.status_code == 503
        assert r.json()["checks"]["model"]["ok"] is False

    # 4) DB connection failure fails /ready with 503
    (models_dir / "CURRENT").write_text("v-lr\n", encoding="utf-8")
    settings_bad_db = Settings(
        database_url="postgresql+psycopg://invalid:invalid@127.0.0.1:59999/missing?connect_timeout=1",
        redis_url="redis://127.0.0.1:63999/0",
        model_dir=str(models_dir),
        expected_model_version="v-lr",
    )
    app_bad_db = create_app(settings_override=settings_bad_db)
    with TestClient(app_bad_db) as client:
        assert client.get("/health").status_code == 200
        r = client.get("/ready")
        assert r.status_code == 503
        assert r.json()["checks"]["database"]["ok"] is False

    engine.dispose()


def test_verify_staged_bundle_before_updating_current_model(
    isolated_pg_schema, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(API_ROOT.parent.parent / "scripts"))
    from promote_model import _verify_live_api_ready

    schema_url, _, _ = isolated_pg_schema
    models_dir, bundle_dir = _force_logistic_fixture_bundle(tmp_path)
    settings = Settings(
        database_url=schema_url,
        model_dir=str(models_dir),
        expected_model_version="v-lr",
    )
    with TestClient(create_app(settings_override=settings)) as client:

        def open_readiness(url, *, timeout):
            readiness = client.get("/ready")
            assert readiness.status_code == 503
            raise urllib.error.HTTPError(
                url, 503, "Service Unavailable", None, BytesIO(readiness.content)
            )

        monkeypatch.setattr("promote_model.urllib.request.urlopen", open_readiness)
        _verify_live_api_ready("http://localhost", "v-lr")
        with pytest.raises(RuntimeError, match="Live API readiness check failed"):
            _verify_live_api_ready("http://localhost", "wrong-version")

        (bundle_dir / "metrics.json").write_text('{"tampered":true}\n', encoding="utf-8")
        with pytest.raises(RuntimeError, match="Live API readiness check failed"):
            _verify_live_api_ready("http://localhost", "v-lr")


def test_seed_scripts_and_secure_password_guard(isolated_pg_schema) -> None:
    import sys

    scripts_dir = str(API_ROOT.parent.parent / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)

    from seed_actions import seed_actions
    from seed_users import seed_users

    schema_url, _, _ = isolated_pg_schema

    secure_default_settings = Settings(
        database_url=schema_url,
        cookie_secure=True,
        demo_analyst_password="change-me-analyst-password",
        demo_manager_password="strong-password-123",
    )
    with pytest.raises(RuntimeError, match="COOKIE_SECURE=true"):
        seed_users(secure_default_settings)

    dev_settings = Settings(
        database_url=schema_url,
        cookie_secure=False,
        demo_analyst_password="analyst-test-password",
        demo_manager_password="manager-test-password",
    )
    assert seed_users(dev_settings) == 2
    assert seed_users(dev_settings) == 0

    assert seed_actions(dev_settings) == 4
    assert seed_actions(dev_settings) == 0

    engine = create_engine(schema_url, future=True)
    with make_session_factory(engine)() as db:
        actions = db.query(ActionCatalog).all()
        assert len(actions) == 4
        assert all("Assumed, not measured" in (a.description or "") for a in actions)
    engine.dispose()
