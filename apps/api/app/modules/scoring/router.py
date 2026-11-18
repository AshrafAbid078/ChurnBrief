"""Models HTTP router: GET /models/current."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db_session
from app.modules.auth.models import User
from app.modules.scoring.schemas import ModelInfoResponse
from app.modules.scoring.service import get_current_model_info

router = APIRouter(prefix="/models", tags=["models"])


@router.get("/current", response_model=ModelInfoResponse)
def current_model(
    request: Request,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> ModelInfoResponse:
    """Return active model metadata, untouched-test metrics, calibration curve, and global SHAP."""
    bundle = getattr(request.app.state, "model_bundle", None)
    return get_current_model_info(db, bundle=bundle)
