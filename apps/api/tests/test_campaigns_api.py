"""Integration tests for P11 campaign actions, lifecycle, concurrency, RBAC, and CSV export."""

from __future__ import annotations

import csv
import io
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote_plus, urlsplit, urlunsplit

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text

from alembic import command
from app.core.audit import AuditLog
from app.core.config import Settings, get_settings
from app.core.db import make_session_factory, reset_db_engine
from app.core.security import hash_password
from app.main import create_app
from app.modules.auth.models import User, UserRole
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.campaigns.models import ActionCatalog, Campaign, CampaignAssignment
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
def campaign_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Isolated PG schema with completed batch, scored customers, catalog actions, and users."""
    base_url = get_settings().database_url
    schema_name = f"test_p11_{uuid.uuid4().hex[:12]}"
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
            version="v1",
            mlflow_run_id=None,
            artifact_path="models/versions/v1",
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
        cat_upgrade = ActionCatalog(
            name="Contract-upgrade offer",
            description="Assumed, not measured.",
            default_cost=Decimal("40.00"),
            default_save_rate=Decimal("0.350"),
            is_active=True,
        )
        db.add_all([analyst, manager, mv, cat_call, cat_upgrade])
        db.flush()

        completed_batch = UploadBatch(
            filename="completed-telco.csv",
            file_sha256="b" * 64,
            uploaded_by=analyst.id,
            status="completed",
            row_count=4,
            error_count=0,
            model_version_id=mv.id,
            completed_at=datetime.now(UTC),
        )
        queued_batch = UploadBatch(
            filename="queued-telco.csv",
            file_sha256="c" * 64,
            uploaded_by=analyst.id,
            status="queued",
            row_count=1,
            error_count=0,
            model_version_id=mv.id,
        )
        db.add_all([completed_batch, queued_batch])
        db.flush()

        # Include a formula-leading external_id to verify CSV formula escaping on export!
        cust_specs = [
            (
                '=HYPERLINK("http://evil","CUST-1")',
                "Month-to-month",
                2,
                Decimal("110.00"),
                Decimal("0.85000"),
            ),
            ("CUST-2", "Month-to-month", 5, Decimal("90.00"), Decimal("0.75000")),
            ("CUST-3", "One year", 24, Decimal("80.00"), Decimal("0.60000")),
            ("CUST-4", "Two year", 60, Decimal("30.00"), Decimal("0.05000")),
        ]
        for ext_id, contract, tenure, mc, prob in cust_specs:
            cust = Customer(
                batch_id=completed_batch.id,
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
            db.add(cust)
            db.flush()
            db.add(
                Prediction(
                    customer_id=cust.id,
                    model_version_id=mv.id,
                    churn_probability=prob,
                    raw_score=float(prob),
                    top_factors=[{"feature": "Contract", "value": contract, "shap": 0.4}],
                )
            )
        db.commit()

        env_ids = {
            "completed_batch_id": str(completed_batch.id),
            "queued_batch_id": str(queued_batch.id),
            "cat_call_id": str(cat_call.id),
            "cat_upgrade_id": str(cat_upgrade.id),
            "mv_id": str(mv.id),
        }

    settings = Settings(
        database_url=schema_url,
        redis_url=get_settings().redis_url,
        model_dir=str(models_dir),
        expected_model_version="v1",
        web_origin="http://localhost:3000",
        cookie_secure=False,
    )
    app = create_app(settings_override=settings)

    try:
        yield {
            "app": app,
            "session_factory": session_factory,
            "ids": env_ids,
        }
    finally:
        engine.dispose()
        reset_db_engine()
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        admin_engine.dispose()


def _create_sample_campaign(
    client: TestClient,
    headers: dict[str, str],
    ids: dict[str, str],
    *,
    name: str = "Q4 Retention Scenario",
    assumptions_note: str = "Assumed save rates for planning only.",
    budget: str = "200.00",
) -> dict:
    resp = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "name": name,
            "batch_id": ids["completed_batch_id"],
            "budget": budget,
            "margin": "0.350",
            "horizon_months": 12,
            "min_probability": "0.200",
            "assumptions_note": assumptions_note,
            "actions": [
                {
                    "catalog_action_id": ids["cat_upgrade_id"],
                    "name": "Contract-upgrade offer",
                    "cost_per_customer": "40.00",
                    "assumed_save_rate": "0.350",
                    "eligibility": [
                        {"field": "Contract", "op": "eq", "value": "Month-to-month"}
                    ],
                    "max_customers": 1,
                },
                {
                    "catalog_action_id": ids["cat_call_id"],
                    "name": "Proactive support call",
                    "cost_per_customer": "15.00",
                    "assumed_save_rate": "0.200",
                    "eligibility": [],
                    "max_customers": None,
                },
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_action_catalog_list_create_rbac_and_csrf(campaign_env) -> None:
    app = campaign_env["app"]
    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    # Both roles can list actions
    r_list = manager.get("/api/v1/actions")
    assert r_list.status_code == 200
    assert len(r_list.json()["items"]) == 2

    # Manager cannot create catalog action
    r_forbid = manager.post(
        "/api/v1/actions",
        headers=manager_headers,
        json={
            "name": "VIP concierge",
            "description": "Assumed",
            "default_cost": "30.00",
            "default_save_rate": "0.220",
        },
    )
    assert r_forbid.status_code == 403
    assert r_forbid.json()["error"]["code"] == "FORBIDDEN"

    # Missing CSRF rejected
    r_csrf = analyst.post(
        "/api/v1/actions",
        headers={"Origin": "http://localhost:3000"},
        json={
            "name": "VIP concierge",
            "default_cost": "30.00",
            "default_save_rate": "0.220",
        },
    )
    assert r_csrf.status_code == 403
    assert r_csrf.json()["error"]["code"] == "CSRF_FAILED"

    # Analyst creates new catalog action
    r_create = analyst.post(
        "/api/v1/actions",
        headers=analyst_headers,
        json={
            "name": "VIP concierge",
            "description": "Assumed, not measured.",
            "default_cost": "30.00",
            "default_save_rate": "0.220",
        },
    )
    assert r_create.status_code == 201, r_create.text
    assert r_create.json()["name"] == "VIP concierge"

    # Duplicate name returns 409
    r_dup = analyst.post(
        "/api/v1/actions",
        headers=analyst_headers,
        json={
            "name": "VIP concierge",
            "default_cost": "30.00",
            "default_save_rate": "0.220",
        },
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "CONFLICT"


def test_campaign_routes_require_sessions_roles_and_csrf(campaign_env) -> None:
    app = campaign_env["app"]
    ids = campaign_env["ids"]
    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )
    anonymous = TestClient(app)
    draft = _create_sample_campaign(analyst, analyst_headers, ids)
    campaigns = "/api/v1/campaigns"
    campaign = f"{campaigns}/{draft['id']}"
    payload = {
        "name": "Authorization fixture",
        "batch_id": ids["completed_batch_id"],
        "budget": "50.00",
        "margin": "0.300",
        "horizon_months": 12,
        "min_probability": "0.200",
        "actions": [{"name": "Call", "cost_per_customer": "0", "assumed_save_rate": "0.2"}],
    }
    analyst_routes = (
        ("POST", "/api/v1/actions", {
            "name": "Trial", "default_cost": "10.00", "default_save_rate": "0.250"
        }),
        ("POST", campaigns, payload),
        ("PUT", campaign, payload),
        ("POST", f"{campaign}/preview", None),
    )
    for method, route, data in analyst_routes:
        assert anonymous.request(method, route, json=data).status_code == 401
        denied = manager.request(method, route, json=data, headers=manager_headers)
        assert (denied.status_code, denied.json()["error"]["code"]) == (403, "FORBIDDEN")
        wrong_origin = {**analyst_headers, "Origin": "http://example.test"}
        denied = analyst.request(method, route, json=data, headers=wrong_origin)
        assert (denied.status_code, denied.json()["error"]["code"]) == (403, "CSRF_FAILED")

    approve = f"{campaign}/approve"
    archive = f"{campaign}/archive"
    export = f"{campaign}/export"
    for route in ("/api/v1/actions", campaigns, campaign, export):
        assert anonymous.get(route).status_code == 401
    assert anonymous.post(approve).status_code == 401
    assert anonymous.post(archive).status_code == 401
    for client, headers in ((analyst, analyst_headers), (manager, manager_headers)):
        for route in ("/api/v1/actions", campaigns, campaign):
            assert client.get(route).status_code == 200
        denied = client.post(archive, headers={"Origin": headers["Origin"]})
        assert (denied.status_code, denied.json()["error"]["code"]) == (403, "CSRF_FAILED")
        # Both roles pass authorization and get the draft-state conflict.
        assert client.post(archive, headers=headers).status_code == 409

    assert analyst.post(f"{campaign}/preview", headers=analyst_headers).status_code == 200
    denied = analyst.post(approve, headers=analyst_headers)
    assert (denied.status_code, denied.json()["error"]["code"]) == (403, "FORBIDDEN")
    denied = manager.post(approve, headers={"Origin": manager_headers["Origin"]})
    assert (denied.status_code, denied.json()["error"]["code"]) == (403, "CSRF_FAILED")
    assert manager.get(campaign).json()["status"] == "previewed"
    assert manager.post(approve, headers=manager_headers).status_code == 200
    for client in (analyst, manager):
        assert client.get(export).status_code == 200
    assert analyst.post(archive, headers=analyst_headers).status_code == 200


def test_campaign_lifecycle_stale_preview_edit_immutability_and_export(campaign_env) -> None:
    app = campaign_env["app"]
    sf = campaign_env["session_factory"]
    ids = campaign_env["ids"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    # Cannot create campaign on unfinished batch
    r_bad_batch = analyst.post(
        "/api/v1/campaigns",
        headers=analyst_headers,
        json={
            "name": "Bad Batch",
            "batch_id": ids["queued_batch_id"],
            "budget": "100.00",
            "margin": "0.300",
            "horizon_months": 12,
            "min_probability": "0.100",
            "actions": [
                {
                    "name": "Call",
                    "cost_per_customer": "10.00",
                    "assumed_save_rate": "0.200",
                    "eligibility": [],
                }
            ],
        },
    )
    assert r_bad_batch.status_code == 422

    # Create campaign with formula-leading name/note to test CSV injection escaping
    created = _create_sample_campaign(
        analyst,
        analyst_headers,
        ids,
        name="=SUM(1,2) Retention",
        assumptions_note="+cmd|' /C calc'!A0",
    )
    campaign_id = created["id"]
    assert created["status"] == "draft"
    assert created["revision"] == 1

    # Draft cannot be exported or approved or archived
    assert analyst.get(f"/api/v1/campaigns/{campaign_id}/export").status_code == 409
    r_draft_approve = manager.post(
        f"/api/v1/campaigns/{campaign_id}/approve", headers=manager_headers
    )
    assert r_draft_approve.status_code == 409
    r_draft_archive = manager.post(
        f"/api/v1/campaigns/{campaign_id}/archive", headers=manager_headers
    )
    assert r_draft_archive.status_code == 409

    # Preview runs greedy optimizer and freezes assignments
    r_prev = analyst.post(f"/api/v1/campaigns/{campaign_id}/preview", headers=analyst_headers)
    assert r_prev.status_code == 200, r_prev.text
    previewed = r_prev.json()
    assert previewed["status"] == "previewed"
    assert previewed["preview_revision"] == 1
    assert previewed["preview_input_hash"]
    assert previewed["selection_run_id"]
    assert previewed["preview_totals"]["targeted_customers"] == 3
    assert len(previewed["assignments"]) == 3

    # Previewed campaign still cannot be exported before approval
    assert analyst.get(f"/api/v1/campaigns/{campaign_id}/export").status_code == 409

    # Analyst cannot approve
    r_analyst_approve = analyst.post(
        f"/api/v1/campaigns/{campaign_id}/approve", headers=analyst_headers
    )
    assert r_analyst_approve.status_code == 403
    assert r_analyst_approve.json()["error"]["code"] == "FORBIDDEN"

    # Edit invalidates preview, increments revision, clears preview fields & deletes assignments
    r_edit = analyst.put(
        f"/api/v1/campaigns/{campaign_id}",
        headers=analyst_headers,
        json={
            "name": "=SUM(1,2) Retention",
            "batch_id": ids["completed_batch_id"],
            "budget": "150.00",
            "margin": "0.350",
            "horizon_months": 12,
            "min_probability": "0.200",
            "assumptions_note": "+cmd|' /C calc'!A0",
            "actions": [
                {
                    "catalog_action_id": ids["cat_upgrade_id"],
                    "name": "@Contract-upgrade",
                    "cost_per_customer": "20.00",
                    "assumed_save_rate": "0.450",
                    "eligibility": [
                        {"field": "Contract", "op": "eq", "value": "Month-to-month"}
                    ],
                    "max_customers": 1,
                },
                {
                    "catalog_action_id": ids["cat_call_id"],
                    "name": "Proactive support call",
                    "cost_per_customer": "15.00",
                    "assumed_save_rate": "0.200",
                    "eligibility": [],
                    "max_customers": None,
                },
            ],
        },
    )
    assert r_edit.status_code == 200, r_edit.text
    edited = r_edit.json()
    assert edited["status"] == "draft"
    assert edited["revision"] == 2
    assert edited["preview_revision"] is None
    assert edited["preview_input_hash"] is None
    assert edited["assignments"] == []
    with sf() as db:
        remaining_rows = db.execute(
            select(func.count(CampaignAssignment.id)).where(
                CampaignAssignment.campaign_id == uuid.UUID(campaign_id)
            )
        ).scalar_one()
        assert remaining_rows == 0

    # Stale preview cannot be approved
    r_stale_approve = manager.post(
        f"/api/v1/campaigns/{campaign_id}/approve", headers=manager_headers
    )
    assert r_stale_approve.status_code == 409

    # Re-preview at revision 2
    r_prev2 = analyst.post(f"/api/v1/campaigns/{campaign_id}/preview", headers=analyst_headers)
    assert r_prev2.status_code == 200
    assert r_prev2.json()["preview_revision"] == 2
    frozen_hash = r_prev2.json()["preview_input_hash"]

    # Mutating live action_catalog defaults does NOT alter snapshotted campaign action or approval!
    with sf() as db:
        cat = db.execute(
            select(ActionCatalog).where(ActionCatalog.id == uuid.UUID(ids["cat_call_id"]))
        ).scalar_one()
        cat.default_cost = Decimal("999.00")
        cat.default_save_rate = Decimal("0.990")
        db.commit()

    # Manager approves
    r_approve = manager.post(
        f"/api/v1/campaigns/{campaign_id}/approve",
        headers=manager_headers,
        json={"revision": 2, "preview_input_hash": frozen_hash},
    )
    assert r_approve.status_code == 200, r_approve.text
    approved = r_approve.json()
    assert approved["status"] == "approved"
    assert approved["approved_input_hash"] == frozen_hash
    assert approved["approved_at"] is not None

    # Approved campaign rejects edits and re-preview
    assert (
        analyst.put(
            f"/api/v1/campaigns/{campaign_id}",
            headers=analyst_headers,
            json={
                "name": "Mutated",
                "batch_id": ids["completed_batch_id"],
                "budget": "50.00",
                "margin": "0.300",
                "horizon_months": 12,
                "min_probability": "0.200",
                "actions": [
                    {
                        "name": "Call",
                        "cost_per_customer": "15.00",
                        "assumed_save_rate": "0.200",
                        "eligibility": [],
                    }
                ],
            },
        ).status_code
        == 409
    )
    r_approved_preview = analyst.post(
        f"/api/v1/campaigns/{campaign_id}/preview", headers=analyst_headers
    )
    assert r_approved_preview.status_code == 409

    # Export works for approved campaign, uses frozen snapshot cost (not 999.00), escapes formulas
    r_export = analyst.get(f"/api/v1/campaigns/{campaign_id}/export")
    assert r_export.status_code == 200
    assert "text/csv" in r_export.headers["content-type"]
    csv_text = r_export.text
    assert "Assumed, not measured" in csv_text
    assert "999.00" not in csv_text
    rows = list(csv.reader(io.StringIO(csv_text)))
    flat_cells = [cell for row in rows for cell in row]
    # Formula cells are prefixed with single quote
    assert any(cell.startswith("'=SUM(1,2)") for cell in flat_cells)
    assert any(cell.startswith("'+cmd|") for cell in flat_cells)
    assert any(cell.startswith("'@Contract-upgrade") for cell in flat_cells)
    assert any(cell.startswith("'=HYPERLINK(") for cell in flat_cells)

    # Archive from approved succeeds, and then export is blocked (409)
    r_archive = manager.post(f"/api/v1/campaigns/{campaign_id}/archive", headers=manager_headers)
    assert r_archive.status_code == 200
    assert r_archive.json()["status"] == "archived"
    assert r_archive.json()["archived_at"] is not None
    assert analyst.get(f"/api/v1/campaigns/{campaign_id}/export").status_code == 409


def test_concurrent_approval_returns_one_success_and_one_409(campaign_env) -> None:
    app = campaign_env["app"]
    sf = campaign_env["session_factory"]
    ids = campaign_env["ids"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    created = _create_sample_campaign(analyst, analyst_headers, ids, name="Concurrent Race")
    campaign_id = created["id"]
    r_prev = analyst.post(f"/api/v1/campaigns/{campaign_id}/preview", headers=analyst_headers)
    assert r_prev.status_code == 200

    # Two independent manager sessions issue simultaneous POST /approve calls
    mgr1, hdrs1 = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )
    mgr2, hdrs2 = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    def _approve(pair: tuple[TestClient, dict[str, str]]) -> int:
        client, headers = pair
        resp = client.post(f"/api/v1/campaigns/{campaign_id}/approve", headers=headers)
        return resp.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(_approve, [(mgr1, hdrs1), (mgr2, hdrs2)]))

    assert sorted(statuses) == [200, 409]

    with sf() as db:
        campaign = db.execute(
            select(Campaign).where(Campaign.id == uuid.UUID(campaign_id))
        ).scalar_one()
        assert campaign.status == "approved"
        approve_audits = db.execute(
            select(func.count(AuditLog.id)).where(
                AuditLog.entity_id == campaign_id,
                AuditLog.action == "campaign.approve",
            )
        ).scalar_one()
        assert approve_audits == 1


def test_stale_preview_hash_mismatch_rejected_on_approve(campaign_env) -> None:
    app = campaign_env["app"]
    sf = campaign_env["session_factory"]
    ids = campaign_env["ids"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    created = _create_sample_campaign(analyst, analyst_headers, ids, name="Tampered Hash")
    campaign_id = created["id"]
    r_prev = analyst.post(f"/api/v1/campaigns/{campaign_id}/preview", headers=analyst_headers)
    assert r_prev.status_code == 200

    # Simulate out-of-band input drift (budget altered without re-previewing)
    with sf() as db:
        campaign = db.execute(
            select(Campaign).where(Campaign.id == uuid.UUID(campaign_id))
        ).scalar_one()
        campaign.budget = Decimal("500.00")
        db.commit()

    r_approve = manager.post(f"/api/v1/campaigns/{campaign_id}/approve", headers=manager_headers)
    assert r_approve.status_code == 409
    assert r_approve.json()["error"]["code"] == "CONFLICT"
