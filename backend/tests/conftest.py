"""Shared pytest fixtures for MarketPilot AI Phase 2 unit tests."""

import pytest

from marketpilot.core.config import get_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> None:
    get_settings.cache_clear()
