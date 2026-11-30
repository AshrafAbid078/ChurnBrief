"""Explainability HTTP router: GET /customers/{id}/explanation."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db_session, get_request_settings
from app.modules.auth.models import User
from app.modules.explain.schemas import CustomerExplanationResponse
from app.modules.explain.service import get_customer_explanation

router = APIRouter(prefix="/customers", tags=["explain"])


@router.get("/{customer_id}/explanation", response_model=CustomerExplanationResponse)
def customer_explanation(
    customer_id: uuid.UUID,
    request: Request,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> CustomerExplanationResponse:
    """Compute the full 22-feature raw-score SHAP explanation for one customer."""
    settings = get_request_settings(request)
    return get_customer_explanation(
        db,
        customer_id=customer_id,
        bundle=getattr(request.app.state, "model_bundle", None),
        settings=settings,
    )
