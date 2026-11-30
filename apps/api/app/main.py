"""FastAPI application factory, middleware, error handlers, and health/readiness probes."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from churnbrief_ml.bundle import verify_bundle_manifest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis import Redis
from sqlalchemy import select, text

from app.core.body_limit import BodyLimitMiddleware
from app.core.config import Settings, get_settings
from app.core.db import init_db, reset_db_engine
from app.core.errors import register_exception_handlers
from app.core.logging import RequestIDMiddleware, configure_logging
from app.ml_runtime.loader import (
    ModelRuntimeError,
    load_model_bundle,
    read_current_pointer,
)
from app.modules import ALL_ROUTERS
from app.modules.batches.models import ModelVersion

logger = logging.getLogger("churnbrief.api")


def _check_database_and_current_model(settings: Settings) -> tuple[bool, str | None, str | None]:
    """Verify PostgreSQL connectivity and fetch the active is_current model version."""
    try:
        session_factory = init_db(settings)
        with session_factory() as db:
            db.execute(text("SELECT 1"))
            current_ver = db.execute(
                select(ModelVersion.version).where(ModelVersion.is_current.is_(True))
            ).scalar_one_or_none()
        return True, current_ver, None
    except Exception as exc:
        return False, None, f"database_error: {type(exc).__name__}"


def _check_model_readiness(
    app: FastAPI,
    settings: Settings,
    db_current_version: str | None,
    db_ok: bool,
) -> tuple[bool, dict[str, Any]]:
    """Verify loaded model bundle, filesystem CURRENT pointer, manifest hashes, and DB parity."""
    bundle = getattr(app.state, "model_bundle", None)
    load_error = getattr(app.state, "model_error", None)
    if bundle is None:
        return False, {
            "ok": False,
            "expected_version": settings.expected_model_version,
            "loaded_version": None,
            "detail": load_error or "Model bundle is not loaded",
        }

    models_dir = settings.resolved_model_dir
    try:
        pointer_version = read_current_pointer(models_dir)
    except ModelRuntimeError as exc:
        return False, {
            "ok": False,
            "expected_version": settings.expected_model_version,
            "loaded_version": bundle.version,
            "detail": str(exc),
        }

    if pointer_version != settings.expected_model_version or bundle.version != pointer_version:
        return False, {
            "ok": False,
            "expected_version": settings.expected_model_version,
            "loaded_version": bundle.version,
            "pointer_version": pointer_version,
            "detail": "Model pointer or loaded version disagrees with EXPECTED_MODEL_VERSION",
        }

    try:
        verify_bundle_manifest(bundle.bundle_dir)
    except Exception as exc:
        return False, {
            "ok": False,
            "expected_version": settings.expected_model_version,
            "loaded_version": bundle.version,
            "detail": f"Manifest verification failed: {exc}",
        }

    if db_ok and db_current_version != bundle.version:
        return False, {
            "ok": False,
            "expected_version": settings.expected_model_version,
            "loaded_version": bundle.version,
            "db_current_version": db_current_version,
            "detail": "Database is_current model version disagrees with loaded model",
        }

    return True, {
        "ok": True,
        "expected_version": settings.expected_model_version,
        "loaded_version": bundle.version,
        "model_family": bundle.model_family,
    }


def _check_redis(settings: Settings) -> dict[str, Any]:
    """Check Redis broker connectivity separately from read-only readiness."""
    client: Redis | None = None
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=1.0, socket_timeout=1.0)
        pong = bool(client.ping())
        return {"ok": pong, "detail": "PONG" if pong else "No PONG"}
    except Exception as exc:
        return {"ok": False, "detail": f"redis_unavailable: {type(exc).__name__}"}
    finally:
        if client is not None:
            client.close()


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the ChurnBrief FastAPI application."""
    configure_logging()
    settings = settings_override or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.model_bundle = None
        app.state.model_error = None
        try:
            app.state.model_bundle = load_model_bundle(
                models_dir=settings.resolved_model_dir,
                expected_version=settings.expected_model_version,
            )
            logger.info(
                "Loaded verified model bundle",
                extra={"model_version": app.state.model_bundle.version},
            )
        except ModelRuntimeError as exc:
            app.state.model_error = str(exc)
            logger.warning("Model bundle failed startup verification: %s", exc)
        yield
        reset_db_engine()

    app = FastAPI(title="ChurnBrief API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.model_bundle = None
    app.state.model_error = None

    upload_limit = (
        settings.max_upload_mb * 1024 * 1024 + 64 * 1024,
        f"Upload exceeds the {settings.max_upload_mb} MB file limit with multipart overhead",
    )
    app.add_middleware(
        BodyLimitMiddleware,
        limits={
            "/api/v1/batches": upload_limit,
            "/api/v1/batches/preview": upload_limit,
            "/api/v1/feedback": (32 * 1024, "Feedback request exceeds the size limit"),
        },
    )
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)

    for router in ALL_ROUTERS:
        app.include_router(router, prefix="/api/v1")

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        """Lightweight liveness probe."""
        return {"status": "ok"}

    @app.get("/ready", tags=["ops"])
    def ready() -> JSONResponse:
        """Readiness probe verifying DB, active model hashes/version, and Redis status."""
        active_settings: Settings = app.state.settings
        db_ok, db_current_version, db_err = _check_database_and_current_model(active_settings)
        model_ok, model_info = _check_model_readiness(
            app, active_settings, db_current_version, db_ok
        )
        redis_info = _check_redis(active_settings)

        all_ready = db_ok and model_ok
        payload = {
            "status": "ready" if all_ready else "not_ready",
            "checks": {
                "database": {
                    "ok": db_ok,
                    "current_version": db_current_version,
                    "detail": db_err or "connected",
                },
                "model": model_info,
                "redis": redis_info,
            },
        }
        return JSONResponse(status_code=200 if all_ready else 503, content=payload)

    return app


app = create_app()
