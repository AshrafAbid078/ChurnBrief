"""Domain module router registry."""

from fastapi import APIRouter

from app.modules.auth.router import router as auth_router
from app.modules.batches.router import router as batches_router
from app.modules.campaigns.router import actions_router, campaigns_router
from app.modules.customers.router import router as customers_router
from app.modules.explain.router import router as explain_router
from app.modules.feedback.router import router as feedback_router
from app.modules.scoring.router import router as models_router

ALL_ROUTERS: list[APIRouter] = [
    auth_router,
    batches_router,
    actions_router,
    campaigns_router,
    customers_router,
    explain_router,
    feedback_router,
    models_router,
]
