"""Registry importing all ORM model modules so Base.metadata is complete."""

from app.core.audit import AuditLog
from app.modules.auth.models import Session, User, UserRole
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.campaigns.models import (
    ActionCatalog,
    Campaign,
    CampaignAction,
    CampaignAssignment,
    CampaignOutcome,
)
from app.modules.customers.models import Customer, Prediction
from app.modules.feedback.models import FeedbackMessage

__all__ = [
    "ActionCatalog",
    "AuditLog",
    "Campaign",
    "CampaignAction",
    "CampaignAssignment",
    "CampaignOutcome",
    "Customer",
    "FeedbackMessage",
    "ModelVersion",
    "Prediction",
    "Session",
    "UploadBatch",
    "User",
    "UserRole",
]
