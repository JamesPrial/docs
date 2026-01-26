"""
Pytest configuration and shared fixtures for Stage 1 Discovery tests.
"""

import pytest
import sys
from pathlib import Path


def pytest_configure(config):
    """Configure pytest for discovery script testing."""
    # Add markers for test categorization
    config.addinivalue_line(
        "markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')"
    )
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests"
    )


@pytest.fixture(scope="session")
def scripts_dir():
    """Return the path to the scripts/core directory."""
    return Path(__file__).parent.parent / "scripts" / "core"


@pytest.fixture(scope="session")
def check_scripts_exist(scripts_dir):
    """
    Check if required scripts exist.
    This is a session-scoped fixture that runs once.
    """
    required_scripts = [
        "discover_sitemap.py",
        "filter_urls.py",
        "check_freshness.py",
    ]

    missing = []
    for script in required_scripts:
        if not (scripts_dir / script).exists():
            missing.append(script)

    if missing:
        pytest.skip(
            f"Required scripts not found: {', '.join(missing)}. "
            f"These tests are designed to run against implementations in {scripts_dir}"
        )
