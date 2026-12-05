# Mimic

[![gds](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml)
[![test](https://github.com/Tor1121/mimic/actions/workflows/test.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/test.yaml)
[![verify](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml)

A protocol emulator ASIC for Tiny Tapeout (IHP SG13CMOS5L, 8x4 tiles): four
programmable I/O state machines that run unmodified RP2040 PIO programs, built
for a chip that has no CPU next to it.

Entry for the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).

**Status (2026-12-05):** the four-machine design with FIFO links and the CRC
unit passes the whole Tiny Tapeout flow for the 8x4 block (commit b485c77):
place and route, DRC, LVS, timing in every corner, the precheck, and the
whole-chip tests on the netlist that came out of the flow. After routing the
slow-corner path is 23.4 ns (42 MHz; the constraint is 25 MHz) and the cells
fill 45% of the block. Since then the units for USB have been merged (a
clock divider that follows the line, a line coder, and with them a
low-speed USB device in four programs that answers a control read with no
CPU in the loop). They are verified in simulation, on the pins of the
gate-level netlist, and in place-and-route experiments; the sign-off build
with them is running.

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
modelled target, and Pico-PIO-USB sends and receives a full-speed USB packet.
Programs written for this project: JTAG master, PS/2 receiver, DMX512
transmitter.
Machines can be chained: one machine's RX FIFO feeds the next one's TX FIFO
inside the chip, so a UART receiver, a seven-instruction repacker and the
official WS2812 program make a serial-to-LED-strip converter that runs with
no host at all once it is set up.
A shared CRC unit checks and appends CRCs of any width up to 32 on the bits
a program shifts, controlled and read through pins (`jmp pin` on "the CRC
was right"), so a packet's CRC is never in a FIFO and never computed by the
host: USB's CRC5 and CRC16, CAN, SD cards, 1-Wire, CRC-32.

Start with [docs/tutorial.md](docs/tutorial.md): a protocol none of the
example sets contains (DMX512), from its timing diagram to a frame on the
pins of the gate-level netlist, in an 8-instruction program.
Read [docs/architecture.md](docs/architecture.md) for the design and the
reasons, [docs/isa.md](docs/isa.md) for the instruction set,
[docs/registers.md](docs/registers.md) for the register map and
[docs/verification.md](docs/verification.md) for what has been verified and how.

## Layout

```
src/          RTL (Verilog): state machine, FIFOs, core, write sequencer, SPI, Tiny Tapeout top
sw/mimic/     assembler, cycle-accurate reference model, host library, SPI bus, drivers, desk-top bench
sw/examples/  protocol programs (.pio) and a runnable demo
sw/board/     what runs on the demo board next to the chip (MicroPython): connection, self-test
sw/tests/     assembler vs pioasm, model tests, official and third-party programs (pytest)
verif/oracle/    model vs rp2040js on random and official programs
verif/lockstep/  RTL vs model, every register, every clock (cocotb)
verif/formal/    proofs by induction: FIFO pair, write sequencer, SPI block
verif/netlist/   structural check of every latch enable in a netlist
test/         whole-chip tests through the pins; also run at gate level
flow/         synthesis scripts, physical-design experiments
docs/         tutorial, architecture, ISA, registers, verification, AI usage
```

## Running it

```
tools/setup_env.sh            # once: tools, cell library, pioasm (about 2.5 GB)
source ~/mimic-tools/env.sh
make sw                       # assembler vs pioasm, model tests, official examples
make oracle                   # model vs rp2040js (needs node)
make formal                   # proofs by induction: FIFO pair, write sequencer, SPI block
make lockstep                 # RTL vs model   (SEEDS=40 CYCLES=5000 for a long run)
make chip                     # whole chip over SPI
make gl                       # same tests on a gate-level netlist
make synth                    # area report
```

Nothing but Python is needed to try a program on the reference model:

```
cd sw && python3 examples/dmx_demo.py     # prints the decoded frame, writes dmx.vcd
```

## Example

A UART transmitter on machine 0, on the reference model:

```python
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

sim = Sim()                     # the reference model with a host attached
host = sim.host

prog = assemble_one(open("sw/examples/uart_tx.pio").read())
host.load_program(prog, 0)      # into machine 0's own 32-word memory
cfg = SMConfig.for_program(prog)
cfg.set_out_shift(True, False, 32).set_out_pins(12, 1).set_sideset_pins(12)
cfg.set_clkdiv(50e6 / (8 * 115200))
host.sm_init(0, cfg)
host.set_enabled(1)
host.put(0, ord("A"))

sim.run(6000)                   # clocks
sim.write_vcd("uart.vcd", names={12: "tx"})
```

Everything from `host.load_program` to `host.put` is the same on the chip:
there `host` is `Host(SpiBus(xfer))` with `xfer` moving bytes over SPI
(`sw/board/tt_demo.py`), and it is the same again in the simulations of the
RTL and of the gate-level netlist (`test/test.py`).

## License

Apache-2.0. The example programs follow the well-known PIO idioms published in
the Raspberry Pi pico-examples (BSD-3-Clause); they were written for this
project. The pico-examples themselves are read from a pinned checkout by the
tests (as an assembler corpus and as programs to run) and are not
redistributed here. `sw/mimic/drivers/i2c.py` is a port of pico-examples'
`pio_i2c.c` and carries its notice.
