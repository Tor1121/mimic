<!---
This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.
-->

## How it works

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Use reset settings for the examples. E1 adds a second input match, selectable receive timing, rotating page service and optional PIO modes. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

Mimic is a protocol emulator. It contains four small state machines that each
hold 32 instructions at a time. Count one tick per instruction plus
any delay or stall ticks. The store can load another page. The
instructions read pins, write pins, shift bits and wait, with exact cycle
timing, so a serial protocol (UART, SPI, I2C, ...) is a program of a few
instructions that is loaded after power-up rather than fixed logic.

The instruction set is binary-compatible with the RP2040's PIO: programs
using supported settings run unchanged from the standard `pioasm`. Each state machine has two
32-bit scratch registers, 32-bit input and output shift registers, a 4-word TX
and a 4-word RX FIFO and a fractional clock divider.

A PIO normally has a processor beside it. This chip has none, so it also
contains what such programs borrow from one: FIFO links that pass data from
one machine to the next, a stall watchdog that gets a program off a dead
bus, a CRC unit, a line coder (NRZI, bit stuffing, Manchester) and a
Manchester receiver for 10 Mbit Ethernet. With them it has been shown, in
simulation, as a low-speed USB device, a CAN node, and an Ethernet station
whose host composes ping replies for the chip to transmit, besides the usual UART, SPI, I2C and LED-strip
programs. The USB device has also been found and used by a real computer,
with the chip's Verilog on an FPGA board, and there the Ethernet station
and its host answered a real ping over a cable.

The [ETR board's RP2350](https://github.com/TinyTapeout/tt-demo-pcb/blob/bbf3dd1f771d5aed249b07ddf130b3ddc8261d60/README.md#rp2-pinout)
loads programs over SPI. GPIO17, 18 and 19 drive `ui_in[0]` (select),
`ui_in[1]` (clock) and `ui_in[2]` (data). GPIO36 reads `uo_out[3]`.
These pins support SPI0. The supplied driver uses software SPI.

E1 targets 48 MHz (20.833333 ns). The archived build of `main` passed on
December 17 (`gds` run 50136308829, commit `e8f5b9d`). Verilog replay
passed on the same commit. Across three placements the smallest margins
were +0.6223 ns for slow setup and +0.0291 ns for fast hold.
The full-speed USB tests cover digital logic. An FPGA version worked as a
[keyboard on a real computer](../flow/fpga/de10_standard/README.md#december-21-2026).
Neither establishes electrical performance of the pads.

## How to test

1. For this example, clock the design at 48 MHz and release reset.
2. Over SPI (mode 0, SCK at most clk/8; clk/6 for transactions that only
   write), read register `0x0E`: it returns
   `0x4D494D43`. Hold chip select low for `0E 00 00 00 00`, then release.
   The first returned byte is status. The next four are `43 4D 49 4D`,
   low byte first. See [the bus implementation](../sw/mimic/spi.py).
3. Set `SYSCFG.LOOPBACK`, load the UART transmit and receive programs into two
   state machines and send bytes from one to the other: no external hardware
   is needed. `sw/board/selftest.py` in the repository does exactly this from
   the demo board's microcontroller, and `sw/` contains the assembler, the
   host library and the example programs.

## External hardware

The loopback test needs no external parts. The ETR board has
[separate Pmod headers](https://github.com/TinyTapeout/tt-demo-pcb/blob/bbf3dd1f771d5aed249b07ddf130b3ddc8261d60/README.md#pmods)
for inputs (`ui_in`), outputs (`uo_out`) and bidirectional pins
(`uio[7:0]`). Use [3.3 V logic](https://tinytapeout.com/specs/gpio/#limitations).
I2C needs external pull-up resistors. See the [external parts guide](external-parts.md).
