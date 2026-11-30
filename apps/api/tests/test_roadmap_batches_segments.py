"""Integration tests for Roadmap 3 (CSV import preview) and Roadmap 4 (Customer segments)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote_plus, urlsplit, urlunsplit

import pytest
from alembic.config import Config
from churnbrief_ml.schema import REQUIRED_COLUMNS
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text

from alembic import command
from app.core.config import Settings, get_settings
from app.core.db import make_session_factory, reset_db_engine
from app.core.security import hash_password
from app.main import create_app
from app.ml_runtime.loader import load_model_bundle
from app.modules.auth.models import User, UserRole
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.campaigns.models import ActionCatalog
from app.modules.customers.models import Customer, Prediction
from tests.test_ml_runtime import _force_logistic_fixture_bundle

API_ROOT = Path(__file__).resolve().parents[1]


def _schema_database_url(base_url: str, schema_name: str) -> str:
    parts = urlsplit(base_url)
    sep = "&" if parts.query else ""
    opt = quote_plus(f"-csearch_path={schema_name}")
    new_query = f"{parts.query}{sep}options={opt}"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


def _login_client(
    app,
    *,
    email: str,
    password: str,
    origin: str = "http://localhost:3000",
) -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
        headers={"Origin": origin},
    )
    assert resp.status_code == 204, resp.text
    csrf = client.cookies.get("churnbrief_csrf")
    assert csrf
    return client, {"Origin": origin, "X-CSRF-Token": csrf}


@pytest.fixture()
def roadmap_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    base_url = get_settings().database_url
    schema_name = f"test_roadmap_{uuid.uuid4().hex[:12]}"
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
            full_name="Test Analyst",
            role=UserRole.ANALYST,
            is_active=True,
        )
        manager = User(
            email="manager@churnbrief.local",
            password_hash=hash_password("manager-pass-123"),
            full_name="Test Manager",
            role=UserRole.MANAGER,
            is_active=True,
        )
        mv = ModelVersion(
            name="churnbrief",
            version="v-lr",
            mlflow_run_id=None,
            artifact_path="models/versions/v-lr",
            metrics={"selected_family": "logistic_regression"},
            feature_schema={"feature_columns": []},
            data_sha256="a" * 64,
            trained_at=datetime.now(UTC),
            is_current=True,
        )
        cat_call = ActionCatalog(
            name="Proactive support call",
            description="Assumed, not measured.",
            default_cost=Decimal("15.00"),
            default_save_rate=Decimal("0.200"),
            is_active=True,
        )
        db.add_all([analyst, manager, mv, cat_call])
        db.flush()

        batch = UploadBatch(
            filename="segments-demo.csv",
            file_sha256="f" * 64,
            uploaded_by=analyst.id,
            status="completed",
            row_count=6,
            error_count=0,
            model_version_id=mv.id,
            completed_at=datetime.now(UTC),
        )
        db.add(batch)
        db.flush()

        # One customer in each of the 6 named segments
        specs = [
            ("SEG-1", "Month-to-month", 4, Decimal("95.00"), Decimal("0.82000")),
            ("SEG-2", "Month-to-month", 24, Decimal("85.00"), Decimal("0.65000")),
            ("SEG-3", "One year", 30, Decimal("90.00"), Decimal("0.55000")),
            ("SEG-4", "Month-to-month", 10, Decimal("70.00"), Decimal("0.35000")),
            ("SEG-5", "Two year", 48, Decimal("60.00"), Decimal("0.30000")),
            ("SEG-6", "Two year", 60, Decimal("40.00"), Decimal("0.10000")),
        ]
        for ext_id, contract, tenure, mc, prob in specs:
            c = Customer(
                batch_id=batch.id,
                external_id=ext_id,
                gender="Female",
                senior_citizen=0,
                partner="No",
                dependents="No",
                tenure=tenure,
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
                monthly_charges=mc,
                total_charges=mc * Decimal(tenure),
            )
            db.add(c)
            db.flush()
            db.add(
                Prediction(
                    customer_id=c.id,
                    model_version_id=mv.id,
                    churn_probability=prob,
                    raw_score=float(prob),
                    top_factors=[{"feature": "Contract", "value": contract, "shap": 0.3}],
                )
            )
        db.commit()
        env_ids = {
            "batch_id": str(batch.id),
            "cat_call_id": str(cat_call.id),
        }

    settings = Settings(
        database_url=schema_url,
        redis_url=get_settings().redis_url,
        model_dir=str(models_dir),
        expected_model_version="v-lr",
        web_origin="http://localhost:3000",
        cookie_secure=False,
    )
    app = create_app(settings_override=settings)
    app.state.model_bundle = load_model_bundle(
        models_dir=models_dir,
        expected_version="v-lr",
    )
    try:
        yield {"app": app, "session_factory": session_factory, "ids": env_ids, "cfg": cfg}
    finally:
        engine.dispose()
        reset_db_engine()
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        admin_engine.dispose()


def test_csv_import_preview_mapping_duplicate_detection_and_zero_persistence(
    roadmap_env,
) -> None:
    app = roadmap_env["app"]
    sf = roadmap_env["session_factory"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    # Build a CSV with renamed headers + extra column + one invalid row
    renamed_headers = [
        "acct_id" if col == "customerID" else ("monthly_fee" if col == "MonthlyCharges" else col)
        for col in REQUIRED_COLUMNS
    ] + ["extra_crm_note"]
    valid_row = [
        "MAP-001", "Female", "0", "Yes", "No", "5", "Yes", "No", "Fiber optic",
        "No", "No", "No", "No", "Yes", "No", "Month-to-month", "Yes",
        "Electronic check", "88.50", "442.50", "ignore-me",
    ]
    bad_row = [
        "MAP-002", "Female", "0", "Yes", "No", "999", "Yes", "No", "Fiber optic",
        "No", "No", "No", "No", "Yes", "No", "Month-to-month", "Yes",
        "Electronic check", "88.50", "442.50", "ignore-me",
    ]
    bad_csv = "\n".join(
        [",".join(renamed_headers), ",".join(valid_row), ",".join(bad_row)]
    ).encode("utf-8")

    # Manager cannot preview (analyst only)
    r_mgr = manager.post(
        "/api/v1/batches/preview",
        headers=manager_headers,
        files={"file": ("mapped.csv", bad_csv, "text/csv")},
    )
    assert r_mgr.status_code == 403

    with sf() as db:
        before_batches = int(db.scalar(select(func.count(UploadBatch.id))) or 0)
        before_customers = int(db.scalar(select(func.count(Customer.id))) or 0)

    # Preview without explicit mapping flags unmapped required columns
    r_prev1 = analyst.post(
        "/api/v1/batches/preview",
        headers=analyst_headers,
        files={"file": ("mapped.csv", bad_csv, "text/csv")},
    )
    assert r_prev1.status_code == 200, r_prev1.text
    p1 = r_prev1.json()
    assert p1["is_valid"] is False
    assert set(p1["unmapped_required_columns"]) == {"customerID", "MonthlyCharges"}
    assert "extra_crm_note" in p1["ignored_source_columns"]

    # Preview WITH explicit mapping surfaces row-level error on row 2 (tenure=999)
    mapping = {
        col: (
            "acct_id"
            if col == "customerID"
            else ("monthly_fee" if col == "MonthlyCharges" else col)
        )
        for col in REQUIRED_COLUMNS
    }
    r_prev2 = analyst.post(
        "/api/v1/batches/preview",
        headers=analyst_headers,
        files={"file": ("mapped.csv", bad_csv, "text/csv")},
        data={"column_mapping": json.dumps(mapping)},
    )
    assert r_prev2.status_code == 200, r_prev2.text
    p2 = r_prev2.json()
    assert p2["is_valid"] is False
    assert p2["unmapped_required_columns"] == []
    assert any(err["column"] == "tenure" and err["row"] == 2 for err in p2["errors"])
    assert len(p2["sample_rows"]) == 2
    assert p2["sample_rows"][0]["customerID"] == "MAP-001"

    # Previewing created ZERO batches and ZERO customers
    with sf() as db:
        assert int(db.scalar(select(func.count(UploadBatch.id))) or 0) == before_batches
        assert int(db.scalar(select(func.count(Customer.id))) or 0) == before_customers

    # Final submission of invalid mapped CSV still goes through strict validation (422, 0 customers)
    r_sub_bad = analyst.post(
        "/api/v1/batches",
        headers=analyst_headers,
        files={"file": ("mapped-bad.csv", bad_csv, "text/csv")},
        data={"column_mapping": json.dumps(mapping)},
    )
    assert r_sub_bad.status_code == 422
    with sf() as db:
        assert int(db.scalar(select(func.count(Customer.id))) or 0) == before_customers

    # Fix row 2 and submit valid mapped CSV -> 202 queued + customers persisted
    good_csv = ("\n".join([",".join(renamed_headers), ",".join(valid_row)])).encode("utf-8")
    r_prev_good = analyst.post(
        "/api/v1/batches/preview",
        headers=analyst_headers,
        files={"file": ("mapped-good.csv", good_csv, "text/csv")},
        data={"column_mapping": json.dumps(mapping)},
    )
    assert r_prev_good.status_code == 200
    assert r_prev_good.json()["is_valid"] is True
    assert r_prev_good.json()["is_exact_duplicate"] is False

    r_sub_good = analyst.post(
        "/api/v1/batches",
        headers=analyst_headers,
        files={"file": ("mapped-good.csv", good_csv, "text/csv")},
        data={"column_mapping": json.dumps(mapping)},
    )
    assert r_sub_good.status_code == 202, r_sub_good.text
    uploaded_batch_id = r_sub_good.json()["batch_id"]

    # Re-previewing the exact same file flags exact repeat upload via SHA-256
    r_dup_preview = analyst.post(
        "/api/v1/batches/preview",
        headers=analyst_headers,
        files={"file": ("mapped-good-again.csv", good_csv, "text/csv")},
        data={"column_mapping": json.dumps(mapping)},
    )
    assert r_dup_preview.status_code == 200
    dup_data = r_dup_preview.json()
    assert dup_data["is_exact_duplicate"] is True
    assert any(match["batch_id"] == uploaded_batch_id for match in dup_data["duplicate_batches"])


def test_customer_segments_match_explorer_filters_and_prefill_campaign_draft(
    roadmap_env,
) -> None:
    app = roadmap_env["app"]
    ids = roadmap_env["ids"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, _manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    r_seg = manager.get(f"/api/v1/batches/{ids['batch_id']}/segments")
    assert r_seg.status_code == 200, r_seg.text
    seg_body = r_seg.json()
    assert seg_body["total_customers"] == 6
    assert len(seg_body["segments"]) == 6
    assert sum(s["customer_count"] for s in seg_body["segments"]) == 6
    assert sum(s["annualized_revenue_exposure"] for s in seg_body["segments"]) == pytest.approx(
        seg_body["total_revenue_at_risk"]
    )

    # Every segment's explorer_filters returns the exact same count in Customer Explorer
    for segment in seg_body["segments"]:
        assert segment["customer_count"] == 1
        ef = segment["explorer_filters"]
        params = {"batch_id": ef["batch_id"]}
        if ef["tier"]:
            params["tier"] = ef["tier"]
        if ef["contract"]:
            params["contract"] = ef["contract"]
        if ef["min_tenure"] is not None:
            params["min_tenure"] = str(ef["min_tenure"])
        if ef["max_tenure"] is not None:
            params["max_tenure"] = str(ef["max_tenure"])
        r_cust = manager.get("/api/v1/customers", params=params)
        assert r_cust.status_code == 200, r_cust.text
        assert r_cust.json()["total"] == segment["customer_count"]

    # Carrying segment prefill into a campaign draft works with strict whitelisted eligibility
    early_mtm = next(s for s in seg_body["segments"] if s["key"] == "high_risk_mtm_early")
    prefill = early_mtm["campaign_prefill"]
    r_camp = analyst.post(
        "/api/v1/campaigns",
        headers=analyst_headers,
        json={
            "name": prefill["name"],
            "batch_id": prefill["batch_id"],
            "budget": "100.00",
            "margin": "0.300",
            "horizon_months": 12,
            "min_probability": str(prefill["min_probability"]),
            "actions": [
                {
                    "catalog_action_id": ids["cat_call_id"],
                    "name": "Proactive support call",
                    "cost_per_customer": "15.00",
                    "assumed_save_rate": "0.200",
                    "eligibility": prefill["eligibility"],
                    "max_customers": None,
                }
            ],
        },
    )
    assert r_camp.status_code == 201, r_camp.text
    r_prev = analyst.post(
        f"/api/v1/campaigns/{r_camp.json()['id']}/preview", headers=analyst_headers
    )
    assert r_prev.status_code == 200
    assert r_prev.json()["preview_totals"]["targeted_customers"] == 1


def test_migration_0003_downgrade_and_reupgrade(roadmap_env) -> None:
    cfg = roadmap_env["cfg"]
    command.downgrade(cfg, "0002_campaign_preview_jobs")
    command.upgrade(cfg, "head")
