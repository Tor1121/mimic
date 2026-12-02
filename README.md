# Mimic

[![gds](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml)
[![test](https://github.com/Tor1121/mimic/actions/workflows/test.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/test.yaml)
[![verify](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml)

A protocol emulator ASIC for Tiny Tapeout (IHP SG13CMOS5L, 8x4 tiles): four
programmable I/O state machines that run unmodified RP2040 PIO programs, built
for a chip that has no CPU next to it.

Entry for the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).

**Status (2026-12-02):** RTL complete for the core feature set and verified in
simulation, including on a gate-level netlist with the foundry's cell models,
against an independent PIO emulator and with the official PIO example
programs. The four-machine design places and routes in the 8x4 block
(detailed routing clean in an experiment build); the full sign-off run with
DRC and the Tiny Tapeout precheck is in progress. Getting there took a
redesign of the storage around what this process can route, described in
[docs/architecture.md](docs/architecture.md), section 6.
See [STATUS.md](STATUS.md).

## What it is

- Binary-compatible with PIO: assemble with the standard `pioasm`.
- 4 state machines, 32-bit registers, 4+4 word FIFOs, fractional clock dividers.
- A 32-word program memory for each machine (PIO has 32 words for all four):
  no relocation, one full program per machine, one load can go to several.
- Stall watchdog: a program stuck on a dead bus recovers by itself.
- Per-pad invert of level, output enable and input (open-drain buses, clock
  polarity), internal loopback, directly readable registers, streamed SPI host
  interface with 8, 16 or 32-bit FIFO words.

Runs the official pico-examples programs as `pioasm` emits them: UART, SPI,
I2C master, WS2812, Manchester and differential Manchester, quadrature
decoders, PWM, NEC infrared, one-wire, HUB75 and the rest: all 34, each with a
test in `sw/tests/`.
By other people: the Raspberry Pi Debug Probe's SWD program reads and writes a
modelled target, and Pico-PIO-USB sends and receives a full-speed USB packet. Programs written for this project: JTAG master, PS/2 receiver.

Read [docs/architecture.md](docs/architecture.md) for the design and the
reasons, [docs/isa.md](docs/isa.md) for the instruction set,
[docs/registers.md](docs/registers.md) for the register map and
[docs/verification.md](docs/verification.md) for what has been verified and how.

## Layout

```
src/        RTL (Verilog): state machine, FIFOs, core, SPI, Tiny Tapeout top
sw/mimic/   assembler, cycle-accurate reference model, host library, drivers
sw/examples/  protocol programs (.pio)
sw/tests/   assembler vs pioasm, model tests, official examples, I2C (pytest)
verif/oracle/    model vs rp2040js on random and official programs
verif/lockstep/  RTL vs model, every register, every clock (cocotb)
test/       whole-chip tests through the pins; also run at gate level
flow/       synthesis scripts and area reports
docs/       architecture, ISA, registers, verification, AI usage
```

## Running it

```
tools/setup_env.sh            # once: tools, cell library, pioasm (about 2.5 GB)
source ~/mimic-tools/env.sh
make sw                       # assembler vs pioasm, model tests, official examples
make oracle                   # model vs rp2040js (needs node)
make formal                   # FIFO proof by induction
make lockstep                 # RTL vs model   (SEEDS=40 CYCLES=5000 for a long run)
make chip                     # whole chip over SPI
make gl                       # same tests on a gate-level netlist
make synth                    # area report
```

## Example

```python
from mimic.asm import assemble_one
from mimic.host import Host, SMConfig

prog = assemble_one(open("sw/examples/uart_tx.pio").read())
host.load_program(prog, base=0)
cfg = SMConfig.for_program(prog, base=0)
cfg.set_out_shift(True, False, 32).set_out_pins(12, 1).set_sideset_pins(12)
cfg.set_clkdiv(50e6 / (8 * 115200))
host.sm_init(0, cfg)
host.set_enabled(1)
host.put(0, ord("A"))
```

`host` is the same object whether it talks to the Python model, the RTL in
simulation or the chip.

## License

Apache-2.0. The example programs follow the well-known PIO idioms published in
the Raspberry Pi pico-examples (BSD-3-Clause); they were written for this
project. The pico-examples themselves are read from a pinned checkout by the
tests (as an assembler corpus and as programs to run) and are not
redistributed here. `sw/mimic/drivers/i2c.py` is a port of pico-examples'
`pio_i2c.c` and carries its notice.
