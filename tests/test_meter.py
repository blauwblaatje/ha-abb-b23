"""Tests for reading the meter over a mocked Modbus unit."""

from unittest.mock import AsyncMock, MagicMock

from modbus_connection import (
    ClientClosedError,
    IllegalDataAddressError,
    ModbusConnectionError,
    ModbusTimeoutError,
)
import pytest

from custom_components.abb_b23.meter import AbbMeter, create_modbus_params
from custom_components.abb_b23.registers import (
    BLOCKS,
    ENERGY,
    PHASE_ENERGY,
    STATUS,
    block_keys,
)


def _mock_unit(failures: dict[int, list[Exception]]) -> MagicMock:
    """Return a unit that answers zeros, after raising ``failures[address]`` in turn."""
    pending = {address: list(errors) for address, errors in failures.items()}

    async def read(address: int, count: int) -> list[int]:
        if pending.get(address):
            raise pending[address].pop(0)
        return [0] * count

    unit = MagicMock()
    unit.read_holding_registers = AsyncMock(side_effect=read)
    return unit


def _reads_of(unit: MagicMock, address: int) -> int:
    return sum(
        1 for call in unit.read_holding_registers.call_args_list if call.args[0] == address
    )


@pytest.mark.parametrize(
    "error",
    [
        ModbusTimeoutError(
            "read_holding_registers(20480, 32): Response timeout after 2.0 seconds"
        ),
        ModbusConnectionError("connection lost"),
    ],
)
async def test_retry_succeeds_on_second_try(error: Exception) -> None:
    """A lost request is retried once and the poll still succeeds."""
    unit = _mock_unit({ENERGY.address: [error]})

    values = await AbbMeter(unit).async_read()

    assert _reads_of(unit, ENERGY.address) == 2
    assert set(values) == {key for block in BLOCKS for key in block_keys(block)}


async def test_retry_only_once() -> None:
    """Two lost requests for the same block fail the poll."""
    unit = _mock_unit(
        {ENERGY.address: [ModbusTimeoutError("t1"), ModbusTimeoutError("t2")]}
    )

    with pytest.raises(ModbusTimeoutError, match="t2"):
        await AbbMeter(unit).async_read()

    assert _reads_of(unit, ENERGY.address) == 2
    # Blocks after the failing one are not read.
    assert _reads_of(unit, PHASE_ENERGY.address) == 0


async def test_closed_client_not_retried() -> None:
    """A deliberately closed connection is not retried."""
    unit = _mock_unit({ENERGY.address: [ClientClosedError("closed")]})

    with pytest.raises(ClientClosedError):
        await AbbMeter(unit).async_read()

    assert _reads_of(unit, ENERGY.address) == 1


async def test_exception_response_on_optional_block_not_retried() -> None:
    """An optional block the meter refuses yields None values, without a retry."""
    unit = _mock_unit(
        {
            PHASE_ENERGY.address: [IllegalDataAddressError()],
            STATUS.address: [IllegalDataAddressError()],
        }
    )

    values = await AbbMeter(unit).async_read()

    assert _reads_of(unit, PHASE_ENERGY.address) == 1
    assert _reads_of(unit, STATUS.address) == 1
    for block in (PHASE_ENERGY, STATUS):
        assert all(values[key] is None for key in block_keys(block))


async def test_exception_response_on_required_block_not_retried() -> None:
    """A required block the meter refuses fails the poll at once."""
    unit = _mock_unit({ENERGY.address: [IllegalDataAddressError()]})

    with pytest.raises(IllegalDataAddressError):
        await AbbMeter(unit).async_read()

    assert _reads_of(unit, ENERGY.address) == 1


@pytest.mark.parametrize(("stored", "expected"), [("E", "E"), ("e", "E"), ("n", "N")])
def test_parity_any_case(stored: str, expected: str) -> None:
    """Entries store parity upper case (before 0.3.2) or lower case (since)."""
    params = create_modbus_params(
        {
            "type": "serial",
            "device": "/dev/ttyUSB0",
            "baudrate": 19200,
            "parity": stored,
            "stopbits": 1,
        }
    )
    assert params.parity == expected
