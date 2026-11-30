"""Tests for P6 read-only API endpoints, SQL KPI parity, tier boundaries, and demo loader."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote_plus, urlsplit, urlunsplit

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text

from alembic import command
from app.core.config import Settings, get_settings
from app.core.db import make_session_factory, reset_db_engine
from app.core.security import hash_password
from app.main import create_app
from app.modules.auth.models import User, UserRole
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


@pytest.fixture()
def readonly_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Create isolated PG schema with two batches and exact boundary probabilities."""
    base_url = get_settings().database_url
    schema_name = f"test_p6_{uuid.uuid4().hex[:12]}"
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

    with session_factory() as db:
        analyst = User(
            email="analyst@churnbrief.local",
            password_hash=hash_password("analyst-pass-123"),
            full_name="Demo Analyst",
            role=UserRole.ANALYST,
        )
        mv = ModelVersion(
            name="churnbrief-logistic_regression",
            version="v-lr",
            mlflow_run_id="fixture-run",
            artifact_path="models/versions/v-lr",
            metrics={
                "test_calibrated": {
                    "roc_auc": 0.85,
                    "pr_auc": 0.67,
                    "brier_score": 0.13,
                    "log_loss": 0.41,
                    "ece": 0.02,
                    "top_decile_lift": 2.9,
                    "recall_at_top_10_pct": 0.29,
                    "recall_at_top_20_pct": 0.51,
                    "calibration_curve": {
                        "prob_pred": [0.2, 0.8],
                        "prob_true": [0.21, 0.79],
                        "bin_counts": [40, 40],
                    },
                }
            },
            feature_schema={"feature_columns": ["gender"]},
            data_sha256="fixture",
            trained_at=datetime.now(UTC),
            is_current=True,
        )
        db.add_all([analyst, mv])
        db.flush()

        batch1 = UploadBatch(
            filename="batch1.csv",
            file_sha256="sha1",
            uploaded_by=analyst.id,
            status="completed",
            row_count=4,
            model_version_id=mv.id,
            completed_at=datetime.now(UTC),
        )
        batch2 = UploadBatch(
            filename="batch2.csv",
            file_sha256="sha2",
            uploaded_by=analyst.id,
            status="completed",
            row_count=1,
            model_version_id=mv.id,
            completed_at=datetime.now(UTC),
        )
        batch_queued = UploadBatch(
            filename="queued.csv",
            file_sha256="sha3",
            uploaded_by=analyst.id,
            status="queued",
            row_count=1,
            model_version_id=mv.id,
        )
        db.add_all([batch1, batch2, batch_queued])
        db.flush()

        # Probabilities test exact tier boundaries:
        # 0.50000 -> high, 0.49999 -> medium, 0.25000 -> medium, 0.24999 -> low
        customer_specs = [
            ("EXT-HIGH", "Month-to-month", Decimal("100.00"), Decimal("0.50000"), 0.0),
            ("EXT-MED-TOP", "One year", Decimal("80.00"), Decimal("0.49999"), -0.0001),
            ("EXT-MED-LOW", "Two year", Decimal("50.00"), Decimal("0.25000"), -1.0986),
            ("EXT-LOW", "Two year", Decimal("40.00"), Decimal("0.24999"), -1.0987),
        ]
        created_customers: list[Customer] = []
        for ext_id, contract, monthly, prob, raw in customer_specs:
            cust = Customer(
                batch_id=batch1.id,
                external_id=ext_id,
                gender="Female",
                senior_citizen=0,
                partner="Yes",
                dependents="No",
                tenure=12,
                phone_service="Yes",
                multiple_lines="No",
                internet_service="Fiber optic",
                online_security="No",
                online_backup="No",
                device_protection="No",
                tech_support="No",
                streaming_tv="No",
                streaming_movies="No",
                contract=contract,
                paperless_billing="Yes",
                payment_method="Electronic check",
                monthly_charges=monthly,
                total_charges=monthly * 12,
                churn_label=False,
            )
            db.add(cust)
            db.flush()
            created_customers.append(cust)
            db.add(
                Prediction(
                    customer_id=cust.id,
                    model_version_id=mv.id,
                    churn_probability=prob,
                    raw_score=raw,
                    top_factors=[{"feature": "Contract", "value": contract, "shap": 0.4}],
                )
            )

        # Shared external_id in batch2 for appearances across uploaded batches
        dup_ext = Customer(
            batch_id=batch2.id,
            external_id="EXT-HIGH",
            gender="Female",
            senior_citizen=0,
            partner="Yes",
            dependents="No",
            tenure=12,
            phone_service="Yes",
            multiple_lines="No",
            internet_service="Fiber optic",
            online_security="No",
            online_backup="No",
            device_protection="No",
            tech_support="No",
            streaming_tv="No",
            streaming_movies="No",
            contract="Month-to-month",
            paperless_billing="Yes",
            payment_method="Electronic check",
            monthly_charges=Decimal("100.00"),
            total_charges=Decimal("1200.00"),
        )
        db.add(dup_ext)
        db.flush()
        db.add(
            Prediction(
                customer_id=dup_ext.id,
                model_version_id=mv.id,
                churn_probability=Decimal("0.62000"),
                raw_score=0.49,
                top_factors=[{"feature": "Contract", "value": "Month-to-month", "shap": 0.5}],
            )
        )
        db.commit()

        ids = {
            "batch1_id": batch1.id,
            "batch2_id": batch2.id,
            "batch_queued_id": batch_queued.id,
            "high_customer_id": created_customers[0].id,
            "model_version_id": mv.id,
        }

    settings = Settings(
        database_url=schema_url,
        redis_url="redis://127.0.0.1:6379/0",
        model_dir=str(models_dir),
        expected_model_version="v-lr",
        risk_high_threshold=0.50,
        risk_medium_threshold=0.25,
    )
    app = create_app(settings_override=settings)

    try:
        yield app, session_factory, ids, schema_url
    finally:
        reset_db_engine()
        engine.dispose()
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        admin_engine.dispose()


def _login(client: TestClient) -> None:
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@churnbrief.local", "password": "analyst-pass-123"},
    )
    assert r.status_code == 204


def test_batch_summary_kpis_equal_independent_sql_and_tier_boundaries(readonly_env) -> None:
    app, session_factory, ids, _ = readonly_env
    batch1_id = ids["batch1_id"]

    with TestClient(app) as client:
        # Unauthenticated rejected
        assert client.get(f"/api/v1/batches/{batch1_id}/summary").status_code == 401
        _login(client)

        # Queued batch summary returns 409 CONFLICT
        assert client.get(f"/api/v1/batches/{ids['batch_queued_id']}/summary").status_code == 409

        resp = client.get(f"/api/v1/batches/{batch1_id}/summary")
        assert resp.status_code == 200
        summary = resp.json()

        # Verify against independent SQL aggregates
        with session_factory() as db:
            row = db.execute(
                select(
                    func.count(Customer.id),
                    func.avg(Prediction.churn_probability),
                    func.sum(Prediction.churn_probability * Customer.monthly_charges * 12),
                )
                .join(Prediction, Prediction.customer_id == Customer.id)
                .where(
                    Customer.batch_id == batch1_id,
                    Prediction.model_version_id == ids["model_version_id"],
                )
            ).one()

        assert summary["total_customers"] == int(row[0]) == 4
        assert summary["avg_churn_probability"] == pytest.approx(float(row[1]), abs=1e-6)
        assert summary["total_revenue_at_risk"] == pytest.approx(float(row[2]), abs=1e-2)
        assert summary["tier_counts"] == {"high": 1, "medium": 2, "low": 1}
        assert len(summary["top_high_risk_customers"]) == 1
        assert summary["top_high_risk_customers"][0]["risk_tier"] == "high"


def test_customers_filters_pagination_profile_explanation_and_model_info(readonly_env) -> None:
    app, _, ids, _ = readonly_env
    batch1_id = ids["batch1_id"]

    with TestClient(app) as client:
        _login(client)

        # Tier filter at exact boundary
        high_only = client.get(f"/api/v1/customers?batch_id={batch1_id}&tier=high")
        assert high_only.status_code == 200
        assert [c["external_id"] for c in high_only.json()["items"]] == ["EXT-HIGH"]

        med_only = client.get(f"/api/v1/customers?batch_id={batch1_id}&tier=medium")
        assert med_only.status_code == 200
        assert {c["external_id"] for c in med_only.json()["items"]} == {
            "EXT-MED-TOP",
            "EXT-MED-LOW",
        }

        # Parameterized search safely escapes SQL wildcards/injection syntax
        search_bad = client.get(
            f"/api/v1/customers?batch_id={batch1_id}&search=' OR '1'='1"
        )
        assert search_bad.status_code == 200
        assert search_bad.json()["total"] == 0

        # Pagination max page_size=100 enforced
        over_limit = client.get(f"/api/v1/customers?batch_id={batch1_id}&page_size=101")
        assert over_limit.status_code == 422

        # Profile includes appearances across uploaded batches
        profile = client.get(f"/api/v1/customers/{ids['high_customer_id']}")
        assert profile.status_code == 200
        profile_json = profile.json()
        assert profile_json["risk_tier"] == "high"
        assert len(profile_json["appearances_across_batches"]) == 2

        # Full explanation returns 22 raw-score SHAP factors summing + base_value to raw_score
        exp_resp = client.get(f"/api/v1/customers/{ids['high_customer_id']}/explanation")
        assert exp_resp.status_code == 200
        exp = exp_resp.json()
        assert len(exp["factors"]) == 22
        assert exp["base_value"] + sum(f["shap"] for f in exp["factors"]) == pytest.approx(
            exp["raw_score"], abs=1e-9
        )

        # /models/current returns metadata, metrics, and limitations
        model_resp = client.get("/api/v1/models/current")
        assert model_resp.status_code == 200
        assert model_resp.json()["version"] == "v-lr"
        assert len(model_resp.json()["limitations"]) >= 3


def test_explanations_follow_pinned_model_after_promotion(readonly_env) -> None:
    app, _, ids, _ = readonly_env
    settings = app.state.settings
    models_dir = settings.resolved_model_dir
    _force_logistic_fixture_bundle(models_dir.parent, version="v-lr-next")
    promoted = create_app(settings_override=settings.model_copy(
        update={"expected_model_version": "v-lr-next"}
    ))

    with TestClient(promoted) as client:
        assert promoted.state.model_bundle.version == "v-lr-next"
        _login(client)
        response = client.get(f"/api/v1/customers/{ids['high_customer_id']}/explanation")
        assert response.status_code == 200, response.text
        assert response.json()["model_version"] == "v-lr"
        assert len(response.json()["factors"]) == 22


def test_load_demo_batch_loads_7043_classic_customers_and_predictions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if not CLASSIC_CSV.is_file():
        pytest.skip("Classic Telco CSV not present in ml/data/raw")
    if not (REPO_ROOT / "models" / "versions" / "v1" / "manifest.json").is_file():
        pytest.skip("v1 model bundle not trained")

    import sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)

    from load_demo_batch import load_demo_batch
    from promote_model import promote_model
    from seed_users import seed_users

    base_url = get_settings().database_url
    schema_name = f"test_p6_demo_{uuid.uuid4().hex[:12]}"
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
        settings = Settings(
            database_url=schema_url,
            model_dir=str(REPO_ROOT / "models"),
            expected_model_version="v1",
            demo_analyst_password="demo-analyst-test-pw",
            demo_manager_password="demo-manager-test-pw",
        )
        seed_users(settings)
        promote_model(version="v1", models_dir=REPO_ROOT / "models", settings=settings)
        batch = load_demo_batch(csv_path=CLASSIC_CSV, settings=settings)

        assert batch.status == "completed"
        assert batch.row_count == 7043

        engine = create_engine(schema_url, future=True)
        with make_session_factory(engine)() as db:
            cust_count = db.execute(
                select(func.count(Customer.id)).where(Customer.batch_id == batch.id)
            ).scalar_one()
            pred_count = db.execute(
                select(func.count(Prediction.id))
                .join(Customer, Prediction.customer_id == Customer.id)
                .where(
                    Customer.batch_id == batch.id,
                    Prediction.model_version_id == batch.model_version_id,
                )
            ).scalar_one()
        engine.dispose()

        assert cust_count == 7043
        assert pred_count == 7043
    finally:
        reset_db_engine()
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        admin_engine.dispose()
