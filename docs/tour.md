# A fifteen-minute tour

**The claims that matter most, each with its evidence.** Open a folded part for the details behind it.
A word is new? Look in the [glossary](glossary.md).

![Simulated CAN bus. The bottom trace shows Mimic pulling the line low in the acknowledgement slot.](img/wave_can.svg)

This is a car's data bus. At 1 Mbit/s a node has **one microsecond** to say "message received", and only if the checksum was right.
The short dip on the bottom line is Mimic doing that. It checks the checksum as the bits arrive and answers without asking
its host. [See it run](demo.md#3-can-one-bit-time-to-make-up-its-mind).

## 1. Who picked the protocols and who judged them?

**212 protocols and devices work in simulation**, each counted once: [the whole list](everything.md).

1. **Outside decoders.** Sigrok reads **24** of the **64 wire families**
   [tested at the pins](protocols.md#read-by-a-decoder-nobody-here-wrote)
   and all **39** [device protocols](protocols.md#device-trials-on-december-18) on those buses.
2. **Protocols invented to test the chip.** Another AI tool made up 40, and
   [all 40 work](invented.md) in simulation. In 11 of them the chip does everything alone.
3. **Blind trials.** In the last round [all 31 real devices](held-out-5.md) work, after a second
   try: on the blind first try 26 did for sending and 15 for reading recordings. Before that,
   [39 separate trials](held-out-3.md#the-three-rounds-side-by-side)
   yielded 30 full and 7 partial results. One document would not open
   and one described the wrong format.
4. **Checks against the specification.** For the remaining wire families,
   a checker written from the specification or reference driver reads
   the pin signals. In the [latest wire trials](protocols.md#wire-trials-on-december-19)
   it also had to reject a damaged signal. We chose those trials and the devices.

The [verification record](verification.md) compares instruction bits with
`pioasm` and program behaviour with an emulator and a real RP2040.
The Linux kernel exchanges packets with the model. The build flow checks
the layout and timing.

<details>
<summary>How the blind rounds were run</summary>

The same AI model that wrote the chip's code wrote rounds one and two in fresh
sessions, one per protocol. Each had the frozen checkout (docs, tests
and examples), a brief and one public specification. It could run the
pinned decoder but was told not to read its source. No working history
or sibling sessions were supplied. Round two could read round one's
archived runs. A different tool in round three could read both rounds.
Public draws picked 16. Of the 24 left, MDIO had since been tried here,
leaving 23 eligible.
See [first draw](../sw/tests/test_heldout.py), [second draw](../sw/tests/test_heldout_2.py)
and [round three checks](../sw/tests/test_heldout_3_results.py).

Two smaller blind rounds were drawn on December 22 and are counted apart from
the 39. All eight protocols work now. On the blind try it was **1 of 4** [infrared remotes](held-out-4.md) and
**3 of 4** [other wire protocols](held-out-4b.md).

</details>

## 2. Five minutes at a keyboard

Mimic has four tiny processors called state machines. Load a PIO program
over SPI, the serial link to the host. Each machine has room for 32
instructions at a time. The instructions set pins, read pins and count
time. The 56 tested PIO programs run unchanged.

[Start here](start-here.md) explains the terms in twenty minutes.
To run the model now, all you need is Python 3.9 or later. Nothing is installed.

Already cloned? From the root use `cd sw`. Inside `sw` go straight to the
demo commands. Only for a new checkout, run this first.

```sh
git clone https://github.com/Tor1121/mimic && cd mimic/sw
```

Run from `sw/`.

```sh
python3 examples/demos.py
```

| Demo | What to watch for |
| --- | --- |
| `can` | Two nodes take turns sending and acknowledging frames. One delimiter bit (1 microsecond at 1 Mbit/s) separates checksum and ACK |
| `usb` | A simulated computer finds a low-speed device and reads its descriptors in twelve control transfers. The SPI host polls the chip about once every forty bit times. The device has just 6.5 bit times to start a reply that depends on the checksum |
| `bridge` | A stage-lighting signal (DMX512) drives an LED strip. The script counts zero host register accesses while it runs |
| `ethernet` | A simulated computer asks for the chip's address and pings it three times. Each bit lasts four 40 MHz clocks. The host composes each reply. The demo uses linked queues and the chip appends CRC-32 |
| `clone` | The chip records I2C traffic. The host supplies learned replies while the chip holds the clock low |
| `uart` | Four instructions send two letters. Follow the timing by counting instructions |

[The demo tests](../sw/tests/test_demos.py) compare the printed results
and regenerated pictures with the page. [demo.md](demo.md) has
the output and a picture of the wires for each, drawn from these runs.

[Whole-chip simulations](../test/test.py) use the host library over SPI.
[Board tests](../sw/tests/test_board.py) compare the self-test traffic
under two interpreters. A manufactured chip remains untested.

## 3. What the tests show

### What does the chip do and what does its host do?

[Section 7 of the architecture guide](architecture.md#7-extensions-for-usb-ethernet-and-can)
explains why each circuit is there and how much space it takes.

| Protocol | The chip, on time | The host, when it can |
| --- | --- | --- |
| CAN | Extra bits, checksum, acknowledgement, giving way to another node | The messages |
| USB | Extra bits, checksum, the answer inside 6.5 bit times | The contents of the answers |
| Ethernet | Receiving a whole frame and its checksum, sending one | Writing the ping reply |
| Modbus and HDLC | The checksum | The messages |
| Stage lights to LED strip | Everything | Nothing |

<details>
<summary>Each of these with its tests and limits</summary>

**CAN.** Three machines form a node with 11-bit identifiers. They add
and remove extra bits to keep the clocks in step, check the CRC-15
checksum as the frame arrives, acknowledge it on time and yield the bus
when another node wins. [The tests](../sw/tests/test_can.py) use a second
node written from the specification. See the whole-chip test `can_node`
and [CAN notes](can-notes.md).

**Low-speed USB.** Four programs handle tokens, data with CRC16 and
handshakes. The host supplies the contents over SPI. The chip meets the
[reply deadline](../sw/tests/test_paths.py#L196-L209) at 16 tested
phases and three clock rates.

- A [simulated computer](../sw/tests/test_usb_device.py) resets the device,
  reads its descriptors and sets its address and configuration. This
  still works at the [signal limits](../sw/tests/usb_margins.py) in the
  USB tables for the width of the first and the last bit and for jitter,
  and with the driver checking only every 4 ms. The two wires change
  together in that test. What happens when they do not is in
  [the status details](status-in-detail.md#what-the-chip-does-not-do).
- A [panel test](../sw/tests/test_usb_panel.py) reads switches and sets
  lights through the device. A laptop did all of this over real wires
  on the FPGA board on December 8. One request also ran on the Verilog
  and the gate-level circuit.

**10 Mbit Ethernet.** The Linux kernel pings the model and receives
its UDP packets in the [automatic tests](../verif/linux/tap_ping.py).
The frame check sequence (FCS) is the checksum at the end of a frame.

| Where the bytes wait | Send | Receive |
| --- | --- | --- |
| Linked queues (FIFOs) | Send only at 20 MHz, 144 bytes before FCS (148 with it), plus preamble. While listening at 40 MHz, 104 bytes before FCS | Up to 100 bytes before FCS |
| The store, separate tests | [One machine sends 1,518 bytes](../sw/tests/test_store.py#L209-L242) using 763 words | [Receives up to 1,518 bytes including FCS](../sw/tests/test_ethernet_store_rx.py) |

For [ping](../sw/tests/test_ping_store.py) the host reads the request, rearms reception, composes the reply and supplies its FCS. The chip can receive one frame during a
reply of up to 100 bytes before FCS. The host must then read the frame
and rearm reception. See `sw/tests/test_ethernet*.py`, whole-chip tests
`ethernet_frame` and `ethernet_both_ways`, and the [receiver notes](eth-rx-notes.md).

**Modbus RTU and HDLC.** The same checksum circuit checks a Modbus frame
and generates the HDLC frame check. The USB line coder also inserts extra
bits for HDLC. Neither circuit changed. A sigrok decoder read the Modbus
device's answer. See the [Modbus](../sw/tests/test_modbus.py) and
[HDLC](../sw/tests/test_hdlc.py) tests.

**Protocol bridge.** A FIFO link passes each brightness level straight
from a DMX512 receiver to a WS2812 LED strip driver. The host stays
idle. See the [signal tests](../sw/tests/test_dmx.py) and whole-chip test
`dmx_to_led_strip`.

**Capture and clone.** The [sixth demo](demo.md) learns I2C transfers.
The chip stretches the clock while the host looks up each read.
[Replay](../sw/tests/test_i2c_clone.py) is read-only by default.
A writable register image is optional.

</details>

### Do existing PIO programs run unchanged?

| Evidence | Where |
| --- | --- |
| All 34 official examples run as `pioasm` assembles them. Checks include pin signals and computed results | [Base set](../sw/tests/test_official_examples.py), [eight more](../sw/tests/test_official_examples_more.py), [I2C](../sw/tests/test_i2c.py) and [word comparison](../sw/tests/test_asm_vs_pioasm.py) |
| 22 other existing programs, including an SWD debug probe and a full-speed USB transceiver | [Protocol tests for selected programs](../sw/tests/test_third_party.py), [emulator comparison](../verif/oracle/differential.py) for all 22 and [separate encoding check](check-it-yourself.md#pico-programs) |
| The model and an RP2040 emulator ran 100,000 random programs (11.8 million instructions) with no unexplained difference in compared steps. About 42% stopped early at a known difference | [Recorded run](verification-log.md#instruction-comparisons-on-december-20) and [comparison](../verif/oracle/differential.py) |
| A real RP2040 answered six questions the datasheet leaves open. Five answers agreed with the model. The sixth exposed the same mistake in the model and emulator. Mimic changed to match the silicon. | [Model regression](../sw/tests/test_silicon.py), [hardware probes](../verif/silicon/pio_corner_cases.py) and [recorded runs](verification-log.md) |
| With one setting on, the model gives every result that we scored in 14,414 test programs and cases on a real Pico W | [The setting](registers.md#pio_compat) and [the last sets](../verif/silicon/changed/README.md) |

[The catalogue](protocols.md) separates protocol tests from instruction comparisons.

### Can you add a protocol without changing the hardware?

| Evidence | Where |
| --- | --- |
| 40 protocols invented to test the chip. All 40 work in simulation, 11 of them with the chip alone | [invented.md](invented.md) |
| 31 weather sensors, remote controls and similar devices. All 31 work in simulation, after a second try | [held-out-5.md](held-out-5.md) |
| DMX512, built from its timing diagram to a frame on the pins of the gate-level circuit, including the mistake the decoder caught | [tutorial.md](tutorial.md) |
| The JTAG master, PS/2 receiver and DMX512 receiver followed the same process | `sw/examples/*.pio`, `sw/tests/test_own_protocols.py`, `test_dmx.py` |
| Thirteen more programs in two days ran on the same chip. They covered MIDI, Modbus RTU both ways, LIN both ways, DALI both ways, Wiegand, PS/2 keyboard, HDLC and RC5 infrared | The [catalogue at that point](https://github.com/Tor1121/mimic/blob/650ed6e70779bdbab600604009ad50684e4d4d73/docs/protocols.md) lists 30 families with protocol checks and identifies which signals sigrok also read |

### Does the circuit behave like the model?

| Layer | What it compares | Result |
| --- | --- | --- |
| Lockstep | [Architectural state of the RTL core against the model](../verif/lockstep/test_lockstep.py) on every clock under random programs and host traffic, once with flip-flops and once with the library’s real latch cell | No mismatch. The tests require specific coverage |
| Whole chip | 68 pin tests over SPI | All 68 passed on RTL and the routed netlist. The [older local gate run](../flow/reports/gates-after-host-fix-2026-12-14.md) covered 38, with one simulator crash after a standalone pass |
| Formal | The FIFO pair, write sequencer, SPI block, stall watchdog, reset synchroniser, store engine, configuration latches, CRC unit, Manchester receiver and a machine's control | [Proofs for ten blocks](https://github.com/Tor1121/mimic/actions/runs/52457857280/job/162279344562) cover all inputs their rules allow |
| Planted faults | A tool changes one small thing in the Verilog at a time and runs the checks on each version | In the final chip none of 2,327 that matters goes unnoticed. [All of them](../verif/mutation/final/README.md). In an earlier version ten had, and [new pin tests](../verif/mutation/unnoticed/results.md) closed those gaps |
| Outside decoders | The device checks grew from [19 distinct device protocols](protocols.md#device-roles-and-replies) to **34** device protocols by December 17, before the [latest trials](protocols.md#device-trials-on-december-18) | sigrok read each back as sent |

The [verification guide](verification.md) explains the checks. The
[log](verification-log.md) records selected historical runs by date.

### Did the layout pass the build checks?

The build flow placed and wired the cells, checked the layout rules,
compared the layout with the circuit and checked timing in every corner.
The design passed precheck and the whole-chip tests on the resulting netlist.

| | |
| --- | --- |
| Complete build | The complete build of this source passed on December 29 (`gds` run 52417529541, commit `f891c23`). The layout check covers the whole chip. Its automatic stop is disabled globally. The replacement check found all 229,417 boxes inside SRAM and none naming Metal4. ([STATUS.md](../STATUS.md)) |
| Clock | The chip meets 48 MHz in the slow corner (125 C, 1.08 V). The slowest path takes 19.854 ns there, leaving 0.979368 ns of the 20.833333 ns period, and 15.467 ns in typical conditions (64.7 MHz). We chose 48 MHz because our [full-speed USB implementation](../sw/tests/test_usb_full_speed.py) uses four clock cycles per bit at 12 Mbit/s. The competition sets no clock target. |
| Area | 669,470 µm² of cells occupy 55.41% of the core (54.64% of the die). Memory takes another 140,183 µm² (11.60% of the core). [area report](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469) |

The first design did not fit. [Section 6 of the architecture guide](architecture.md#6-size-speed-and-the-physical-build)
records each experimental build on the way to one that did.

### More to look at

- [Debugger](debugger.md) — Stop before a machine puts a word in a queue, then step once to see it arrive.
- [Program limits](program-limits.md) — Programs and host drivers lifted **25 of 101** limits without changing the hardware. Another **29** needed hardware. This chip has three of them.
- [VGA picture](../flow/fpga/de10_standard/vga/README.md#what-the-pins-draw) — Compare the bars and lettering drawn from the store in simulation.
- [Ethernet](../flow/reports/ping-second-reply-2026-12-17.md) — One frame can arrive during a ping reply. The host must then read it and rearm.

## 4. How the chip handles work a processor would do

The Pico also has [DMA](pico-dma.md). It can move words between
machines and calculate some checksums without running a CPU loop.

| Addition | Why a chip with no processor beside it needs it |
| --- | --- |
| A program memory per machine | Four protocols at once, 32 resident instructions each. Longer programs can swap pages |
| Stall watchdog | A program waiting on a dead bus recovers by itself |
| FIFO links | Machines pass data directly to one another for bridges and long frames |
| Two CRC units | The chip checks the checksum before the reply is due. SPI is too slow for that |
| Edge-following clock divider, line coder | Follow the sender’s clock for USB and CAN. Handle NRZI, both kinds of bit stuffing and Manchester coding |
| Store, 4 KB | Holds 64 pages of program, or long messages such as two full-size Ethernet frames. Feeds and empties a machine's queue without the controller |
| Manchester receiver | For reception the board clocks the whole chip at 40 or 48 MHz. A fixed circuit finds the edges and a program takes the bits |
| Loopback, pad inverts, readable state | The chip can be tested with nothing connected |

### Who did what

The owner ran the project. He chose to build on PIO, decided what to build
and in what order, tested the hardware and brought in outside reviews that
changed the direction more than once. He directed two AI tools, which wrote
the Verilog, model, tests and documents and proposed ways to do things for
him to choose from. The competition asks how AI was used, and the
[design record](ai-usage.md) gives the details. Since December 6,
each change to the chip has required both a passing build and the owner's
approval. The record identifies earlier additions the AI made on its own
and gives the reasons for its decisions. Independent tools, real hardware,
proofs and planted faults check the work.

### If you read only three files

| File | Why |
| --- | --- |
| `sw/examples/usb_device.pio` | Four USB programs, 91 instructions in the source. Low speed changes the token loop and adds five receiver instructions (96 loaded). The comments say why each line is where it is |
| `src/mimic_sm.v` | One state machine, the whole of it |
| `verif/formal/spi_props.vh` | What "the SPI block is correct" means, written without describing how it is built |

## 5. What has not been shown

[STATUS.md](../STATUS.md) tracks current work.

- **Silicon.** The chip has not been manufactured.
- **Hardware coverage.** Most results come from simulation. A real
  RP2040 settled one rule and then matched the model on all 300 random
  programs. With one setting on it gave every scored result of 14,414 more programs and cases. On an [FPGA board](../flow/fpga/de10_standard/README.md),
  Mimic passed its self-test, recorded its own pin and played both ends of
  SPI, DMX512 and DALI. One laptop through one hub found the USB device,
  read the board's switches and set its lights. Over one short cable to
  one adapter, the earlier linked queues carried host-composed replies
  to 299 of 300 pings, and so did the store path on December 21. That evening a trial version with the receiver
  that is now in the chip answered 300 of 300 at 48 MHz.
  The [simultaneous receive test](../flow/reports/ping-second-reply-2026-12-17.md)
  used the model and Verilog.
- **Full-speed USB signals.** At 48 MHz the FPGA version was a
  [keyboard on one laptop](../flow/fpga/de10_standard/README.md#december-21-2026).
  Digital tests cover [its reports](../sw/tests/test_usb_keyboard.py).
  Its levels and edges were not measured, and pad performance remains untested.
- **Full CAN error handling.** The programs handle 29-bit identifiers
  and some errors. [The limits](protocols.md#what-is-missing) include
  overlapping error flags and overload frames.
- **Analogue reality.** The digital models leave out slow edges and
  reflections.
