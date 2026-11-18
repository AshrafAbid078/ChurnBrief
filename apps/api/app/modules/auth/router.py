"""Auth HTTP router: /auth/login, /auth/logout, and /auth/me."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from redis import Redis
from sqlalchemy.orm import Session

from app.core.deps import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    get_current_session,
    get_current_user,
    get_db_session,
    get_redis_client,
    get_request_settings,
)
from app.modules.auth.models import Session as AuthSession
from app.modules.auth.models import User
from app.modules.auth.schemas import LoginRequest, UserResponse
from app.modules.auth.service import authenticate_and_create_session, revoke_session

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", status_code=204)
def login(
    payload: LoginRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db_session)],
    redis_client: Annotated[Redis, Depends(get_redis_client)],
) -> Response:
    """Authenticate email/password, issue HttpOnly session and CSRF cookies, and return 204."""
    settings = get_request_settings(request)
    client_ip = request.client.host if request.client else "unknown"
    _, _, raw_session, raw_csrf = authenticate_and_create_session(
        db,
        redis_client,
        email=payload.email,
        password=payload.password,
        client_ip=client_ip,
        settings=settings,
    )

    max_age = settings.session_ttl_hours * 3600
    response = Response(status_code=204)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session,
        max_age=max_age,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=raw_csrf,
        max_age=max_age,
        path="/",
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return response


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    auth: Annotated[tuple[AuthSession, User], Depends(get_current_session)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Revoke current session, write audit entry, and clear session/CSRF cookies."""
    auth_session, user = auth
    settings = get_request_settings(request)
    revoke_session(db, auth_session=auth_session, user=user)

    response = Response(status_code=204)
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return response


@router.get("/me", response_model=UserResponse)
def me(user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
    """Return the authenticated user's identity and role."""
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
    )
