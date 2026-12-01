"""Celery Beat dispatches named tasks without importing their scoring runtime."""

from app.workers.celery_app import create_celery_app

beat_app = create_celery_app(load_worker_tasks=False)
