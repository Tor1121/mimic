# A fifteen-minute tour

For someone who has to form an opinion of this project quickly: a judge, a
reviewer, or you in six months. Every claim below names the file or the
recorded run that backs it, and the last section lists what has *not* been
shown.

*If the vocabulary is new (state machine, tick, FIFO), read
[start-here.md](start-here.md) first. It takes twenty minutes.*

## 1. What it is, in three sentences

Mimic is a chip with four tiny processors that do nothing but set pins,
read pins and count time exactly. A protocol is a program of at most 32
instructions, loaded over SPI after the chip is made; the instruction set
is the Raspberry Pi Pico's PIO, so programs that already exist run as they
are. Around that core the chip has what a PIO program normally borrows
from the processor next to it, because here there is none.

## 2. Five minutes at a keyboard

Only Python 3 is needed. Nothing is installed.

```
git clone https://github.com/Tor1121/mimic && cd mimic/sw
python3 examples/demos.py
```

| Demonstration | What happens | Why it is not easy |
| --- | --- | --- |
| `uart` | The four-instruction program sends two letters | It is the easy one: timing is counting instructions |
| `usb` | A modelled computer finds a low-speed USB device and reads its descriptors: twelve control transfers | Each answer must begin within 6.5 bit times and depends on a CRC; the host is asked once in forty bit times |
| `can` | Another node's frame is acknowledged; a frame of ours is acknowledged by it | The acknowledgement is due one bit time after the CRC, 1 microsecond at this speed |
| `ethernet` | A modelled computer asks for the chip's address and pings it three times | A bit lasts four 40 MHz clocks; a frame is a hundred bytes in one burst, with a CRC-32 |
| `bridge` | A stage-lighting signal (DMX512) in, an LED-strip signal out | The host does nothing while it runs; the script counts its register accesses: none |

Each prints what the other end of the wire made of the chip's signals, and
stops with an error if that is not what was sent. [demo.md](demo.md) has
the output and a picture of the wires for each, drawn from these runs.

The same Python host library, unchanged, drives the simulation of the
Verilog and of the gate-level circuit (`test/test.py`), and is what a
microcontroller next to the real chip will run (`sw/board/`).

## 3. The claims, and what backs each

### "Existing PIO programs run unchanged"

| Evidence | Where |
| --- | --- |
| All 34 programs of the official `pico-examples`, as the official assembler emits them, each with a test of what it does on the pins | `sw/tests/test_official_examples*.py` |
| 22 programs by other people, among them the Debug Probe's SWD program and Pico-PIO-USB's full-speed USB transceiver | `sw/tests/test_third_party.py`, [verification.md](verification.md) |
| The model compared instruction by instruction with an emulator of the real RP2040, on 100,000 random programs (11.8 million instructions): no unexplained difference | `make oracle`; [verification.md](verification.md), layer 3 |
| Six questions the datasheet leaves open, asked of a real RP2040 on a Pico. Five answers agreed with the model. The sixth did not, and the emulator had the same mistake; the chip was changed to do what the silicon does. Release 1.4.4 of rp2040js fixed the emulator too | `verif/silicon/`, `sw/tests/test_silicon.py`; [verification.md](verification.md), "A real RP2040" |

[protocols.md](protocols.md) lists every one of them, and the other
protocols below, with its program and how far it was tested.

### "A new protocol is a new program, not a new chip"

| Evidence | Where |
| --- | --- |
| DMX512, built from its timing diagram to a frame on the pins of the gate-level circuit, including the mistake the decoder caught | [tutorial.md](tutorial.md) |
| Written for this project the same way: JTAG master, PS/2 receiver, DMX512 receiver | `sw/examples/*.pio`, `sw/tests/test_own_protocols.py`, `test_dmx.py` |
| Thirteen more programs in two days, each a new protocol or the other side of one: MIDI, Modbus RTU both ways, LIN both ways, DALI both ways, Wiegand, PS/2 keyboard, HDLC, RC5 infrared. No change to the chip for any of them | [protocols.md](protocols.md): 30 protocol families in all |

### "It reaches protocols a plain PIO cannot reach alone"

These need the additions (section 7 of [architecture.md](architecture.md)
tells how each came about and what it cost in area).

| Protocol | What the chip does by itself | Evidence |
| --- | --- | --- |
| USB, low-speed device | Four programs answer every packet inside USB's time limit: tokens, data with CRC16, handshakes. The host over SPI only fills in *what* to answer | A modelled computer enumerates the device (reset, descriptors, address, configuration). It still does with the line as bad as the USB tables allow, and with the driver looking only every 4 ms: `sw/tests/test_usb_device.py`, `sw/tests/usb_margins.py`. A program for a computer then reads a board's switches and sets its lights through the device: `sw/tests/test_usb_panel.py`. On the FPGA board a Windows laptop has done all of this on real wires (December 8). One request also on the Verilog and the gate-level circuit |
| 10 Mbit Ethernet, both ways | Sends a frame of up to 144 bytes with preamble and CRC-32, Manchester coded, from four linked FIFOs, with link pulses in between, or a frame of full size (1,518 bytes) from the store with one machine; receives up to 100 bytes before FCS in FIFOs or 1,518 including FCS in the store. [Ping](../sw/tests/test_ping_store.py) can receive one frame during a reply of up to 100 bytes before FCS. Reception then needs a host read and rearm | The kernel of a Linux machine pings the modelled chip and receives its UDP packets (`verif/linux/tap_ping.py`, in the automatic tests); `sw/tests/test_ethernet*.py`; whole-chip tests `ethernet_frame` and `ethernet_both_ways`; [eth-rx-notes.md](eth-rx-notes.md) |
| Modbus RTU and HDLC | The same CRC unit judges a Modbus frame and makes an HDLC frame check; the same line coder that stuffs bits for USB stuffs them for HDLC. Neither unit was changed | `sw/tests/test_modbus.py`, `test_hdlc.py`; a Modbus device's answer read by sigrok's decoder |
| CAN (11-bit identifiers) | Three machines are a node: stuff bits removed and added, CRC-15 checked as the frame arrives, the ACK in the bit after it, and arbitration against another node | `sw/tests/test_can.py` against a second node written from the specification; whole-chip test `can_node`; [can-notes.md](can-notes.md) |
| Protocol bridge with no host | DMX512 in, WS2812 out, through a FIFO link | `sw/tests/test_dmx.py`, whole-chip test `dmx_to_led_strip` |

### "The circuit does what the model does"

| Layer | What it compares | Result |
| --- | --- | --- |
| Lockstep | Every register of the Verilog against the model, on every clock, under random programs and random host traffic; once with flip-flops and once with the real latch cell of the library | no mismatch; coverage items are required, not hoped for |
| Whole chip | Fifty-eight scenarios through the pins and over SPI | pass on the Verilog, on a gate-level netlist, and on the netlist that came out of place and route (the newest, of December 16, on the first and the last of the three) |
| Formal | Ten blocks: the FIFO pair, the write sequencer, the SPI block, the stall watchdog, the reset synchroniser, the store's engine, the configuration latches, the CRC unit, the Manchester receiver and a machine's control, proven for all inputs their rules allow | proven; `verif/formal/` |
| Planted faults | A tool changes one small thing in the Verilog at a time and runs the checks on each version | New pin tests catch changes the old checks missed. [See the counts and examples](../verif/mutation/unnoticed/results.md) |
| Decoders by other people | **49 wire families**, **24** read by sigrok, and **39** [device protocols](protocols.md#device-trials-on-december-18), all read by sigrok. See the first [19 distinct device protocols](protocols.md#device-roles-and-replies) and the December 17 total of **34** device protocols before the latest [device trials](protocols.md#device-trials-on-december-18). | every one read back as sent |

All of it is in [verification.md](verification.md); the dated record of
every run is in [verification-log.md](verification-log.md).

### "It can be manufactured"

The current design passes Tiny Tapeout's complete build: place and route,
design-rule check, layout-versus-schematic, timing in every corner, the
precheck, and the whole-chip tests on the resulting netlist.

| | |
| --- | --- |
| Complete build | The build of this source before the merge passed on December 16 (`gds` run 49873259871, commit `60e8fc9`). One of the flow's own checks is switched off for the memory block ([STATUS.md](../STATUS.md)) |
| Clock | built for 48 MHz in the slow corner (125 C, 1.08 V), where 25 MHz is required. The slowest path of this build takes 20.000 ns there, 0.833579 ns inside the 20.833333, and 15.727 ns in typical conditions (63.6 MHz) |
| Area | cells fill 49.90% (602,818 µm²) of the 8x4-tile block, the memory block 7% |

How it got there is the most instructive part of the project: the first
design did not fit, and the route to one that does is section 6 of
[architecture.md](architecture.md), with a table of every experiment
build.

## 4. Where it is more than a copy of PIO

| Addition | Why a chip with no processor beside it needs it |
| --- | --- |
| A program memory per machine | Four protocols at once, 32 instructions each |
| Stall watchdog | A program waiting on a dead bus recovers by itself |
| FIFO links | Data moves from one machine to the next without a host: bridges, and long frames |
| CRC unit | A checksum must be checked before the answer is due; SPI is too slow for that |
| Edge-following clock divider, line coder | The other end's clock is not ours (USB, CAN); NRZI, bit stuffing of both kinds, Manchester |
| Manchester receiver | For reception the board clocks the whole chip at 40 MHz. Each bit lasts four clocks. A fixed circuit finds the edges and a program takes the bits |
| Loopback, pad inverts, readable state | The chip can be tested with nothing connected |

## 5. What has not been shown

- **Silicon.** The chip has not been manufactured.
- **The design on real hardware.** Most of what is above is simulation.
  What is not: the questions put to a real RP2040, which changed one rule,
  and 300 random programs run on one since, which all came out as the
  model says. And an FPGA version runs on a DE10-Standard board
  (`flow/fpga/`). There it passes its self-test, records its own pin and
  plays both ends of SPI, DMX512 and DALI. A Windows laptop found its USB
  device, and a program on the laptop read the board's switches and set
  its lights. That is one computer and one hub. The Ethernet programs
  sent packets to that laptop's network adapter over a real cable and
  answered its `ping`, 299 times of 300: one adapter, one short cable.
- **Full-speed USB on a board.** At 48 MHz the digital tests cover
  enumeration and [keyboard reports](../sw/tests/test_usb_keyboard.py).
  The laptop used low speed. USB pad performance remains untested.
- **Full CAN error handling.** The programs handle 29-bit identifiers
  and some errors. [The limits](protocols.md#what-is-missing) include
  overlapping error flags and overload frames.
- **Analogue reality.** The modelled lines are digital: no slow edges, no
  reflections.

[STATUS.md](../STATUS.md) is kept current and says what is being worked on.

## 6. Who did what

The competition asks how AI was used. The honest answer is long, so it has
its own page: [ai-usage.md](ai-usage.md). In short: an AI wrote the
Verilog, the model, the tests and the documents, and proposed most of the
design. The owner ran the project. He set what was built and in what
order, and he decides what goes into the chip: since December 6 nothing
goes in without a passing build and his agreement, and what the AI added
on its own before that is marked in the record. He did the work on real
hardware, and he brought in outside reviews that changed the direction
more than once. What the AI decided is recorded with its reason, and checked
by something other than the AI's word: the official assembler, an
emulator, a real RP2040, proofs, decoders by other people, planted
faults.

## 7. If you read only three files

| File | Why |
| --- | --- |
| `sw/examples/usb_device.pio` | Four programs, 91 instructions, a USB device. The comments say why each line is where it is |
| `src/mimic_sm.v` | One state machine, the whole of it |
| `verif/formal/spi_props.vh` | What "the SPI block is correct" means, written without describing how it is built |
