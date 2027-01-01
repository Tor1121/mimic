# The long version

This page has the details behind the [front page](../README.md): every claim with its proof, how the checks were
run, the build in numbers and the reasons for them. Open the parts you need.

- [Claims and proofs](#what-it-does-and-where-the-proof-is)
- [What the chip adds to a PIO](#more-than-a-pio)
- [One letter from Python, step by step](#try-it)
- [Details](#details): who checked what, the work split between chip and controller, the build in numbers, the
  repository's layout and the checks
- [License and files from elsewhere](#license)

The blind trials have [their own page](blind-trials.md).

## What it does, and where the proof is

| Claim | Proof |
| --- | --- |
| **It runs existing PIO programs for the Raspberry Pi Pico unchanged.** 56 so far: all 34 official examples and 22 by other people. Some of the 22 were compared instruction by instruction only, not as a protocol at the pins | [What was compared](tour.md#do-existing-pio-programs-run-unchanged) |
| **It can keep a real Pico's timing.** With one setting on, the model gives every result that we scored in 14,414 test programs and cases on a Pico W. In 38 of them the Pico's own two readings differ in a part we do not score. The Verilog agrees with the model. The setting is off after reset | [The setting](registers.md#pio_compat) and [the last 3,000 readings](../verif/silicon/changed/README.md) |
| **It answers without waiting for its controller.** A low-speed USB device must begin its answer within 6.5 bit times. The chip checks the packet by itself and begins after 2.9 to 4.2, while its controller looks only every 40 bit times | [The wires, in simulation](demo.md#2-usb-an-answer-that-cannot-wait-for-the-host) |
| **It runs full-speed USB, 12 Mbit/s, on real wires.** On an FPGA board at 48 MHz it was a USB keyboard that typed on a Windows laptop | [The bench record](../flow/fpga/de10_standard/README.md#december-21-2026) |
| **It answers over a real Ethernet cable.** A trial version with the receiver of this chip answered 300 of 300 pings of that laptop at 48 MHz. An earlier version answered 299 of 300 at 40 MHz. The controller prepared each reply | [The same record](../flow/fpga/de10_standard/README.md#december-21-2026) |
| **Ethernet and full-speed USB fit one clock, 48 MHz.** One chip can speak both without changing its clock. This version has received Ethernet at 48 MHz in simulation only. On the board, a trial version of the same receiver answered 300 of 300 pings | [Tests at 48 MHz](../sw/tests/test_mrx48.py) and [the trial](../flow/fpga/de10_standard/README.md#december-21-2026) |
| **It speaks 40 protocols that were invented to test it.** 8,000 requests from a public random number, every answer right. In 11 of them the chip does everything alone, and in the others a small processor calculates | [All 40, the rules and the independent review](invented.md) |
| **It speaks all 31 devices of the last blind round.** Sending and reading real recordings, after a second try. On the blind first try 26 worked for sending and 15 for reading | [The round](held-out-5.md) |
| **It reads recordings made from real devices.** We played a public collection into the simulated chip. It read 372 of 556 hardware files in full, and every miss is listed | [The replay](receiver-fixes.md) |
| **Four programs run at once,** or four machines share one protocol | [Four protocols together](../sw/tests/test_together.py) |
| **It fits and it is fast enough.** The layout passes Tiny Tapeout's complete flow at 48 MHz in the worst case | [The build](https://github.com/Tor1121/mimic/actions/runs/52417529541) |
| **Its tests notice a broken chip.** We planted all 2,327 small faults that our tool can make in the final chip, one at a time. The checks caught 2,232, 80 are proven to change nothing, and 15 do not build. On an earlier version ten had got through, and new tests closed those gaps | [Every planted fault](../verif/mutation/final/README.md) |

**Not shown:** the chip has not been manufactured. The board is one FPGA,
one laptop and one short cable, and its runs used versions of the design
before the current one. [STATUS.md](../STATUS.md) lists the known gaps.

## More than a PIO

The four machines run the Pico's PIO instructions. On a Pico,
[PIO and DMA](pico-dma.md) can keep working while both processors
sleep. Mimic needs a host to load it over SPI. It handles urgent work locally.

- **Checksums and bit coding** as the bits arrive, for USB, CAN and Ethernet
- **A 4 KB store** (2,048 words of 16 bits) that streams data, looks up
  answers and holds further pages of program
- **Links between machines,** so one can feed the next without the controller
- **A watchdog** that gets a program off a dead bus

![The chip in blocks: an SPI port, four state machines with a program memory each, pin logic, a shared 4 KB store, two CRC units, a line coder, an Ethernet receiver and a watchdog](img/architecture.svg)

[docs/tour.md](tour.md), section 4, has the list of additions.
[docs/architecture.md](architecture.md), section 7, has the reason and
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
python3 examples/demos.py        # six demonstrations, under half a minute
```

[docs/demo.md](demo.md) shows each with its output and a picture of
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

[The board interface](../sw/board/tt_demo.py) uses SPI for these host calls.
[Pin tests](../test/test.py) drive the simulated circuit over SPI. Operation
on manufactured silicon remains untested.

</details>

## How the memory's power is checked

The layout was built with LibreLane 3.1.0. Its power-grid check mistakes
empty gaps in the SRAM's outline for metal, so during the build three checks
read a temporary copy of the outline with those gaps cut out. Placement and
routing use the foundry's file. Afterwards the same checks, and LVS, are
repeated on the finished layout with 3.1.0.dev4 and the foundry's file
unmodified. [The two-step check](two-step-check.md) explains both steps
and what the check-only copy changes.

## Details

<details>
<summary>Who checked the protocols, and how the blind rounds were run</summary>

1. **Outside decoders.** Sigrok reads **24** of the **64 wire families**
   [tested at the pins](protocols.md#read-by-a-decoder-nobody-here-wrote)
   and all **39** [device protocols](protocols.md#device-trials-on-december-18) carried on existing buses.
2. **Blind trials, rounds 1 to 3.** [39 separate trials](held-out-3.md#the-three-rounds-side-by-side)
   yielded 30 full and 7 partial results. One trial was void and one unfinished.
   The same AI model that wrote the chip's code wrote rounds one and two in fresh
   sessions, one per protocol. Each had the frozen checkout (docs, tests
   and examples), a brief and one public specification. It could run the
   pinned decoder but was told not to read its source. No working history
   or sibling sessions were supplied. Round two could read round one's
   archived runs. A different tool in round three could read both rounds.
   Public draws picked 16. Of the 24 left, MDIO had since been tried here,
   leaving 23 eligible.
   [The judge’s table](../verif/heldout/judge3/results.tsv) records the last 23.
   [Rounds 4 to 5](blind-trials.md) used other decoders and that second tool, and are counted apart.
3. **Invented protocols.** [The original test of each](invented.md) judged the answers. The tests stayed
   sealed until all 40 programs were in.
4. **Checks against the specification.** For the remaining wire families,
   a checker written from the specification or reference driver reads the
   pin signals. We chose the devices and the [latest wire trials](protocols.md#wire-trials-on-december-19)
   here, unlike the held-out rounds.

[Independent checks](verification.md) compare instruction bits with
`pioasm` and behaviour with an emulator and a real RP2040. The Linux kernel
pings the model. The build flow checks the layout and timing.

</details>

<details>
<summary>What the chip does on the wire and what stays with its controller</summary>

The host loads programs over SPI. The table separates the work the chip
does on the wire from the work that remains on the host.

| What the chip does on the wire | What the host does | Evidence |
| --- | --- | --- |
| **Turns DMX512 lighting levels into an LED-strip signal.** Two machines pass each brightness value through a FIFO link. | Loads the bridge. No further accesses. | [Bridge tests](../sw/tests/test_dmx.py) |
| **Answers I2C reads and writes directly from the store.** It serves 256 bytes of writable memory or the date and time registers of a DS1307 or PCF8563. The stored time stays fixed between writes. | Loads the initial values. No service during transfers. | [Memory](../sw/tests/test_i2c_memory.py) and [clock registers](../sw/tests/test_register_targets.py) |
| **Draws a VGA picture continuously from the store.** Three machines generate the sync signals and a 640 × 480 raster with 80 × 48 independently coloured cells. | Uploads the picture once. No refresh work. | [Pictures reconstructed from simulated pins](../flow/fpga/de10_standard/vga/README.md#what-the-pins-draw) |
| **Captures 15 consecutive 64-byte Ethernet frames at the minimum gap.** At 10 Mbit/s, burst mode checks each checksum and stores all 15 frames without pausing for readout. | Arms once, then reads and rearms after the burst. | [Burst capacity and CRC tests](../sw/tests/test_board_limits.py) |
| **Receives a full Ethernet frame, checks its checksum and takes in another frame while sending a ping reply.** At 40 MHz it samples both clock edges and stores one unread frame up to 1,518 bytes including the frame check sequence (FCS). Replies fit 100 bytes before FCS. | Reads and rearms, then composes the reply and supplies its FCS. | [Full-size reception](../sw/tests/test_ethernet_store_rx.py) and [reception during transmission](../flow/reports/ping-second-reply-2026-12-17.md). On the FPGA it answered [299 of 300 pings](../flow/fpga/de10_standard/README.md#december-21-2026) over a real cable |
| **Sends a full 1,518-byte Ethernet frame from the store on one machine.** The chip adds the four-byte FCS. | Loads 1,514 bytes and starts transmission. | [Full-size transmission](../sw/tests/test_store.py) |
| **Sends an Ethernet frame in one burst from linked queues.** Send-only mode at 20 MHz carries 144 bytes before FCS (148 with it), plus preamble. While listening at 40 MHz the limit is 104 bytes before FCS. | Fills the queues. | [Send only](../sw/tests/test_ethernet.py) and [both directions](../sw/tests/test_ethernet_rx.py) |
| **Starts a low-speed USB reply within 6.5 bit times.** Four machines check the address and CRC and send ACK, NAK or data. | Prepares the response data. | [Enumeration](../sw/tests/test_usb_device.py) and [switches and lights](../sw/tests/test_usb_panel.py). At 48 MHz the FPGA version was a [full-speed USB keyboard](../flow/fpga/de10_standard/README.md#december-21-2026) on a real computer. Ethernet reception runs at the same 48 MHz if [MRX_CLOCK](registers.md#line-coder) says so, so far without a board test of both together. |
| **Acknowledges a valid CAN frame and yields to a winning sender.** Three machines check the CRC, wait one delimiter bit and drive the ACK slot. | Supplies outgoing frames. | [72 tests against a second node](../sw/tests/test_can.py) |
| **Checks CRCs and inserts or removes stuff bits as data flows.** Modbus and HDLC reuse the USB circuits. CAN adds a setting for runs of either bit value. | Configures the two CRC units and the line coder. | [Modbus and HDLC](tour.md) and [CAN](can-notes.md) |
| **Recovers when a bus goes silent.** The watchdog redirects a machine stalled on a pin wait to its recovery instruction. | Sets the timeout and recovery address. | [Discarding a partial PS/2 frame](../sw/tests/test_own_protocols.py), timing [Ethernet link pulses](../sw/tests/test_ethernet.py#L148-L195) and detecting silence in [Modbus](../sw/tests/test_modbus.py), [LIN](../sw/tests/test_lin.py) and [DALI](../sw/tests/test_dali_rx.py) |
| **Switches from listening to replying on low-speed USB by loading another 32-instruction page.** A machine can run longer programs from the store. An uncontended swap takes 100 clocks (2.0833 µs at 48 MHz). Simultaneous requests take turns. | Preloads pages and replies with their CRCs. | [Three-machine exchange at 48 MHz](running-together.md#can-pages-save-a-machine) and [page swaps](store-study.md) |
| **Records its own pins at up to one sample per clock.** The sampling loop takes one instruction. An edge trigger adds two waits and each relay uses two instructions. | Arms capture and reads the samples. | [Logic analyser and limits](logic-analyser.md) |

[docs/tour.md](tour.md), section 4, has the list of additions;
[docs/architecture.md](architecture.md), section 7, has the reason and
the cost of each.

At 48 MHz the SPI rates below apply to data bits before command overhead.
A transaction that only writes may run at a sixth of the
chip's clock, 8 Mbit/s, and at a quarter, 12 Mbit/s, with the port's
spike filter switched off. And the data of a FIFO can travel on four
lines, 24 Mbit/s read or written and up to 48 written at the faster
clocks, if the host is lent three input pins and three output pins while
it does so. Even at a 40 MHz chip clock, four lines let an 8-channel audio stream at 48 kHz, which one of the blind
sessions of the [held-out round](held-out.md) could feed at a third of
its rate, run unbroken at the full rate
([stream comparison](../sw/tests/test_heldout_followup.py),
[filter limits](../verif/formal/spi.sby), [write tests](../sw/tests/test_spi_fast_writes.py)
and [four-line tests](../sw/tests/test_spi_four_lines.py)).

**What a program can still change**

- [Debugger](debugger.md) — Stop one machine, inspect its registers and step through a program.
- [Program limits](program-limits.md) — Programs and host drivers lifted **25 of 101** limits without changing the hardware. Another **29** needed hardware. This chip has three of them.
- [VGA picture](../flow/fpga/de10_standard/vga/README.md#what-the-pins-draw) — In simulation, three programs draw from the store while the host sits idle.
- [Ethernet](../flow/reports/ping-second-reply-2026-12-17.md) — Receive one frame during a ping reply, then read it and rearm the receiver.

</details>

<details>
<summary>The outside witnesses: assembler, emulator, a real Pico, sigrok, Linux, a solver</summary>

A design checked only by its own author's tests proves little. These are
the outside witnesses:

| Witness | What it checked | Result |
| --- | --- | --- |
| Raspberry Pi's assembler | [Compare instruction words and metadata](../sw/tests/test_asm_vs_pioasm.py) | Identical for local examples, the 34 official programs and, in a [separate pass](check-it-yourself.md#pico-programs), the extra 22 |
| An emulator of the real RP2040 (rp2040js) | [100,000 random programs](verification-log.md#instruction-comparisons-on-december-20) | No unexplained difference in 11.8 million [compared instructions](../verif/oracle/differential.py). Known differences stopped about 42% early |
| A real RP2040 | Six questions the datasheet leaves open, asked of a Pico; then 300 small random programs; then 14,414 programs and cases, compared clock by clock | five answers agreed; the sixth showed model and emulator both wrong, and the chip was changed to match the silicon. [All 300](../verif/silicon/pico_random.py) agreed in the [recorded run](verification-log.md). With one setting on, all 14,414 agreed as well ([the last sets](../verif/silicon/changed/README.md)). [The stall regression](../sw/tests/test_silicon.py) checks the model |
| A real FPGA board | The chip's Verilog on a DE10-Standard, driven by a Pico over SPI | the self-test passes; the chip records its own pin; it plays both ends of SPI, DMX512 and DALI; a Windows laptop finds its USB device; the host composed ping replies and the board sent 299 of 300 over a cable. A trial version with the receiver of this chip sent 300 of 300 at 48 MHz. An early SPI spike counted as a clock. The filter now defaults on. [Saved board evidence](../sw/tests/test_witness.py) |
| sigrok's protocol decoders | All device rows, from the first [19 distinct device protocols](protocols.md#device-roles-and-replies) through the latest [device trials](protocols.md#device-trials-on-december-18), and the wire families in the [decoder table](protocols.md#read-by-a-decoder-nobody-here-wrote) | the [decoder table](protocols.md#read-by-a-decoder-nobody-here-wrote) identifies the fields checked, including 22 of 24 samples for one audio stream |
| The Linux kernel | Ethernet address resolution and ping | The register-bus check requires every reply. The SPI check also accepts loss of the first ping alone |
| A tool that plants faults in the Verilog | Would the checks notice a broken chip? | **In the final chip every planted fault that matters is noticed.** Of 2,327, the checks catch 2,232, 80 are proven to change nothing and 15 do not build. [Results](../verif/mutation/final/README.md). In [an earlier version](../verif/mutation/unnoticed/results.md) 10 faults went unnoticed until we added pin tests |
| A solver (SymbiYosys) | Ten parts of the chip, for every sequence of inputs their rules allow, however long: the FIFOs, the write sequencer, the SPI port, the stall watchdog, the reset synchroniser, the store's engine, the configuration latches, the CRC unit, the Manchester receiver and a machine's control (program counter, jumps, delays, waits, the corners of its FIFOs) | [Proof job](https://github.com/Tor1121/mimic/actions/runs/52457857280/job/162279344562) |
| Tiny Tapeout's own flow | Layout rules, circuit against layout, timing, precheck | [All seven checking jobs passed](https://github.com/Tor1121/mimic/actions/runs/52417529541) |

[docs/verification.md](verification.md) has each of these in detail,
and what they do not show.

</details>

<details>
<summary>The build in numbers</summary>

| Design and trials | Result |
| --- | --- |
| [40 invented protocols](invented.md) | All 40 give right answers, 11 of them with the chip alone |
| [Blind round 5](held-out-5.md), 31 real devices | All 31 work now, sending and receiving. On the blind try 26 sending and 15 receiving |
| [Blind rounds 4](held-out-4.md) and [4B](held-out-4b.md) | All 8 work now. On the blind try 1 of 4 and 3 of 4 |
| [First blind round](held-out.md) | Four full, three partial, one void |
| [Second round, with memory](held-out-2.md) | Seven full, one partial |
| [Third round, with a different AI writer](held-out-3.md) | Nineteen full, three partial, one unfinished |
| Unchanged PIO programs | [56 run unchanged](tour.md#do-existing-pio-programs-run-unchanged), all 34 official examples and 22 others. Some of the 22 have only an instruction comparison |
| At once | [Four protocols at once](../sw/tests/test_together.py), or four machines sharing one protocol |
| Memory | 4 KB: 2,048 words of 16 bits, in two halves. It can keep two full-size Ethernet frames. A program can continue on the next 32-instruction page by itself. One machine can send a full-size Ethernet frame |
| Clock | 48 MHz in the worst case, with 0.979368 ns to spare. We chose 48 MHz because our [full-speed USB implementation](../sw/tests/test_usb_full_speed.py) uses four clock cycles per bit at 12 Mbit/s. The competition sets no clock target. |
| [Protocol emulator ASIC entry](https://blog.janestreet.com/protocol-emulator-asic-competition/) | Designed for [130 nm manufacture](https://tinytapeout.com). 669,470 µm² of cells occupy 55.41% of the core (54.64% of the die). Memory takes another 140,183 µm² (11.60% of the core). [area report](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469) |
| Build | Passes the complete flow and precheck with a [separate check of every layout marker](memory-waiver.md) |
| [Evidence](verification.md) | The guide distinguishes tests, proofs and board observations. We plant faults to see which ones the tests catch |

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
  [smaller variants and their limits](running-together.md).
- **The clock.** The chip is built for 48 MHz in the worst case (125 C,
  1.08 V). In the current build (December 29) the slowest path takes
  19.854 ns there, 0.979368 ns inside the 20.833333, and 15.467 ns under
  ordinary conditions (64.7 MHz). The [December 10 attempt](verification-log.md)
  to reach 48 MHz by fetching instructions early made the chip slower.
  The [current design](codex-experiment.md) shortened the path
  to the pins and shares more logic. The build also measures the routed
  wires and adds buffers or strengthens gates where needed.

  The margins depend on how tightly the tools pack the cells. This build
  asks for 62%. The smaller design before it was tried at
  [three densities](codex-experiment.md#three-placements-at-48-mhz).
  No timing result says whether the pads meet USB's electrical limits.
- **Cells occupy 55.41% of the core (54.64% of the die).** Memory takes
  another 11.60% of the core. With only one horizontal signal layer, the
  first design ran out of routing tracks.
  [docs/architecture.md](architecture.md), section 6, has the
  experiments.

And what has not been shown: the chip has not been manufactured. The
nearest thing is an FPGA version, which runs on its board: driven by a
Raspberry Pi Pico it passes its self-test, records its own pin, and plays
both ends of SPI, DMX512 and DALI, and a Windows laptop found its USB
device and read the board's switches through it. On a real Ethernet
cable it transmitted packets and host-composed `ping` replies, and at 48 MHz it was a USB keyboard ([flow/fpga/](../flow/fpga/de10_standard/README.md)).
[STATUS.md](../STATUS.md) lists the known gaps.

</details>

<details>
<summary>Protocol counts through the second batch</summary>

Wire protocols span **42 protocol families** at this milestone. The
35 protocol families tested against the protocol itself by December 14
grew by [seven on December 15](protocols.md#seven-families-added-on-december-15).
The first batch covered **15 device protocols** and the second brought
the count to **19 distinct device protocols**. By December 17 we had
**34** device protocols.

</details>

<details>
<summary>Reference pages and the repository's layout</summary>

Reference material, for when you need it ([docs/README.md](README.md)
lists every page):

| | |
| --- | --- |
| [docs/demo.md](demo.md) | Six demonstrations to run, with their output and waveforms |
| [docs/protocols.md](protocols.md) | Every protocol, the program that speaks it, and how far it was tested |
| [docs/glossary.md](glossary.md) | Key terms in plain language |
| [docs/isa.md](isa.md) | The instruction set, precisely |
| [docs/registers.md](registers.md) | Every setting of the chip |
| [docs/verification.md](verification.md) | What has been checked and how; [selected historical runs](verification-log.md) are recorded separately |
| [docs/ai-usage.md](ai-usage.md) | What the owner decided and what the AI tools did |
| [STATUS.md](../STATUS.md) | Where the project stands today and what is next |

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
assembler and examples are available. The [check guide](check-it-yourself.md)
covers the separate decoder, blind trial and circuit checks.

The [check guide](check-it-yourself.md) covers the local runner,
additional decoder and web checks, and comparison with the routed build.

```
# from the top of the repository (cd .. if you are still in sw/)
python3 check.py quick        # 1–3 minutes with Python 3.9+ and pytest
python3 check.py --list       # what there is and what each needs
```

For all local groups, run `python3 check.py` after the replay build below
(about 11 hours with gates). For zero skips use the [two decoder passes](check-it-yourself.md#complete-software-suite-with-both-sets-of-decoders) instead of `make sw`.

After installing the [prerequisites](check-it-yourself.md#more-checks), run individual checks from the root.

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

<details>
<summary>Earlier evidence for the protocol comparison</summary>

The first 35 protocol families tested against the protocol itself by December 14
include both custom and existing programs. Wire protocols span **42 protocol families**
in the December 15 tables. The first two device tables show **15 device protocols**
in the initial selection and **19 distinct device protocols** after adding
the first group of replies from the store. The next trials brought the
total to **34** device protocols.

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
