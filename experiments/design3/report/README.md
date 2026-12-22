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

In the **recover** program, the chip sends a numbered SOF token and
an IN token every millisecond. After a fresh report it starts Ethernet
while sending the USB ACK. If that ACK is lost, the repeated DATA
packet gets another ACK and no second datagram. The host computer
can stay off the SPI bus indefinitely.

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
python3 "$here/show.py" --recover 7fc3ff018000a601 bad-retry retry abffffffffffffcd \
    --capture /tmp/recovered.pcap --waveform /tmp/recovered.vcd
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

The fourth command shows what happens after a lost host ACK. The
peripheral repeats DATA0 first with a damaged CRC, then intact. Open
the capture to see only the original DATA0 report and the new DATA1
report. Replace `--recover` with `--serial` for the same recovery policy
with a later Ethernet start. The VCD timescale is one picosecond. The
sample time is rounded independently so every three clocks take exactly
62,500 ps.

## What overlaps

| Path | USB and Ethernet | SPI use after setup |
|---|---|---|
| Host reference | Wait for validation, read the two words, encode the whole frame, then start Ethernet | Four reads and 148 writes |
| One shot | Start Ethernet while the USB ACK is leaving. Calculate the final 20 bytes while transmitting the prefix | None |
| Repeated, including serial retry | Finish the ACK, then turn the USB transmitter into the tail encoder. Compute while the other machines transmit | None |
| Recover | Start the preamble during ACK. Compute the tail after ACK while the prefix is still leaving | None |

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

In the five-poll direct RTL replay of the recover program, clock zero
follows setup. SOF and IN start 323 clocks apart, with 48,000 clocks
between successive starts of each kind. The three fresh replies produce
simultaneous enables in [48561,48624), [144653,144718) and
[240565,240630), or 63, 65 and 65 clocks. Both intervening retransmissions
receive ACK. The ACK gap from return to J is 19 clocks on a fresh DATA
packet and 18 on a repeat. With serial retry the gap is 18 for both.

## Programs and memory

| Resource | One shot | Repeated |
|---|---|---|
| SM0 | Validate DATA and shift two words | Watch run lengths, send preamble and header |
| SM1 | Watch run lengths, then encode tail on page 5 | Set expected PID and check DATA on pages 8 and 9 |
| SM2 | Watch SE1, then send whole frame | Build token, send IN and ACK, encode tail and clean up on pages 1 through 4 |
| SM3 | Send IN and ACK | Watch SE1, then send tail and end pulse |
| Store | 145 waveform words and one page, 177 words | 192 lookup words and six pages, 384 words |
| Program sizes | SM0 through SM3 use 32, 14, 22, 22 words. The overlay uses 28 | At most 32 words per machine on every page |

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

The two retry profiles add pages 6 and 7 to the SOF program. SM1 sends
both legal SYNC and PID words over the same queue, followed by the
observed header. SM2 compares them during payload reception, while
SM1 continues checking CRC16, length and EOP. A valid header with the
previous toggle requests ACK only. SM2 never publishes its bytes to
Ethernet. The transmitter is responsible for resending identical bytes
as required by USB 2.0 §8.6.4, Figure 8-47. No copy of the last payload
is needed in this receiver.

Silence needs special handling. When no packet arrives, there is no
end-of-packet flag to keep SM1 parked during cleanup. The missing
header sets flag 6 instead. Testing that flag too keeps the next SOF
and both legal headers out of the queue until all stale words have
been discarded. `rearm.py` checks the three queued words after silence
and the next complete transfer. Its negative control changes that
single instruction in the initial and stored page images. The queue
then has only one word and the next SOF has a bad SYNC bit.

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
support or control transfer. Only the two retry profiles ACK an intact
DATA packet with the previous toggle. All profiles suppress Ethernet
for that packet. The one-shot program needs a fresh setup
after success or rejection. The rearming program assumes an idle line
between polls. A request arriving while busy is not queued.

These tests check digital levels. USB uses four clocks per bit.
Ethernet uses 24 clocks per five bits, with two or three clocks per
half bit and up to 8.33 ns nominal edge displacement. They cannot
establish electrical compliance, actual clock tolerance, link pulses,
cable reach or interoperability through analog front ends. Do not wire
an Ethernet cable directly to logic pins.

The fixed-phase receiver assumes a close clock match. In an
external-trigger test with an exact 48 MHz host and an eight-byte FF
report, some sampled phases at both ends of the ±2,500 ppm full-speed
function tolerance gave no ACK and no Ethernet. This is a limitation
even without added jitter. `clock_grid.py` separates a silent loss
from any wrong output and enumerates phase bins for two payloads.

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
| `sof`, `ack_retry=True` | ACK valid repeats without forwarding them | 576 |
| `sof`, `ack_retry=True, early_grant=True` | Grant Ethernet during ACK on a fresh packet | 576 |

Leave GPIO0 low in all timer modes. The timeout mode includes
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

## Connect two chips over USB

Use the same module path to put the [UDP receiver](../overlap)
on one simulated chip and the recover program on another.

```sh
python3 "$here/round_trip.py" -
python3 "$here/round_trip.py" --no-loss 7fc3ff018000a601 abffffffffffffcd
```

With `-`, enter two eight-byte reports as hex words separated by a
space. Both chips are armed before the prompt. The bench supplies two
independent Ethernet waveforms and returns one recorded output TD+
waveform to the receiver. By default it also hides the first ACK from
the USB peripheral. Neither chip receives any SPI activity during the
five polls.

The peripheral uses all 1,024 store words. It checks the incoming
Ethernet, IPv4 and UDP checksums and serves the report on endpoint
11.1. The host uses 576 words. Both chips sample the shared USB pair
before either takes its next step. A single bit of packet data cannot
move between them except through those pin samples. The harness
checks the completed wire recording after the last report leaves.

The two flows use opposite MAC addresses, IP addresses and UDP
ports. The input has a UDP length of 26 and a `MIMIC-RX` marker.
The output has a length of 34 and carries both the report and its
complements. Looping an output frame back into the receiver must
leave a rejected-frame indication and no pending USB data.

These are observed sample indices in the default lost-ACK run, with
zero at the first shared clock after setup. Both chips see the same
wire level before either advances, except for the masked ACK.

| SOF number | SOF K | IN K | Reply | Reply K | ACK K | Both pairs enabled at host |
|---:|---:|---:|---|---:|---:|---|
| 2,046 | 47,662 | 47,985 | NAK | 48,139 | — | — |
| 2,047 | 95,662 | 95,985 | DATA0 | 96,141 | 96,560 | [96573,96636) |
| 0 | 143,662 | 143,985 | DATA0 again | 144,141 | 144,559 | — |
| 1 | 191,662 | 191,985 | NAK | 192,139 | — | — |
| 2 | 239,662 | 239,985 | DATA1 | 240,141 | 240,584 | [240597,240660) |

The first frame starts while the host is still sending its ACK.
The peripheral sees idle J for all 77 ACK clocks. The next DATA0
gets another ACK and no frame. After the last slot, both chips
remain on the wire for another 2,048 idle clocks. The host must have
queued its next SOF and both permitted headers by the final readback.

## Arm a board

**Use a freshly reset, expendable chip image. The loader overwrites
all 1,024 store words, including data retained across reset.** Generate
an image locally, then transfer it to a Pico running MicroPython. The
file contains register commands and a SHA256 to detect corruption. Use
only images you trust. The digest does not establish who made them.

```sh
PYTHONPATH="$trial/sw:$PWD" python3 "$here/board_image.py" /tmp/report.bin --mode recover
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
bus = pico_fpga.connect(spi_hz=6_000_000, clk_hz=48_000_000).bus
load_after_reset(bus, "report.bin")
```

The SCK limit with the input filter enabled and reads in use is
6 MHz at a 48 MHz target clock. With a 125 MHz SPI source, a Pico's
closest slower divider is 22, giving about 5.682 MHz. The RP2040
datasheet §4.4.3.6.1 gives the divider as `CPSDVSR × (1 + SCR)` with
an even prescaler. Check the actual clock and wiring on the board.
Lower the requested SPI speed for a longer connection.

The loader checks the ID, stopped state, idle inputs and both comparator
readbacks before initializing SRAM. It also checks for non-default pad
settings and any compatibility controls present in the installed
register map. It checks both stream completions.
If loading fails, reset before retrying. After success, leave SPI idle.
Both `recover` and `sof` start at frame zero. The other image modes are
`single` and `request`, which need the external trigger. Reset before
reusing the port. A fresh host and SPI bus object are required, because
the setup bypasses the driver's configuration cache.

For the FPGA header mapping in the repository, verify the version and
orientation on the board. The older low-speed USB example reverses the
roles of GPIO2 and GPIO3. This full-speed profile uses the mapping below.
The SPI control lines are separate from the bidirectional protocol pins.

| Signal | Chip port | FPGA header signal | Pico |
|---|---|---|---|
| Chip select | ui_in 0 | GPIO[0] | GP17 |
| SCK | ui_in 1 | GPIO[1] | GP18 |
| MOSI | ui_in 2 | GPIO[2] | GP19 |
| MISO | uo_out 3 | GPIO[3] | GP16 |
| Request | uio 0 | GPIO[10] | Hold low during setup and in timer modes |
| D− | uio 2 | GPIO[12] | External USB interface |
| D+ | uio 3 | GPIO[13] | External USB interface |
| TD+ | uio 4 | GPIO[14] | External Ethernet transmit interface |
| TD− | uio 5 | GPIO[15] | External Ethernet transmit interface |

Use a common ground. The digital package tests do not qualify physical
interfaces or establish that the target board carries the required
48 MHz design. This loader has been tested with simulations and Unix
MicroPython. It has not been tried on a physical Pico.

## Reproduce the checks

Use the staged simulator with the matching software and run from the
experiment checkout. The model and package checks here used
Python 3.11. Include the local source root for the cold-start
helper. Set `MICROPYTHON` to a Unix MicroPython executable or put
`micropython` on PATH to include all the loader checks.

```sh
export PYTHONPATH="$trial/sw:$trial/sw/tests:$trial/verif/replay:$PWD:$here:$here/../link:$here/../overlap"
export REPLAY_SIM="$trial/verif/replay/obj_dir/Vreplay_top"
make -C "$trial/verif/replay"
python3 "$here/assemble.py" "$PIOASM"
(
    cd "$here"
    python3 -m pytest -q -p recorder check_report.py audit_report.py \
        check_repeat.py audit_repeat.py automatic.py wires.py \
        check_three.py check_round_trip.py check_board.py check_capture.py
)
python3 "$here/retry_check.py" "$REPLAY_SIM" --overlap
python3 "$here/retry_check.py" "$REPLAY_SIM" --overlap --damage
python3 "$here/retry_check.py" "$REPLAY_SIM"
python3 "$here/rearm.py" "$REPLAY_SIM"
python3 "$here/rearm.py" "$REPLAY_SIM" --serial
python3 "$here/sof_words.py" "$REPLAY_SIM"
python3 "$here/sof_wire.py" "$REPLAY_SIM"
python3 "$here/timed_check.py" "$REPLAY_SIM" sof --clean
python3 "$here/timed_check.py" "$REPLAY_SIM" sof --arrival
python3 "$here/timed_check.py" "$REPLAY_SIM" sof --lengths
for clock in sof periodic timeout
do
    python3 "$here/timed_check.py" "$REPLAY_SIM" "$clock"
done
python3 "$here/stress.py" "$REPLAY_SIM" 1024
python3 "$here/challenge.py" "$REPLAY_SIM" 100
python3 "$here/clock_grid.py" "$REPLAY_SIM"
```

The pytest recorder compares driven pins, directions and register
reads against the Verilog on every recorded edge. The direct checks
below it use the model only to record the initial register setup. They
predict all later clocks independently. Most include a wrong prediction
that the simulator must catch. On a chip with the rotating page order,
repeat the first retry command with `--fair` to write and read the
selector before checking identical subsequent clocks.

`sof_words.py` isolates SM1. `sof_wire.py` runs the ordinary SOF
transmitter with it. Both shorten the run by manually returning to
the start pages between frames. They check the frame counter and
CRC and, in the second case, the actual line encoding including
stuffing. The separate timed runs use the ordinary programs on all
four machines with full 48,000-clock periods.

### Package simulation

```sh
"$here/package.sh" "$trial" report_pins,repeat_pins
"$here/package.sh" "$trial" timer_pins
"$here/package.sh" "$trial" sof_retry_pins
"$here/package.sh" "$trial" board_image_pins
```

These cocotb tests load the chip through its SPI pins and use only
the package pins after setup. They check every sampled level, including
gaps, and read status at the end. The wrapper reuses a single compiled
two-state RTL design. Its explicit initialization options and behavioral
array do not model unknown values or timing in a physical memory. The
same test modules can also be selected in the repository's four-state
gate simulation with the matching netlist and process models.

The last test uses the literal `recover` board image with one SPI
transaction per register access and no change to the input filter.
One SCK period takes eight system clocks. The 20,834 ps simulation
clock therefore gives a 166,672 ps SCK period. The other tests use
burst writes and a faster write clock after disabling the input filter.

### Reuse the waveform

Run `python3 "$here/wires.py" > /tmp/wires.json` or set `D3_WIRE_TRACE`
to a new path during the recorded pytest run. The samples cover a fresh
DATA0, its retry and a fresh DATA1. Each row of `runs` gives a count of
clocks followed by pin inputs, output enables and driven levels. Combine
them using `(pads_in & ~output_enable) | (pads_out & output_enable)`.
The `polls` list gives absolute sample indices for packet starts,
releases and the overlap. The digest covers the uncompressed triples
of input, enable and output bytes. All intervals exclude the final
index.
