"""Smoke tests verifying package structure and imports for Milestone 1."""

import importlib

import market_intelligence


def test_package_version_is_defined() -> None:
    """Verify the top-level package exposes a version string."""
    assert isinstance(market_intelligence.__version__, str)
    assert market_intelligence.__version__ == "0.1.0"


def test_subpackages_are_importable() -> None:
    """Verify all scaffolded subpackages import cleanly without side effects."""
    subpackages = [
        "ingestion",
        "storage",
        "validation",
        "analytics",
        "research",
        "features",
        "models",
        "portfolio",
        "news",
        "assistant",
    ]
    for subpkg in subpackages:
        module = importlib.import_module(f"market_intelligence.{subpkg}")
        assert module.__name__ == f"market_intelligence.{subpkg}"
