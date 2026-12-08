# ABB B21/B23/B24 energy meter for Home Assistant

Reads ABB B21, B23 and B24 kWh meters over Modbus RTU, using Home Assistant's
shared Modbus connections (HA 2026.12+). One config entry per meter; meters on
the same RS-485 bus share one connection automatically.

This is an unofficial integration, not affiliated with or endorsed by ABB.
The ABB logo is a trademark of ABB.

The bus can be reached through:

- an **ESPHome serial proxy** (e.g. a LilyGO T-CAN485 with a `serial_proxy:`
  entry, `port_type: RS485`, on its RS-485 UART),
- a local USB-RS-485 adapter, or
- a Modbus TCP gateway.

## Install

Marketplace (HACS) → ⋮ → *Custom repositories* → add this repository as an
*Integration*, install, restart Home Assistant.

## Set up

*Settings → Devices & services → Add integration → ABB B21/B23/B24 energy meter*

1. Pick **Serial port**, then the port listed under *Serial proxies*.
2. Baud rate / parity / stop bits must match the meter (factory: 19200, even, 1).
3. Enter the meter's Modbus address. Repeat for each meter; the form
   pre-fills the port and the next address.

## Sensors

Voltages (L-N, and L-L disabled by default), currents, active/reactive/apparent
power (total and per phase), frequency, power factor (per phase disabled by
default, see below), and the total energy
accumulators (import / export / net, full 64-bit), and active import energy
per phase. Quantities the meter variant does not measure (it reports an
"invalid" value, e.g. reactive power on a B23 112-100) are not created.

Per-phase power factor is disabled by default: the B23 112-10E reports it as
invalid even under load (only the total power factor is available). Enable
the sensors if your meter does report it.

Diagnostics:

- **Power failures**: the meter's power fail counter.
- **Meter problem**: on while the meter has any error or alarm flag set. The
  manual does not document what each bit means, so the raw error, warning,
  alarm and information flag words are shown as attributes.

## Polling and dropped frames

The meter is polled every 10 seconds. A request that gets no answer (e.g. a
frame lost over WiFi to a serial proxy) is retried once. If a poll still
fails, the sensors keep their last values; only after 3 failed polls in a row
(~30 s) do they become unavailable. Cached values are shown again unchanged,
so energy totals never go backwards.
