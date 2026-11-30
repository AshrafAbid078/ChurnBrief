from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from redis import Redis
from sqlalchemy.orm import Session

from app.core.csrf import verify_origin
from app.core.deps import get_db_session, get_redis_client, get_request_settings, require_role
from app.modules.auth.models import User, UserRole
from app.modules.feedback.schemas import FeedbackCreateRequest, FeedbackListResponse
from app.modules.feedback.service import list_feedback, save_feedback

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", status_code=204)
def submit_feedback(
    payload: FeedbackCreateRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db_session)],
    redis_client: Annotated[Redis, Depends(get_redis_client)],
) -> Response:
    """Accept a message from a homepage visitor."""
    verify_origin(request, get_request_settings(request).web_origin)
    client_ip = request.client.host if request.client else "unknown"
    save_feedback(db, redis_client, message=payload.message, client_ip=client_ip)
    return Response(status_code=204)


@router.get("", response_model=FeedbackListResponse)
def feedback_inbox(
    _manager: Annotated[User, Depends(require_role(UserRole.MANAGER))],
    db: Annotated[Session, Depends(get_db_session)],
    response: Response,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
) -> FeedbackListResponse:
    """Read the latest feedback in the manager inbox."""
    response.headers["Cache-Control"] = "no-store"
    return list_feedback(db, page=page)
