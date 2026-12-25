# ESP32 Telink SWire Programmer

Vibe coded ESP-IDF firmware for using an ESP32 as a serial-controlled Telink SWire
programmer for TLSR826x and TLSR825x targets.

Originally used ESP32 C3 for testing.

The firmware exposes a small ASCII command shell over the ESP32 UART. It drives a
single open-drain GPIO as SWire using the ESP32 RMT peripheral and can reset the
target with an optional second open-drain GPIO. A Python host helper is included
for scripting raw transfers.

## Status

This repository currently implements:

- GPIO-driven open-drain SWire TX with internal pull-up enabled.
- 10 MHz RMT RX capture for SWS reads. The default ESP32-C3 profile shares
  GPIO4 for TX and RX and does not allocate an RMT TX channel on that pad.
- Idempotent GPIO configuration avoids remuxing a pad already used by RMT RX.
- TLSR826x 2-byte and TLSR825x 3-byte SWire addressing.
- Configurable Telink SWire pulse timings for 0/1 bit encoding.
- Target reset helper.
- Raw byte write/read/transfer commands over serial.
- SPI flash JEDEC ID, status, read, page write, sector erase, and chip erase
  through the target's MSPI registers.
- Python helper for serial automation.

The default chip family is `tlsr826x`, with a 2-byte SWire address. The firmware
startup status and the Python host helper use this default. Select `tlsr825x`
only when programming TLSR825x targets; the interactive `chip` command remains
available to switch families at runtime.

## Hardware

Recommended wiring:

- ESP32 `GND` to target `GND`; a common ground is required.
- ESP32 `GPIO4` to target `SWire/SWS` through a series resistor around
  `750 Ohm`. The default profile uses GPIO4 as a shared open-drain TX/RX pin.
- Do not use ESP32-C3 `GPIO21` as the default SWS input when the UART console
  is routed to GPIO20/21; GPIO21 is the console TX pin in that configuration.
  A separate SWS input is optional and must use a free, board-safe GPIO.
- The internal pull-up is weak. Use an external pull-up to the target IO voltage
  when the target board does not already provide one.
- ESP32 `GPIO5` to target `RESET`; this is the default reset pin and can be
  changed with `pin reset <gpio>`.
- ESP32 `3V3` as an IO reference only when appropriate for the target board. Do
  not power or connect a target beyond ESP32 IO limits.

Use a pull-up on SWire if the target board does not already have one. Start with
4.7 kOhm to 10 kOhm to the target IO voltage. The ESP32 and target must use
compatible IO voltage levels.

## Build And Flash

Install ESP-IDF, then from this project directory. Run the single-wire
regression contract before flashing:

```powershell
python tools\\test_single_wire_rmt_contract.py
idf.py set-target esp32c3
idf.py build
idf.py -p COMx flash monitor
```

Replace `COMx` with the ESP32 serial port.

## Firmware Commands

The monitor baud rate is `115200`. Commands are newline terminated.

```text
help
status
chip tlsr825x|tlsr826x
bitorder lsb|msb
readmode fixed|edge
preset normal|slow|slower|debug|ultra
pin swire <gpio>
pin sws <gpio>
pin reset <gpio|none>
timing <0_low_us> <0_high_us> <1_low_us> <1_high_us> <sample_us>
break [low_us]
reset [low_ms]
activate [reset_ms] [window_ms]
soft-activate [window_ms] [divider]
cpu stop|run
level
sws-test [pulses] [low_ms] [high_ms]
sws-rx-test
sws-rx-scan
write <hex-byte> [hex-byte...]
read <count>
xfer <read-count> <hex-byte> [hex-byte...]
flash id
flash id-slow
flash id-scan
flash status
flash read <addr> <count>
flash write <addr> <hex-byte> [hex-byte...]
flash erase-sector <addr>
flash erase-chip
```

Examples:

```text
pin reset 5
pin swire 4
pin sws 4
chip tlsr826x
activate 10 100
break 200
flash id
flash read 0x000000 16
flash erase-sector 0x000000
flash write 0x000000 02 00 00 00
```

For reset-less wiring, use `pin reset none`, manually power-cycle the target,
then run `soft-activate 600 50`. This TLSR826x-specific command writes the
MCU software-reset register (`0x006F=0x20`), repeatedly sends CPU STOP
(`0x0602=0x05`) during the activation window, writes the SWS divider
(`0x00B2=50`), and immediately reads the divider back. A successful local TX
only means the ESP32 generated the SWire frame; the command reports PASS only
when the readback matches. The `activate` command uses the external RESET pin
and requires it to be connected. The reset-less sequence is based on the
TLSR826x activation flow in [pvvx/TlsrComSwireWriter](https://github.com/pvvx/TlsrComSwireWriter/blob/master/TLSR826xComFlasher.py).

If reset works but SWire does not, first verify the ESP32 pin and pull-up:

```text
level
sws-test 20 50 50
```

`level` should report `DATA 1` when SWire is idle with the pull-up connected.
During `sws-test`, GPIO4 should visibly toggle low/high independent of the
Telink target.

The RMT transport sends SWire bytes MSB-first by default, matching the STM32
programmer waveform encoder. If you are debugging a protocol capture, the
legacy `bitorder` command is still available:

```text
bitorder msb
activate 10 500
sws-read 0x0602 1
flash id
```

If readback is not working, first verify that SWire reads can return non-zero
data and that the target's SWire divider was slowed during activation:

```text
activate 20 2000
sws-echo
sws-probe
sws-rx-test
```

The `soft-activate 600 50` response includes the number of STOP frames sent
and the divider readback. This slows the target's own SWire transmitter; the
target does not automatically slow readback just because the ESP32 master
transmits slowly.

Responses are ASCII:

```text
OK wrote=3
DATA 12 34 AB CD
ERR invalid write byte
```

## Host Helper

Install `pyserial`:

```powershell
python -m pip install pyserial
```

Send raw commands:

```powershell
python tools\telink_swire.py --port COMx raw "status" "break 200" "write 5A 00 FF"
```

Read the flash JEDEC ID:

```powershell
python tools\telink_swire.py --port COMx flash-id --chip tlsr826x
```

The host helper runs `activate` before flash operations by default. That requires
the ESP32 reset GPIO to be wired to the target reset pin.

Read the whole flash to a binary file. The helper reads the JEDEC ID first and
uses the capacity byte to choose the dump size:

```powershell
python tools\telink_swire.py --port COMx flash-dump --chip tlsr826x firmware.bin
```

Read a specific flash range:

```powershell
python tools\telink_swire.py --port COMx flash-read --chip tlsr826x 0x000000 0x80000 dump.bin
```

Write a binary file to flash, erasing covered 4KB sectors first and verifying
each chunk by reading it back:

```powershell
python tools\telink_swire.py --port COMx flash-write --chip tlsr826x 0x000000 firmware.bin
```

For a full firmware replacement, make a backup first with `flash-dump`, then
erase the whole flash before writing:

```powershell
python tools\telink_swire.py --port COMx flash-write --chip tlsr826x --chip-erase 0x000000 firmware.bin
```

Erase a flash region or the whole flash:

```powershell
python tools\telink_swire.py --port COMx flash-erase --chip tlsr826x 0x000000 0x10000
python tools\telink_swire.py --port COMx flash-erase --chip tlsr826x --chip-erase
```

## Timing Notes

The default bit timing follows the documented Telink SWire encoding. The ESP32
drives SWM as open-drain GPIO and captures SWS with RMT at 10 MHz. Bytes are sent
MSB-first by default.

- `0`: low 1 us, high 4 us
- `1`: low 4 us, high 1 us
- sample delay: 2 us

Adjust with the `timing` command for the specific Telink family and target board.
Use a logic analyzer during bring-up; single-wire protocols are sensitive to
pull-up strength, capacitance, and firmware timing jitter.

Telink targets transmit SWire readback at their own `reg_swire_clk_div`
(`0x00b2`) speed. `activate` writes divider `50` after CPU stop so read pulses
are slow enough for ESP32 RMT capture.

Recommended single-wire RMT bring-up sequence (default GPIO4 TX/RX):

```text
status
level
sws-test 20 50 50
sws-rx-scan
chip tlsr826x
pin swire 4
pin sws 21
preset normal
sws-test 20 50 50
activate 20 2000
sws-echo
sws-probe
flash id
flash id
flash id
```

If `flash id` is not stable, repeat with `preset slow`. Use `flash id-slow`
only as a diagnostic; the normal `flash id` path uses the FIFO-assisted flash
read sequence.
