"""Authentication, Redis login rate limiting, and session lifecycle service."""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime, timedelta

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import write_audit_log
from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.security import generate_opaque_token, hash_password, hash_token, verify_password
from app.modules.auth.models import Session as AuthSession
from app.modules.auth.models import User, UserRole

logger = logging.getLogger("churnbrief.auth")

LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 15 * 60

# Precomputed once per process so unknown-email logins perform comparable Argon2 work.
_DUMMY_ARGON2_HASH = hash_password("churnbrief-constant-time-dummy-password")


def _rate_limit_key(email: str, client_ip: str) -> str:
    digest = hashlib.sha256(f"{email}|{client_ip}".encode()).hexdigest()
    return f"login_fail:{digest}"


def authenticate_and_create_session(
    db: Session,
    redis_client: Redis,
    *,
    email: str,
    password: str,
    client_ip: str,
    settings: Settings,
) -> tuple[User, AuthSession, str, str]:
    """Verify credentials with Redis rate limiting and create an opaque server-side session."""
    normalized_email = email.strip().lower()
    rl_key = _rate_limit_key(normalized_email, client_ip)

    try:
        current_failures = int(redis_client.get(rl_key) or 0)
    except RedisError as exc:
        logger.error("Redis rate limiter unavailable during login: %s", type(exc).__name__)
        raise AppError(
            status_code=503,
            code=ErrorCode.DISPATCH_ERROR,
            message="Authentication rate limiter is temporarily unavailable",
        ) from exc

    if current_failures >= LOGIN_MAX_FAILURES:
        raise AppError(
            status_code=429,
            code=ErrorCode.RATE_LIMITED,
            message="Too many failed login attempts. Try again in 15 minutes.",
        )

    user = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if user is None:
        verify_password(_DUMMY_ARGON2_HASH, password)
        password_ok = False
    else:
        password_ok = verify_password(user.password_hash, password)

    if user is None or not user.is_active or not password_ok:
        try:
            pipe = redis_client.pipeline()
            pipe.incr(rl_key)
            pipe.expire(rl_key, LOGIN_WINDOW_SECONDS, nx=True)
            pipe.execute()
        except RedisError as exc:
            logger.warning("Failed to record login failure in Redis: %s", type(exc).__name__)
        raise AppError(
            status_code=401,
            code=ErrorCode.UNAUTHENTICATED,
            message="Invalid email or password",
        )

    try:
        redis_client.delete(rl_key)
    except RedisError:
        pass

    raw_session_token = generate_opaque_token(32)
    raw_csrf_token = generate_opaque_token(32)
    now = datetime.now(UTC)
    auth_session = AuthSession(
        user_id=user.id,
        token_hash=hash_token(raw_session_token),
        csrf_hash=hash_token(raw_csrf_token),
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
    )
    db.add(auth_session)
    db.flush()

    write_audit_log(
        db,
        user_id=user.id,
        action="auth.login",
        entity_type="session",
        entity_id=str(auth_session.id),
        payload={"role": UserRole(user.role).value},
    )
    db.commit()
    logger.info("User logged in", extra={"status_code": 204})
    return user, auth_session, raw_session_token, raw_csrf_token


def revoke_session(
    db: Session,
    *,
    auth_session: AuthSession,
    user: User,
) -> None:
    """Revoke the active server-side session and write an audit log entry."""
    auth_session.revoked_at = datetime.now(UTC)
    write_audit_log(
        db,
        user_id=user.id,
        action="auth.logout",
        entity_type="session",
        entity_id=str(auth_session.id),
    )
    db.commit()
    logger.info("User logged out", extra={"status_code": 204})
