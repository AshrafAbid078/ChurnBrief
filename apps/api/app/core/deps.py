"""FastAPI dependencies for DB, Redis, session auth, CSRF enforcement, and roles."""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.csrf import verify_csrf_tokens
from app.core.db import init_db
from app.core.errors import AppError, ErrorCode
from app.core.security import hash_token
from app.ml_runtime.loader import LoadedModelBundle

SESSION_COOKIE_NAME = "churnbrief_session"
CSRF_COOKIE_NAME = "churnbrief_csrf"
_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def get_request_settings(request: Request) -> Settings:
    """Return app-scoped Settings (respecting test overrides)."""
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def get_db_session(request: Request) -> Iterator[Session]:
    """Yield one SQLAlchemy session bound to the app's configured DATABASE_URL."""
    settings = get_request_settings(request)
    session_factory = init_db(settings)
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def get_redis_client(request: Request) -> Iterator[Redis]:
    """Yield a Redis client for rate limiting or broker operations."""
    settings = get_request_settings(request)
    client = Redis.from_url(settings.redis_url, socket_connect_timeout=2.0, socket_timeout=2.0)
    try:
        yield client
    finally:
        client.close()


def get_loaded_bundle(request: Request) -> LoadedModelBundle:
    """Return the startup-verified model bundle or raise MODEL_UNAVAILABLE."""
    bundle = getattr(request.app.state, "model_bundle", None)
    if bundle is None:
        detail = getattr(request.app.state, "model_error", None) or "Model bundle unavailable"
        raise AppError(
            status_code=503,
            code=ErrorCode.MODEL_UNAVAILABLE,
            message="Model runtime is unavailable",
            details={"reason": detail},
        )
    return bundle


def get_current_session(
    request: Request,
    db: Annotated[Session, Depends(get_db_session)],
) -> tuple[Any, Any]:
    """Resolve opaque session cookie to an active session/user and enforce CSRF on writes."""
    from app.modules.auth.models import Session as AuthSession
    from app.modules.auth.models import User

    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise AppError(
            status_code=401,
            code=ErrorCode.UNAUTHENTICATED,
            message="Authentication required",
        )

    token_digest = hash_token(raw_token)
    row = db.execute(
        select(AuthSession, User)
        .join(User, User.id == AuthSession.user_id)
        .where(AuthSession.token_hash == token_digest)
    ).one_or_none()

    if row is None:
        raise AppError(
            status_code=401,
            code=ErrorCode.UNAUTHENTICATED,
            message="Invalid session",
        )

    auth_session, user = row
    now = datetime.now(UTC)
    if auth_session.revoked_at is not None or auth_session.expires_at <= now:
        raise AppError(
            status_code=401,
            code=ErrorCode.UNAUTHENTICATED,
            message="Session has expired or been revoked",
        )

    if not user.is_active:
        raise AppError(
            status_code=401,
            code=ErrorCode.UNAUTHENTICATED,
            message="User account is inactive",
        )

    if request.method.upper() in _STATE_CHANGING_METHODS:
        settings = get_request_settings(request)
        verify_csrf_tokens(
            request,
            expected_csrf_hash=auth_session.csrf_hash,
            expected_web_origin=settings.web_origin,
            csrf_cookie_name=CSRF_COOKIE_NAME,
        )

    return auth_session, user


def get_current_user(
    auth: Annotated[tuple[Any, Any], Depends(get_current_session)],
) -> Any:
    """Return the authenticated active user."""
    return auth[1]


def require_role(*allowed_roles: Any) -> Callable[..., Any]:
    """FastAPI dependency enforcing backend role-based authorization."""
    from app.modules.auth.models import UserRole

    allowed = {UserRole(r) for r in allowed_roles}

    def _check_role(user: Annotated[Any, Depends(get_current_user)]) -> Any:
        if UserRole(user.role) not in allowed:
            raise AppError(
                status_code=403,
                code=ErrorCode.FORBIDDEN,
                message="You do not have permission to perform this action",
            )
        return user

    return _check_role
