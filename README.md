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

## What is new here

The instruction set is that of the Raspberry Pi Pico's PIO block, on
purpose: years of programs written for it run here unchanged, bit for bit
as the official assembler emits them. 56 of them are tested, among them
Raspberry Pi's own debug probe and a full-speed USB transceiver by other
people.

But a PIO block sits next to a fast processor that does the hard parts.
This chip has no processor, only a slow serial link to a host. Everything
below is something a PIO cannot do without its processor, and Mimic does by
itself:

| What the chip does by itself | Why a PIO alone cannot | Shown by |
| --- | --- | --- |
| Answers a USB packet with ACK, NAK or data inside USB's limit of 6.5 bit times | The answer depends on a CRC and an address; a host over SPI is far too slow to decide | A low-speed USB device in four programs, enumerated by a modelled computer |
| Acknowledges a CAN frame in the bit after its CRC, and gives way when another node wins the bus | Same: the CRC verdict is needed one bit time (1 to 8 microseconds) after the last bit | A CAN node in three programs, 54 tests against a second node |
| Turns one protocol into another with no host taking part | A PIO's machines can only hand data to the processor | A stage-lighting signal (DMX512) in, an LED-strip signal out, through a FIFO link |
| Sends an Ethernet frame of 144 bytes in one burst, with its checksum | A machine's queue holds 16 bytes, which last 13 microseconds on the wire; the processor has to keep refilling it | The machines' queues linked into one; the CRC unit appends CRC-32 |
| Gets a program off a bus that has gone dead | A stuck program waits for ever; the processor has to notice and restart it | The stall watchdog; it also drops a half-received PS/2 frame and times Ethernet's link pulses |
| Answers a `ping` over 10 Mbit Ethernet | Each bit lasts four clocks, too short for a program to find its edge; and the frame's checksum and length again need a processor | A small fixed receiver finds the bits, a program takes them; the Linux kernel pings the modelled chip in the automatic tests |
| Checks a frame's CRC as the frame arrives, and stuffs bits, for protocols it was not built for | A PIO has no CRC and no bit stuffing; its processor computes them, too late to act within the frame | Two small units, written for USB, also carry CAN, Ethernet, Modbus and HDLC without change |
| Records its own pins like a logic analyser | Nothing was built for this: it is a one-instruction program and the FIFO links | [docs/logic-analyser.md](docs/logic-analyser.md) |

[docs/tour.md](docs/tour.md), section 4, has the list of additions;
[docs/architecture.md](docs/architecture.md), section 7, has the reason and
the cost of each.

### Checked by things we did not write

A design checked only by its own author's tests proves little. These are
the outside witnesses:

| Witness | What it checked | Result |
| --- | --- | --- |
| Raspberry Pi's assembler | Every program is encoded as the official tool encodes it | identical, for every example program |
| An emulator of the real RP2040 (rp2040js) | The model, on 100,000 random programs | no unexplained difference |
| A real RP2040 | Six questions the datasheet leaves open, asked of a Pico | five answers agreed; the sixth showed model and emulator both wrong, and the chip was changed to match the silicon |
| sigrok's protocol decoders | The waveforms of 21 protocol families | every one read back as sent |
| The Linux kernel | Ethernet: it asks for the chip's address and pings it | every ping answered |
| A tool that plants faults in the Verilog | Whether the tests would notice a wrong chip | 381 of 398 faults caught; the other 17 change nothing the chip does |
| Tiny Tapeout's own flow | Layout rules, circuit against layout, timing, precheck | every job passes |

[docs/verification.md](docs/verification.md) has each of these in detail,
and what they do not show.

### What that choice costs

Three numbers will look small next to other designs. Each is a consequence
of a decision, not an oversight.

- **32 instructions per machine.** A PIO jump holds a 5-bit address, so a
  machine that runs existing programs unchanged can address 32 words and no
  more. (A real PIO shares 32 among its four machines; here each has its
  own.) The memories are built from latches, not an SRAM macro: a machine
  reads its instruction and executes it in the same clock, which is what
  makes timing a matter of counting instructions, and a clocked memory
  would put a clock between the two. We did not try a macro. The cost is
  real: a long protocol is split over several machines (the USB device
  takes all four, the CAN node three), so fewer things run at once.
- **The clock.** The build guarantees 40 MHz in the worst case (125 C,
  1.08 V) and reaches 52 MHz under ordinary conditions. The slowest path
  is a machine fetching, decoding and executing an instruction and driving
  a pad in one clock; faster than that would need the instruction fetched
  a clock ahead, which no program could notice but which we have not built.
- **46% of the block is cells.** The limit is wiring, not ideas: the
  process gives this block one metal layer for horizontal wires, and the
  first design needed more horizontal wire than exists.
  [docs/architecture.md](docs/architecture.md), section 6, has the
  experiments.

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
| [docs/verification.md](docs/verification.md) | What has been checked and how; [the record of each run](docs/verification-log.md) is kept apart |
| [docs/ai-usage.md](docs/ai-usage.md) | What the AI did and what the human decided |
| [STATUS.md](STATUS.md) | Where the project stands today and what is next |

## What the competition asks, and where the answer is

The left column is the competition's own wording
([announcement](https://blog.janestreet.com/protocol-emulator-asic-competition/)).

| The competition asks | The answer in one line | Where to look |
| --- | --- | --- |
| "Can the chip be reprogrammed to support protocols it wasn't designed for?" | A protocol is a program of at most 32 instructions, loaded over SPI. The instruction set is the Pico's, so programs that already exist for it run unchanged: 34 from Raspberry Pi's examples, 22 by other people | [docs/tutorial.md](docs/tutorial.md) builds one from a timing diagram; [docs/protocols.md](docs/protocols.md) lists them all |
| Which protocols are demonstrated | 30 protocol families tested against the protocol itself, among them a USB device, a CAN node and 10 Mbit Ethernet both ways. For 21 of them the waveforms are also read by sigrok's decoders, which nobody here wrote; and the kernel of a Linux machine pings the modelled chip over Ethernet in the automatic tests | [docs/protocols.md](docs/protocols.md) |
| Anything unique the architecture makes possible | Existing PIO programs as they are; machines that feed each other without a host; a watchdog that gets a program off a dead bus; answers inside USB's and CAN's time limits with the host on a slow serial link; a logic analyser that is a one-instruction program, with no hardware of its own | [docs/tour.md](docs/tour.md), section 4; [docs/architecture.md](docs/architecture.md), section 7; [docs/logic-analyser.md](docs/logic-analyser.md) |
| How it was designed | Each decision with its reason and its cost, including the design that did not fit and how it was made to | [docs/architecture.md](docs/architecture.md), section 6 above all |
| How it was verified | Layers from the official assembler's output to proofs, each run recorded with its date. Then the checks themselves were tested: of 398 small faults planted in the Verilog by a tool, 381 are caught and the other 17 change nothing the chip does | [docs/verification.md](docs/verification.md) |
| A passing GDS and precheck from the Tiny Tapeout flow | Run 47966528228: every job passed | [Status](#status) below |
| Gate-level simulation ("strongly recommended") | The whole-chip tests pass on the netlist that came out of place and route | [docs/verification.md](docs/verification.md), layer 5 |
| Architecture and instruction set documentation | | [docs/architecture.md](docs/architecture.md), [docs/isa.md](docs/isa.md), [docs/registers.md](docs/registers.md) |
| An assembler with example programs | The project's own assembler, checked against the official one, which can be used instead | `sw/mimic/asm.py`, `sw/examples/` |
| Running protocols at once; controller and target | Four independent machines; both roles for UART, SPI, I2C, DMX512, CAN, Modbus, LIN and DALI, and USB as a device | [docs/protocols.md](docs/protocols.md), last table |
| How AI was used | An AI wrote the code and the documents; the owner set the direction and the order of work, decides what goes into the chip, and did the hardware work. The record has who decided what, what the AI got wrong, and which checks do not rest on its word | [docs/ai-usage.md](docs/ai-usage.md) |
| What has not been shown | No silicon. The FPGA version of the chip compiles and has not yet run on its board | [docs/tour.md](docs/tour.md), section 5 |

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
  watchdog doubles as the timer for the link pulses in between.
- **Ethernet, receiving:** a block of about twenty flip-flops, the
  *Manchester receiver*, finds the bits of an arriving frame; a
  17-instruction program takes them while the CRC unit checks them. With
  sending beside it, the chip answers `ping` from a computer, in
  simulation. It needs the chip at 40 MHz
  ([docs/eth-rx-notes.md](docs/eth-rx-notes.md)).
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

**2026-12-08:** the design, with Ethernet both ways, passes the whole Tiny
Tapeout build at a 40 MHz clock (run 47966528228, commit b164134): place
and route, the manufacturing rule checks (DRC, LVS), timing in every
corner, Tiny Tapeout's precheck, and the whole-chip tests on the
circuit that came out of the build. This build has the first change made
because of a measurement on a real RP2040 (an IN that waits for room in
its FIFO; [docs/verification.md](docs/verification.md), "A real RP2040"). The chip is guaranteed at 40 MHz in
the worst case (25 MHz is required) and the cells fill 46% of the block. It has not been manufactured, and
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
verif/mutation/  faults planted in the Verilog, to test the checks
verif/linux/     the Linux kernel pings the model of the chip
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
