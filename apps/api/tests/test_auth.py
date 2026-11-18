"""Tests for P5 auth, server-side sessions, CSRF, Origin checks, roles, and rate limit."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import quote_plus, urlsplit, urlunsplit

import pytest
from alembic.config import Config
from fastapi import Depends
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import create_engine, select, text

from alembic import command
from app.core.audit import AuditLog
from app.core.config import Settings, get_settings
from app.core.db import make_session_factory, reset_db_engine
from app.core.deps import require_role
from app.core.security import hash_password
from app.main import create_app
from app.modules.auth.models import Session as AuthSession
from app.modules.auth.models import User, UserRole
from tests.test_ml_runtime import _force_logistic_fixture_bundle

API_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def _schema_database_url(base_url: str, schema_name: str) -> str:
    parts = urlsplit(base_url)
    sep = "&" if parts.query else ""
    opt = quote_plus(f"-csearch_path={schema_name}")
    new_query = f"{parts.query}{sep}options={opt}"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


@pytest.fixture()
def auth_env(monkeypatch: pytest.MonkeyPatch, tmp_path):
    """Set up isolated PG schema, clean Redis prefix/keys, model bundle, and seeded users."""
    base_url = get_settings().database_url
    schema_name = f"test_p5_{uuid.uuid4().hex[:12]}"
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
        db.add_all(
            [
                User(
                    email="analyst@churnbrief.local",
                    password_hash=hash_password("analyst-pass-123"),
                    full_name="Demo Analyst",
                    role=UserRole.ANALYST,
                ),
                User(
                    email="manager@churnbrief.local",
                    password_hash=hash_password("manager-pass-123"),
                    full_name="Demo Manager",
                    role=UserRole.MANAGER,
                ),
            ]
        )
        db.commit()

    settings = Settings(
        database_url=schema_url,
        redis_url="redis://127.0.0.1:6379/0",
        model_dir=str(models_dir),
        expected_model_version="v-lr",
        web_origin="http://localhost:3000",
        cookie_secure=False,
        cookie_samesite="lax",
        session_ttl_hours=8,
    )
    app = create_app(settings_override=settings)

    @app.post("/api/v1/_test-analyst-write")
    def _analyst_write(
        user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    ) -> dict[str, str]:
        return {"role": UserRole(user.role).value}

    @app.post("/api/v1/_test-manager-write")
    def _manager_write(
        user: Annotated[User, Depends(require_role(UserRole.MANAGER))],
    ) -> dict[str, str]:
        return {"role": UserRole(user.role).value}

    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    for key in redis_client.scan_iter(match="login_fail:*"):
        redis_client.delete(key)

    try:
        yield app, session_factory, redis_client
    finally:
        for key in redis_client.scan_iter(match="login_fail:*"):
            redis_client.delete(key)
        redis_client.close()
        reset_db_engine()
        engine.dispose()
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        admin_engine.dispose()


def test_login_me_logout_cookies_and_audit_logs(auth_env, caplog: pytest.LogCaptureFixture) -> None:
    app, session_factory, _ = auth_env
    caplog.set_level(logging.INFO, logger="churnbrief")

    with TestClient(app) as client:
        # Unauthenticated /auth/me -> 401
        unauth = client.get("/api/v1/auth/me")
        assert unauth.status_code == 401
        assert unauth.json()["error"]["code"] == "UNAUTHENTICATED"

        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "ANALYST@churnbrief.local", "password": "analyst-pass-123"},
        )
        assert login_resp.status_code == 204
        assert "churnbrief_session" in client.cookies
        assert "churnbrief_csrf" in client.cookies

        # Verify cookie security attributes on Set-Cookie header
        set_cookie_headers = login_resp.headers.get_list("set-cookie")
        session_cookie_hdr = next(h for h in set_cookie_headers if "churnbrief_session=" in h)
        csrf_cookie_hdr = next(h for h in set_cookie_headers if "churnbrief_csrf=" in h)
        assert "HttpOnly" in session_cookie_hdr
        assert "SameSite=lax" in session_cookie_hdr.replace("SameSite=Lax", "SameSite=lax")
        assert "HttpOnly" not in csrf_cookie_hdr

        me_resp = client.get("/api/v1/auth/me")
        assert me_resp.status_code == 200
        assert me_resp.json()["email"] == "analyst@churnbrief.local"
        assert me_resp.json()["role"] == "analyst"

        # Logout revokes session and clears cookies
        csrf_token = client.cookies.get("churnbrief_csrf")
        logout_resp = client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": csrf_token, "Origin": "http://localhost:3000"},
        )
        assert logout_resp.status_code == 204
        assert client.get("/api/v1/auth/me").status_code == 401

    # No secrets or tokens in logs
    log_text = caplog.text
    assert "analyst-pass-123" not in log_text
    assert csrf_token not in log_text

    # Audit log recorded login and logout
    with session_factory() as db:
        actions = list(
            db.execute(select(AuditLog.action).order_by(AuditLog.id)).scalars().all()
        )
        assert actions == ["auth.login", "auth.logout"]


def test_csrf_and_origin_enforcement_and_role_guards(auth_env) -> None:
    app, _, _ = auth_env
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "analyst@churnbrief.local", "password": "analyst-pass-123"},
        )
        assert resp.status_code == 204
        csrf = client.cookies.get("churnbrief_csrf")

        # Missing CSRF header -> 403 CSRF_FAILED
        r_no_hdr = client.post(
            "/api/v1/_test-analyst-write",
            headers={"Origin": "http://localhost:3000"},
        )
        assert r_no_hdr.status_code == 403
        assert r_no_hdr.json()["error"]["code"] == "CSRF_FAILED"

        # Mismatched CSRF token -> 403 CSRF_FAILED
        r_bad_tok = client.post(
            "/api/v1/_test-analyst-write",
            headers={"X-CSRF-Token": "wrong-token", "Origin": "http://localhost:3000"},
        )
        assert r_bad_tok.status_code == 403
        assert r_bad_tok.json()["error"]["code"] == "CSRF_FAILED"

        # Origin mismatch -> 403 CSRF_FAILED
        r_bad_origin = client.post(
            "/api/v1/_test-analyst-write",
            headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example"},
        )
        assert r_bad_origin.status_code == 403
        assert r_bad_origin.json()["error"]["code"] == "CSRF_FAILED"

        for headers in [
            {"X-CSRF-Token": csrf, "Origin": "http://["},
            {b"X-CSRF-Token": b"\xff", b"Origin": b"http://localhost:3000"},
        ]:
            malformed = client.post("/api/v1/_test-analyst-write", headers=headers)
            assert malformed.status_code == 403
            assert malformed.json()["error"]["code"] == "CSRF_FAILED"

        # Missing Origin & Referer -> 403 CSRF_FAILED
        r_no_origin = client.post(
            "/api/v1/_test-analyst-write",
            headers={"X-CSRF-Token": csrf},
        )
        assert r_no_origin.status_code == 403
        assert r_no_origin.json()["error"]["code"] == "CSRF_FAILED"

        # Valid analyst write -> 200, manager-only write -> 403 FORBIDDEN
        r_ok = client.post(
            "/api/v1/_test-analyst-write",
            headers={"X-CSRF-Token": csrf, "Origin": "http://localhost:3000"},
        )
        assert r_ok.status_code == 200

        r_forbidden = client.post(
            "/api/v1/_test-manager-write",
            headers={"X-CSRF-Token": csrf, "Origin": "http://localhost:3000"},
        )
        assert r_forbidden.status_code == 403
        assert r_forbidden.json()["error"]["code"] == "FORBIDDEN"


def test_expired_and_revoked_sessions_rejected(auth_env) -> None:
    app, session_factory, _ = auth_env
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "manager@churnbrief.local", "password": "manager-pass-123"},
            ).status_code
            == 204
        )
        with session_factory() as db:
            sess = db.execute(select(AuthSession)).scalar_one()
            sess.expires_at = datetime.now(UTC) - timedelta(minutes=1)
            db.commit()

        assert client.get("/api/v1/auth/me").status_code == 401

        # Re-login and mark revoked directly in DB
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "manager@churnbrief.local", "password": "manager-pass-123"},
            ).status_code
            == 204
        )
        with session_factory() as db:
            latest = db.execute(
                select(AuthSession).order_by(AuthSession.created_at.desc())
            ).scalars().first()
            assert latest is not None
            latest.revoked_at = datetime.now(UTC)
            db.commit()

        assert client.get("/api/v1/auth/me").status_code == 401


def test_redis_login_rate_limiter_locks_after_five_failures(auth_env) -> None:
    app, _, _ = auth_env
    with TestClient(app) as client:
        for _ in range(5):
            r = client.post(
                "/api/v1/auth/login",
                json={"email": "analyst@churnbrief.local", "password": "wrong-password"},
            )
            assert r.status_code == 401

        r6 = client.post(
            "/api/v1/auth/login",
            json={"email": "analyst@churnbrief.local", "password": "analyst-pass-123"},
        )
        assert r6.status_code == 429
        assert r6.json()["error"]["code"] == "RATE_LIMITED"
