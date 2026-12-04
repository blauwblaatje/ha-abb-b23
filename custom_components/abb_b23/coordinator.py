"""Poll an ABB meter."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import logging

from modbus_connection import ModbusConnectionError, ModbusError, ModbusTimeoutError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .const import DOMAIN, MAX_CONSECUTIVE_FAILURES, SCAN_INTERVAL_SECONDS
from .meter import AbbMeter, MeterInfo

_LOGGER = logging.getLogger(__name__)


@dataclass
class AbbRuntimeData:
    """What a loaded entry keeps around."""

    coordinator: AbbCoordinator
    info: MeterInfo


type AbbConfigEntry = ConfigEntry[AbbRuntimeData]


class AbbCoordinator(DataUpdateCoordinator[dict[str, float | None]]):
    """Fetch all measurements of one meter."""

    config_entry: AbbConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: AbbConfigEntry, meter: AbbMeter
    ) -> None:
        """Set up the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.meter = meter
        self._failures = 0

    async def _async_update_data(self) -> dict[str, float | None]:
        """Read the meter, riding out a few failed polls on the last good data."""
        try:
            data = await self.meter.async_read()
        except (ModbusError, OSError) as err:
            self._failures += 1
            cached = self.data_or_none
            # No data yet (first refresh) or out of patience: go unavailable.
            if cached is None or self._failures >= MAX_CONSECUTIVE_FAILURES:
                if isinstance(err, (ModbusTimeoutError, ModbusConnectionError, OSError)):
                    # No answer: the link or meter is down, not misbehaving.
                    raise UpdateFailedUnreachable(
                        f"Meter not reachable: {err}"
                    ) from err
                raise UpdateFailed(f"Error reading meter: {err}") from err
            if self._failures == 1:
                _LOGGER.warning(
                    "Error reading meter, keeping last values for up to %d polls: %s",
                    MAX_CONSECUTIVE_FAILURES - 1,
                    err,
                )
            else:
                _LOGGER.debug("Error reading meter again (%d): %s", self._failures, err)
            return cached
        if 0 < self._failures < MAX_CONSECUTIVE_FAILURES:
            # The coordinator itself logs recovery after it raised UpdateFailed.
            _LOGGER.info("Reading meter recovered after %d failed polls", self._failures)
        self._failures = 0
        return data
