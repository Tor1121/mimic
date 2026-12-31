# Mimic is a chip that learns protocols after it is made

Four tiny processors set pins, read pins and count time. A protocol is a
short program you load over a serial link. Load another program and the
same chip speaks a different protocol.

**It starts with programs that already exist.** 56 programs written for the
Raspberry Pi Pico's PIO run on it unchanged, 22 of them by other people.
We also ran 14,414 test programs and cases on a real Pico. With one setting
on, the chip's model printed the same as the Pico in every one.

**Then it does work a PIO leaves to a processor.** It checks a USB packet
and starts the answer by itself, before its controller has looked. Built
into an FPGA board at 48 MHz, earlier versions of the design typed on a
Windows laptop as a full-speed USB keyboard, and answered 300 of 300 pings
over an Ethernet cable with replies the controller had prepared.

**And it learns protocols that we did not pick one by one. All 40 invented
protocols and all 31 real devices work, and the hardware never changed.** Another AI
tool invented the 40 to test the chip, and each got one try. In 11 of them the chip does everything
alone, and in the others a small processor calculates. The 31 are weather sensors, remote controls
and similar devices. The chip sends their signals and reads recordings of the
real ones. Some of them needed a second try, so their blind scores were lower. All of this
is in simulation. [Every result, misses included](#the-blind-trials), is below.

**Nothing has been manufactured yet.** These results come from simulation
and an FPGA board. The [table](#what-it-does-and-where-the-proof-is) says
which is which.

**[See what it does in two minutes](https://tor1121.github.io/mimic/)**,
[run the chip's model in your browser](https://tor1121.github.io/mimic/play/),
[write a program for it yourself](docs/your-turn.md) with three small challenges,
see [six demonstrations](docs/demo.md) in five minutes, or take the
[fifteen-minute tour](docs/tour.md) of the evidence.

[![gds](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml)
[![test](https://github.com/Tor1121/mimic/actions/workflows/test.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/test.yaml)
[![verify](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml)

## What it does, and where the proof is

| Claim | Proof |
| --- | --- |
| **It runs existing PIO programs for the Raspberry Pi Pico unchanged.** 56 so far: all 34 official examples and 22 by other people. Some of the 22 were compared instruction by instruction only, not as a protocol at the pins | [What was compared](docs/tour.md#do-existing-pio-programs-run-unchanged) |
| **It can keep a real Pico's timing, clock for clock.** With one setting on, the model prints what a Pico W printed in all 14,414 test programs and cases we ran on one. The Verilog agrees with the model. The setting is off after reset | [The setting](docs/registers.md#pio_compat) and [the last 3,000 readings](verif/silicon/changed/README.md) |
| **It answers without waiting for its controller.** A low-speed USB device must begin its answer within 6.5 bit times. The chip checks the packet by itself and begins after 2.9 to 4.2, while its controller looks only every 40 bit times | [The wires, in simulation](docs/demo.md#2-usb-an-answer-that-cannot-wait-for-the-host) |
| **It runs full-speed USB, 12 Mbit/s, on real wires.** On an FPGA board at 48 MHz it was a USB keyboard that typed on a Windows laptop | [The bench record](flow/fpga/de10_standard/README.md#december-21-2026) |
| **It answers over a real Ethernet cable.** A trial version with the receiver of this chip answered 300 of 300 pings of that laptop at 48 MHz. An earlier version answered 299 of 300 at 40 MHz. The controller prepared each reply | [The same record](flow/fpga/de10_standard/README.md#december-21-2026) |
| **Ethernet and full-speed USB fit one clock, 48 MHz.** One chip can speak both without changing its clock. This version has received Ethernet at 48 MHz in simulation only. On the board, a trial version of the same receiver answered 300 of 300 pings | [Tests at 48 MHz](sw/tests/test_mrx48.py) and [the trial](flow/fpga/de10_standard/README.md#december-21-2026) |
| **It speaks 40 protocols that were invented to test it.** 8,000 requests from a public random number, every answer right. In 11 of them the chip does everything alone, and in the others a small processor calculates | [All 40, the rules and the independent review](docs/invented.md) |
| **It speaks all 31 devices of the last blind round.** Sending and reading real recordings, after a second try. On the blind first try 26 worked for sending and 15 for reading | [The round](docs/held-out-5.md) |
| **It reads recordings made from real devices.** We played a public collection into the simulated chip. It read 372 of 556 hardware files in full, and every miss is listed | [The replay](docs/receiver-fixes.md) |
| **Four programs run at once,** or four machines share one protocol | [Four protocols together](sw/tests/test_together.py) |
| **It fits and it is fast enough.** The layout passes Tiny Tapeout's complete flow at 48 MHz in the worst case | [The build](https://github.com/Tor1121/mimic/actions/runs/52417529541) |
| **Its tests notice a broken chip.** We planted all 2,327 small faults that our tool can make in the final chip, one at a time. The checks caught 2,232, 80 are proven to change nothing, and 15 do not build. On an earlier version ten had got through, and new tests closed those gaps | [Every planted fault](verif/mutation/final/README.md) |

**Not shown:** the chip has not been manufactured. The board is one FPGA,
one laptop and one short cable, and its runs used versions of the design
before the current one. [STATUS.md](STATUS.md) lists the known gaps.

## The blind trials

**Another AI tool invented 40 new protocols, and all 40 work on this
chip.** Fresh AI sessions wrote the programs without the tests, and a public random number chose
the 8,000 requests. In 11 of them the chip does everything alone, checksum included. In the others a small
processor calculates. We had set a strict rule for what it may do, and an independent
review found that 26 of the 40 programs keep it, 10 do not and 4 can be read either way.
[All 40 and the rules](docs/invented.md).

**In round 5 the chip handles all 31 devices, and the hardware never
changed.** They are weather sensors and remote controls, every one on the list
of the public decoder rtl_433 that met our rules, with pulses on one wire. The
decoder reads every signal that the chip sends. The chip reads three real
recordings of each device, 93 in all. This is simulation, without a radio.

| Round 5 | Works now | On the blind try |
| --- | --- | --- |
| Send | 31 of 31 | **26 of 31** |
| Receive real recordings | 31 of 31 | **15 of 31** |

The later tries in round 5 were not blind: we had measured the same recordings to correct
our descriptions. None of the misses came from a limit of the chip. We had
described seven signals wrongly or not completely, six programs gave a reading
in another form than the decoder, and our converter refused three recordings.
A fresh AI session that had not taken part
[repeated the whole round](docs/held-out-5.md#the-independent-review) and got
the same results. [Every miss and its reason](docs/held-out-5.md#results).

**In rounds 4 and 4B, every miss was our mistake, not the chip's.** We
had given the writer or the decoder incomplete instructions. With those
corrected, all of them work on the same chip. The programs of the three
remote controls did not need one instruction changed.

| Round | Works now | On the blind try |
| --- | --- | --- |
| Round 4, infrared remotes only | 4 of 4 | **1 of 4** |
| Round 4B, other wires | 4 of 4 | **3 of 4** |
| First three rounds | 32 of 39 | **30 of 39**, and 7 in part. One was void and one unfinished |

**Only the blind try counts as a score.** On a later try the writer knew
the first result. The two later successes of the first three rounds ran on
a later version of the chip.

**We did not choose the protocols one by one.** The names are those that
four open-source decoder programs can read: sigrok, DSView,
IrpTransmogrifier and, in round 5, rtl_433. We set rules that dropped what
we had tried before.
Public random numbers drew from the rest, and two rounds took all that were
left. The chip was frozen during each round. A fresh AI session or a second
AI tool wrote each program from the protocol's specification or, in round 5,
from our description of the signal, and one of
those decoders read the pins of the simulated chip.

![The blind trials, round by round, each protocol marked as working in full, working in part or without a result. Two more marks show which misses worked on a later try and which were our own mistake](docs/img/blind.svg)

The two small marks in the picture say more about the misses:

- **Six worked on a later try:** caliper and 7-segment
  ([round 3](docs/held-out-3.md#results)), three infrared remotes
  ([round 4](docs/held-out-4.md#second-attempts-not-blind)) and PXX1
  ([round 4B](docs/held-out-4b.md#second-attempts-not-blind)).
- **Six were our own mistake:** the same three remotes, PXX1, the
  caliper and the laser scanner. The laser scanner had no later
  run, because no document we found defines a bit the decoder checks.

Every attempt is published, failures included:
[round 1](docs/held-out.md), [2](docs/held-out-2.md), [3](docs/held-out-3.md),
[4](docs/held-out-4.md), [4B](docs/held-out-4b.md) and [5](docs/held-out-5.md).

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

The four machines run the Pico's PIO instructions. On a Pico,
[PIO and DMA](docs/pico-dma.md) can keep working while both processors
sleep. Mimic needs a host to load it over SPI. It handles urgent work locally.

- **Checksums and bit coding** as the bits arrive, for USB, CAN and Ethernet
- **A 4 KB store** (2,048 words of 16 bits) that streams data, looks up
  answers and holds further pages of program
- **Links between machines,** so one can feed the next without the controller
- **A watchdog** that gets a program off a dead bus

![The chip in blocks: an SPI port, four state machines with a program memory each, pin logic, a shared 4 KB store, two CRC units, a line coder, an Ethernet receiver and a watchdog](docs/img/architecture.svg)

[docs/tour.md](docs/tour.md), section 4, has the list of additions.
[docs/architecture.md](docs/architecture.md), section 7, has the reason and
the cost of each.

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

[docs/demo.md](docs/demo.md) shows each with its output and a picture of
the wires.

<details>
<summary>Send one letter from Python, step by step</summary>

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

</details>

## What the competition asks, and where the answer is

This table summarizes the [announcement and FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/).
We checked the whole entry against the rules [on December 25](flow/reports/submission-check-2026-12-25.md), on the build of that day. We will do it again before we enter.

| Topic | Our answer | Where to look |
| --- | --- | --- |
| Can a new program add a protocol after fabrication? | Yes. Programs load over SPI, and one machine can be [given another program](sw/tests/test_reprogram.py) while the other three go on | [docs/tutorial.md](docs/tutorial.md) |
| Which protocols are demonstrated? | All 40 [invented for the test](docs/invented.md) and all 31 real devices of the [last blind round](docs/held-out-5.md), in simulation. Chosen by us: **64 wire families**, **24** read by sigrok, and **39** [device protocols](docs/protocols.md#device-trials-on-december-18), all read by sigrok | [docs/protocols.md](docs/protocols.md) |
| What does the architecture make possible? | Existing PIO programs as they are, machines that feed each other, and answers inside USB's and CAN's time limits with the controller on a slow link | [docs/tour.md](docs/tour.md), section 4 |
| How was it designed? | Every decision with its reason and cost, the design that did not fit included | [docs/architecture.md](docs/architecture.md) |
| How was it verified? | From the assembler to the routed chip | [docs/verification.md](docs/verification.md) |
| A passing GDS and precheck | Passed on December 29, with one [memory check replaced](docs/memory-waiver.md) | [STATUS.md](STATUS.md) |
| Gate-level simulation (strongly recommended) | [All 68 whole-chip pin tests pass](https://github.com/Tor1121/mimic/actions/runs/52417529541/job/162480851501) on the routed circuit. With its real wire delays, 67 of 68 pass at each corner, and the other has a 1 ns limit made for simulation without delays ([report](flow/reports/final-chip-52417529541.md)) | [docs/verification.md](docs/verification.md), layer 5 |
| Architecture and instruction set documentation | Three pages | [Architecture](docs/architecture.md), [instructions](docs/isa.md), [registers](docs/registers.md) |
| Assembler and example programs | Our own, checked against the official one, which also works | `sw/mimic/asm.py`, `sw/examples/` |
| Concurrent protocols and both roles (optional advantages) | Four independent machines. Both roles for nine buses, Ethernet both ways, USB as a device | [docs/protocols.md](docs/protocols.md), last table |
| How was AI used? | The owner chose what to build, decides what goes into the chip and did the hardware work. He directed two AI tools, which wrote the code and the documents | [docs/ai-usage.md](docs/ai-usage.md) |
| Our limitations | No silicon yet, and one board, one laptop and one short cable so far | [docs/tour.md](docs/tour.md), section 5 |

<details>
<summary>Earlier evidence for the protocol comparison</summary>

The first 35 protocol families tested against the protocol itself by December 14
include both custom and existing programs. Wire protocols span **42 protocol families**
in the December 15 tables. The first two device tables show **15 device protocols**
in the initial selection and **19 distinct device protocols** after adding
the first group of replies from the store. The next trials brought the
total to **34** device protocols.

</details>

## Where to read next

| If you want | Read | Time |
| --- | --- | --- |
| To see it working | [docs/demo.md](docs/demo.md) | 5 min |
| The evidence, and what has not been shown | [docs/tour.md](docs/tour.md) | 15 min |
| To understand the chip from one digital logic course | [docs/start-here.md](docs/start-here.md) | 20 min |
| To try it yourself, with a check that says PASS | [docs/your-turn.md](docs/your-turn.md) | 10 min and up |
| To follow one protocol from nothing, mistakes included | [docs/tutorial.md](docs/tutorial.md) | 20 min |
| Why it is built this way | [docs/architecture.md](docs/architecture.md). Each section starts with a short summary | 1 h+ |
| To check our claims on your computer | [docs/check-it-yourself.md](docs/check-it-yourself.md) | 1–3 min and up |

[docs/README.md](docs/README.md) lists every page.

### How the memory's power is checked

The layout was built with LibreLane 3.1.0. Its power-grid check mistakes
empty gaps in the SRAM's outline for metal, so during the build three checks
read a temporary copy of the outline with those gaps cut out. Placement and
routing use the foundry's file. Afterwards the same checks, and LVS, are
repeated on the finished layout with 3.1.0.dev4 and the foundry's file
unmodified. [The two-step check](docs/two-step-check.md) explains both steps
and what the check-only copy changes.

## Details

<details>
<summary>Who checked the protocols, and how the blind rounds were run</summary>

1. **Outside decoders.** Sigrok reads **24** of the **64 wire families**
   [tested at the pins](docs/protocols.md#read-by-a-decoder-nobody-here-wrote)
   and all **39** [device protocols](docs/protocols.md#device-trials-on-december-18) carried on existing buses.
2. **Blind trials, rounds 1 to 3.** [39 separate trials](docs/held-out-3.md#the-three-rounds-side-by-side)
   yielded 30 full and 7 partial results. One trial was void and one unfinished.
   The same AI model that wrote the chip's code wrote rounds one and two in fresh
   sessions, one per protocol. Each had the frozen checkout (docs, tests
   and examples), a brief and one public specification. It could run the
   pinned decoder but was told not to read its source. No working history
   or sibling sessions were supplied. Round two could read round one's
   archived runs. A different tool in round three could read both rounds.
   Public draws picked 16. Of the 24 left, MDIO had since been tried here,
   leaving 23 eligible.
   [The judge’s table](verif/heldout/judge3/results.tsv) records the last 23.
   [Rounds 4 to 5](#the-blind-trials) used other decoders and that second tool, and are counted apart.
3. **Invented protocols.** [The original test of each](docs/invented.md) judged the answers. The tests stayed
   sealed until all 40 programs were in.
4. **Checks against the specification.** For the remaining wire families,
   a checker written from the specification or reference driver reads the
   pin signals. We chose the devices and the [latest wire trials](docs/protocols.md#wire-trials-on-december-19)
   here, unlike the held-out rounds.

[Independent checks](docs/verification.md) compare instruction bits with
`pioasm` and behaviour with an emulator and a real RP2040. The Linux kernel
pings the model. The build flow checks the layout and timing.

</details>

<details>
<summary>What the chip does on the wire and what stays with its controller</summary>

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
| **Starts a low-speed USB reply within 6.5 bit times.** Four machines check the address and CRC and send ACK, NAK or data. | Prepares the response data. | [Enumeration](sw/tests/test_usb_device.py) and [switches and lights](sw/tests/test_usb_panel.py). At 48 MHz the FPGA version was a [full-speed USB keyboard](flow/fpga/de10_standard/README.md#december-21-2026) on a real computer. Ethernet reception runs at the same 48 MHz if [MRX_CLOCK](docs/registers.md#line-coder) says so, so far without a board test of both together. |
| **Acknowledges a valid CAN frame and yields to a winning sender.** Three machines check the CRC, wait one delimiter bit and drive the ACK slot. | Supplies outgoing frames. | [72 tests against a second node](sw/tests/test_can.py) |
| **Checks CRCs and inserts or removes stuff bits as data flows.** Modbus and HDLC reuse the USB circuits. CAN adds a setting for runs of either bit value. | Configures the two CRC units and the line coder. | [Modbus and HDLC](docs/tour.md) and [CAN](docs/can-notes.md) |
| **Recovers when a bus goes silent.** The watchdog redirects a machine stalled on a pin wait to its recovery instruction. | Sets the timeout and recovery address. | [Discarding a partial PS/2 frame](sw/tests/test_own_protocols.py), timing [Ethernet link pulses](sw/tests/test_ethernet.py#L148-L195) and detecting silence in [Modbus](sw/tests/test_modbus.py), [LIN](sw/tests/test_lin.py) and [DALI](sw/tests/test_dali_rx.py) |
| **Switches from listening to replying on low-speed USB by loading another 32-instruction page.** A machine can run longer programs from the store. An uncontended swap takes 100 clocks (2.0833 µs at 48 MHz). Simultaneous requests take turns. | Preloads pages and replies with their CRCs. | [Three-machine exchange at 48 MHz](docs/running-together.md#can-pages-save-a-machine) and [page swaps](docs/store-study.md) |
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

**What a program can still change**

- [Debugger](docs/debugger.md) — Stop one machine, inspect its registers and step through a program.
- [Program limits](docs/program-limits.md) — Programs and host drivers lifted **25 of 101** limits without changing the hardware. Another **29** needed hardware. This chip has three of them.
- [VGA picture](flow/fpga/de10_standard/vga/README.md#what-the-pins-draw) — In simulation, three programs draw from the store while the host sits idle.
- [Ethernet](flow/reports/ping-second-reply-2026-12-17.md) — Receive one frame during a ping reply, then read it and rearm the receiver.

</details>

<details>
<summary>The outside witnesses: assembler, emulator, a real Pico, sigrok, Linux, a solver</summary>

A design checked only by its own author's tests proves little. These are
the outside witnesses:

| Witness | What it checked | Result |
| --- | --- | --- |
| Raspberry Pi's assembler | [Compare instruction words and metadata](sw/tests/test_asm_vs_pioasm.py) | Identical for local examples, the 34 official programs and, in a [separate pass](docs/check-it-yourself.md#pico-programs), the extra 22 |
| An emulator of the real RP2040 (rp2040js) | [100,000 random programs](docs/verification-log.md#instruction-comparisons-on-december-20) | No unexplained difference in 11.8 million [compared instructions](verif/oracle/differential.py). Known differences stopped about 42% early |
| A real RP2040 | Six questions the datasheet leaves open, asked of a Pico; then 300 small random programs; then 14,414 programs and cases, compared clock by clock | five answers agreed; the sixth showed model and emulator both wrong, and the chip was changed to match the silicon. [All 300](verif/silicon/pico_random.py) agreed in the [recorded run](docs/verification-log.md). With one setting on, all 14,414 agreed as well ([the last sets](verif/silicon/changed/README.md)). [The stall regression](sw/tests/test_silicon.py) checks the model |
| A real FPGA board | The chip's Verilog on a DE10-Standard, driven by a Pico over SPI | the self-test passes; the chip records its own pin; it plays both ends of SPI, DMX512 and DALI; a Windows laptop finds its USB device; the host composed ping replies and the board sent 299 of 300 over a cable. A trial version with the receiver of this chip sent 300 of 300 at 48 MHz. An early SPI spike counted as a clock. The filter now defaults on. [Saved board evidence](sw/tests/test_witness.py) |
| sigrok's protocol decoders | All device rows, from the first [19 distinct device protocols](docs/protocols.md#device-roles-and-replies) through the latest [device trials](docs/protocols.md#device-trials-on-december-18), and the wire families in the [decoder table](docs/protocols.md#read-by-a-decoder-nobody-here-wrote) | the [decoder table](docs/protocols.md#read-by-a-decoder-nobody-here-wrote) identifies the fields checked, including 22 of 24 samples for one audio stream |
| The Linux kernel | Ethernet address resolution and ping | The register-bus check requires every reply. The SPI check also accepts loss of the first ping alone |
| A tool that plants faults in the Verilog | Would the checks notice a broken chip? | **In the final chip every planted fault that matters is noticed.** Of 2,327, the checks catch 2,232, 80 are proven to change nothing and 15 do not build. [Results](verif/mutation/final/README.md). In [an earlier version](verif/mutation/unnoticed/results.md) 10 faults went unnoticed until we added pin tests |
| A solver (SymbiYosys) | Ten parts of the chip, for every sequence of inputs their rules allow, however long: the FIFOs, the write sequencer, the SPI port, the stall watchdog, the reset synchroniser, the store's engine, the configuration latches, the CRC unit, the Manchester receiver and a machine's control (program counter, jumps, delays, waits, the corners of its FIFOs) | [Proof job](https://github.com/Tor1121/mimic/actions/runs/52457857280/job/162279344562) |
| Tiny Tapeout's own flow | Layout rules, circuit against layout, timing, precheck | [All seven checking jobs passed](https://github.com/Tor1121/mimic/actions/runs/52417529541) |

[docs/verification.md](docs/verification.md) has each of these in detail,
and what they do not show.

</details>

<details>
<summary>The build in numbers</summary>

| Design and trials | Result |
| --- | --- |
| [40 invented protocols](docs/invented.md) | All 40 give right answers, 11 of them with the chip alone |
| [Blind round 5](docs/held-out-5.md), 31 real devices | All 31 work now, sending and receiving. On the blind try 26 sending and 15 receiving |
| [Blind rounds 4](docs/held-out-4.md) and [4B](docs/held-out-4b.md) | All 8 work now. On the blind try 1 of 4 and 3 of 4 |
| [First blind round](docs/held-out.md) | Four full, three partial, one void |
| [Second round, with memory](docs/held-out-2.md) | Seven full, one partial |
| [Third round, with a different AI writer](docs/held-out-3.md) | Nineteen full, three partial, one unfinished |
| Unchanged PIO programs | [56 run unchanged](docs/tour.md#do-existing-pio-programs-run-unchanged), all 34 official examples and 22 others. Some of the 22 have only an instruction comparison |
| At once | [Four protocols at once](sw/tests/test_together.py), or four machines sharing one protocol |
| Memory | 4 KB: 2,048 words of 16 bits, in two halves. It can keep two full-size Ethernet frames. A program can continue on the next 32-instruction page by itself. One machine can send a full-size Ethernet frame |
| Clock | 48 MHz in the worst case, with 0.979368 ns to spare. We chose 48 MHz because our [full-speed USB implementation](sw/tests/test_usb_full_speed.py) uses four clock cycles per bit at 12 Mbit/s. The competition sets no clock target. |
| [Protocol emulator ASIC entry](https://blog.janestreet.com/protocol-emulator-asic-competition/) | Designed for [130 nm manufacture](https://tinytapeout.com). 669,470 µm² of cells occupy 55.41% of the core (54.64% of the die). Memory takes another 140,183 µm² (11.60% of the core). [area report](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469) |
| Build | Passes the complete flow and precheck with a [separate check of every layout marker](docs/memory-waiver.md) |
| [Evidence](docs/verification.md) | The guide distinguishes tests, proofs and board observations. We plant faults to see which ones the tests catch |

The complete build of this source passed on December 29 (`gds` run 52417529541, commit `f891c23`). The layout check covers the whole chip. Its automatic stop is disabled globally. The replacement check found all 229,417 boxes inside SRAM and none naming Metal4.

The live layout preview shows the roughly 1.7 mm by 0.7 mm die. It can change
with deployment. Use the [dated build](https://github.com/Tor1121/mimic/actions/runs/52417529541) for measurements
([turn it in 3D](https://tor1121.github.io/mimic/layout/)):

[![The layout of the chip as it came out of place and route](https://tor1121.github.io/mimic/gds_render_small.png)](https://tor1121.github.io/mimic/gds_render.png)

</details>

### What it costs, and what is not shown

<details>
<summary>Instructions, clock and area: three numbers and the decisions behind them</summary>

Three numbers will look small next to other designs. Each is a consequence
of a decision, not an oversight.

- **32 instructions per machine.** A PIO jump holds a 5-bit address, so a
  machine that runs existing programs unchanged can address 32 words and no
  more. (A real PIO shares 32 among its four machines; here each has its
  own.) The program memories are built from latches, not an SRAM macro: a
  machine reads and evaluates its instruction in the same clock. Delays
  and stalls add ticks. The shared store has room for 64 further
  pages. Programs reach 32 of them at a time and the controller chooses which half.
  A swap takes 100 clocks without contention, or 2.0833 microseconds at
  48 MHz and 2.5 at 40 MHz. Simultaneous requests take turns. Each machine
  still holds only 32 instructions at one moment, and the original USB
  and CAN demos use four and three machines respectively. See the
  [smaller variants and their limits](docs/running-together.md).
- **The clock.** The chip is built for 48 MHz in the worst case (125 C,
  1.08 V). In the current build (December 29) the slowest path takes
  19.854 ns there, 0.979368 ns inside the 20.833333, and 15.467 ns under
  ordinary conditions (64.7 MHz). The [December 10 attempt](docs/verification-log.md)
  to reach 48 MHz by fetching instructions early made the chip slower.
  The [current design](docs/codex-experiment.md) shortened the path
  to the pins and shares more logic. The build also measures the routed
  wires and adds buffers or strengthens gates where needed.

  The margins depend on how tightly the tools pack the cells. This build
  asks for 62%. The smaller design before it was tried at
  [three densities](docs/codex-experiment.md#three-placements-at-48-mhz).
  No timing result says whether the pads meet USB's electrical limits.
- **Cells occupy 55.41% of the core (54.64% of the die).** Memory takes
  another 11.60% of the core. With only one horizontal signal layer, the
  first design ran out of routing tracks.
  [docs/architecture.md](docs/architecture.md), section 6, has the
  experiments.

And what has not been shown: the chip has not been manufactured. The
nearest thing is an FPGA version, which runs on its board: driven by a
Raspberry Pi Pico it passes its self-test, records its own pin, and plays
both ends of SPI, DMX512 and DALI, and a Windows laptop found its USB
device and read the board's switches through it. On a real Ethernet
cable it transmitted packets and host-composed `ping` replies, and at 48 MHz it was a USB keyboard ([flow/fpga/](flow/fpga/de10_standard/README.md)).
[STATUS.md](STATUS.md) lists the known gaps.

</details>

<details>
<summary>Protocol counts through the second batch</summary>

Wire protocols span **42 protocol families** at this milestone. The
35 protocol families tested against the protocol itself by December 14
grew by [seven on December 15](docs/protocols.md#seven-families-added-on-december-15).
The first batch covered **15 device protocols** and the second brought
the count to **19 distinct device protocols**. By December 17 we had
**34** device protocols.

</details>

<details>
<summary>Reference pages and the repository's layout</summary>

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
| [docs/ai-usage.md](docs/ai-usage.md) | What the owner decided and what the AI tools did |
| [STATUS.md](STATUS.md) | Where the project stands today and what is next |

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
verif/heldout/   the blind rounds: rules, programs, results
verif/invented/  the 40 invented protocols: sheets, programs, tests, review
test/         whole-chip tests through the pins
flow/         synthesis scripts, physical-design experiments, and an FPGA build (flow/fpga/)
docs/         the pages listed in docs/README.md
```

</details>

<details>
<summary>Running the checks</summary>

**Try the six demos and document checks in 1–3 minutes.** From the root,
`python3 check.py quick` also runs selected compatibility tests when the
assembler and examples are available. The [check guide](docs/check-it-yourself.md)
covers the separate decoder, blind trial and circuit checks.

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

</details>

## License

Apache-2.0. The example programs follow the well-known PIO idioms published in
the Raspberry Pi pico-examples (BSD-3-Clause); they were written for this
project. The pico-examples themselves are read from a pinned checkout by the
tests (as an assembler corpus and as programs to run) and are not
redistributed here. Nor are the other people's programs that
`tools/fetch_third_party.sh` downloads for the tests.

These files come from elsewhere. Each says so in its first lines:

| File | From | Licence |
| --- | --- | --- |
| `sw/mimic/drivers/i2c.py` | The driver is a port of pico-examples' `pio_i2c.c` | BSD-3-Clause |
| `sw/examples/i2c_48.pio` | Adapted from pico-examples' `i2c.pio` | BSD-3-Clause |
| `librelane_plugin_sram_pdn.py`, `odb_stripes.py` | The build step that lays the power stripes over the memory macro. Tiny Tapeout's CMOS5L SRAM example, adapted there from Ken Pettit's design. Copied unchanged | Apache-2.0 |
| `src/pdn_cfg.tcl` | LibreLane's power-grid script, with the lines for macros left out | Apache-2.0 |
| `src/RM_IHPSG13_1P_1024x16_c2_bm_bist.trimmed.lef` | IHP's open process kit, with pieces of one layer cut out. Kept for a test, not used by the build | Apache-2.0 |
