"""Domain module router registry."""

from fastapi import APIRouter

from app.modules.auth.router import router as auth_router
from app.modules.batches.router import router as batches_router
from app.modules.customers.router import router as customers_router
from app.modules.explain.router import router as explain_router
from app.modules.scoring.router import router as models_router

ALL_ROUTERS: list[APIRouter] = [
    auth_router,
    batches_router,
    customers_router,
    explain_router,
    models_router,
]
