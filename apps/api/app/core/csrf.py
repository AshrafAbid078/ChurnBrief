"""Double-submit CSRF and Origin/Referer validation."""

from __future__ import annotations

import secrets
from urllib.parse import urlsplit

from fastapi import Request

from app.core.errors import AppError, ErrorCode
from app.core.security import hash_token


def _normalize_origin(url: str) -> str | None:
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username is not None:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def verify_origin(request: Request, expected_web_origin: str) -> None:
    """Ensure Origin (or fallback Referer origin) matches WEB_ORIGIN."""
    expected = _normalize_origin(expected_web_origin)
    if expected is None:
        raise AppError(
            status_code=403,
            code=ErrorCode.CSRF_FAILED,
            message="Invalid configured web origin",
        )

    origin_hdr = request.headers.get("origin")
    if origin_hdr is not None:
        if origin_hdr.strip().lower() != expected:
            raise AppError(
                status_code=403,
                code=ErrorCode.CSRF_FAILED,
                message="Request Origin does not match WEB_ORIGIN",
            )
        return

    referer_hdr = request.headers.get("referer")
    if referer_hdr is not None and _normalize_origin(referer_hdr) == expected:
        return

    raise AppError(
        status_code=403,
        code=ErrorCode.CSRF_FAILED,
        message="Missing or mismatched Origin/Referer header",
    )


def verify_csrf_tokens(
    request: Request,
    *,
    expected_csrf_hash: str,
    expected_web_origin: str,
    csrf_cookie_name: str = "churnbrief_csrf",
) -> None:
    """Enforce Origin check and double-submit CSRF token + DB session hash check."""
    verify_origin(request, expected_web_origin)

    cookie_token = request.cookies.get(csrf_cookie_name) or ""
    header_token = request.headers.get("x-csrf-token") or ""
    if not cookie_token or not header_token:
        raise AppError(
            status_code=403,
            code=ErrorCode.CSRF_FAILED,
            message="Missing CSRF token",
        )

    if not secrets.compare_digest(header_token.encode(), cookie_token.encode()):
        raise AppError(
            status_code=403,
            code=ErrorCode.CSRF_FAILED,
            message="CSRF token mismatch",
        )

    if not secrets.compare_digest(hash_token(header_token), expected_csrf_hash):
        raise AppError(
            status_code=403,
            code=ErrorCode.CSRF_FAILED,
            message="CSRF token does not match session",
        )
