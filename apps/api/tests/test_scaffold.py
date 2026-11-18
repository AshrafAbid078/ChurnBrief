"""Scaffold smoke tests for churnbrief-api."""

import churnbrief_ml
from fastapi import FastAPI

from app.main import create_app


def test_create_app_returns_fastapi() -> None:
    """Verify the FastAPI factory and path dependency on churnbrief_ml work."""
    app = create_app()
    assert isinstance(app, FastAPI)
    assert app.title == "ChurnBrief API"
    assert churnbrief_ml.__version__ == "0.1.0"
