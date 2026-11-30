"""Integration tests for P11 campaign actions, lifecycle, concurrency, RBAC, and CSV export."""

from __future__ import annotations

import csv
import io
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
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
from app.modules.campaigns import service as campaign_service
from app.modules.campaigns.models import (
    ActionCatalog,
    Campaign,
    CampaignAssignment,
    CampaignOutcome,
)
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


def test_background_preview_is_recovered_and_assignments_are_paginated(
    campaign_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = campaign_env["app"]
    sf = campaign_env["session_factory"]
    analyst, headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    created = _create_sample_campaign(analyst, headers, campaign_env["ids"])
    campaign_id = uuid.UUID(created["id"])
    path = f"/api/v1/campaigns/{campaign_id}"
    calls = []

    def dispatch(campaign, job, *, settings):
        calls.append((campaign, job, settings))
        return len(calls) > 1

    monkeypatch.setattr(campaign_service, "_BACKGROUND_PAIR_THRESHOLD", 1)
    monkeypatch.setattr(campaign_service, "enqueue_campaign_preview", dispatch)
    response = analyst.post(f"{path}/preview", headers=headers)
    assert response.status_code == 202
    queued = response.json()
    assert queued["status"] == "draft"
    assert queued["assignments"] == []
    job_id = uuid.UUID(queued["preview_job_id"])
    assert analyst.post(f"{path}/preview", headers=headers).json()["preview_job_id"] == str(job_id)
    assert len(calls) == 1

    with sf() as db, db.begin():
        db.get(Campaign, campaign_id).preview_job_due_at = datetime.now(UTC) - timedelta(minutes=1)
    with sf() as db:
        assert campaign_service.dispatch_due_campaign_previews(db, settings=app.state.settings) == 1
        assert [(c, j) for c, j, _ in calls] == [(campaign_id, job_id)] * 2
        campaign_service.run_pending_campaign_preview(db, campaign_id=campaign_id, job_id=job_id)
        campaign_service.run_pending_campaign_preview(db, campaign_id=campaign_id, job_id=job_id)

    ready = analyst.get(path, params={"include_assignments": "false"}).json()
    assert ready["status"] == "previewed"
    assert ready["preview_job_id"] is None
    assert ready["preview_job_error"] is None
    assert ready["assignments"] == []
    params = {"selection_run_id": ready["selection_run_id"], "page_size": 1}
    first = analyst.get(f"{path}/assignments", params=params).json()
    second = analyst.get(f"{path}/assignments", params={**params, "page": 2}).json()
    assert first["total"] == second["total"] == 3
    assert [first["items"][0]["rank"], second["items"][0]["rank"]] == [1, 2]
    assigned = second["items"][0]
    filtered = analyst.get(f"{path}/assignments", params={
        **params,
        "search": assigned["customer_external_id"].lower(),
        "action_id": assigned["campaign_action_id"],
    })
    assert filtered.json()["items"] == [assigned]
    stale = analyst.get(
        f"{path}/assignments", params={**params, "selection_run_id": str(uuid.uuid4())}
    )
    assert stale.status_code == 409
    with sf() as db:
        assert db.scalar(select(func.count(AuditLog.id)).where(
            AuditLog.entity_id == str(campaign_id), AuditLog.action == "campaign.preview"
        )) == 1


def test_background_preview_cannot_publish_after_edit(
    campaign_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = campaign_env["app"]
    analyst, headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    created = _create_sample_campaign(analyst, headers, campaign_env["ids"])
    campaign_id = uuid.UUID(created["id"])
    path = f"/api/v1/campaigns/{campaign_id}"
    monkeypatch.setattr(campaign_service, "_BACKGROUND_PAIR_THRESHOLD", 1)
    monkeypatch.setattr(campaign_service, "enqueue_campaign_preview", lambda *a, **kw: False)
    job_id = uuid.UUID(analyst.post(f"{path}/preview", headers=headers).json()["preview_job_id"])
    optimize = campaign_service.run_greedy_selection

    def edit_while_running(**kwargs):
        edited = analyst.put(
            path, headers=headers, json={**created, "name": "Edited during preview"}
        )
        assert edited.status_code == 200, edited.text
        return optimize(**kwargs)

    monkeypatch.setattr(campaign_service, "run_greedy_selection", edit_while_running)
    with campaign_env["session_factory"]() as db:
        campaign_service.run_pending_campaign_preview(db, campaign_id=campaign_id, job_id=job_id)
    detail = analyst.get(path).json()
    assert detail["revision"] == 2
    assert detail["status"] == "draft"
    assert detail["preview_job_id"] is None
    assert detail["preview_job_error"] is None
    assert detail["selection_run_id"] is None
    assert detail["assignments"] == []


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


def test_duplicate_campaign_creates_independent_draft_and_enforces_rbac_csrf(
    campaign_env,
) -> None:
    app = campaign_env["app"]
    sf = campaign_env["session_factory"]
    ids = campaign_env["ids"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    original = _create_sample_campaign(
        analyst, analyst_headers, ids, name="Baseline Plan", budget="200.00"
    )
    orig_id = original["id"]
    r_prev = analyst.post(f"/api/v1/campaigns/{orig_id}/preview", headers=analyst_headers)
    assert r_prev.status_code == 200
    orig_preview = r_prev.json()

    # Mutate live ActionCatalog defaults; duplicate must snapshot the source campaign's values.
    with sf() as db:
        cat_upgrade = db.execute(
            select(ActionCatalog).where(ActionCatalog.id == uuid.UUID(ids["cat_upgrade_id"]))
        ).scalar_one()
        cat_upgrade.default_cost = Decimal("999.00")
        cat_upgrade.default_save_rate = Decimal("0.990")
        db.commit()

    # Manager cannot duplicate (403 FORBIDDEN); analyst without CSRF gets 403 CSRF_FAILED.
    r_mgr = manager.post(
        f"/api/v1/campaigns/{orig_id}/duplicate", headers=manager_headers
    )
    assert r_mgr.status_code == 403
    assert r_mgr.json()["error"]["code"] == "FORBIDDEN"

    r_no_csrf = analyst.post(
        f"/api/v1/campaigns/{orig_id}/duplicate",
        headers={"Origin": "http://localhost:3000"},
    )
    assert r_no_csrf.status_code == 403
    assert r_no_csrf.json()["error"]["code"] == "CSRF_FAILED"

    # Analyst duplicates into independent draft
    r_dup = analyst.post(
        f"/api/v1/campaigns/{orig_id}/duplicate",
        headers=analyst_headers,
    )
    assert r_dup.status_code == 201, r_dup.text
    copy = r_dup.json()
    assert copy["id"] != orig_id
    assert copy["name"] == "Baseline Plan (Copy)"
    assert copy["status"] == "draft"
    assert copy["revision"] == 1
    assert copy["preview_revision"] is None
    assert copy["preview_totals"] is None
    assert copy["assignments"] == []
    assert copy["batch_id"] == original["batch_id"]
    assert copy["budget"] == 200.0
    assert copy["margin"] == 0.35
    assert copy["horizon_months"] == 12
    assert copy["min_probability"] == 0.2
    assert len(copy["actions"]) == 2
    upgrade_copy = next(a for a in copy["actions"] if a["name"] == "Contract-upgrade offer")
    assert upgrade_copy["cost_per_customer"] == 40.0
    assert upgrade_copy["assumed_save_rate"] == 0.35
    assert upgrade_copy["max_customers"] == 1
    assert upgrade_copy["eligibility"] == [
        {"field": "Contract", "op": "eq", "value": "Month-to-month"}
    ]

    # Audit log records campaign.duplicate with source_campaign_id
    with sf() as db:
        audit_row = db.execute(
            select(AuditLog).where(
                AuditLog.entity_id == copy["id"],
                AuditLog.action == "campaign.duplicate",
            )
        ).scalar_one()
        assert audit_row.payload["source_campaign_id"] == orig_id

    # Edit copy independently and verify original campaign and frozen preview are untouched
    r_edit = analyst.put(
        f"/api/v1/campaigns/{copy['id']}",
        headers=analyst_headers,
        json={
            "name": "Lower Budget Scenario",
            "batch_id": ids["completed_batch_id"],
            "budget": "55.00",
            "margin": "0.350",
            "horizon_months": 12,
            "min_probability": "0.200",
            "assumptions_note": "Reduced budget test.",
            "actions": [
                {
                    "catalog_action_id": ids["cat_upgrade_id"],
                    "name": "Contract-upgrade offer",
                    "cost_per_customer": "40.00",
                    "assumed_save_rate": "0.300",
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
    assert r_edit.json()["revision"] == 2

    r_orig_after = analyst.get(f"/api/v1/campaigns/{orig_id}")
    assert r_orig_after.status_code == 200
    orig_after = r_orig_after.json()
    assert orig_after["status"] == "previewed"
    assert orig_after["budget"] == 200.0
    assert orig_after["preview_totals"] == orig_preview["preview_totals"]


def test_compare_campaigns_ready_missing_stale_batch_mismatch_and_manager_approval(
    campaign_env,
) -> None:
    app = campaign_env["app"]
    sf = campaign_env["session_factory"]
    ids = campaign_env["ids"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    plan_a = _create_sample_campaign(
        analyst, analyst_headers, ids, name="Plan A (Full Budget)", budget="200.00"
    )
    plan_a_id = plan_a["id"]
    r_prev_a = analyst.post(f"/api/v1/campaigns/{plan_a_id}/preview", headers=analyst_headers)
    assert r_prev_a.status_code == 200
    prev_a = r_prev_a.json()

    # Comparing a campaign with itself is rejected (422)
    r_same = manager.get(
        f"/api/v1/campaigns/compare?left_id={plan_a_id}&right_id={plan_a_id}"
    )
    assert r_same.status_code == 422

    # Duplicate into Plan B (still draft, no preview yet)
    r_dup = analyst.post(
        f"/api/v1/campaigns/{plan_a_id}/duplicate",
        headers=analyst_headers,
        json={"name": "Plan B (Lean Budget)"},
    )
    assert r_dup.status_code == 201
    plan_b_id = r_dup.json()["id"]

    # Compare before Plan B is previewed -> identifies Plan B as missing preview
    r_missing = manager.get(
        f"/api/v1/campaigns/compare?left_id={plan_a_id}&right_id={plan_b_id}"
    )
    assert r_missing.status_code == 200, r_missing.text
    missing_body = r_missing.json()
    assert missing_body["comparable"] is False
    assert missing_body["same_batch"] is True
    assert missing_body["same_model_version"] is True
    assert missing_body["left"]["preview_state"] == "ready"
    assert missing_body["right"]["preview_state"] == "missing"
    assert missing_body["right"]["needs_preview"] is True
    assert any("Plan B (Lean Budget)" in reason for reason in missing_body["blocking_reasons"])
    assert missing_body["deltas"] is None

    # Edit Plan B (budget 30.00 -> cannot afford $40 upgrade, only $15 calls) -> stale until preview
    r_edit_b = analyst.put(
        f"/api/v1/campaigns/{plan_b_id}",
        headers=analyst_headers,
        json={
            "name": "Plan B (Lean Budget)",
            "batch_id": ids["completed_batch_id"],
            "budget": "30.00",
            "margin": "0.350",
            "horizon_months": 12,
            "min_probability": "0.200",
            "assumptions_note": "Lean budget scenario.",
            "actions": [
                {
                    "catalog_action_id": ids["cat_upgrade_id"],
                    "name": "Contract-upgrade offer",
                    "cost_per_customer": "40.00",
                    "assumed_save_rate": "0.300",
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
    assert r_edit_b.status_code == 200

    r_stale = manager.get(
        f"/api/v1/campaigns/compare?left_id={plan_a_id}&right_id={plan_b_id}"
    )
    assert r_stale.status_code == 200
    stale_body = r_stale.json()
    assert stale_body["comparable"] is False
    assert stale_body["right"]["preview_state"] == "stale"
    assert stale_body["right"]["needs_preview"] is True
    assert any("Plan B (Lean Budget)" in reason for reason in stale_body["blocking_reasons"])

    # Preview Plan B -> now both are comparable!
    r_prev_b = analyst.post(f"/api/v1/campaigns/{plan_b_id}/preview", headers=analyst_headers)
    assert r_prev_b.status_code == 200
    prev_b = r_prev_b.json()

    r_cmp = manager.get(
        f"/api/v1/campaigns/compare?left_id={plan_a_id}&right_id={plan_b_id}"
    )
    assert r_cmp.status_code == 200, r_cmp.text
    cmp_body = r_cmp.json()
    assert cmp_body["comparable"] is True
    assert cmp_body["same_batch"] is True
    assert cmp_body["same_model_version"] is True
    assert cmp_body["blocking_reasons"] == []
    assert cmp_body["assumptions_evidence_label"] == "Assumed, not measured"
    assert cmp_body["scenario_evidence_label"] == "Calculated scenario"

    # Verify exact deltas match preview totals
    totals_a = prev_a["preview_totals"]
    totals_b = prev_b["preview_totals"]
    assert cmp_body["deltas"]["budget_delta"] == pytest.approx(-170.0)
    assert cmp_body["deltas"]["targeted_customers_delta"] == (
        totals_b["targeted_customers"] - totals_a["targeted_customers"]
    )
    assert cmp_body["deltas"]["total_cost_delta"] == pytest.approx(
        totals_b["total_cost"] - totals_a["total_cost"]
    )
    assert cmp_body["deltas"]["expected_net_gain_delta"] == pytest.approx(
        totals_b["expected_net_gain"] - totals_a["expected_net_gain"]
    )

    # Verify action alignment and assumptions_differ flag
    by_action = {row["action_name"]: row for row in cmp_body["by_action"]}
    assert set(by_action.keys()) == {"Contract-upgrade offer", "Proactive support call"}
    assert by_action["Contract-upgrade offer"]["assumptions_differ"] is True
    assert by_action["Proactive support call"]["assumptions_differ"] is False
    left_by_name = {item["name"]: item for item in totals_a["by_action"]}
    right_by_name = {item["name"]: item for item in totals_b["by_action"]}
    for action_name in ("Contract-upgrade offer", "Proactive support call"):
        assert (
            by_action[action_name]["left"]["targeted_customers"]
            == left_by_name[action_name]["targeted_customers"]
        )
        assert (
            by_action[action_name]["right"]["targeted_customers"]
            == right_by_name[action_name]["targeted_customers"]
        )
    assert by_action["Proactive support call"]["left"]["targeted_customers"] == 3
    assert by_action["Proactive support call"]["right"]["targeted_customers"] == 2
    assert by_action["Proactive support call"]["targeted_customers_delta"] == -1
    assert by_action["Proactive support call"]["total_cost_delta"] == pytest.approx(-15.0)

    # Overlap counts are consistent with targeted counts
    overlap = cmp_body["overlap"]
    assert overlap is not None
    assert (
        overlap["shared_customers"] + overlap["left_only_customers"]
        == totals_a["targeted_customers"]
    )
    assert (
        overlap["shared_customers"] + overlap["right_only_customers"]
        == totals_b["targeted_customers"]
    )

    # Different batch & model version blocks comparison cleanly
    with sf() as db:
        analyst_user = db.execute(
            select(User).where(User.email == "analyst@churnbrief.local")
        ).scalar_one()
        mv2 = ModelVersion(
            name="churnbrief",
            version="v2",
            mlflow_run_id=None,
            artifact_path="models/versions/v2",
            metrics={"selected_family": "logistic_regression"},
            feature_schema={"feature_columns": []},
            data_sha256="d" * 64,
            trained_at=datetime.now(UTC),
            is_current=False,
        )
        db.add(mv2)
        db.flush()
        other_batch = UploadBatch(
            filename="other-telco.csv",
            file_sha256="e" * 64,
            uploaded_by=analyst_user.id,
            status="completed",
            row_count=1,
            error_count=0,
            model_version_id=mv2.id,
            completed_at=datetime.now(UTC),
        )
        db.add(other_batch)
        db.flush()
        other_cust = Customer(
            batch_id=other_batch.id,
            external_id="OTHER-1",
            gender="Male",
            senior_citizen=0,
            partner="No",
            dependents="No",
            tenure=3,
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
            monthly_charges=Decimal("95.00"),
            total_charges=Decimal("285.00"),
        )
        db.add(other_cust)
        db.flush()
        db.add(
            Prediction(
                customer_id=other_cust.id,
                model_version_id=mv2.id,
                churn_probability=Decimal("0.80000"),
                raw_score=0.8,
                top_factors=[{"feature": "Contract", "value": "Month-to-month", "shap": 0.4}],
            )
        )
        db.commit()
        other_batch_id = str(other_batch.id)

    r_other = analyst.post(
        "/api/v1/campaigns",
        headers=analyst_headers,
        json={
            "name": "Other Batch Plan",
            "batch_id": other_batch_id,
            "budget": "100.00",
            "margin": "0.350",
            "horizon_months": 12,
            "min_probability": "0.200",
            "actions": [
                {
                    "catalog_action_id": ids["cat_call_id"],
                    "name": "Proactive support call",
                    "cost_per_customer": "15.00",
                    "assumed_save_rate": "0.200",
                    "eligibility": [],
                    "max_customers": None,
                }
            ],
        },
    )
    assert r_other.status_code == 201
    other_id = r_other.json()["id"]
    r_other_prev = analyst.post(
        f"/api/v1/campaigns/{other_id}/preview", headers=analyst_headers
    )
    assert r_other_prev.status_code == 200

    r_mismatch = manager.get(
        f"/api/v1/campaigns/compare?left_id={plan_a_id}&right_id={other_id}"
    )
    assert r_mismatch.status_code == 200
    mismatch = r_mismatch.json()
    assert mismatch["comparable"] is False
    assert mismatch["same_batch"] is False
    assert mismatch["same_model_version"] is False
    assert len(mismatch["blocking_reasons"]) >= 2

    # Manager approves Plan B through the existing approval flow
    r_approve = manager.post(
        f"/api/v1/campaigns/{plan_b_id}/approve",
        headers=manager_headers,
        json={
            "revision": prev_b["revision"],
            "preview_input_hash": prev_b["preview_input_hash"],
        },
    )
    assert r_approve.status_code == 200
    assert r_approve.json()["status"] == "approved"


def test_manager_return_with_comment_requires_fresh_preview_and_pdf_report_export(
    campaign_env,
) -> None:
    app = campaign_env["app"]
    sf = campaign_env["session_factory"]
    ids = campaign_env["ids"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    created = _create_sample_campaign(
        analyst, analyst_headers, ids, name="Reviewable Q1 Plan", budget="200.00"
    )
    campaign_id = created["id"]
    r_prev = analyst.post(f"/api/v1/campaigns/{campaign_id}/preview", headers=analyst_headers)
    assert r_prev.status_code == 200

    # PDF report is rejected before approval
    r_pdf_early = manager.get(f"/api/v1/campaigns/{campaign_id}/report.pdf")
    assert r_pdf_early.status_code == 409

    # Analyst cannot return (403 FORBIDDEN); manager without CSRF gets 403 CSRF_FAILED
    r_analyst_ret = analyst.post(
        f"/api/v1/campaigns/{campaign_id}/return",
        headers=analyst_headers,
        json={"comment": "Not allowed"},
    )
    assert r_analyst_ret.status_code == 403
    assert r_analyst_ret.json()["error"]["code"] == "FORBIDDEN"

    r_no_csrf = manager.post(
        f"/api/v1/campaigns/{campaign_id}/return",
        headers={"Origin": "http://localhost:3000"},
        json={"comment": "Missing csrf"},
    )
    assert r_no_csrf.status_code == 403
    assert r_no_csrf.json()["error"]["code"] == "CSRF_FAILED"

    # Manager returns preview with a comment
    r_ret = manager.post(
        f"/api/v1/campaigns/{campaign_id}/return",
        headers=manager_headers,
        json={"comment": "Please lower budget to $90 and verify save rate.", "revision": 1},
    )
    assert r_ret.status_code == 200, r_ret.text
    returned = r_ret.json()
    assert returned["status"] == "draft"
    assert returned["preview_revision"] is None
    assert returned["preview_totals"] is None
    assert returned["return_comment"] == "Please lower budget to $90 and verify save rate."
    assert returned["returned_by_email"] == "manager@churnbrief.local"
    assert returned["return_revision"] == 1

    # Audit log records campaign.return and frozen assignments were cleared
    with sf() as db:
        audit_row = db.execute(
            select(AuditLog).where(
                AuditLog.entity_id == campaign_id,
                AuditLog.action == "campaign.return",
            )
        ).scalar_one()
        assert audit_row.payload["comment"] == "Please lower budget to $90 and verify save rate."
        remaining_assignments = db.scalar(
            select(func.count(CampaignAssignment.id)).where(
                CampaignAssignment.campaign_id == uuid.UUID(campaign_id)
            )
        )
        assert remaining_assignments == 0

    # Cannot approve returned draft until edited and freshly previewed
    r_approve_blocked = manager.post(
        f"/api/v1/campaigns/{campaign_id}/approve", headers=manager_headers
    )
    assert r_approve_blocked.status_code == 409

    # Analyst edits budget to $90 -> revision 2 -> still draft -> fresh preview -> manager approves
    r_edit = analyst.put(
        f"/api/v1/campaigns/{campaign_id}",
        headers=analyst_headers,
        json={
            "name": "Reviewable Q1 Plan",
            "batch_id": ids["completed_batch_id"],
            "budget": "90.00",
            "margin": "0.350",
            "horizon_months": 12,
            "min_probability": "0.200",
            "assumptions_note": "Adjusted per manager feedback.",
            "actions": [
                {
                    "catalog_action_id": ids["cat_call_id"],
                    "name": "Proactive support call",
                    "cost_per_customer": "15.00",
                    "assumed_save_rate": "0.200",
                    "eligibility": [],
                    "max_customers": None,
                }
            ],
        },
    )
    assert r_edit.status_code == 200
    assert r_edit.json()["revision"] == 2
    assert manager.post(
        f"/api/v1/campaigns/{campaign_id}/approve", headers=manager_headers
    ).status_code == 409

    r_prev2 = analyst.post(f"/api/v1/campaigns/{campaign_id}/preview", headers=analyst_headers)
    assert r_prev2.status_code == 200
    r_app = manager.post(f"/api/v1/campaigns/{campaign_id}/approve", headers=manager_headers)
    assert r_app.status_code == 200

    # Generate one-page PDF report from approved snapshot
    r_pdf = manager.get(f"/api/v1/campaigns/{campaign_id}/report.pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"].startswith("application/pdf")
    pdf_bytes = r_pdf.content
    assert pdf_bytes.startswith(b"%PDF-1.4")
    assert pdf_bytes.strip().endswith(b"%%EOF")
    assert b"Reviewable Q1 Plan" in pdf_bytes
    assert b"Assumed, not measured" in pdf_bytes
    assert b"Calculated scenario" in pdf_bytes
    assert b"manager@churnbrief.local" in pdf_bytes
    assert b"Model Version \\(Predicted\\): v1" in pdf_bytes

    with sf() as db:
        pdf_audit = db.execute(
            select(AuditLog).where(
                AuditLog.entity_id == campaign_id,
                AuditLog.action == "campaign.report_export",
            )
        ).scalar_one()
        assert pdf_audit.payload["format"] == "pdf"


def test_campaign_outcome_tracking_holdout_integrity_and_export(campaign_env) -> None:
    app = campaign_env["app"]
    sf = campaign_env["session_factory"]
    ids = campaign_env["ids"]

    analyst, analyst_headers = _login_client(
        app, email="analyst@churnbrief.local", password="analyst-pass-123"
    )
    manager, manager_headers = _login_client(
        app, email="manager@churnbrief.local", password="manager-pass-123"
    )

    created = _create_sample_campaign(
        analyst, analyst_headers, ids, name="Pilot Outcome Campaign", budget="200.00"
    )
    campaign_id = created["id"]
    assert analyst.post(
        f"/api/v1/campaigns/{campaign_id}/preview", headers=analyst_headers
    ).status_code == 200

    # Cannot initialize outcomes before approval
    r_early = analyst.post(
        f"/api/v1/campaigns/{campaign_id}/outcomes/initialize",
        headers=analyst_headers,
        json={"holdout_rate": "0.333", "holdout_seed": 7, "followup_window_days": 30},
    )
    assert r_early.status_code == 409

    # Approve campaign
    assert manager.post(
        f"/api/v1/campaigns/{campaign_id}/approve", headers=manager_headers
    ).status_code == 200

    # Manager cannot initialize outcomes (analyst only)
    r_mgr_init = manager.post(
        f"/api/v1/campaigns/{campaign_id}/outcomes/initialize",
        headers=manager_headers,
        json={"holdout_rate": "0.333", "holdout_seed": 7, "followup_window_days": 30},
    )
    assert r_mgr_init.status_code == 403

    # Analyst initializes pilot tracking with seeded holdout split
    r_init = analyst.post(
        f"/api/v1/campaigns/{campaign_id}/outcomes/initialize",
        headers=analyst_headers,
        json={"holdout_rate": "0.333", "holdout_seed": 7, "followup_window_days": 45},
    )
    assert r_init.status_code == 201, r_init.text
    summary = r_init.json()
    assert summary["initialized"] is True
    assert summary["model_version"] == "v1"
    assert summary["followup_window_days"] == 45
    assert summary["holdout"]["assigned_count"] == 1
    assert summary["treatment"]["assigned_count"] == 2
    assert summary["observed_retention_lift"] is None

    # Re-initialization is refused (409)
    r_reinit = analyst.post(
        f"/api/v1/campaigns/{campaign_id}/outcomes/initialize",
        headers=analyst_headers,
        json={"holdout_rate": "0.200", "holdout_seed": 7, "followup_window_days": 45},
    )
    assert r_reinit.status_code == 409

    # List outcome rows (both manager and analyst can view)
    r_list = manager.get(f"/api/v1/campaigns/{campaign_id}/outcomes")
    assert r_list.status_code == 200
    items = r_list.json()["items"]
    assert len(items) == 3
    treatment_row = next(item for item in items if item["cohort"] == "treatment")
    holdout_row = next(item for item in items if item["cohort"] == "holdout")

    # Holdout integrity: cannot mark holdout customer contacted/accepted
    r_holdout_bad = analyst.patch(
        f"/api/v1/campaigns/{campaign_id}/outcomes/{holdout_row['id']}",
        headers=analyst_headers,
        json={"contacted": True},
    )
    assert r_holdout_bad.status_code == 422

    # Record follow-up churn on holdout customer (churned=True -> 100% holdout churn)
    r_holdout_ok = analyst.patch(
        f"/api/v1/campaigns/{campaign_id}/outcomes/{holdout_row['id']}",
        headers=analyst_headers,
        json={"churned": True, "notes": "Churned during 45-day window"},
    )
    assert r_holdout_ok.status_code == 200
    assert r_holdout_ok.json()["churned"] is True
    assert r_holdout_ok.json()["followup_date"] is not None

    # Record outreach + acceptance + retained on treatment customer (0% treatment churn)
    r_treat_ok = analyst.patch(
        f"/api/v1/campaigns/{campaign_id}/outcomes/{treatment_row['id']}",
        headers=analyst_headers,
        json={"contacted": True, "accepted": True, "churned": False, "notes": "Retained"},
    )
    assert r_treat_ok.status_code == 200
    treat_updated = r_treat_ok.json()
    assert treat_updated["contacted"] is True
    assert treat_updated["contacted_at"] is not None
    assert treat_updated["accepted"] is True
    assert treat_updated["accepted_at"] is not None
    assert treat_updated["churned"] is False

    # Summary computes observed churn rates and retention lift
    r_after = manager.get(f"/api/v1/campaigns/{campaign_id}/outcomes")
    assert r_after.status_code == 200
    after_sum = r_after.json()["summary"]
    assert after_sum["treatment"]["observed_churn_rate"] == pytest.approx(0.0)
    assert after_sum["holdout"]["observed_churn_rate"] == pytest.approx(1.0)
    assert after_sum["observed_retention_lift"] == pytest.approx(1.0)

    # An observation at the deadline counts. Earlier, later, or undated records
    # remain available for tracking and export without affecting the pilot rates.
    holdout_id = uuid.UUID(holdout_row["id"])
    with sf() as db:
        started_at = db.get(CampaignOutcome, holdout_id).created_at
    deadline = started_at + timedelta(days=45)
    outcome_path = f"/api/v1/campaigns/{campaign_id}/outcomes"
    for date, counted in (
        (deadline, True),
        (started_at - timedelta(seconds=1), False),
        (deadline + timedelta(seconds=1), False),
        (None, False),
    ):
        updated = analyst.patch(
            f"{outcome_path}/{holdout_id}",
            headers=analyst_headers,
            json={"followup_date": date.isoformat() if date is not None else None},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["churned"] is True
        result = manager.get(outcome_path).json()["summary"]
        assert result["holdout"]["observed_followup_count"] == int(counted)
        assert result["observed_retention_lift"] == (1.0 if counted else None)

    # Export outcomes CSV with formula escaping and model attribution
    r_csv = manager.get(f"/api/v1/campaigns/{campaign_id}/outcomes/export")
    assert r_csv.status_code == 200
    assert "model_version" in r_csv.text
    assert ",v1," in r_csv.text
    assert "holdout" in r_csv.text
    assert "treatment" in r_csv.text
    assert "'=HYPERLINK" in r_csv.text

    with sf() as db:
        init_audit = db.execute(
            select(AuditLog).where(
                AuditLog.entity_id == campaign_id,
                AuditLog.action == "campaign.outcomes_initialize",
            )
        ).scalar_one()
        assert init_audit.payload["holdout_count"] == 1
