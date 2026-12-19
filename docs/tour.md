# A fifteen-minute tour

**Mimic acknowledges a CAN message after one delimiter bit following the checksum.**
At 1 Mbit/s that leaves **one microsecond**. The programmable I/O
(PIO) machines use a dedicated checksum unit. Mimic checks it as the bits
arrive and answers without asking its host.

![Simulated CAN bus. The bottom trace shows Mimic pulling the line low in the acknowledgement slot.](img/wave_can.svg)

In the [CAN demo](demo.md#3-can-one-bit-time-to-make-up-its-mind),
the short dip on the bottom line is Mimic saying “message received”.

## 1. Who picked the protocols and who judged them?

1. **Outside decoders.** Sigrok reads **24** of the **64 wire families**
   [tested at the pins](protocols.md#read-by-a-decoder-nobody-here-wrote)
   and all **39** [device protocols](protocols.md#device-trials-on-december-18) on those buses.
2. **Blind trials.** In a separate experiment, writers got [39 protocols nobody here chose](held-out-3.md#the-three-rounds-side-by-side).
   Public draws picked eight [in round one](held-out.md) and eight
   [in round two](held-out-2.md). A different AI tool took the 23 still eligible
   [in round three](held-out-3.md). Decoders read 30 in full and 7 in
   part. One document would not open and one described the wrong format.
3. **Checks against the specification.** For the remaining wire families,
   a checker written from the specification or reference driver reads
   the pin signals. In the [latest wire trials](protocols.md#wire-trials-on-december-19)
   it also had to reject a damaged signal. We chose those trials and the devices.

The [verification record](verification.md) compares instruction bits with
`pioasm` and program behaviour with an emulator and a real RP2040.
The Linux kernel exchanges packets with the model. The build flow checks
the layout and timing.

- [Debugger](debugger.md) — Stop before a machine puts a word in a queue, then step once to see it arrive.
- [Program limits](program-limits.md) — Programs and host drivers lifted **25 of 101** limits without changing the hardware. Another **29** need hardware.
- [VGA picture](../flow/fpga/de10_standard/vga/README.md#what-the-pins-draw) — Compare the bars and lettering drawn from the store in simulation.
- [Ethernet](../flow/reports/ping-second-reply-2026-12-17.md) — One frame can arrive during a ping reply. The host must then read it and rearm.

The two held-out rounds registered for December 22, [infrared](held-out-4.md)
and [other wire protocols](held-out-4b.md), have no results yet.

## 2. Five minutes at a keyboard

Mimic has four tiny processors called state machines. Load a PIO program
over SPI, the serial link to the host. Each machine has room for 32
instructions at a time. The instructions set pins, read pins and count
time. The 56 tested PIO programs run unchanged.

[Start here](start-here.md) explains the terms in twenty minutes.
To run the model now, all you need is Python 3.9 or later. Nothing is installed.

```
# Already cloned? From the root use cd sw. Inside sw skip this line.
git clone https://github.com/Tor1121/mimic && cd mimic/sw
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

Each prints what the other end of the wire made of the chip's signals, and
stops with an error if that is not what was sent. [demo.md](demo.md) has
the output and a picture of the wires for each, drawn from these runs.

The same Python host library, unchanged, drives the simulation of the
Verilog and of the gate-level circuit (`test/test.py`), and is what a
microcontroller next to the real chip will run (`sw/board/`).

## 3. What the tests show

### What does the chip do and what does its host do?

[Section 7 of the architecture guide](architecture.md#7-extensions-for-usb-ethernet-and-can)
explains why each circuit is there and how much space it takes.

**CAN.** Three machines form a node with 11-bit identifiers. They add
and remove extra bits to keep the clocks in step, check the CRC-15
checksum as the frame arrives, acknowledge it on time and yield the bus
when another node wins. [The tests](../sw/tests/test_can.py) use a second
node written from the specification. See the whole-chip test `can_node`
and [CAN notes](can-notes.md).

**Low-speed USB.** Four programs handle tokens, data with CRC16 and
handshakes. The host supplies the contents over SPI. The chip meets the
deadline for each reply.

- A [simulated computer](../sw/tests/test_usb_device.py) resets the device,
  reads its descriptors and sets its address and configuration. This
  still works at the [signal limits](../sw/tests/usb_margins.py) in the
  USB tables and with the driver checking only every 4 ms.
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
| The store | One machine sends a full-size frame of 1,518 bytes | Up to 1,518 bytes including FCS |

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

### Do existing PIO programs run unchanged?

| Evidence | Where |
| --- | --- |
| All 34 official examples run as `pioasm` assembles them. Each has a test of the pin signals | `sw/tests/test_official_examples*.py` |
| 22 other existing programs, including an SWD debug probe and a full-speed USB transceiver | `sw/tests/test_third_party.py`, [verification.md](verification.md) |
| The model and an RP2040 emulator ran 100,000 random programs (11.8 million instructions) with no unexplained difference at any step | `make oracle` and [verification](verification.md), layer 3 |
| A real RP2040 answered six questions the datasheet leaves open. Five answers agreed with the model. The sixth exposed the same mistake in the model and emulator. Mimic changed to match the silicon. Release 1.4.4 fixed the emulator too | [Silicon tests](../sw/tests/test_silicon.py) and [recorded runs](../verif/silicon/) |

[protocols.md](protocols.md) lists every one of them, and the other
protocols in this tour, with its program and how far it was tested.

### Can you add a protocol without changing the hardware?

| Evidence | Where |
| --- | --- |
| DMX512, built from its timing diagram to a frame on the pins of the gate-level circuit, including the mistake the decoder caught | [tutorial.md](tutorial.md) |
| The JTAG master, PS/2 receiver and DMX512 receiver followed the same process | `sw/examples/*.pio`, `sw/tests/test_own_protocols.py`, `test_dmx.py` |
| Thirteen more programs in two days ran on the same chip. They covered MIDI, Modbus RTU both ways, LIN both ways, DALI both ways, Wiegand, PS/2 keyboard, HDLC and RC5 infrared | The [catalogue at that point](https://github.com/Tor1121/mimic/blob/650ed6e70779bdbab600604009ad50684e4d4d73/docs/protocols.md) lists 30 families with protocol checks and identifies which signals sigrok also read |

### Does the circuit behave like the model?

| Layer | What it compares | Result |
| --- | --- | --- |
| Lockstep | Every register of the Verilog against the model on every clock under random programs and host traffic, once with flip-flops and once with the library’s real latch cell | No mismatch. The tests require specific coverage |
| Whole chip | 58 pin tests over SPI | All 58 passed on RTL and the routed netlist. The [older local gate run](../flow/reports/gates-after-host-fix-2026-12-14.md) covered 38, with one simulator crash after a standalone pass |
| Formal | The FIFO pair, write sequencer, SPI block, stall watchdog, reset synchroniser, store engine, configuration latches, CRC unit, Manchester receiver and a machine's control | [Proofs for ten blocks](../verif/formal/) cover all inputs their rules allow |
| Planted faults | A tool changes one small thing in the Verilog at a time and runs the checks on each version | New pin tests catch changes the old checks missed. [See the counts and examples](../verif/mutation/unnoticed/results.md) |
| Outside decoders | The device checks grew from [19 distinct device protocols](protocols.md#device-roles-and-replies) to **34** device protocols by December 17, before the [latest trials](protocols.md#device-trials-on-december-18) | sigrok read each back as sent |

The [verification guide](verification.md) explains the checks. The
[log](verification-log.md) records selected historical runs by date.

### Did the layout pass the build checks?

The build flow placed and wired the cells, checked the layout rules,
compared the layout with the circuit and checked timing in every corner.
The design passed precheck and the whole-chip tests on the resulting netlist.

| | |
| --- | --- |
| Complete build | `main`'s build of this source passed on December 17 (`gds` run 50136308829, commit `e8f5b9d`). The layout check covers the whole chip. Its automatic stop is disabled globally. The replacement check found all 115,239 boxes inside SRAM and none naming Metal4. ([STATUS.md](../STATUS.md)) |
| Clock | built for 48 MHz in the slow corner (125 C, 1.08 V), where 25 MHz is required. The slowest path of this build takes 20.000 ns there, 0.833579 ns inside the 20.833333, and 15.727 ns in typical conditions (63.6 MHz) |
| Area | cells fill 49.90% (602,818 µm²) of the 8x4-tile block, the memory block 7% |

The first design did not fit. [Section 6 of the architecture guide](architecture.md#6-size-speed-and-the-physical-build)
records each experimental build on the way to one that did.

## 4. How the chip handles work a processor would do

| Addition | Why a chip with no processor beside it needs it |
| --- | --- |
| A program memory per machine | Four protocols at once, 32 resident instructions each. Longer programs can swap pages |
| Stall watchdog | A program waiting on a dead bus recovers by itself |
| FIFO links | Machines pass data directly to one another for bridges and long frames |
| CRC unit | The chip checks the checksum before the reply is due. SPI is too slow for that |
| Edge-following clock divider, line coder | Follow the sender’s clock for USB and CAN. Handle NRZI, both kinds of bit stuffing and Manchester coding |
| Manchester receiver | For reception the board clocks the whole chip at 40 MHz. Each bit lasts four clocks. A fixed circuit finds the edges and a program takes the bits |
| Loopback, pad inverts, readable state | The chip can be tested with nothing connected |

### Who did what

The competition asks how AI was used. The [design record](ai-usage.md) gives the details. An AI
proposed most of the design and wrote the Verilog, model, tests and
documents. The owner ran the project, set priorities, tested the hardware
and brought in outside reviews that changed its direction more than once. Since December 6,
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
  programs. On an [FPGA board](../flow/fpga/de10_standard/README.md),
  Mimic passed its self-test, recorded its own pin and played both ends of
  SPI, DMX512 and DALI. One laptop through one hub found the USB device,
  read the board's switches and set its lights. Over one short cable to
  one adapter, the earlier linked queues carried host-composed replies
  to 299 of 300 pings. The [simultaneous receive test](../flow/reports/ping-second-reply-2026-12-17.md)
  used the model and Verilog.
- **Full-speed USB on a board.** At 48 MHz the digital tests cover
  enumeration and [keyboard reports](../sw/tests/test_usb_keyboard.py).
  The laptop used low speed. USB pad performance remains untested.
- **Full CAN error handling.** The programs handle 29-bit identifiers
  and some errors. [The limits](protocols.md#what-is-missing) include
  overlapping error flags and overload frames.
- **Analogue reality.** The digital models leave out slow edges and
  reflections.
