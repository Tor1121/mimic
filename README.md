# Mimic

**A chip that learns protocols after it is made.** Load a short program and it is a USB keyboard, an
Ethernet port or a CAN node. Load another program, and the same chip is something else.

Made for Jane Street's [Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
on Tiny Tapeout: IHP 130 nm, 8×4 tiles, 48 MHz.

**[Website](https://tor1121.github.io/mimic/)** · **[Run it in your browser](https://tor1121.github.io/mimic/play/)** ·
**[See the chip in 3D](https://tor1121.github.io/mimic/layout/)** · **[Judges: start here](#what-the-competition-asks)**

[![gds](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml)
[![test](https://github.com/Tor1121/mimic/actions/workflows/test.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/test.yaml)
[![verify](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml/badge.svg)](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml)

![Simulated wires of one chip that sends a serial character, talks SPI, sets stage lights and plays a keyboard at the same moment](docs/img/hero.svg)

## What it has done

| | |
| --- | --- |
| **212 protocols and devices** | In simulation, on one chip: 64 wire protocols, 39 chips and devices that use them, 69 from the blind rounds and 40 that were invented to test it. [The whole list](docs/everything.md) |
| **56 Pico programs run unchanged** | All 34 official examples for the Raspberry Pi Pico's PIO, and 22 programs by other people. [What was compared](docs/tour.md#do-existing-pio-programs-run-unchanged) |
| **40 of 40 invented protocols work** | Another AI tool invented them to test the chip. Fresh AI sessions wrote the programs without the tests, and a public random number chose 8,000 requests. Every answer was right. [All 40](docs/invented.md) |
| **31 of 31 in the last blind round** | Weather sensors, remote controls and others from a public list. The chip sends their signals and reads recordings of the real ones. [The round](docs/held-out-5.md) |
| **A full-speed USB keyboard** | On an FPGA board it typed on a Windows laptop, at 12 Mbit/s. [The bench record](flow/fpga/de10_standard/README.md#december-21-2026) |
| **300 of 300 pings answered** | Over a real Ethernet cable, with the same laptop, at 48 MHz. [The same record](flow/fpga/de10_standard/README.md#december-21-2026) |
| **14,414 of 14,414 cases match a real Pico** | With one setting on, the chip's model gives every result that we scored on a Pico W. [How it was scored](docs/verification.md#on-real-hardware) |

**What to know about these:** the 212 are simulation. Many show one end of the wire or a few operations. The hardware did not change for the 40 and the 31. In 11 of the 40 the chip does everything alone. In
the others a small processor calculates, and by our strict rule for it 26 of the 40 count. Some of the 31 needed a second try: blind, 26 worked for sending and 15 for
reading. USB and Ethernet ran on earlier versions of this design, and the controller prepared the ping replies. Some of the 22 Pico
programs were compared instruction by instruction, not as a protocol.
[Every blind result, misses included](docs/blind-trials.md).

## What sets it apart

- **It starts with a library that exists.** A new instruction set starts with no programs. Mimic runs those of the Pico, and
  Raspberry Pi's own assembler works for it.
- **It meets deadlines without its controller.** In our USB comparison a Pico's processor checks the packets. Here that
  work is on the chip: two checksum units, a line coder, an Ethernet receiver and a watchdog. It starts a low-speed USB answer after 2.9 to
  4.2 bit times. The limit is 6.5, and its controller looks only every 40.
- **It does several things at once.** Four machines run four programs and share 4 KB of memory for data and
  longer programs. Ethernet coming in and USB keystrokes going out work at the same 48 MHz clock.

![The chip in blocks: an SPI port, four state machines with a program memory each, pin logic, a shared 4 KB store, two CRC units, a line coder, an Ethernet receiver and a watchdog](docs/img/architecture.svg)

## A protocol in four instructions

This is a complete serial-port transmitter. Another program makes another protocol.

```
.program uart_tx
.side_set 1 opt
    pull       side 1 [7]  ; line high (stop bit / idle); fetch the next byte
    set x, 7   side 0 [7]  ; line low for 8 ticks (start bit); 8 bits to go
bitloop:
    out pins, 1            ; put one data bit on the pin ...
    jmp x-- bitloop   [6]  ; ... keep it there for 8 ticks in total; repeat
```

[Learn how it works](docs/start-here.md), or [write one yourself](docs/your-turn.md) in the browser.

## How it was checked

- **By judges we did not write:** Raspberry Pi's assembler, a real Pico, sigrok's decoders, the Linux kernel and a mathematical solver.
- **By breaking it.** We planted all 2,327 small faults that our tool can make in the chip. The checks caught 2,232, 80 are proven to
  change nothing, and 15 do not build. [Every fault](verif/mutation/final/README.md)
- **Down to the layout.** The logic of the routed circuit is proven equal to the Verilog, the memory block aside. It passes all 68 pin tests, and 67 of them with calculated wire
  delays. The other looks 1 ns after a reset, too early for real delays. [The report](flow/reports/final-chip-52417529541.md)

[How each check works](docs/verification.md)

## The chip

[![The layout of the chip as it came out of place and route](https://tor1121.github.io/mimic/gds_render_small.png)](https://tor1121.github.io/mimic/gds_render.png)

| | |
| --- | --- |
| Machines | 4, each with 32 instructions and queues in both directions |
| Shared memory | 4 KB, shared by data and up to 64 more pages of program |
| Clock | 48 MHz in the worst case, because our full-speed USB uses four clocks for a bit at 12 Mbit/s. The competition sets no clock target. |
| Size | 8×4 tiles. Cells fill 55.41% of the core (54.64% of the die) and the memory another 11.60% of the core. [Area report](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469) |
| Status | The complete build of this source passed on December 29 (`gds` run 52417529541, commit `f891c23`), Tiny Tapeout's precheck included. [One check of the memory was replaced](docs/memory-waiver.md) |

## What the competition asks

This table summarizes the [announcement and FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/).

| Topic | Our answer |
| --- | --- |
| New protocols after fabrication | Programs load over SPI. One machine can [get another program](sw/tests/test_reprogram.py) while the other three go on |
| Protocols shown | [212, each with its proof](docs/everything.md). All 40 invented ones and all 31 devices of the last blind round are in it. Chosen by us, unlike the held-out rounds: **64 wire families**, **24** read by sigrok, and **39** [device protocols](docs/protocols.md#device-trials-on-december-18), all read by sigrok. [The list](docs/protocols.md) |
| Architecture and its reasons | [Architecture](docs/architecture.md), [instructions](docs/isa.md), [registers](docs/registers.md) |
| Assembler and example programs | Raspberry Pi's, or [ours](sw/mimic/asm.py), which gives the same words. [Examples](sw/examples) |
| Verification | [Nine layers](docs/verification.md), from the assembler to the routed chip |
| A passing GDS and precheck | [The build](https://github.com/Tor1121/mimic/actions/runs/52417529541) of December 29 |
| Gate-level simulation (strongly recommended) | [All 68 pin tests pass](https://github.com/Tor1121/mimic/actions/runs/52417529541/job/162480851501) on the routed circuit |
| Concurrent protocols and both roles (optional advantages) | Four at once. Both roles for nine buses, Ethernet both ways, USB as a device |
| Use of AI | The owner chose what to build, decides what goes into the chip and did the hardware work. He directed two AI tools, which wrote the code and the documents. [Details](docs/ai-usage.md) |
| Our limitations | [Below](#not-shown-yet), and in [STATUS.md](STATUS.md) |

## Not shown yet

- **No chip has been made.** Mimic ran in simulation and on an FPGA board.
- **The board has not run this exact version.** The USB and Ethernet runs were made before the last changes, with one laptop and one short cable.
- **Ethernet and USB at the same time** have worked in simulation only. The board test is [prepared](docs/bench-48mhz.md).

## Try it

You need Python 3.9 or later.

```sh
git clone https://github.com/Tor1121/mimic && cd mimic/sw
python3 examples/demos.py        # six demonstrations, under half a minute
cd .. && python3 check.py quick  # half a minute; it names the checks that need more than Python
```

## Read more

| If you want | Read | Time |
| --- | --- | --- |
| To see it work | [Six demonstrations](docs/demo.md) | 5 min |
| The evidence and its limits | [The tour](docs/tour.md) | 15 min |
| To understand it from one digital logic course | [Start here](docs/start-here.md) | 20 min |
| To check our claims yourself | [Check it yourself](docs/check-it-yourself.md) | 3 min and up |
| Every decision and its cost | [Architecture](docs/architecture.md) | 1 h |
| Every claim, number and proof on one page | [The long version](docs/in-depth.md) | 30 min |

[All pages](docs/README.md). [New words explained](docs/glossary.md). License: Apache-2.0. [A few files come from elsewhere](docs/in-depth.md#license).
