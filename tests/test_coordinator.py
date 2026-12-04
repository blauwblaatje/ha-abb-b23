"""Tests for riding out short read failures in the coordinator."""

from unittest.mock import AsyncMock, MagicMock

from modbus_connection import IllegalDataAddressError, ModbusTimeoutError
import pytest

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.update_coordinator import (
    UpdateFailed,
    UpdateFailedUnreachable,
)

from custom_components.abb_b23.const import DOMAIN, MAX_CONSECUTIVE_FAILURES
from custom_components.abb_b23.coordinator import AbbCoordinator

GOOD = {"active_import_energy_total": 1234.5, "active_power_total": 3300.0}
NEWER = {"active_import_energy_total": 1234.6, "active_power_total": 3310.0}
TIMEOUT = ModbusTimeoutError("read_holding_registers(20480, 32): Response timeout")


def _coordinator(
    hass: HomeAssistant,
    *results,
    state: ConfigEntryState = ConfigEntryState.LOADED,
) -> AbbCoordinator:
    """A coordinator whose meter returns, or raises, ``results`` in turn."""
    entry = ConfigEntry(
        data={},
        discovery_keys={},
        domain=DOMAIN,
        minor_version=1,
        options=None,
        source="user",
        state=state,
        subentries_data=None,
        title="ABB meter",
        unique_id=None,
        version=1,
    )
    meter = MagicMock()
    meter.async_read = AsyncMock(side_effect=list(results))
    return AbbCoordinator(hass, entry, meter)


async def test_cached_data_on_short_failures(hass: HomeAssistant) -> None:
    """One or two failed polls keep the last good values available."""
    assert MAX_CONSECUTIVE_FAILURES == 3
    coordinator = _coordinator(hass, dict(GOOD), TIMEOUT, TIMEOUT, dict(NEWER))

    await coordinator.async_refresh()
    for _ in range(2):
        await coordinator.async_refresh()
        assert coordinator.last_update_success
        assert coordinator.data == GOOD

    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.data == NEWER


async def test_unavailable_on_third_failure(hass: HomeAssistant) -> None:
    """The third failed poll in a row marks the data unavailable."""
    coordinator = _coordinator(
        hass, dict(GOOD), TIMEOUT, TIMEOUT, TIMEOUT, TIMEOUT, dict(NEWER)
    )
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    await coordinator.async_refresh()

    await coordinator.async_refresh()
    assert not coordinator.last_update_success

    # Stays unavailable while failures continue; cached values are not served.
    await coordinator.async_refresh()
    assert not coordinator.last_update_success

    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.data == NEWER


async def test_counter_resets_on_success(hass: HomeAssistant) -> None:
    """Failures must be consecutive to make the data unavailable."""
    coordinator = _coordinator(
        hass, dict(GOOD), TIMEOUT, TIMEOUT, dict(NEWER), TIMEOUT, TIMEOUT
    )
    for _ in range(6):
        await coordinator.async_refresh()
        assert coordinator.last_update_success
    assert coordinator.data == NEWER


async def test_first_refresh_still_fails(hass: HomeAssistant) -> None:
    """With nothing cached yet, the first failure is not hidden."""
    coordinator = _coordinator(hass, TIMEOUT)

    with pytest.raises(UpdateFailedUnreachable):
        await coordinator._async_update_data()


async def test_first_refresh_raises_not_ready(hass: HomeAssistant) -> None:
    """A failing first refresh during setup raises ConfigEntryNotReady."""
    coordinator = _coordinator(
        hass, TIMEOUT, state=ConfigEntryState.SETUP_IN_PROGRESS
    )

    with pytest.raises(ConfigEntryNotReady):
        await coordinator.async_config_entry_first_refresh()


async def test_meter_refusing_required_block_is_an_error(
    hass: HomeAssistant,
) -> None:
    """A meter that answers with an exception is failing, not unreachable."""
    refused = IllegalDataAddressError()
    coordinator = _coordinator(hass, dict(GOOD), refused, refused, refused)
    for _ in range(3):
        await coordinator.async_refresh()

    with pytest.raises(UpdateFailed) as caught:
        await coordinator._async_update_data()
    assert not isinstance(caught.value, UpdateFailedUnreachable)
