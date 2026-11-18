"""Structured JSON logging with request-ID propagation and secret/PII redaction."""

from __future__ import annotations

import contextvars
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

request_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "secret",
        "secret_key",
        "csrf_secret",
        "token",
        "session_token",
        "churnbrief_session",
        "churnbrief_csrf",
        "x-csrf-token",
        "cookie",
        "authorization",
    }
)


def redact_value(value: str) -> str:
    """Redact a customer identifier or sensitive string for logs."""
    if len(value) <= 4:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


def sanitize_log_extra(extra: dict[str, Any]) -> dict[str, Any]:
    """Strip or redact sensitive keys from structured log payloads."""
    sanitized: dict[str, Any] = {}
    for key, val in extra.items():
        if key.lower() in _SENSITIVE_KEYS:
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = val
    return sanitized


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line JSON with request_id context."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_ctx.get(),
        }
        for attr in ("batch_id", "job_id", "model_version", "customer_id_redacted", "status_code"):
            val = getattr(record, attr, None)
            if val is not None:
                payload[attr] = val
        return json.dumps(payload, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root/app logger with structured JSON formatting."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    app_logger = logging.getLogger("churnbrief")
    app_logger.handlers.clear()
    app_logger.addHandler(handler)
    app_logger.setLevel(level)
    app_logger.propagate = False


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a unique X-Request-ID per request and bind it into request_id_ctx."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)
