# USB report to UDP at 48 MHz

Connect an already addressed full-speed endpoint and a receiver of
Manchester pin levels. A host loads the chip over SPI. The chip sends
an IN token to address 11, endpoint 1. The peripheral supplies eight
bytes. Only a successful transaction produces a datagram. The bytes in
that datagram come from two words shifted out of the received packet.

These are programs for the candidate chip. They require no new RTL.
The two masked input comparisons detect SE0 and SE1. The line coder
stays in USB NRZI mode for the entire run. The Ethernet output uses
raw pin levels.

## See a report

Run from the experiment checkout after [staging the chip](../README.md).
Use its Python library. Either the two-feature tree or the proposed
chip with compatibility options off supplies the two masked compares.

```sh
trial="$PWD/../design3-trial"
export PYTHONPATH="$trial/sw"
here="$PWD/experiments/design3/report"
python3 "$here/show.py" 7fc3ff018000a601 --capture /tmp/report.pcap
python3 "$here/show.py" 7fc3ff018000a601 bad-1234567890abcdef abffffffffffffcd \
    --capture /tmp/sequence.pcap --waveform /tmp/sequence.vcd
python3 "$here/automatic.py" sof
```

These commands use the cycle model. Supply any eight bytes per
report. A `bad-` prefix corrupts the USB CRC after calculating it.
The demo decodes each packet from the output pins. The capture contains
the observed Ethernet bytes from destination address to end of payload,
with the preamble and FCS stripped after checking them. The waveform
also includes output enables, program counters and setup.

The first command uses the overlapping one-shot program. Multiple
arguments select the rearming program. The second command compresses
poll spacing to 4,608 clocks to exercise cleanup. That 96 µs spacing
is a test load. The third command runs six frames on the on-chip timer
with the request pin held low. It checks SOF numbers 2,046 and 2,047
through wrap, then zero through three. A CRC error and a missing reply
keep the pending DATA toggle.

## What overlaps

| Path | USB and Ethernet | SPI use after setup |
|---|---|---|
| Host reference | Wait for validation, read the two words, encode the whole frame, then start Ethernet | Four reads and 148 writes |
| One shot | Start Ethernet while the USB ACK is leaving. Calculate the final 20 bytes while transmitting the prefix | None |
| Repeated | Finish the ACK, then turn the USB transmitter into the tail encoder. Compute while the other machines transmit | None |

In each path the CRC register does one job at a time. USB uses CRC16.
After acceptance the chip starts CRC32 from a precomputed seed for the
constant Ethernet prefix. The reference path computes CRC32 in host
software. There is no Ethernet receiver in this demo.

For `7fc3ff018000a601`, with the peripheral replying 14 clocks after
the token's first J following SE0, sample zero is the first high request
sample. The right endpoint of each drive interval is excluded.

| Observed event | One shot | Repeated |
|---|---:|---:|
| First USB reply K | 157 | 158 |
| First ACK K | 572 | 575 |
| ACK gap from return to J | 15 | 17 |
| USB release | 648 | 651 |
| Ethernet enable | 578 | 782 |
| Ethernet first preamble bit | 579 | 783 |
| Ethernet release | 3,364 | 3,870 |
| Both pairs enabled | 70 clocks | 0 clocks |

These are cycle-model measurements after the direct register setup.
Changing the SPI timing can change the one-shot polling phase by two
clocks. The receiver checks the ACK and each Ethernet sample under
either schedule.

## Programs and memory

| Resource | One shot | Repeated |
|---|---|---|
| SM0 | Validate DATA and shift two words | Watch run lengths, send preamble and header |
| SM1 | Watch run lengths, then encode tail on page 5 | Set expected PID and check DATA on pages 8 and 9 |
| SM2 | Watch SE1, then send whole frame | Build token, send IN and ACK, encode tail and clean up on pages 1 through 4 |
| SM3 | Send IN and ACK | Watch SE1, then send tail and end pulse |
| Store | 145 waveform words and one page, 177 words | 192 lookup words and six pages, 384 words |
| Program sizes | 22, 32, 14, 22 resident and 28 overlay | At most 32 words per machine on every page |

In the one-shot path a transmit stream starts with the preamble. The
encoder receives the USB words over a linked FIFO, then uses a receive
stream to fill store addresses 104 through 143 before the transmitter
reaches them. Address 144 contains the end pulse. The buffer test writes
other data to the tail first and checks the order of every store access.

In the repeated path the prefix transmitter asks for successive words
at 832 through 1023. Each holds five half symbols. SM1 passes both
provisional USB words to SM2 over a linked queue. A failed poll discards
them, waits out a possible 64-byte packet and keeps the expected DATA
toggle. Success advances the toggle. SM2 delivers twenty 32-bit words
of Manchester symbols to SM3 over the next queue. The output pair
stays enabled through the handoff. The encoder can stall on a full
queue. Neither transmitter can wait for data once transmission begins.

## Wire format

GPIO2 is D− and GPIO3 is D+. GPIO4 is the positive Ethernet transmit
output and GPIO5 its complement while sending data. GPIO0 is a request.
Keep it low during setup and pulse it high for four clocks per poll
when using external triggering. In timer mode leave it low. Connect
all other inputs to defined levels before releasing reset.

The Ethernet source and destination are locally administered addresses
ending in 01 and 02. The IPv4 UDP endpoints are `192.0.2.1:47000` and
`192.0.2.2:48000`. The payload starts with version 1 and length 8.
The repeated program appends the five ASCII bytes `MIMIC`, revision 1,
address 11 and endpoint 1. Both formats finish with

```text
report[0:4]  inverse[0:4]  report[4:8]  inverse[4:8]
```

A word and its complement have a fixed one's-complement sum. This
keeps the nonzero UDP checksum correct for every report. Ethernet FCS
changes with the data and comes from the live CRC32 calculation.
The receiver checks both checksums, the IPv4 header checksum, the
complements, the preamble and every differential sample. The frame
is 64 or 72 bytes from destination address through FCS.

## Scope

This is one preconfigured USB IN transaction type and a unidirectional
Ethernet frame source. There is no attach, enumeration, hub
support or control transfer. A wrong DATA toggle gets no ACK and
produces no frame. In particular this does not implement a general
host's duplicate ACK policy. The one-shot program needs a fresh setup
after success or rejection. The rearming program assumes an idle line
between polls. A request arriving while busy is not queued.

These tests check digital levels. USB uses four clocks per bit.
Ethernet uses 24 clocks per five bits, with two or three clocks per
half bit and up to 8.33 ns nominal edge displacement. They cannot
establish electrical compliance, actual clock tolerance, link pulses,
cable reach or interoperability through analog front ends. Do not wire
an Ethernet cable directly to logic pins.

## Host timing

The public setup calls are `prepare(host)` for one report and
`arm(host, cadence=...)` for a series. Start from reset and idle J.
All the flags used to coordinate the running programs are private to
the program. Avoid touching its queues, SRAM or control registers
during a transaction.

| Cadence | What starts the poll | Store words |
|---|---|---:|
| `request` | Four clocks high on GPIO0 | 384 |
| `timeout` | 48,000 idle clocks at the request WAIT after cleanup | 384 |
| `periodic` | A 48,000-clock timer on SM3 | 384 |
| `sof` | The same timer issues SOF and schedules IN at a fixed phase | 512 |

Leave GPIO0 low for the last three modes. The timeout mode includes
the time spent working and rearming. The test sequence measured
intervals of 51,421 through 52,231 clocks. The periodic mode avoids that
variation. Its timer counts down every four clocks, including the SE1
fault path. Reload and interrupt take four more clocks, so the period is
`4 × 11,999 + 4`. A frame takes that timer off duty for exactly 3,100
clocks. It counts at double speed for the next 3,100 to catch up.

In SOF mode SM1 calculates CRC5 over an 11-bit counter, packs the SOF
word and queues it to SM2. The count advances even on rejection and
wraps from 2,047 to zero. The DATA toggle advances only on acceptance.
SM2 holds the timer flag up long enough for SM1 to see it and both use
its falling edge as a reference. SM1 counts 79 groups of four clocks
before releasing IN. SM2 has time to send SOF, including its stuff bits,
and load its IN program. During IN, SM1 loads the packet checker. This
uses four more pages. No additional hardware or clock is needed.

The timing checks use the [USB 2.0 base specification](https://www.usb.org/document-library/usb-20-specification),
sections 7.1.9, 7.1.12, 7.1.13.2.1, 7.1.18.1 and 7.1.19.1.

* Measure inter-packet times from the transition from SE0 to J to the
  next K. A host waits at least two bit times. There is no maximum
  between unrelated transactions such as SOF and IN. For its ACK the
  host must respond within 7.5 bits. Here one bit is four clocks.
* The direct tests measure the SE0 width as eight clocks, nominally
  166.67 ns. The transmitter limit is 160 to 175 ns. A nominal 48 MHz
  source gives a 1 ms frame with no digital variation at the first K.
  The specified interval is 1 ms ±500 ns and successive intervals must
  differ by less than half a bit.
* Arrival delay at the host can include propagation both ways.
  A responding device at its own detachable connector has a maximum of
  6.5 bit times. For a captive cable it must stay below 7.5 bit times at
  the plug. A late arrival driven at the host in a test models a longer
  path. It does not license a slower device.

For the timed SOF profile both first K edges repeat every 48,000 clocks.
The IN start is always 323 clocks after SOF starts. Two or fewer inserted
zeros in the frame number and CRC leave 179 through 187 clocks from SOF
return to J until the next K. The host receiver looks for the response
after IN. Including its input synchronization, K may arrive through
clock 66 after J. At clock 67 the receiver has timed out. This cutoff
falls in the specified window of 16 to 18 bit times. A second transaction
cannot start for many more than 18 bit times. The short-range reference
and external-trigger programs use the shorter wait for a direct endpoint.

## Try a live USB source

Set the module path from the same checkout. The last two directories
supply the coupled receiver and its USB peer.

```sh
export PYTHONPATH="$trial/sw:$trial/sw/tests:$PWD:$here:$here/../link:$here/../overlap"
python3 "$here/three.py" -
python3 "$here/three.py" --sof ffffffffffffffff
python3 "$here/three.py" --fault disconnect
```

A dash waits for 16 hex digits after all three simulated instances have
been set up. The source gets nine register writes with the queued report
and its USB CRC. The other two receive no new bus operations before
delivery. The first two exchange a digital D− and D+ pair. The second
and third share one recorded, sliced TD+ level with independently
sampled edges. The third sends the bytes on a separate USB bus. The
checks decode both USB waveforms, the Ethernet frame and its checksums.
Disconnecting TD+ lets the first ACK through while the last endpoint
continues to answer NAK.

The USB source uses the existing queue driver with an explicitly
selected DATA PID. It does not track ACK to choose the next PID. Its
measured turnaround is 27 clocks, or 6.75 bits, so it needs the
captive-cable timing budget. All three chips share a digital test bench.
There is no physical cable, PHY or hub in this test.

## Arm a board

**Use a freshly reset, expendable chip image. The loader overwrites
all 1,024 store words, including data retained across reset.** Generate
an image locally, then transfer it to a Pico running MicroPython. The
file contains register commands and a SHA256 to detect corruption. Use
only images you trust. The digest does not establish who made them.

```sh
python3 "$here/board_image.py" /tmp/report.bin --mode sof
```

Use the staged chip's `sw/board/pico_fpga.py` SPI wiring and copy that
module, `report.bin`, `load_report.py` and the staged `sw/mimic` package
with `__init__.py`, `isa.py`, `regs.py`, `program.py`, `host.py` and
`spi.py` to the Pico. Clock the target externally at 48 MHz. Connecting
with a clock argument only checks the SPI rate. It does not set the
target clock. Leave GPIO0 low and supply idle J on GPIO2 and GPIO3.
Provide suitable front ends for both pairs. The GPIO numbering on
the target is separate from the Pico's SPI pins.

```python
import pico_fpga
from load_report import load_after_reset
bus = pico_fpga.connect(clk_hz=48_000_000).bus
load_after_reset(bus, "report.bin")
```

The loader checks the ID, stopped state, idle inputs and both comparator
readbacks before initializing SRAM. It checks both stream completions.
If loading fails, reset before retrying. After success, leave SPI idle.
The `sof` program starts at frame zero. The other image modes are
`single` and `request`, which need the external trigger. Reset before
reusing the port. A fresh host and SPI bus object are required, because
the setup bypasses the driver's configuration cache.
