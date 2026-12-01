<!---
This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.
-->

## How it works

Mimic is a protocol emulator. It contains four small state machines that each
execute one instruction per clock from a 64-word program memory. The
instructions read pins, write pins, shift bits and wait, with exact cycle
timing, so a serial protocol (UART, SPI, I2C, ...) is a program of a few
instructions that is loaded after power-up rather than fixed logic.

The instruction set is binary-compatible with the RP2040's PIO: programs
assembled with the standard `pioasm` run unchanged. Each state machine has two
32-bit scratch registers, 32-bit input and output shift registers, a 4-word TX
and a 4-word RX FIFO, a fractional clock divider, and its own 32-word window
into program memory. A stall watchdog lets a program recover by itself when a
bus stops responding.

A host (the RP2 on the demo board) loads programs and exchanges data through an
SPI slave interface on `ui_in[2:0]` and `uo_out[3]`.

## How to test

1. Clock the design at up to 50 MHz and release reset.
2. Over SPI (mode 0, SCK at most clk/8), read register `0x0E`: it returns
   `0x4D494D43`.
3. Set `SYSCFG.LOOPBACK`, load the UART transmit and receive programs into two
   state machines and send bytes from one to the other: no external hardware
   is needed. `sw/` in the repository contains the assembler, the host library
   and example programs.

## External hardware

None required. Protocol pins are on the bidirectional PMOD (`uio[7:0]`), the
output PMOD and the input PMOD; connect whatever device you want to talk to.
I2C needs external pull-up resistors.
