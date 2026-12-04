"""Shared test setup.

pytest-homeassistant-custom-component lags Home Assistant releases, and this
integration needs 2026.12+, so a bare Home Assistant instance is enough here.
"""

from pathlib import Path
import sys

import pytest

from homeassistant.core import HomeAssistant

# Make ``custom_components.abb_b23`` importable.
sys.path.insert(0, str(Path(__file__).parents[1]))


@pytest.fixture
async def hass(tmp_path: Path):
    """A minimal, unstarted Home Assistant instance."""
    hass = HomeAssistant(str(tmp_path))
    yield hass
    await hass.async_stop(force=True)
