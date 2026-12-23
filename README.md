# Mimic is a chip that learns protocols after it is made

> **[E1 rehearsal](docs/adopting-e1.md) · Do not merge.** Existing programs start with the original behavior. E1 adds a second pad comparison, 48 MHz receive windows, rotating page grants and selectable PIO behavior. Earlier build and board results belong to their recorded revisions. [E1 physical record](docs/adopting-e1.md#physical-record).

Four tiny processors set pins, read pins and count time. A protocol is
a short program you load over a serial link. The controller on that link is
the **host**. The **USB host** is the computer on the USB wires.

**Mimic can acknowledge a low-speed USB packet without asking its host.**
Mimic checks the checksum as the bits arrive. Its host supplies the
response data in advance. The programmable I/O (PIO) machines decide
whether to acknowledge the packet.
In [this simulation](docs/demo.md#2-usb-an-answer-that-cannot-wait-for-the-host)
the USB host sends SETUP and the request. The reply starts **3.2 bit times** after the request data packet ends. USB allows **6.5**.
[See the measured edges](sw/examples/demos.py#L194-L217) and [the picture check](sw/tests/test_demos.py).

![The two USB wires in simulation. The computer sends a request in blue and Mimic acknowledges it in orange.](docs/img/wave_usb.svg)

## Who checked it?

1. **Outside decoders.** Sigrok reads **24** of the **64 wire families**
   [tested at the pins](docs/protocols.md#read-by-a-decoder-nobody-here-wrote)
   and all **39** [device protocols](docs/protocols.md#device-trials-on-december-18) carried on existing buses.
2. **Blind trials.** [39 separate trials](docs/held-out-3.md#the-three-rounds-side-by-side)
   yielded 30 full and 7 partial results. One trial was void and one unfinished.
   The same AI model that built the chip wrote rounds one and two in fresh
   sessions, one per protocol. Each had the frozen checkout (docs, tests
   and examples), a brief and one public specification. It could run the
   pinned decoder but was told not to read its source. No working history
   or sibling sessions were supplied. Round two could read round one's
   archived runs. A different tool in round three could read both rounds.
   Public draws picked 16. Of the 24 left, MDIO had since been tried here,
   leaving 23 eligible.
   [The judge’s table](verif/heldout/judge3/results.tsv) records the last 23.
3. **Checks against the specification.** For the remaining wire families,
   a checker written from the specification or reference driver reads the
   pin signals. We chose the devices and the [latest wire trials](docs/protocols.md#wire-trials-on-december-19)
   here, unlike the held-out rounds.

[Independent checks](docs/verification.md) compare instruction bits with
`pioasm` and behaviour with an emulator and a real RP2040. The Linux kernel
pings the model. The build flow checks the layout and timing.

## What can a program change?

- [Debugger](docs/debugger.md) — Stop one machine, inspect its registers and step through a program.
- [Program limits](docs/program-limits.md) — Programs and host drivers lifted **25 of 101** limits without changing the hardware. Another **29** need hardware.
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
| Unchanged PIO programs | [56 run unchanged](docs/tour.md#do-existing-pio-programs-run-unchanged), all 34 official examples and 22 others. Some of the 22 have only an instruction comparison |
| At once | [Four protocols at once](sw/tests/test_together.py), or four machines sharing one protocol |
| Memory | 1,024 words. A program can continue on the next 32-instruction page by itself. One machine can send a full-size Ethernet frame |
| Clock | 48 MHz target. [E1 timing](docs/adopting-e1.md#physical-record). We chose 48 MHz because our [full-speed USB implementation](sw/tests/test_usb_full_speed.py) uses four clock cycles per bit at 12 Mbit/s. The competition sets no clock target. |
| [Protocol emulator ASIC entry](https://blog.janestreet.com/protocol-emulator-asic-competition/) | Designed for [130 nm manufacture](https://tinytapeout.com). [E1 area](docs/adopting-e1.md#physical-record) · [December area report](https://github.com/Tor1121/mimic/actions/runs/50190708259/job/154787012471) |
| December baseline | Passed the complete flow and precheck with a [separate check of every layout marker](docs/memory-waiver.md). The workflow pins LibreLane 3.1.0.dev4, the version recommended for this memory block. The recorded build used 3.1.0rc1 |
| [Evidence](docs/verification.md) | The guide distinguishes tests, proofs and board observations. We plant faults to see which ones the tests catch |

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

The live preview is not evidence for E1. It shows the roughly 1.7 mm by 0.7 mm die. It can change
with deployment. Use the [dated build](https://github.com/Tor1121/mimic/actions/runs/50136308829) for measurements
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

In this loop a completed instruction takes one tick plus the number in
brackets behind it says, so *timing is counting*: a bit that must last 8
ticks is written as instructions that add up to 8. The `pull` waits with the line idle while the queue is empty.
[EXEC has a separate timing rule](docs/isa.md#what-a-tick-does). The two lines with a dot
name the program and say that `side` sets one pin. Change the program and the same chip speaks a different
protocol. [docs/start-here.md](docs/start-here.md) walks through this
program line by line.

## More than a PIO

Taking the Pico's instruction set was a choice: 56 existing programs are
tested here bit for bit as the official assembler emits them, among them
Raspberry Pi's own debug probe and a full-speed USB transceiver by other
people.

The host loads programs over SPI. The table separates the work the chip
does on the wire from the work that remains on the host.

| What the chip does on the wire | What the host does | Evidence |
| --- | --- | --- |
| **Turns DMX512 lighting levels into an LED-strip signal.** Two machines pass each brightness value through a FIFO link. | Loads the bridge. No further accesses. | [Bridge tests](sw/tests/test_dmx.py) |
| **Answers I2C reads and writes directly from the store.** It serves 256 bytes of writable memory or the date and time registers of a DS1307 or PCF8563. The stored time stays fixed between writes. | Loads the initial values. No service during transfers. | [Memory](sw/tests/test_i2c_memory.py) and [clock registers](sw/tests/test_register_targets.py) |
| **Draws a VGA picture continuously from the store.** Three machines generate the sync signals and a 640 × 480 raster with 80 × 48 independently coloured cells. | Uploads the picture once. No refresh work. | [Pictures reconstructed from simulated pins](flow/fpga/de10_standard/vga/README.md#what-the-pins-draw) |
| **Captures 15 consecutive 64-byte Ethernet frames at the minimum gap.** At 10 Mbit/s, burst mode checks each checksum and stores all 15 frames without pausing for readout. | Arms once, then reads and rearms after the burst. | [Burst capacity and CRC tests](sw/tests/test_board_limits.py) |
| **Receives a full Ethernet frame, checks its checksum and takes in another frame while sending a ping reply.** At 40 MHz it samples both clock edges and stores one unread frame up to 1,518 bytes including the frame check sequence (FCS). Replies fit 100 bytes before FCS. | Reads and rearms, then composes the reply and supplies its FCS. | [Full-size reception](sw/tests/test_ethernet_store_rx.py) and [reception during transmission](flow/reports/ping-second-reply-2026-12-17.md). On the FPGA it answered [299 of 300 pings](flow/fpga/de10_standard/README.md#december-21-2026) over a real cable |
| **Sends a full 1,518-byte Ethernet frame from the store on one machine.** The chip adds the four-byte FCS. | Loads 1,514 bytes and starts transmission. | [Full-size transmission](sw/tests/test_store.py) |
| **Sends an Ethernet frame in one burst from linked queues.** Send-only mode at 20 MHz carries 144 bytes before FCS (148 with it), plus preamble. While listening at 40 MHz the limit is 104 bytes before FCS. | Fills the queues. | [Send only](sw/tests/test_ethernet.py) and [both directions](sw/tests/test_ethernet_rx.py) |
| **Starts a low-speed USB reply within 6.5 bit times.** Four machines check the address and CRC and send ACK, NAK or data. | Prepares the response data. | [Enumeration](sw/tests/test_usb_device.py) and [switches and lights](sw/tests/test_usb_panel.py). At 48 MHz the FPGA version was a [full-speed USB keyboard](flow/fpga/de10_standard/README.md#december-21-2026) on a real computer. That is a separate clock setting from Ethernet reception. |
| **Acknowledges a valid CAN frame and yields to a winning sender.** Three machines check the CRC, wait one delimiter bit and drive the ACK slot. | Supplies outgoing frames. | [72 tests against a second node](sw/tests/test_can.py) |
| **Checks CRCs and inserts or removes stuff bits as data flows.** Modbus and HDLC reuse the USB circuits. CAN adds a setting for runs of either bit value. | Configures the CRC unit and line coder. | [Modbus and HDLC](docs/tour.md) and [CAN](docs/can-notes.md) |
| **Recovers when a bus goes silent.** The watchdog redirects a machine stalled on a pin wait to its recovery instruction. | Sets the timeout and recovery address. | [Discarding a partial PS/2 frame](sw/tests/test_own_protocols.py), timing [Ethernet link pulses](sw/tests/test_ethernet.py#L148-L195) and detecting silence in [Modbus](sw/tests/test_modbus.py), [LIN](sw/tests/test_lin.py) and [DALI](sw/tests/test_dali_rx.py) |
| **Switches from listening to replying on low-speed USB by loading another 32-instruction page.** A machine can run longer programs from the 1,024-word store. An uncontended swap takes 100 clocks (2.0833 µs at 48 MHz). Simultaneous requests default to lowest first. Enable PAGE_ORDER to rotate. | Preloads pages and replies with their CRCs. | [Three-machine exchange at 48 MHz](docs/running-together.md#can-pages-save-a-machine) and [page swaps](docs/store-study.md) |
| **Records its own pins at up to one sample per clock.** The sampling loop takes one instruction. An edge trigger adds two waits and each relay uses two instructions. | Arms capture and reads the samples. | [Logic analyser and limits](docs/logic-analyser.md) |

[docs/tour.md](docs/tour.md), section 4, has the list of additions;
[docs/architecture.md](docs/architecture.md), section 7, has the reason and
the cost of each.

At 48 MHz the SPI rates below apply to data bits before command overhead.
A transaction that only writes may run at a sixth of the
chip's clock, 8 Mbit/s, and at a quarter, 12 Mbit/s, with the port's
spike filter switched off. And the data of a FIFO can travel on four
lines, 24 Mbit/s read or written and up to 48 written at the faster
clocks, if the host is lent three input pins and three output pins while
it does so. Even at a 40 MHz chip clock, four lines let an 8-channel audio stream at 48 kHz, which one of the blind
sessions of the [held-out round](docs/held-out.md) could feed at a third of
its rate, run unbroken at the full rate
([stream comparison](sw/tests/test_heldout_followup.py),
[filter limits](verif/formal/spi.sby), [write tests](sw/tests/test_spi_fast_writes.py)
and [four-line tests](sw/tests/test_spi_four_lines.py)).

## Checked by things we did not write

A design checked only by its own author's tests proves little. These are
the outside witnesses:

| Witness | What it checked | Result |
| --- | --- | --- |
| Raspberry Pi's assembler | [Compare instruction words and metadata](sw/tests/test_asm_vs_pioasm.py) | Identical for local examples, the 34 official programs and, in a [separate pass](docs/check-it-yourself.md#pico-programs), the extra 22 |
| An emulator of the real RP2040 (rp2040js) | [100,000 random programs](docs/verification-log.md#instruction-comparisons-on-december-20) | No unexplained difference in 11.8 million [compared instructions](verif/oracle/differential.py). Known differences stopped about 42% early |
| A real RP2040 | Six questions the datasheet leaves open, asked of a Pico; then 300 small random programs | five answers agreed; the sixth showed model and emulator both wrong, and the chip was changed to match the silicon. [All 300](verif/silicon/pico_random.py) agreed in the [recorded run](docs/verification-log.md). [The stall regression](sw/tests/test_silicon.py) checks the model |
| A real FPGA board | The chip's Verilog on a DE10-Standard, driven by a Pico over SPI | the self-test passes; the chip records its own pin; it plays both ends of SPI, DMX512 and DALI; a Windows laptop finds its USB device; the host composed ping replies and the board sent 299 of 300 over a cable using the earlier linked queues. An early SPI spike counted as a clock. The filter now defaults on. [Saved board evidence](sw/tests/test_witness.py) |
| sigrok's protocol decoders | All device rows, from the first [19 distinct device protocols](docs/protocols.md#device-roles-and-replies) through the latest [device trials](docs/protocols.md#device-trials-on-december-18), and the wire families in the [decoder table](docs/protocols.md#read-by-a-decoder-nobody-here-wrote) | the [decoder table](docs/protocols.md#read-by-a-decoder-nobody-here-wrote) identifies the fields checked, including 22 of 24 samples for one audio stream |
| The Linux kernel | Ethernet address resolution and ping | The register-bus check requires every reply. The SPI check also accepts loss of the first ping alone |
| A tool that plants faults in the Verilog | Would the checks notice a broken chip? | **10 planted faults changed documented behaviour and went unnoticed until we added pin tests.** Time limits hid 9 of them. The old tool counted a timeout as a catch. The last fault passed every old check. Of 1,900 hardware faults, 14 do not build. Standing checks now catch 1,814. The other 72 cannot change behaviour. Machine-checked proofs cover 72 verdicts and 0 rely on reading the code. [Results](verif/mutation/unnoticed/results.md) |
| A solver (SymbiYosys) | Ten parts of the chip, for every sequence of inputs their rules allow, however long: the FIFOs, the write sequencer, the SPI port, the stall watchdog, the reset synchroniser, the store's engine, the configuration latches, the CRC unit, the Manchester receiver and a machine's control (program counter, jumps, delays, waits, the corners of its FIFOs) | [Proof job](https://github.com/Tor1121/mimic/actions/runs/50136308744/job/154651534896) |
| Tiny Tapeout's own flow | Layout rules, circuit against layout, timing, precheck | [All eight jobs passed](https://github.com/Tor1121/mimic/actions/runs/50136308829) |

[docs/verification.md](docs/verification.md) has each of these in detail,
and what they do not show.

**Try the six demos and document checks in 1–3 minutes.** From the root,
`python3 check.py quick` also runs selected compatibility tests when the
assembler and examples are available. The [check guide](docs/check-it-yourself.md)
covers the separate decoder, blind trial and circuit checks.

## What the competition asks, and where the answer is

This table summarizes the [announcement and FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/).
The last row records our own limits. See the [full rules check](flow/reports/rules-check-2026-12-20.md) for the evidence and submission steps.

| Topic | The answer in one line | Where to look |
| --- | --- | --- |
| Can a new program add a protocol after fabrication? | The host loads programs over SPI. Each machine holds 32 instructions at a time and can swap pages. All 34 official examples and 22 other programs run unchanged. The [instruction table](docs/isa.md) lists unsupported settings. Each machine has its own 32, so one can be given another program while the other three go on without missing a clock ([test](sw/tests/test_reprogram.py)) | [docs/tutorial.md](docs/tutorial.md) builds one from a timing diagram; [docs/protocols.md](docs/protocols.md) lists them all |
| Which protocols are demonstrated | **64 wire families**, **24** read by sigrok, and **39** [device protocols](docs/protocols.md#device-trials-on-december-18), all read by sigrok. The Linux kernel pings the modelled chip | [docs/protocols.md](docs/protocols.md) |
| Anything unique the architecture makes possible | Existing PIO programs as they are; machines that feed each other without a host; a watchdog that gets a program off a dead bus; answers inside USB's and CAN's time limits with the host on a slow serial link; a logic analyser with a one-instruction sampling loop and no dedicated hardware | [docs/tour.md](docs/tour.md), section 4; [docs/architecture.md](docs/architecture.md), section 7; [docs/logic-analyser.md](docs/logic-analyser.md) |
| How it was designed | Design decisions, reasons and costs, including the design that did not fit and how it was made to | [docs/architecture.md](docs/architecture.md), section 6 above all |
| How it was verified | From the assembler to the routed chip, including how pin tests exposed faults the other checks missed | [docs/verification.md](docs/verification.md) |
| A passing GDS and precheck from the Tiny Tapeout flow | The archived build of `main` passed on December 17 (`gds` run 50136308829, commit `e8f5b9d`). The layout check covers the whole chip. Its automatic stop is disabled globally. The replacement check found all 115,239 boxes inside SRAM and none naming Metal4. | [STATUS.md](STATUS.md) |
| Gate-level simulation (strongly recommended) | [All 58 whole-chip pin tests passed on the routed netlist](https://github.com/Tor1121/mimic/actions/runs/50136308829/job/154742780025) | [docs/verification.md](docs/verification.md), layer 5 |
| Architecture and instruction set documentation | | [docs/architecture.md](docs/architecture.md), [docs/isa.md](docs/isa.md), [docs/registers.md](docs/registers.md) |
| Assembler or toolchain with example programs | The project's own assembler, checked against the official one, which can be used instead | `sw/mimic/asm.py`, `sw/examples/` |
| Concurrent protocols and both roles (optional advantages) | Four independent machines; both roles for UART, SPI, I2C, 1-Wire, DMX512, CAN, Modbus, LIN and DALI; Ethernet both ways; USB as a device | [docs/protocols.md](docs/protocols.md), last table |
| How AI was used | An AI wrote the code and the documents; the owner set the direction and the order of work, decides what goes into the chip, and did the hardware work. The record has who decided what, what the AI got wrong with what caught each mistake, and which checks do not rest on its word | [docs/ai-usage.md](docs/ai-usage.md) |
| Our limitations | No silicon. An FPGA version runs on its board: it passes its self-test and its demonstrations there, a Windows laptop found its USB device and talked to it, and the laptop's network adapter got its Ethernet packets over a real cable and received a host-composed `ping` reply. That is one board, one laptop, one short cable, and nothing there has been looked at with a logic analyser | [docs/tour.md](docs/tour.md), section 5 |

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

Only Python 3.9 or later is needed to run a program on the software model of the
chip.

Already cloned? From the root use `cd sw`. Inside `sw` go straight to the
demo commands. Only for a new checkout, run this first.

```sh
git clone https://github.com/Tor1121/mimic && cd mimic/sw
```

Run from `sw/`.

```sh
python3 examples/demos.py        # six demonstrations, about fifteen seconds
```

The six, in the order they run:

1. the four-instruction UART transmitter from above sends two letters;
2. a modelled computer finds the chip as a USB device and reads its name;
3. another CAN node's frame is acknowledged within the one bit time CAN
   allows;
4. the host composes a ping reply and the chip sends it over Ethernet,
5. a stage-lighting signal comes out as an LED-strip signal, with no host
   taking part;
6. the chip listens to an I2C device and then answers in its place.

[docs/demo.md](docs/demo.md) shows each with its output and a picture of
the wires, like this one of the CAN frame:

![A CAN frame on the bus, field by field, and the chip pulling the bus low in the acknowledge slot](docs/img/wave_can.svg)

Run this example in Python from `sw/` so the transmitter can open its
program by relative path. It sends the letter `A`.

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

[The board interface](sw/board/tt_demo.py) uses SPI for these host calls.
[Pin tests](test/test.py) drive the simulated circuit over SPI. Operation
on manufactured silicon remains untested.

## What it costs, and what is not shown

Three numbers will look small next to other designs. Each is a consequence
of a decision, not an oversight.

- **32 instructions per machine.** A PIO jump holds a 5-bit address, so a
  machine that runs existing programs unchanged can address 32 words and no
  more. (A real PIO shares 32 among its four machines; here each has its
  own.) The program memories are built from latches, not an SRAM macro: a
  machine reads and evaluates its instruction in the same clock. Delays
  and stalls add ticks. The shared store holds up to 32 further pages.
  A swap takes 100 clocks without contention, or 2.0833 microseconds at
  48 MHz and 2.5 at 40 MHz. Simultaneous requests default to lowest first. Enable PAGE_ORDER to rotate. Each machine
  still holds only 32 instructions at one moment, and the original USB
  and CAN demos use four and three machines respectively. See the
  [smaller variants and their limits](docs/running-together.md).
- **December baseline.** The old chip was built for 48 MHz in the worst case (125 C,
  1.08 V). In the December 17 build the slowest path takes
  20.000 ns there, 0.833579 ns inside the 20.833333, and 15.727 ns under
  ordinary conditions (63.6 MHz). The [December 10 attempt](docs/verification-log.md)
  to reach 48 MHz by fetching instructions early made the chip slower.
  The [December design](docs/codex-experiment.md) shortened the path
  to the pins and shares more logic. The build also measures the routed
  wires and adds buffers or strengthens gates where needed.

  Across three placements, the smallest margin for a late signal was
  +0.6223 ns (slow setup at 47% requested density). For an early signal
  it was +0.0291 ns (fast hold at 48%). The build requests 40% because
  it gave the most hold margin. The [placement trials](docs/codex-experiment.md#three-placements-at-48-mhz)
  gives all three results and the digital full-speed USB tests. These
  tests do not establish whether the pads meet USB electrical limits.
- **December cells occupied 49.90% of the core (49.20% of the die).** Memory takes
  another 6.59% of the core. With only one horizontal signal layer, the
  first design ran out of routing tracks.
  [docs/architecture.md](docs/architecture.md), section 6, has the
  experiments.

And what has not been shown: the chip has not been manufactured. The
nearest thing is an FPGA version, which runs on its board: driven by a
Raspberry Pi Pico it passes its self-test, records its own pin, and plays
both ends of SPI, DMX512 and DALI, and a Windows laptop found its USB
device and read the board's switches through it. On a real Ethernet
cable it transmitted packets and host-composed `ping` replies ([flow/fpga/](flow/fpga/de10_standard/README.md)).
[STATUS.md](STATUS.md) lists the known gaps.

## Reading order

New to this kind of chip? Read in this order.

| Step | Read | Time | What you get |
| --- | --- | --- | --- |
| 1 | [docs/start-here.md](docs/start-here.md) | 20 min | What the chip is for, how it works, what the words mean. Assumes one digital logic course |
| 2 | [docs/demo.md](docs/demo.md) | 5 min | Six demonstrations running on your laptop, each with a picture of the wires |
| 3 | [docs/tutorial.md](docs/tutorial.md) | 20 min | A protocol nobody gave us (DMX512, stage lighting) built from its timing diagram, including the mistake the tests caught |
| 4 | [docs/architecture.md](docs/architecture.md) | 1 h+ | Why the chip is built the way it is. Each section starts with a short plain summary; read just those for the 10-minute version |

Short of time, or here to judge it? [docs/demo.md](docs/demo.md) shows it
working in five minutes, and [docs/tour.md](docs/tour.md) is a
fifteen-minute tour of the evidence and
what has not been shown.

Reference material, for when you need it ([docs/README.md](docs/README.md)
lists every page):

| | |
| --- | --- |
| [docs/demo.md](docs/demo.md) | Six demonstrations to run, with their output and waveforms |
| [docs/protocols.md](docs/protocols.md) | Every protocol, the program that speaks it, and how far it was tested |
| [docs/glossary.md](docs/glossary.md) | Key terms in plain language |
| [docs/isa.md](docs/isa.md) | The instruction set, precisely |
| [docs/registers.md](docs/registers.md) | Every setting of the chip |
| [docs/verification.md](docs/verification.md) | What has been checked and how; [selected historical runs](docs/verification-log.md) are recorded separately |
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
verif/lockstep/  core architectural registers compared on each tested clock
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

The [check guide](docs/check-it-yourself.md) covers the local runner,
additional decoder and web checks, and comparison with the routed build.

```
# from the top of the repository (cd .. if you are still in sw/)
python3 check.py quick        # 1–3 minutes with Python 3.9+ and pytest
python3 check.py --list       # what there is and what each needs
```

For all local groups, run `python3 check.py` after the replay build below
(about 11 hours with gates). For zero skips use the [two decoder passes](docs/check-it-yourself.md#complete-software-suite-with-both-sets-of-decoders) instead of `make sw`.

After installing the [prerequisites](docs/check-it-yourself.md#more-checks), run individual checks from the root.

```
tools/setup_env.sh            # allow 3.2 GB plus builds. See the guide for packages
source ~/mimic-tools/env.sh
make -C verif/replay           # build the simulator before software tests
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
