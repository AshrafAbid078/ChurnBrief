"""Scaffold smoke tests for churnbrief_ml."""

import churnbrief_ml


def test_package_imports() -> None:
    """Verify the shared ML package exposes its version."""
    assert churnbrief_ml.__version__ == "0.1.0"
