"""Customers HTTP router: GET /customers and GET /customers/{id}."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db_session, get_request_settings
from app.modules.auth.models import User
from app.modules.customers.schemas import CustomerListResponse, CustomerProfileResponse
from app.modules.customers.service import SortOption, get_customer_profile, list_customers

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=CustomerListResponse)
def customers_list(
    request: Request,
    batch_id: uuid.UUID,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
    tier: Literal["high", "medium", "low"] | None = None,
    contract: str | None = None,
    min_tenure: Annotated[int | None, Query(ge=0, le=120)] = None,
    max_tenure: Annotated[int | None, Query(ge=0, le=120)] = None,
    search: str | None = None,
    sort: SortOption = "probability_desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> CustomerListResponse:
    """List customers for a batch with tier, contract, tenure, search, sorting, and pagination."""
    settings = get_request_settings(request)
    return list_customers(
        db,
        batch_id=batch_id,
        settings=settings,
        tier=tier,
        contract=contract,
        min_tenure=min_tenure,
        max_tenure=max_tenure,
        search=search,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/{customer_id}", response_model=CustomerProfileResponse)
def customer_detail(
    customer_id: uuid.UUID,
    request: Request,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> CustomerProfileResponse:
    """Return customer profile, prediction summary, and appearances across uploaded batches."""
    settings = get_request_settings(request)
    return get_customer_profile(db, customer_id=customer_id, settings=settings)
