from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import write_audit_log
from app.core.errors import AppError, ErrorCode
from app.core.security import hash_token
from app.modules.feedback.models import FeedbackMessage
from app.modules.feedback.schemas import FeedbackItemResponse, FeedbackListResponse

FEEDBACK_WINDOW_SECONDS = 10 * 60
FEEDBACK_SUBMISSIONS_PER_WINDOW = 5
FEEDBACK_PAGE_SIZE = 20


def save_feedback(db: Session, redis_client: Redis, *, message: str, client_ip: str) -> None:
    rate_key = f"feedback_submit:{hash_token(client_ip)}"
    try:
        with redis_client.pipeline() as pipe:
            pipe.incr(rate_key)
            pipe.expire(rate_key, FEEDBACK_WINDOW_SECONDS, nx=True)
            attempts, _ = pipe.execute()
    except RedisError as exc:
        raise AppError(
            status_code=503,
            code=ErrorCode.DISPATCH_ERROR,
            message="Feedback is temporarily unavailable. Try again in a moment.",
        ) from exc
    if attempts > FEEDBACK_SUBMISSIONS_PER_WINDOW:
        raise AppError(
            status_code=429,
            code=ErrorCode.RATE_LIMITED,
            message="Too many feedback messages. Try again in 10 minutes.",
        )

    with db.begin():
        entry = FeedbackMessage(message=message)
        db.add(entry)
        db.flush()
        write_audit_log(
            db,
            user_id=None,
            action="feedback.submit",
            entity_type="feedback",
            entity_id=str(entry.id),
        )


def list_feedback(db: Session, *, page: int) -> FeedbackListResponse:
    records = db.scalars(
        select(FeedbackMessage)
        .order_by(FeedbackMessage.created_at.desc(), FeedbackMessage.id.desc())
        .offset((page - 1) * FEEDBACK_PAGE_SIZE)
        .limit(FEEDBACK_PAGE_SIZE + 1)
    ).all()
    return FeedbackListResponse(
        items=[FeedbackItemResponse.model_validate(row) for row in records[:FEEDBACK_PAGE_SIZE]],
        has_more=len(records) > FEEDBACK_PAGE_SIZE,
    )
