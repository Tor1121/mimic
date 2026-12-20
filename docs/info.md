<!---
This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.
-->

## How it works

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

A host (the RP2 on the demo board) loads programs and exchanges data through an
SPI slave interface on `ui_in[2:0]` and `uo_out[3]`.

The chip meets 48 MHz (20.833333 ns). `main`'s build of this source passed on
December 17 (`gds` run 50136308829, commit `e8f5b9d`). Verilog replay
passed on the same commit. Across three placements the smallest margins
were +0.6223 ns for slow setup and +0.0291 ns for fast hold.
The full-speed USB tests cover digital
logic only. They do not establish electrical performance of the pads.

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

The loopback test needs no external parts. For a real bus, verify the
Pmod wiring against the project's pin map and provide the interface
parts the bus needs. I2C needs external pull-up resistors. See the
[external parts guide](external-parts.md).
