"""Tests for P8 upload, validation failure persistence, template, errors, retry, and RBAC."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote_plus, urlsplit, urlunsplit

import pytest
from alembic.config import Config
from churnbrief_ml.schema import REQUIRED_COLUMNS
from churnbrief_ml.validation import validate_csv_bytes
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
from app.modules.customers.models import Customer
from tests.test_ml_runtime import _force_logistic_fixture_bundle

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parent.parent
CLASSIC_CSV = REPO_ROOT / "ml" / "data" / "raw" / "WA_Fn-UseC_-Telco-Customer-Churn.csv"

_VALID_HEADER = list(REQUIRED_COLUMNS)
_VALID_ROW_1 = [
    "CUST-1001",
    "Female",
    "0",
    "Yes",
    "No",
    "1",
    "Yes",
    "No",
    "Fiber optic",
    "No",
    "No",
    "No",
    "No",
    "Yes",
    "No",
    "Month-to-month",
    "Yes",
    "Electronic check",
    "85.50",
    "85.50",
]
_VALID_ROW_2 = [
    "CUST-1002",
    "Male",
    "1",
    "No",
    "Yes",
    "0",
    "No",
    "No phone service",
    "DSL",
    "Yes",
    "Yes",
    "No",
    "Yes",
    "No",
    "Yes",
    "Two year",
    "No",
    "Mailed check",
    "42.25",
    "",
]


def _make_csv_bytes(
    rows: list[list[str]],
    *,
    header: list[str] | None = None,
    bom: bool = False,
) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    if header is not None:
        writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    raw = buf.getvalue().encode("utf-8")
    return b"\xef\xbb\xbf" + raw if bom else raw


def _schema_database_url(base_url: str, schema_name: str) -> str:
    parts = urlsplit(base_url)
    sep = "&" if parts.query else ""
    opt = quote_plus(f"-csearch_path={schema_name}")
    new_query = f"{parts.query}{sep}options={opt}"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


@pytest.fixture()
def upload_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Set up isolated PG schema, model bundle, and analyst + manager users."""
    base_url = get_settings().database_url
    schema_name = f"test_p8_{uuid.uuid4().hex[:12]}"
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
        manager = User(
            email="manager@churnbrief.local",
            password_hash=hash_password("manager-pass-123"),
            full_name="Demo Manager",
            role=UserRole.MANAGER,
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
        db.add_all([analyst, manager, mv_old, mv_cur])
        db.commit()
        ids = {
            "analyst_id": analyst.id,
            "manager_id": manager.id,
            "mv_old_id": mv_old.id,
            "mv_cur_id": mv_cur.id,
        }

    settings = Settings(
        database_url=schema_url,
        redis_url=get_settings().redis_url,
        secret_key="test-secret-p8-key-32-bytes-minimum",
        csrf_secret="test-csrf-p8-key-32-bytes-minimum",
        cookie_secure=False,
        cookie_samesite="lax",
        web_origin="http://localhost:3000",
        model_dir=str(models_dir),
        expected_model_version="v-lr",
        max_upload_mb=20,
        max_upload_rows=50000,
    )
    app = create_app(settings_override=settings)
    yield app, session_factory, ids, models_dir, schema_url

    engine.dispose()
    reset_db_engine()
    with admin_engine.connect() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
    admin_engine.dispose()


def _login(
    client: TestClient,
    email: str = "analyst@churnbrief.local",
    password: str = "analyst-pass-123",
) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 204
    csrf = client.cookies.get("churnbrief_csrf")
    assert csrf
    return csrf


def test_template_download_and_strict_contract(upload_env) -> None:
    app, _, _, _, _ = upload_env
    with TestClient(app) as client:
        assert client.get("/api/v1/batches/template").status_code == 401

        _login(client, "manager@churnbrief.local", "manager-pass-123")
        r = client.get("/api/v1/batches/template")
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        assert ".csv" in r.headers.get("content-disposition", "")

        validation = validate_csv_bytes(r.content)
        assert validation.is_valid is True
        assert validation.row_count == 2


def test_upload_valid_csv_with_bom_and_classic_csv(upload_env) -> None:
    app, session_factory, ids, _, _ = upload_env
    csv_bytes = _make_csv_bytes([_VALID_ROW_1, _VALID_ROW_2], header=_VALID_HEADER, bom=True)

    with TestClient(app) as client:
        csrf = _login(client)
        r = client.post(
            "/api/v1/batches",
            files={"file": ("subdir/jan_cohort.csv", csv_bytes, "text/csv")},
            headers={"X-CSRF-Token": csrf, "Origin": "http://localhost:3000"},
        )
        assert r.status_code == 202
        body = r.json()
        assert body["status"] == "queued"
        assert body["row_count"] == 2
        assert body["model_version"] == "v-lr"
        assert body["filename"] == "jan_cohort.csv"
        assert body["dispatched"] is True
        batch_id = uuid.UUID(body["id"])

        with session_factory() as db:
            batch = db.get(UploadBatch, batch_id)
            assert batch is not None
            assert batch.status == "queued"
            assert batch.model_version_id == ids["mv_cur_id"]
            assert batch.row_count == 2
            cust_count = db.execute(
                select(func.count(Customer.id)).where(Customer.batch_id == batch_id)
            ).scalar_one()
            assert cust_count == 2
            audit_rows = db.execute(
                select(AuditLog).where(
                    AuditLog.entity_id == str(batch_id),
                    AuditLog.action == "batch.upload",
                )
            ).scalars().all()
            assert len(audit_rows) == 1

        if CLASSIC_CSV.is_file():
            r_classic = client.post(
                "/api/v1/batches",
                files={
                    "file": (
                        "WA_Fn-UseC_-Telco-Customer-Churn.csv",
                        CLASSIC_CSV.read_bytes(),
                        "text/csv",
                    )
                },
                headers={"X-CSRF-Token": csrf, "Origin": "http://localhost:3000"},
            )
            assert r_classic.status_code == 202
            classic_body = r_classic.json()
            assert classic_body["status"] == "queued"
            assert classic_body["row_count"] == 7043
            with session_factory() as db:
                cust_count = db.execute(
                    select(func.count(Customer.id)).where(
                        Customer.batch_id == uuid.UUID(classic_body["id"])
                    )
                ).scalar_one()
                assert cust_count == 7043


def test_upload_validation_failures_persist_batch_and_escape_error_csv(upload_env) -> None:
    app, session_factory, _, _, _ = upload_env
    # Formula-like column name (=BADCOL) + >100 bad rows scenario + bad cell cases
    bad_rows: list[list[str]] = []
    for idx in range(105):
        row = list(_VALID_ROW_1)
        row[0] = f"CUST-{idx}"
        row[5] = "007"  # implicit numeric notation rejected
        row[19] = "" if idx == 0 else row[19]
        bad_rows.append(row)

    csv_bad_105 = _make_csv_bytes(bad_rows, header=_VALID_HEADER)

    formula_header = list(_VALID_HEADER)
    formula_header[1] = "=CMD|'/C calc'!A0"
    csv_formula_col = _make_csv_bytes([_VALID_ROW_1], header=formula_header)

    csv_dup_ids = _make_csv_bytes([_VALID_ROW_1, list(_VALID_ROW_1)], header=_VALID_HEADER)
    csv_empty = b""
    csv_zero_rows = _make_csv_bytes([], header=_VALID_HEADER)
    csv_bad_utf8 = b"\xff\xfe\x00\x00"
    oversized_charge = [*_VALID_ROW_1[:-1], "100000000.00"]
    csv_oversized_charge = _make_csv_bytes([oversized_charge], header=_VALID_HEADER)

    with TestClient(app) as client:
        csrf = _login(client)
        headers = {"X-CSRF-Token": csrf, "Origin": "http://localhost:3000"}

        for payload in (
            csv_bad_105, csv_dup_ids, csv_empty, csv_zero_rows, csv_bad_utf8, csv_oversized_charge,
        ):
            resp = client.post(
                "/api/v1/batches",
                files={"file": ("bad.csv", payload, "text/csv")},
                headers=headers,
            )
            assert resp.status_code == 422
            err = resp.json()["error"]
            assert err["code"] == "VALIDATION_ERROR"
            if payload == csv_oversized_charge:
                assert err["details"]["errors"][0]["column"] == "TotalCharges"
            batch_id = uuid.UUID(err["details"]["batch_id"])
            with session_factory() as db:
                batch = db.get(UploadBatch, batch_id)
                assert batch is not None
                assert batch.status == "validation_failed"
                assert batch.model_version_id is None
                cust_count = db.execute(
                    select(func.count(Customer.id)).where(Customer.batch_id == batch_id)
                ).scalar_one()
                assert cust_count == 0

        # Verify bounded error report (100 max errors serialized) on the 105-error upload
        resp_105 = client.post(
            "/api/v1/batches",
            files={"file": ("many_errors.csv", csv_bad_105, "text/csv")},
            headers=headers,
        )
        assert resp_105.status_code == 422
        b105_id = resp_105.json()["error"]["details"]["batch_id"]
        err_json = client.get(f"/api/v1/batches/{b105_id}/errors?format=json").json()
        assert err_json["error_count"] > 100
        assert len(err_json["errors"]) == 100

        # Formula injection escaping in /errors?format=csv
        resp_formula = client.post(
            "/api/v1/batches",
            files={"file": ("formula.csv", csv_formula_col, "text/csv")},
            headers=headers,
        )
        assert resp_formula.status_code == 422
        bf_id = resp_formula.json()["error"]["details"]["batch_id"]
        err_csv = client.get(f"/api/v1/batches/{bf_id}/errors?format=csv")
        assert err_csv.status_code == 200
        assert "text/csv" in err_csv.headers.get("content-type", "")
        parsed = list(csv.reader(io.StringIO(err_csv.text)))
        assert any(cell.startswith("'=CMD") for row in parsed for cell in row)

        # Non-.csv extension rejected cleanly
        resp_ext = client.post(
            "/api/v1/batches",
            files={"file": ("notes.txt", csv_dup_ids, "text/plain")},
            headers=headers,
        )
        assert resp_ext.status_code == 422
        assert resp_ext.json()["error"]["code"] == "VALIDATION_ERROR"


def test_upload_streamed_size_and_row_caps(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    upload_env,
) -> None:
    _, session_factory, _, models_dir, schema_url = upload_env
    tight_settings = Settings(
        database_url=schema_url,
        redis_url=get_settings().redis_url,
        secret_key="test-secret-p8-key-32-bytes-minimum",
        csrf_secret="test-csrf-p8-key-32-bytes-minimum",
        cookie_secure=False,
        cookie_samesite="lax",
        web_origin="http://localhost:3000",
        model_dir=str(models_dir),
        expected_model_version="v-lr",
        max_upload_mb=1,
        max_upload_rows=3,
    )
    app = create_app(settings_override=tight_settings)

    rows_4 = []
    for idx in range(4):
        row = list(_VALID_ROW_1)
        row[0] = f"CAP-{idx}"
        rows_4.append(row)
    csv_4_rows = _make_csv_bytes(rows_4, header=_VALID_HEADER)

    # Build >1 MB CSV payload cleanly
    big_chunk = b",".join([b"x"] * 20) + b"\n"
    oversized_csv = (",".join(_VALID_HEADER) + "\n").encode() + big_chunk * 30000

    with TestClient(app) as client:
        csrf = _login(client)
        headers = {"X-CSRF-Token": csrf, "Origin": "http://localhost:3000"}

        r_rows = client.post(
            "/api/v1/batches",
            files={"file": ("too_many_rows.csv", csv_4_rows, "text/csv")},
            headers=headers,
        )
        assert r_rows.status_code == 422
        details = r_rows.json()["error"]["details"]
        assert details["batch_id"]
        with session_factory() as db:
            cust_count = db.execute(
                select(func.count(Customer.id)).where(
                    Customer.batch_id == uuid.UUID(details["batch_id"])
                )
            ).scalar_one()
            assert cust_count == 0

        r_big = client.post(
            "/api/v1/batches",
            files={"file": ("too_big.csv", oversized_csv, "text/csv")},
            headers=headers,
        )
        assert r_big.status_code == 413
        assert r_big.json()["error"]["code"] == "VALIDATION_ERROR"
        assert "multipart overhead" in r_big.json()["error"]["message"]

        # The outer limit leaves room for multipart headers. A slightly oversized file
        # reaches the exact file-size check with the existing error details.
        r_file_limit = client.post(
            "/api/v1/batches",
            files={"file": ("file_limit.csv", b"x" * (1024 * 1024 + 1), "text/csv")},
            headers=headers,
        )
        assert r_file_limit.status_code == 413
        assert r_file_limit.json()["error"]["details"] == {"max_upload_mb": 1}


def test_upload_dispatch_failure_leaves_queued_with_delay_notice(upload_env) -> None:
    app, session_factory, _, models_dir, schema_url = upload_env
    broken_redis_settings = Settings(
        database_url=schema_url,
        redis_url="redis://127.0.0.1:6399/0",
        secret_key="test-secret-p8-key-32-bytes-minimum",
        csrf_secret="test-csrf-p8-key-32-bytes-minimum",
        cookie_secure=False,
        cookie_samesite="lax",
        web_origin="http://localhost:3000",
        model_dir=str(models_dir),
        expected_model_version="v-lr",
    )
    csv_bytes = _make_csv_bytes([_VALID_ROW_1], header=_VALID_HEADER)

    with TestClient(app) as client:
        csrf = _login(client)
        # Simulate broker outage after user has an active DB session.
        app.state.settings = broken_redis_settings
        r = client.post(
            "/api/v1/batches",
            files={"file": ("valid.csv", csv_bytes, "text/csv")},
            headers={"X-CSRF-Token": csrf, "Origin": "http://localhost:3000"},
        )
        assert r.status_code == 202
        body = r.json()
        assert body["status"] == "queued"
        assert body["dispatched"] is False
        assert "delay" in body["notice"].lower()

        with session_factory() as db:
            batch = db.get(UploadBatch, uuid.UUID(body["id"]))
            assert batch is not None
            assert batch.status == "queued"
            assert batch.row_count == 1


def test_retry_failed_batch_model_mismatch_and_non_failed(upload_env) -> None:
    app, session_factory, ids, _, _ = upload_env
    with session_factory() as db:
        failed_match = UploadBatch(
            filename="failed_match.csv",
            file_sha256="f1",
            uploaded_by=ids["analyst_id"],
            status="failed",
            row_count=1,
            error_count=0,
            model_version_id=ids["mv_cur_id"],
            scoring_attempt=1,
            error_code="LEASE_EXPIRED",
            error_message="Worker timed out",
        )
        failed_mismatch = UploadBatch(
            filename="failed_mismatch.csv",
            file_sha256="f2",
            uploaded_by=ids["analyst_id"],
            status="failed",
            row_count=1,
            error_count=0,
            model_version_id=ids["mv_old_id"],
            scoring_attempt=1,
            error_code="MODEL_VERSION_MISMATCH",
            error_message="Missing pinned v0-old",
        )
        completed_batch = UploadBatch(
            filename="completed.csv",
            file_sha256="f3",
            uploaded_by=ids["analyst_id"],
            status="completed",
            row_count=1,
            error_count=0,
            model_version_id=ids["mv_cur_id"],
            scoring_attempt=1,
        )
        db.add_all([failed_match, failed_mismatch, completed_batch])
        db.commit()
        failed_match_id = failed_match.id
        failed_mismatch_id = failed_mismatch.id
        completed_id = completed_batch.id

    with TestClient(app) as client:
        csrf = _login(client)
        headers = {"X-CSRF-Token": csrf, "Origin": "http://localhost:3000"}

        r_ok = client.post(f"/api/v1/batches/{failed_match_id}/retry", headers=headers)
        assert r_ok.status_code == 202
        body = r_ok.json()
        assert body["status"] == "queued"
        assert body["model_version_id"] == str(ids["mv_cur_id"])
        assert body["error_code"] is None
        assert body["error_message"] is None

        with session_factory() as db:
            refreshed = db.get(UploadBatch, failed_match_id)
            assert refreshed is not None
            assert refreshed.status == "queued"
            assert refreshed.model_version_id == ids["mv_cur_id"]
            assert refreshed.scoring_attempt == 1

        r_mismatch = client.post(f"/api/v1/batches/{failed_mismatch_id}/retry", headers=headers)
        assert r_mismatch.status_code == 409
        assert r_mismatch.json()["error"]["code"] == "MODEL_VERSION_MISMATCH"

        r_conflict = client.post(f"/api/v1/batches/{completed_id}/retry", headers=headers)
        assert r_conflict.status_code == 409
        assert r_conflict.json()["error"]["code"] == "CONFLICT"


def test_upload_errors_retry_rbac_and_csrf(upload_env) -> None:
    app, session_factory, ids, _, _ = upload_env
    with session_factory() as db:
        val_failed = UploadBatch(
            filename="bad.csv",
            file_sha256="bad",
            uploaded_by=ids["analyst_id"],
            status="validation_failed",
            row_count=None,
            error_count=1,
            error_report=[{"row": 1, "column": "tenure", "message": "invalid"}],
            model_version_id=None,
        )
        db.add(val_failed)
        db.commit()
        vf_id = val_failed.id

    csv_bytes = _make_csv_bytes([_VALID_ROW_1], header=_VALID_HEADER)

    with TestClient(app) as client:
        # Unauthenticated rejected
        r_unauth = client.post(
            "/api/v1/batches",
            files={"file": ("a.csv", csv_bytes, "text/csv")},
        )
        assert r_unauth.status_code == 401
        assert client.get(f"/api/v1/batches/{vf_id}/errors").status_code == 401
        assert client.post(f"/api/v1/batches/{vf_id}/retry").status_code == 401

        # Manager gets 403 FORBIDDEN on upload, errors, retry (even with valid CSRF)
        mgr_csrf = _login(client, "manager@churnbrief.local", "manager-pass-123")
        mgr_headers = {"X-CSRF-Token": mgr_csrf, "Origin": "http://localhost:3000"}
        assert (
            client.post(
                "/api/v1/batches",
                files={"file": ("a.csv", csv_bytes, "text/csv")},
                headers=mgr_headers,
            ).status_code
            == 403
        )
        assert client.get(f"/api/v1/batches/{vf_id}/errors").status_code == 403
        assert client.post(f"/api/v1/batches/{vf_id}/retry", headers=mgr_headers).status_code == 403

        # Analyst without CSRF or wrong Origin gets 403 CSRF_FAILED
        analyst_csrf = _login(client, "analyst@churnbrief.local", "analyst-pass-123")
        r_nocsrf = client.post(
            "/api/v1/batches",
            files={"file": ("a.csv", csv_bytes, "text/csv")},
            headers={"Origin": "http://localhost:3000"},
        )
        assert r_nocsrf.status_code == 403
        assert r_nocsrf.json()["error"]["code"] == "CSRF_FAILED"

        r_bad_origin = client.post(
            f"/api/v1/batches/{vf_id}/retry",
            headers={"X-CSRF-Token": analyst_csrf, "Origin": "https://evil.example"},
        )
        assert r_bad_origin.status_code == 403
        assert r_bad_origin.json()["error"]["code"] == "CSRF_FAILED"


def test_csv_formula_escaping_all_triggers() -> None:
    from app.core.csv_utils import escape_csv_cell, render_csv_rows

    for sample in (
        "=1+1", "+1+1", "-1+1", "@SUM", "\t1+1", "\r1+1", "  =1+1", "\n=1+1", "\ufeff\f=1+1"
    ):
        escaped = escape_csv_cell(sample)
        assert escaped == f"'{sample}"

    rendered = render_csv_rows(["value", "reason"], [["\r=1+1", "notes\rsecond line"]])
    assert list(csv.reader(io.StringIO(rendered, newline=""))) == [
        ["value", "reason"], ["'\r=1+1", "notes\rsecond line"]
    ]

    for safe in ("", None, "customer-123", "Month-to-month", "85.50"):
        expected = "" if safe is None else safe
        assert escape_csv_cell(safe) == expected

