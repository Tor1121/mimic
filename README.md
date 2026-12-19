# Mimic is a chip that learns protocols after it is made

Four tiny processors set pins, read pins and count time. A protocol is
a short program you load over a serial link.

**Mimic can acknowledge a low-speed USB packet without asking its host.**
A plain programmable I/O (PIO) block needs a processor to verify the
checksum. Mimic does that as the bits arrive.
In [this simulation](docs/demo.md#2-usb-an-answer-that-cannot-wait-for-the-host)
the reply starts **3.2 bit times** after the request ends. USB allows **6.5**.

![The two USB wires in simulation. The computer sends a request in blue and Mimic acknowledges it in orange.](docs/img/wave_usb.svg)

## Who checked it?

1. **Outside decoders.** Sigrok reads **24** of the **64 wire families**
   [tested at the pins](docs/protocols.md#read-by-a-decoder-nobody-here-wrote)
   and all **39** [device protocols](docs/protocols.md#device-trials-on-december-18) carried on existing buses.
2. **Blind trials.** A separate experiment covered [39 protocols nobody here chose](docs/held-out-3.md#the-three-rounds-side-by-side).
   Each AI writer saw only the task text at the start of a fresh session.
   The writers could consult the repository and a public specification.
   Public draws picked 16 across two rounds. A third covered all 23 left.
   Outside decoders read 30 in full and 7 in part. One trial was void
   and one unfinished.
3. **Checks against the specification.** For the remaining wire families,
   a checker written from the specification or reference driver reads the
   pin signals. We chose the devices and the [latest wire trials](docs/protocols.md#wire-trials-on-december-19)
   here, unlike the held-out rounds.

[Independent checks](docs/verification.md) compare instruction bits with
`pioasm` and behaviour with an emulator and a real RP2040. The Linux kernel
pings the model. The build flow checks the layout and timing.

## What can a program change?

- [Debugger](docs/debugger.md) — Stop one machine, inspect its registers and step through a program.
- [Program limits](docs/program-limits.md) — Programs alone lifted **25 of 101** limits. Another **29** need hardware.
- [VGA picture](flow/fpga/de10_standard/vga/README.md#what-the-pins-draw) — In simulation, three programs draw from the store while the host sits idle.
- [Ethernet](flow/reports/ping-second-reply-2026-12-17.md) — Receive one frame during a ping reply, then read it and rearm the receiver.

The two held-out rounds registered for December 22 have no results yet
([infrared codes](docs/held-out-4.md) and [other wire protocols](docs/held-out-4b.md)).

[Try the model in your browser](https://tor1121.github.io/mimic/play/) or
[take the fifteen-minute tour](docs/tour.md). Edit a program, press Run
and watch the pins without installing anything.

[![gds](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml)
[![test](https://github.com/Tor1121/mimic/actions/workflows/test.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/test.yaml)
[![verify](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml)

| Design and trials | Result |
| --- | --- |
| [First blind round](docs/held-out.md) | Four full, three partial, one void |
| [Second round, with memory](docs/held-out-2.md) | Seven full, one partial |
| [Third round, with a different AI writer](docs/held-out-3.md) | Nineteen full, three partial, one unfinished |
| Unchanged PIO programs | 56 run unchanged, including all 34 official examples and 22 others |
| At once | Four protocols, or one long protocol spread over the four machines |
| Memory | 1,024 words. A program can continue on the next 32-instruction page by itself. One machine can send a full-size Ethernet frame |
| Clock | 48 MHz in the worst case, with 0.833579 ns to spare. The competition requires 25 MHz |
| [Protocol emulator ASIC entry](https://blog.janestreet.com/protocol-emulator-asic-competition/) | Designed for [130 nm manufacture](https://tinytapeout.com). Cells fill 49.90% (602,818 µm²) of the 8x4-tile block, memory 7% |
| Build | Passes the complete flow and precheck with [one check disabled for the memory block](STATUS.md) |
| [Evidence](docs/verification.md) | Every claim has a test. We plant faults to see which ones the tests catch |

<details>
<summary>Protocol counts through the second batch</summary>

Wire protocols span **42 protocol families** at this milestone. The
35 protocol families tested against the protocol itself by December 14
grew by [seven on December 15](docs/protocols.md#seven-families-added-on-december-15).
The first batch covered **15 device protocols** and the second brought
the count to **19 distinct device protocols**. By December 17 we had
**34** device protocols.

</details>

![The chip in blocks: an SPI port, four state machines with a program memory each, pin logic, and four shared units](docs/img/architecture.svg)

And as it would be manufactured, about 1.7 mm by 0.7 mm, from the latest build
([turn it in 3D](https://tor1121.github.io/mimic/)):

[![The layout of the chip as it came out of place and route](https://tor1121.github.io/mimic/gds_render_small.png)](https://tor1121.github.io/mimic/gds_render.png)

## The idea in one example

This is a complete serial-port (UART) transmitter for Mimic. Four
instructions:

```
.program uart_tx
.side_set 1 opt
    pull       side 1 [7]  ; line high (stop bit / idle); fetch the next byte
    set x, 7   side 0 [7]  ; line low for 8 ticks (start bit); 8 bits to go
bitloop:
    out pins, 1            ; put one data bit on the pin ...
    jmp x-- bitloop   [6]  ; ... keep it there for 8 ticks in total; repeat
```

Every instruction takes one tick, and as many more as the number in
brackets behind it says, so *timing is counting*: a bit that must last 8
ticks is written as instructions that add up to 8. (The one exception is
an instruction that has to wait, like the `pull` here when there is no
byte to fetch: it waits, with the line idle.) The two lines with a dot
name the program and say that `side` sets one pin. Change the program and the same chip speaks a different
protocol. [docs/start-here.md](docs/start-here.md) walks through this
program line by line.

## More than a PIO

Taking the Pico's instruction set was a choice: 56 existing programs are
tested here bit for bit as the official assembler emits them, among them
Raspberry Pi's own debug probe and a full-speed USB transceiver by other
people.

But a copy of PIO would not be enough. A PIO block sits next to a fast
processor; this chip has only a slow serial link to a host. Everything
below is something a PIO cannot do without its processor, and Mimic does
by itself:

| What the chip does by itself | Why a PIO alone cannot | Shown by |
| --- | --- | --- |
| Answers a USB packet with ACK, NAK or data inside USB's limit of 6.5 bit times | The answer depends on a CRC and an address; a host over SPI is far too slow to decide | A low-speed USB device in four programs, enumerated by a modelled computer, which then reads a board's switches and sets its lights through it |
| Acknowledges a CAN frame in the bit after its CRC, and gives way when another node wins the bus | Same: the CRC verdict is needed one bit time (1 to 8 microseconds) after the last bit | A CAN node in three programs, 72 tests against a second node |
| Turns one protocol into another with no host taking part | A PIO's machines can only hand data to the processor | A stage-lighting signal (DMX512) in, an LED-strip signal out, through a FIFO link |
| Sends an Ethernet frame of 144 bytes in one burst, with its checksum | A machine's queue holds 16 bytes, which last 13 microseconds on the wire; the processor has to keep refilling it | The machines' queues linked into one; the CRC unit appends CRC-32 |
| Gets a program off a bus that has gone dead | A stuck program waits for ever; the processor has to notice and restart it | The stall watchdog; it also drops a half-received PS/2 frame, times Ethernet's link pulses, and finds the end of a frame for Modbus, LIN and DALI, whose frames end with silence |
| Answers a `ping` over 10 Mbit Ethernet | The board must clock the whole chip at **40 MHz for Ethernet reception** and **48 MHz for digital full-speed USB**. An Ethernet bit lasts 100 ns. At 40 MHz that gives exactly four clocks per bit, too few for a program to find the edge. The chip also has to check the frame | A fixed receiver samples both clock edges, a program takes the bits and the CRC unit checks the frame. The host supplies the outgoing CRC, so [one new frame can arrive during a reply](flow/reports/ping-second-reply-2026-12-17.md). The ping driver must then read and rearm. [Burst capture](docs/program-limits.md#ten-more-limits-in-priority-order) can instead hold 15 minimum frames without host service |
| Checks a frame's CRC as the frame arrives, and stuffs bits, for protocols it was not built for | A PIO has no CRC and no bit stuffing; its processor computes them, too late to act within the frame | Two small units, written for USB, also carry CAN, Ethernet, Modbus and HDLC without change |
| Runs a program longer than 32 instructions, and sends a full-size Ethernet frame (1,518 bytes) from one machine | A PIO program is at most 32 instructions and a queue 8 words; the processor reloads the one and refills the other | The store: 1,024 words from which the chip itself swaps a machine's program in 2.0833 microseconds, or feeds and empties a queue at the machine's pace ([docs/store-study.md](docs/store-study.md)) |
| Records its own pins like a logic analyser | Nothing was built for this: it is a one-instruction program and the FIFO links | [docs/logic-analyser.md](docs/logic-analyser.md) |

[docs/tour.md](docs/tour.md), section 4, has the list of additions;
[docs/architecture.md](docs/architecture.md), section 7, has the reason and
the cost of each.

The link to the host is the other half of that sentence, and it is faster
than it looks. A transaction that only writes may run at a sixth of the
chip's clock, 8 Mbit/s, and at a quarter, 12 Mbit/s, with the port's
spike filter switched off. And the data of a FIFO can travel on four
lines, 24 Mbit/s read or written and up to 48 written at the faster
clocks, if the host is lent three input pins and three output pins while
it does so. That is
what lets an 8-channel audio stream at 48 kHz, which one of the blind
sessions of the [held-out round](docs/held-out.md) could feed at a third of
its rate, run unbroken at the full rate
([docs/registers.md](docs/registers.md), "SPI framing").

## Checked by things we did not write

A design checked only by its own author's tests proves little. These are
the outside witnesses:

| Witness | What it checked | Result |
| --- | --- | --- |
| Raspberry Pi's assembler | Every program is encoded as the official tool encodes it | identical, for every example program |
| An emulator of the real RP2040 (rp2040js) | The model, on 100,000 random programs | no unexplained difference |
| A real RP2040 | Six questions the datasheet leaves open, asked of a Pico; then 300 small random programs | five answers agreed; the sixth showed model and emulator both wrong, and the chip was changed to match the silicon. All 300 programs then came out as the model says. Release 1.4.4 of rp2040js fixed the emulator too |
| A real FPGA board | The chip's Verilog on a DE10-Standard, driven by a Pico over SPI | the self-test passes; the chip records its own pin; it plays both ends of SPI, DMX512 and DALI; a Windows laptop finds its USB device; it sends Ethernet packets to a real network adapter and answers its `ping`, 299 of 300. The first hour also found what no simulation had: a spike on the SPI clock wire counts as a clock |
| sigrok's protocol decoders | All device rows, from the first [19 distinct device protocols](docs/protocols.md#device-roles-and-replies) through the latest [device trials](docs/protocols.md#device-trials-on-december-18), and the wire families in the [decoder table](docs/protocols.md#read-by-a-decoder-nobody-here-wrote) | every one read back as sent |
| The Linux kernel | Ethernet address resolution and ping | The register-bus check requires every reply. The SPI check also accepts loss of the first ping alone |
| A tool that plants faults in the Verilog | Would the checks notice a broken chip? | **10 planted faults changed documented behaviour and went unnoticed until we added pin tests.** Time limits hid 9 of them. The old tool counted a timeout as a catch. The last fault passed every old check. Of 1,900 hardware faults, 14 do not build. Standing checks now catch 1,814. The other 72 cannot change behaviour. Machine-checked proofs cover 72 verdicts and 0 rely on reading the code. [Results](verif/mutation/unnoticed/results.md) |
| A solver (SymbiYosys) | Ten parts of the chip, for every sequence of inputs their rules allow, however long: the FIFOs, the write sequencer, the SPI port, the stall watchdog, the reset synchroniser, the store's engine, the configuration latches, the CRC unit, the Manchester receiver and a machine's control (program counter, jumps, delays, waits, the corners of its FIFOs) | proven |
| Tiny Tapeout's own flow | Layout rules, circuit against layout, timing, precheck | every job passes |

[docs/verification.md](docs/verification.md) has each of these in detail,
and what they do not show.

**Do not take our word for it.** `python3 check.py quick` checks the first
claims in a minute, and [docs/check-it-yourself.md](docs/check-it-yourself.md)
gives, for every claim, the command that checks it and the automatic run
that checks it on every change.

## What the competition asks, and where the answer is

The left column is the competition's own wording
([announcement](https://blog.janestreet.com/protocol-emulator-asic-competition/)).

| The competition asks | The answer in one line | Where to look |
| --- | --- | --- |
| "Can the chip be reprogrammed to support protocols it wasn't designed for?" | A protocol is a program of at most 32 instructions, loaded over SPI. The instruction set is the Pico's, so programs that already exist for it run unchanged: 34 from Raspberry Pi's examples, 22 by other people. Each machine has its own 32, so one can be given another program while the other three go on without missing a clock (`sw/tests/test_reprogram.py`) | [docs/tutorial.md](docs/tutorial.md) builds one from a timing diagram; [docs/protocols.md](docs/protocols.md) lists them all |
| Which protocols are demonstrated | **64 wire families**, **24** read by sigrok, and **39** [device protocols](docs/protocols.md#device-trials-on-december-18), all read by sigrok. The Linux kernel pings the modelled chip | [docs/protocols.md](docs/protocols.md) |
| Anything unique the architecture makes possible | Existing PIO programs as they are; machines that feed each other without a host; a watchdog that gets a program off a dead bus; answers inside USB's and CAN's time limits with the host on a slow serial link; a logic analyser that is a one-instruction program, with no hardware of its own | [docs/tour.md](docs/tour.md), section 4; [docs/architecture.md](docs/architecture.md), section 7; [docs/logic-analyser.md](docs/logic-analyser.md) |
| How it was designed | Each decision with its reason and its cost, including the design that did not fit and how it was made to | [docs/architecture.md](docs/architecture.md), section 6 above all |
| How it was verified | From the assembler to the routed chip, including how pin tests exposed faults the other checks missed | [docs/verification.md](docs/verification.md) |
| A passing GDS and precheck from the Tiny Tapeout flow | `main`'s build of this source passed on December 17 (`gds` run 50136308829, commit `e8f5b9d`). One of the flow's own checks is switched off for the memory block | [STATUS.md](STATUS.md) |
| Gate-level simulation ("strongly recommended") | The 58 whole-chip pin tests pass on the netlist that came out of place and route | [docs/verification.md](docs/verification.md), layer 5 |
| Architecture and instruction set documentation | | [docs/architecture.md](docs/architecture.md), [docs/isa.md](docs/isa.md), [docs/registers.md](docs/registers.md) |
| An assembler with example programs | The project's own assembler, checked against the official one, which can be used instead | `sw/mimic/asm.py`, `sw/examples/` |
| Running protocols at once; controller and target | Four independent machines; both roles for UART, SPI, I2C, 1-Wire, DMX512, CAN, Modbus, LIN and DALI; Ethernet both ways; USB as a device | [docs/protocols.md](docs/protocols.md), last table |
| How AI was used | An AI wrote the code and the documents; the owner set the direction and the order of work, decides what goes into the chip, and did the hardware work. The record has who decided what, what the AI got wrong with what caught each mistake, and which checks do not rest on its word | [docs/ai-usage.md](docs/ai-usage.md) |
| What has not been shown | No silicon. An FPGA version runs on its board: it passes its self-test and its demonstrations there, a Windows laptop found its USB device and talked to it, and the laptop's network adapter got its Ethernet packets over a real cable and had its `ping` answered. That is one board, one laptop, one short cable, and nothing there has been looked at with a logic analyser | [docs/tour.md](docs/tour.md), section 5 |

<details>
<summary>Earlier evidence for the protocol comparison</summary>

The first 35 protocol families tested against the protocol itself by December 14
include both custom and existing programs. Wire protocols span **42 protocol families**
in the December 15 tables. The first two device tables show **15 device protocols**
in the initial selection and **19 distinct device protocols** after adding
the first group of replies from the store. The next trials brought the
total to **34** device protocols.

</details>

## Try it

Nothing but Python 3 is needed to run a program on the software model of the
chip.

```
git clone https://github.com/Tor1121/mimic && cd mimic/sw
python3 examples/demos.py        # six demonstrations, about fifteen seconds
```

The six, in the order they run:

1. the four-instruction UART transmitter from above sends two letters;
2. a modelled computer finds the chip as a USB device and reads its name;
3. another CAN node's frame is acknowledged within the one bit time CAN
   allows;
4. a `ping` over Ethernet is answered;
5. a stage-lighting signal comes out as an LED-strip signal, with no host
   taking part;
6. the chip listens to an I2C device and then answers in its place.

[docs/demo.md](docs/demo.md) shows each with its output and a picture of
the wires, like this one of the CAN frame:

![A CAN frame on the bus, field by field, and the chip pulling the bus low in the acknowledge slot](docs/img/wave_can.svg)

Or write it out yourself: the UART transmitter from above, sending the
letter `A`:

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
cfg.set_clkdiv(48e6 / (8 * 115200))                          #    8 ticks per bit at 115,200 baud, from a 48 MHz clock
host.sm_init(0, cfg)
host.set_enabled(1)             # 3. enable machine 0
host.put(0, ord("A"))           # 4. put a byte in its queue

sim.run(6000)                   # let 6,000 clocks pass
sim.write_vcd("uart.vcd", names={12: "tx"}, clk_hz=48e6)
```

Open `uart.vcd` in a waveform viewer ([GTKWave](https://gtkwave.sourceforge.net),
or the VS Code extension "WaveTrace") to see the start bit, the eight data
bits and the stop bit.

Steps 1 to 4 are the same on the real chip. There `host` talks over SPI
(`sw/board/tt_demo.py`) instead of to the model, and the same code drives the
simulations of the actual circuit (`test/test.py`).

## What it costs, and what is not shown

Three numbers will look small next to other designs. Each is a consequence
of a decision, not an oversight.

- **32 instructions per machine.** A PIO jump holds a 5-bit address, so a
  machine that runs existing programs unchanged can address 32 words and no
  more. (A real PIO shares 32 among its four machines; here each has its
  own.) The program memories are built from latches, not an SRAM macro: a
  machine reads its instruction and executes it in the same clock, which
  is what makes timing a matter of counting instructions, and a clocked
  memory would put a clock between the two. A memory macro does stand
  beside them (the store): it holds 32 further pages, and a machine can
  swap its program for one of them in 100 clocks. That lengthens a
  program wherever it has 2.0833 microseconds to spare. It does not give a
  machine more than 32 instructions at one moment, and the USB device
  and the CAN node, written before the store, still take four machines
  and three.
- **The clock.** The chip is built for 48 MHz in the worst case (125 C,
  1.08 V). In the current build (December 16) the slowest path takes
  20.000 ns there, 0.833579 ns inside the 20.833333, and 15.727 ns under
  ordinary conditions (63.6 MHz). The [December 10 attempt](docs/verification-log.md)
  to reach 48 MHz by fetching instructions early made the chip slower.
  The [current design](docs/codex-experiment.md) shortened the path
  to the pins and shares more logic. The build also measures the routed
  wires and adds buffers or strengthens gates where needed.

  Across three placements, the smallest margin for a late signal was
  +0.6223 ns (slow setup at 47% requested density). For an early signal
  it was +0.0291 ns (fast hold at 48%). The build requests 40% because
  it gave the most hold margin. The [design record](docs/codex-experiment.md)
  gives all three results and the digital full-speed USB tests. These
  tests do not establish whether the pads meet USB electrical limits.
- **49.90% (602,818 µm²) of the block is cells, and the memory another 7%.** The limit is wiring, not ideas: the
  process gives this block one metal layer for horizontal wires, and the
  first design needed more horizontal wire than exists.
  [docs/architecture.md](docs/architecture.md), section 6, has the
  experiments.

And what has not been shown: the chip has not been manufactured. The
nearest thing is an FPGA version, which runs on its board: driven by a
Raspberry Pi Pico it passes its self-test, records its own pin, and plays
both ends of SPI, DMX512 and DALI, and a Windows laptop found its USB
device and read the board's switches through it. On a real Ethernet
cable it sent packets to the laptop's network adapter and answered its
`ping` ([flow/fpga/](flow/fpga/de10_standard/README.md)).
[STATUS.md](STATUS.md) lists the known gaps.

## Reading order

New to this kind of chip? Read in this order.

| Step | Read | Time | What you get |
| --- | --- | --- | --- |
| 1 | [docs/start-here.md](docs/start-here.md) | 20 min | What the chip is for, how it works, what the words mean. Assumes one digital logic course |
| 2 | [docs/demo.md](docs/demo.md) | 5 min | Five protocols running on your laptop, each with a picture of the wires |
| 3 | [docs/tutorial.md](docs/tutorial.md) | 20 min | A protocol nobody gave us (DMX512, stage lighting) built from its timing diagram, including the mistake the tests caught |
| 4 | [docs/architecture.md](docs/architecture.md) | 1 h+ | Why the chip is built the way it is. Each section starts with a short plain summary; read just those for the 10-minute version |

Short of time, or here to judge it? [docs/demo.md](docs/demo.md) shows it
working in five minutes, and [docs/tour.md](docs/tour.md) is a
fifteen-minute tour: each claim with the evidence for it, and a list of
what has not been shown.

Reference material, for when you need it ([docs/README.md](docs/README.md)
lists every page):

| | |
| --- | --- |
| [docs/demo.md](docs/demo.md) | Six demonstrations to run, with their output and waveforms |
| [docs/protocols.md](docs/protocols.md) | Every protocol, the program that speaks it, and how far it was tested |
| [docs/glossary.md](docs/glossary.md) | Every term used here, in plain language |
| [docs/isa.md](docs/isa.md) | The instruction set, precisely |
| [docs/registers.md](docs/registers.md) | Every setting of the chip |
| [docs/verification.md](docs/verification.md) | What has been checked and how; [the record of each run](docs/verification-log.md) is kept apart |
| [docs/ai-usage.md](docs/ai-usage.md) | What the AI did and what the human decided |
| [STATUS.md](STATUS.md) | Where the project stands today and what is next |

## Repository layout

```
src/          the chip itself (Verilog): state machine, FIFOs, core, SPI, top level
sw/mimic/     assembler, software model of the chip, host library, drivers
sw/examples/  protocol programs (.pio) and runnable demos
sw/board/     code for the microcontroller next to the chip on the demo board (MicroPython)
sw/pc/        a program for a computer that talks to the chip as a USB device
sw/tests/     tests of the assembler, the model, and all the example programs
verif/oracle/    the model compared with an emulator of the real RP2040
verif/lockstep/  the Verilog compared with the model, every register, every clock
verif/formal/    mathematical proofs for ten parts of the chip
verif/netlist/   a structural check of the gate-level circuit
verif/equiv/     the routed netlist proved to be the circuit of the Verilog
verif/mutation/  faults planted in the Verilog, to test the checks
verif/linux/     the Linux kernel pings the model of the chip
test/         whole-chip tests through the pins
flow/         synthesis scripts, physical-design experiments, and an FPGA build (flow/fpga/)
docs/         everything listed under "Reading order"
```

## Running the checks

One script runs every check and prints a line a claim
([docs/check-it-yourself.md](docs/check-it-yourself.md) has the claim
behind each line, and what no command can show):

```
# from the top of the repository (cd .. if you are still in sw/)
python3 check.py quick        # a minute; Python 3 and pytest
python3 check.py              # everything this machine has the tools for
python3 check.py --list       # what there is and what each needs
```

The checks one at a time:

```
tools/setup_env.sh            # once: tools, cell library, pioasm (about 2.5 GB; needs git, curl, cmake, a C++ compiler)
source ~/mimic-tools/env.sh
make sw                       # assembler vs pioasm, model tests, official examples
make oracle                   # model vs rp2040js (needs node)
make formal                   # proofs: ten parts of the chip, and faults planted to see each proof fail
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
`pio_i2c.c` and carries its notice. `librelane_plugin_sram_pdn.py` and
`odb_stripes.py`, the build step that lays the power stripes over the
memory macro, are Tiny Tapeout's (Apache-2.0, from their CMOS5L SRAM
example, adapted there from Ken Pettit's design), copied unchanged; their
headers say so.
