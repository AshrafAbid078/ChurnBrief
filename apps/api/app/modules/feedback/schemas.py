import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class FeedbackCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=10, max_length=2000, pattern=r"^[^\x00]+$"
        ),
    ]


class FeedbackItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    message: str
    created_at: datetime


class FeedbackListResponse(BaseModel):
    items: list[FeedbackItemResponse]
    has_more: bool
