"""Pydantic v2 schemas for authentication."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from app.modules.auth.models import UserRole


class LoginRequest(BaseModel):
    """Email and password credentials for session login."""

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=512)


class UserResponse(BaseModel):
    """Public profile of the currently authenticated user."""

    id: uuid.UUID
    email: str
    full_name: str | None
    role: UserRole
    is_active: bool
