# Mimic

[![gds](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml)
[![test](https://github.com/Tor1121/mimic/actions/workflows/test.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/test.yaml)
[![verify](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml)

**A chip that learns protocols after it is made.** Mimic contains four tiny
processors whose only job is to set pins, read pins and count time exactly.
A protocol (UART, SPI, I2C, LED strips, USB, CAN, ...) is a short program that you
load into the chip over a serial link. A new protocol is a new program, not a
new chip.

It is an entry for the [Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/),
designed for manufacture through [Tiny Tapeout](https://tinytapeout.com) in a
130 nm process.

## The idea in one example

This is a complete serial-port (UART) transmitter for Mimic. Four
instructions:

```
    pull       side 1 [7]  ; line high (stop bit / idle); fetch the next byte
    set x, 7   side 0 [7]  ; line low for 8 ticks (start bit); 8 bits to go
bitloop:
    out pins, 1            ; put one data bit on the pin ...
    jmp x-- bitloop   [6]  ; ... keep it there for 8 ticks in total; repeat
```

Every instruction takes exactly one tick, so *timing is counting
instructions*: a bit that must last 8 ticks is written as instructions that
add up to 8. Change the program and the same chip speaks a different
protocol. [docs/start-here.md](docs/start-here.md) walks through this
program line by line.

The instruction set is that of the Raspberry Pi Pico's PIO block, so existing
PIO programs run unchanged. What Mimic adds is everything a PIO program
normally relies on a neighbouring processor for, because this chip has none.

## Start here

New to this kind of chip? Read in this order.

| Step | Read | Time | What you get |
| --- | --- | --- | --- |
| 1 | [docs/start-here.md](docs/start-here.md) | 20 min | What the chip is for, how it works, what the words mean. Assumes one digital logic course |
| 2 | [Try it](#try-it) below | 5 min | The UART program running on your laptop, with a waveform to look at |
| 3 | [docs/tutorial.md](docs/tutorial.md) | 20 min | A protocol nobody gave us (DMX512, stage lighting) built from its timing diagram, including the mistake the tests caught |
| 4 | [docs/architecture.md](docs/architecture.md) | 1 h+ | Why the chip is built the way it is. Each section starts with a short plain summary; read just those for the 10-minute version |

Short of time, or here to judge it? [docs/tour.md](docs/tour.md) is a
fifteen-minute tour: each claim with the evidence for it, and a list of
what has not been shown.

Reference material, for when you need it:

| | |
| --- | --- |
| [docs/protocols.md](docs/protocols.md) | Every protocol, the program that speaks it, and how far it was tested |
| [docs/glossary.md](docs/glossary.md) | Every term used here, in plain language |
| [docs/isa.md](docs/isa.md) | The instruction set, precisely |
| [docs/registers.md](docs/registers.md) | Every setting of the chip |
| [docs/verification.md](docs/verification.md) | What has been checked, how, and the record of each run |
| [docs/ai-usage.md](docs/ai-usage.md) | What the AI did and what the human decided |
| [STATUS.md](STATUS.md) | Where the project stands today and what is next |

## What the competition asks, and where the answer is

The left column is the competition's own wording
([announcement](https://blog.janestreet.com/protocol-emulator-asic-competition/)).

| The competition asks | The answer in one line | Where to look |
| --- | --- | --- |
| "Can the chip be reprogrammed to support protocols it wasn't designed for?" | A protocol is a program of at most 32 instructions, loaded over SPI. The instruction set is the Pico's, so programs that already exist for it run unchanged: 34 from Raspberry Pi's examples, 22 by other people | [docs/tutorial.md](docs/tutorial.md) builds one from a timing diagram; [docs/protocols.md](docs/protocols.md) lists them all |
| Which protocols are demonstrated | 21 protocol families tested against the protocol itself, among them a USB device, a CAN node and Ethernet sending | [docs/protocols.md](docs/protocols.md) |
| Anything unique the architecture makes possible | Existing PIO programs as they are; machines that feed each other without a host; a watchdog that gets a program off a dead bus; answers inside USB's and CAN's time limits with the host on a slow serial link; a logic analyser that is a one-instruction program, with no hardware of its own | [docs/tour.md](docs/tour.md), section 4; [docs/architecture.md](docs/architecture.md), section 7; [docs/logic-analyser.md](docs/logic-analyser.md) |
| How it was designed | Each decision with its reason and its cost, including the design that did not fit and how it was made to | [docs/architecture.md](docs/architecture.md), section 6 above all |
| How it was verified | Six layers, from the official assembler's output to proofs, each run recorded with its date | [docs/verification.md](docs/verification.md) |
| A passing GDS and precheck from the Tiny Tapeout flow | Run 47703655657: every job passed | [Status](#status) below |
| Gate-level simulation ("strongly recommended") | The whole-chip tests pass on the netlist that came out of place and route | [docs/verification.md](docs/verification.md), layer 5 |
| Architecture and instruction set documentation | | [docs/architecture.md](docs/architecture.md), [docs/isa.md](docs/isa.md), [docs/registers.md](docs/registers.md) |
| An assembler with example programs | The project's own assembler, checked against the official one, which can be used instead | `sw/mimic/asm.py`, `sw/examples/` |
| Running protocols at once; controller and target | Four independent machines; both roles for UART, SPI, I2C, DMX512, CAN, and USB as a device | [docs/protocols.md](docs/protocols.md), last table |
| How AI was used | An AI wrote the code and the documents; what it decided, what it got wrong, and what checks do not rest on its word | [docs/ai-usage.md](docs/ai-usage.md) |
| What has not been shown | No silicon, and nothing on real hardware yet | [docs/tour.md](docs/tour.md), section 5 |

## Try it

Nothing but Python 3 is needed to run a program on the software model of the
chip.

```
git clone https://github.com/Tor1121/mimic && cd mimic/sw
python3 examples/dmx_demo.py     # sends a DMX512 frame, prints it decoded, writes dmx.vcd
```

Or the UART transmitter from above, sending the letter `A`:

```python
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

sim = Sim()                     # the software model of the chip, with a host attached
host = sim.host

prog = assemble_one(open("examples/uart_tx.pio").read())
host.load_program(prog, 0)      # 1. load: into machine 0's program memory
cfg = SMConfig.for_program(prog)                             # 2. configure:
cfg.set_out_shift(True, False, 32)                           #    send the low bit first
cfg.set_out_pins(12, 1).set_sideset_pins(12)                 #    pin 12 is the TX line
cfg.set_clkdiv(50e6 / (8 * 115200))                          #    8 ticks per bit at 115,200 baud
host.sm_init(0, cfg)
host.set_enabled(1)             # 3. enable machine 0
host.put(0, ord("A"))           # 4. put a byte in its queue

sim.run(6000)                   # let 6,000 clocks pass
sim.write_vcd("uart.vcd", names={12: "tx"})
```

Open `uart.vcd` in a waveform viewer ([GTKWave](https://gtkwave.sourceforge.net),
or the VS Code extension "WaveTrace") to see the start bit, the eight data
bits and the stop bit.

Steps 1 to 4 are the same on the real chip. There `host` talks over SPI
(`sw/board/tt_demo.py`) instead of to the model, and the same code drives the
simulations of the actual circuit (`test/test.py`).

## What is in the chip

- **Four state machines** (the tiny processors), each with two counters, two
  32-bit shift registers, a clock divider, and a 4-word queue in each
  direction. Binary-compatible with PIO: programs are assembled with the
  standard `pioasm`.
- **A 32-instruction program memory for each machine.** PIO has 32 for all
  four together.
- **A serial (SPI) interface** through which the host loads programs,
  changes settings and moves data.

And the things a neighbouring processor would otherwise have to do:

- **Watchdog:** a program stuck waiting on a dead bus recovers by itself.
- **FIFO links:** one machine's output queue feeds the next one's input
  queue inside the chip, so the chip can turn one protocol into another
  with no host at all. Two machines make a stage-lighting desk (DMX512)
  drive an LED strip: `python3 examples/dmx_leds_demo.py`.
- **CRC unit:** checks and appends checksums (any CRC up to 32 bits: USB,
  CAN, SD cards, 1-Wire, CRC-32) on the bits a program shifts.
- **USB helpers:** a clock divider that follows the incoming signal, and a
  line coder for USB's bit encoding. With them, four programs make a
  low-speed USB device.
- **Ethernet, sending:** the same line coder with a Manchester setting, the
  FIFO links as a frame buffer and the CRC unit for the checksum send
  10 Mbit Ethernet frames of up to 144 bytes in one burst, and the stall
  watchdog doubles as the timer for the link pulses in between. (Sending only,
  and in simulation; receiving needs a faster clock than this chip has.)
- **CAN:** the line coder also stuffs the way CAN does, and with that
  three machines are a CAN node: it sends, receives, checks the CRC as the
  frame arrives, acknowledges in the bit after it, and gives way when
  another node wins the bus ([docs/can-notes.md](docs/can-notes.md)).
- **Loopback, pad inverts, readable registers, 8/16/32-bit data words** for
  testing and for running standard programs unmodified.

Each of these is explained, with the reason for it, in
[docs/architecture.md](docs/architecture.md).

## What has been shown to work

- **All 34 programs of the official Raspberry Pi `pico-examples`**, exactly
  as the official assembler emits them: UART, SPI, I2C, WS2812 LED strips,
  Manchester coding, quadrature decoders, PWM, infrared remote control,
  one-wire, LED matrix panels and the rest. Each has a test in `sw/tests/`.
- **Programs by other people:** the Raspberry Pi Debug Probe's SWD program
  reads and writes a modelled target; Pico-PIO-USB sends and receives a USB
  packet; 22 more third-party programs behave as on a real PIO.
- **Programs written for this project:** JTAG master, PS/2 keyboard
  receiver, DMX512 transmitter and receiver, a DMX512-to-LED-strip bridge
  that runs without a host, a 10 Mbit Ethernet transmitter, a low-speed
  USB device that answers a computer's requests, and a CAN node.

"Shown to work" means in simulation: on the software model, on the Verilog,
and on the gate-level circuit. The chip has not been manufactured yet.

## Status

**2026-12-06:** the design passes the whole Tiny Tapeout build (run
47703655657, with the coder setting for CAN): place and route, the
manufacturing rule checks (DRC, LVS), timing in every corner, Tiny
Tapeout's precheck, and the whole-chip tests on the circuit that came out
of the build. The slowest path is 27.4 ns, so the chip could run at 36 MHz
where 25 MHz is required, and the cells fill 47% of the block. It has not been manufactured, and
nothing has run on real hardware yet; an FPGA build for that is in
`flow/fpga/`.
[STATUS.md](STATUS.md) has the details and what is next.

## Repository layout

```
src/          the chip itself (Verilog): state machine, FIFOs, core, SPI, top level
sw/mimic/     assembler, software model of the chip, host library, drivers
sw/examples/  protocol programs (.pio) and runnable demos
sw/board/     code for the microcontroller next to the chip on the demo board (MicroPython)
sw/tests/     tests of the assembler, the model, and all the example programs
verif/oracle/    the model compared with an emulator of the real RP2040
verif/lockstep/  the Verilog compared with the model, every register, every clock
verif/formal/    mathematical proofs for three blocks
verif/netlist/   a structural check of the gate-level circuit
test/         whole-chip tests through the pins
flow/         synthesis scripts, physical-design experiments, and an FPGA build (flow/fpga/)
docs/         everything listed under "Start here"
```

## Running the checks

```
tools/setup_env.sh            # once: tools, cell library, pioasm (about 2.5 GB)
source ~/mimic-tools/env.sh
make sw                       # assembler vs pioasm, model tests, official examples
make oracle                   # model vs rp2040js (needs node)
make formal                   # proofs: FIFO pair, write sequencer, SPI block
make lockstep                 # Verilog vs model   (SEEDS=40 CYCLES=5000 for a long run)
make chip                     # whole chip over SPI
make gl                       # the same tests on a gate-level netlist
make synth                    # area report
```

## License

Apache-2.0. The example programs follow the well-known PIO idioms published in
the Raspberry Pi pico-examples (BSD-3-Clause); they were written for this
project. The pico-examples themselves are read from a pinned checkout by the
tests (as an assembler corpus and as programs to run) and are not
redistributed here. `sw/mimic/drivers/i2c.py` is a port of pico-examples'
`pio_i2c.c` and carries its notice.
