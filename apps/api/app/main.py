"""Application factory placeholder for ChurnBrief API."""

from fastapi import FastAPI

from app.modules import ALL_ROUTERS


def create_app() -> FastAPI:
    """Create the FastAPI application instance."""
    app = FastAPI(title="ChurnBrief API", version="0.1.0")
    for router in ALL_ROUTERS:
        app.include_router(router, prefix="/api/v1")
    return app
