"""Celery application configuration, beat schedule, and worker model bundle cache."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

from celery import Celery
from celery.signals import worker_init, worker_ready

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging

if TYPE_CHECKING:
    from app.ml_runtime.loader import LoadedModelBundle

logger = logging.getLogger("churnbrief.workers")

_BUNDLE_CACHE: dict[tuple[Path, str], LoadedModelBundle] = {}


def create_celery_app(
    settings: Settings | None = None, *, load_worker_tasks: bool = True
) -> Celery:
    """Build configured Celery instance bound to REDIS_URL with 60s reconciliation beat."""
    cfg = settings or get_settings()
    app = Celery(
        "churnbrief_workers",
        broker=cfg.redis_url,
        backend=cfg.redis_url,
        include=(["app.workers.tasks", "app.workers.reconciliation"] if load_worker_tasks else []),
    )
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_reject_on_worker_lost=True,
        broker_connection_retry_on_startup=True,
        result_expires=3600,
        beat_schedule={
            "reconcile-batches-every-60s": {
                "task": "app.workers.reconciliation.reconcile_batches",
                "schedule": 60.0,
            },
            "reconcile-campaign-previews-every-60s": {
                "task": "app.workers.reconciliation.reconcile_campaign_previews",
                "schedule": 60.0,
            },
        },
    )
    return app


celery_app = create_celery_app()


def get_worker_bundle(settings: Settings | None = None) -> LoadedModelBundle:
    """Load and verify the expected model bundle once per (model_dir, version) pair."""
    from app.ml_runtime.loader import load_model_bundle

    cfg = settings or get_settings()
    resolved_dir = cfg.resolved_model_dir
    key = (resolved_dir, cfg.expected_model_version)
    cached = _BUNDLE_CACHE.get(key)
    if cached is not None:
        return cached
    bundle = load_model_bundle(
        models_dir=resolved_dir,
        expected_version=cfg.expected_model_version,
    )
    _BUNDLE_CACHE[key] = bundle
    return bundle


def clear_worker_bundle_cache() -> None:
    """Reset cached model bundles (used in tests)."""
    _BUNDLE_CACHE.clear()


@worker_init.connect
def _on_worker_init(**_kwargs: object) -> None:
    """Configure JSON logs and verify the expected model bundle when worker starts."""
    configure_logging()
    cfg = get_settings()
    bundle = get_worker_bundle(cfg)
    logger.info(
        "Celery worker initialized model_version=%s model_family=%s",
        bundle.version,
        bundle.model_family,
        extra={"model_version": bundle.version},
    )


@worker_ready.connect
def _on_worker_ready(**_kwargs: object) -> None:
    """Publish hosted readiness only after Celery has connected to the broker."""
    readiness_file = os.environ.get("CHURNBRIEF_WORKER_READY_FILE")
    if readiness_file:
        Path(readiness_file).write_text("ok\n", encoding="utf-8")
