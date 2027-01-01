# How much did Mimic read from real wires?

**Mimic reads 372 of 556 in full, after we corrected our receiving programs.** [What we corrected](receiver-fixes.md).
This page is about the first attempt.

**296 of 556 hardware recordings were read in full on the first attempt.**
Another 19 were partial, 86 were wrong and 155 were not read. The last
group includes 133 without a usable comparison. Of the 423 hardware files
we could compare, 296 were full (70.0%). On 286 of those the two readers
agreed exactly. On ten the wire supported Mimic.

Count files, including short extracts and repeated exports. A one-byte
capture and an hour of traffic each get one vote. Several files can come
from the same device. The result describes this collection.

## Follow one reply

A logic analyser writes down a voltage as 0 or 1 at regular intervals.
In recording 17 the interval is one microsecond. A humidity sensor sends
a low pulse, then holds the line high for about 27 microseconds for zero
or 73 for one. Look at the line 48 microseconds after it rises.

![Nine measured pulses, with the wire byte and the byte read one pulse late](real-recordings.svg)

The high times wander a little. The first eight give `00000010`, or
`02` in hexadecimal. Skip the first pulse and the next eight give
`00000101`, or `05`.

The controller pulled low at sample 23,382 and released at 24,348.
That is 966 microseconds. Mimic's host program makes its own 1,025
microsecond request. By the time it looks for the release, the short
high has gone and the sensor is already answering. It mistakes part of
the reply for the handshake.

| Reader | Four data bytes | Check byte | Sum agrees? |
|---|---|---|---|
| Pulse widths and reference | 02 D1 00 EE | C1 | Yes |
| First Verilog run | 05 A2 01 DD | 83 | No |
| Passive retry | 02 D1 00 EE | C1 | Yes |

Add the four bytes and keep the last two hex digits to check the sum.
A good sum alone can fool you. On file 33, both `02 2B 00 E8 15` on
the wire and `04 56 01 D0 2B` from Mimic pass. The bytes still differ.

## How to read the score

The [rules](../verif/real/RULES.md) and [inventory](../verif/real/plan.tsv)
were committed in `ccd3bb7` before decoding. The inventory gives the path,
SHA-256, nearest note, origin and decision. The collection has a public
domain default. No local exception for a recording was found. Three files
used earlier were set aside. Hardware is a classification from acquisition
notes, including bench traffic. Synthetic covers identified generated
patterns. Unclear means the available evidence was insufficient. These
labels use folder and path heuristics, so they can be wrong.

[First results](../verif/real/results.tsv) were committed in `d1f4b5d`.
Each ID is the zero-based row in the inventory after its header. Full
requires a nonempty matching sequence, including repeats and applicable
error events. Part means only an ordered subset arrived. Wrong includes
extra or changed events. Not read includes silence, no complete reference
event and cases we could not run. Compared counts trials with a nonempty
reference inside the planned clock limit, including silent receivers.

| Group | Selected | Compared | Full | Part | Wrong | Not read |
|---|---:|---:|---:|---:|---:|---:|
| hardware | 556 | 423 | 296 | 19 | 86 | 155 |
| synthetic | 28 | 27 | 27 | 0 | 0 | 1 |
| unclear | 221 | 201 | 116 | 12 | 38 | 55 |
| All | 805 | 651 | 439 | 31 | 124 | 211 |

Of 805 selected files, 693 went through a receiver. **688 ran on the
Verilog** and five MDIO files used the clocked model so the driver could
answer in the middle of a request. Of those 693, two lacked a working
reference, 18 full-speed USB cases required 48 MHz above the 40 MHz limit
and 22 others had no complete reference event. That leaves 651 comparisons.
Of those, 57 gave no complete receiver event.

<details>
<summary>First attempts by protocol, all origins</summary>

| Group | Selected | Compared | Full | Part | Wrong | Not read |
|---|---:|---:|---:|---:|---:|---:|
| ac97 | 7 | 0 | 0 | 0 | 0 | 7 |
| am230x | 30 | 24 | 1 | 0 | 5 | 24 |
| aud | 1 | 0 | 0 | 0 | 0 | 1 |
| avr_pdi | 3 | 0 | 0 | 0 | 0 | 3 |
| caliper | 14 | 14 | 0 | 0 | 0 | 14 |
| can | 14 | 8 | 6 | 0 | 2 | 6 |
| cec | 5 | 5 | 4 | 0 | 1 | 0 |
| dali | 1 | 1 | 1 | 0 | 0 | 0 |
| dcf77 | 6 | 5 | 0 | 2 | 0 | 4 |
| dmx512 | 15 | 15 | 8 | 0 | 7 | 0 |
| dsi | 1 | 1 | 1 | 0 | 0 | 0 |
| em4100 | 16 | 15 | 9 | 0 | 6 | 1 |
| em4305 | 1 | 0 | 0 | 0 | 0 | 1 |
| flexray | 4 | 4 | 4 | 0 | 0 | 0 |
| gpib | 6 | 5 | 5 | 0 | 0 | 1 |
| i2c | 165 | 159 | 137 | 1 | 21 | 6 |
| jtag | 22 | 0 | 0 | 0 | 0 | 22 |
| lin | 5 | 5 | 5 | 0 | 0 | 0 |
| lpc | 8 | 0 | 0 | 0 | 0 | 8 |
| maple_bus | 1 | 1 | 1 | 0 | 0 | 0 |
| mcs48 | 1 | 0 | 0 | 0 | 0 | 1 |
| mdio | 5 | 5 | 5 | 0 | 0 | 0 |
| microwire | 4 | 0 | 0 | 0 | 0 | 4 |
| midi | 16 | 16 | 16 | 0 | 0 | 0 |
| miller | 1 | 0 | 0 | 0 | 0 | 1 |
| modbus | 7 | 7 | 6 | 0 | 1 | 0 |
| nec | 10 | 9 | 3 | 2 | 3 | 2 |
| onewire | 12 | 12 | 12 | 0 | 0 | 0 |
| pjdl | 2 | 0 | 0 | 0 | 0 | 2 |
| ps2 | 2 | 2 | 2 | 0 | 0 | 0 |
| qi | 2 | 2 | 0 | 0 | 2 | 0 |
| rc5 | 4 | 4 | 3 | 0 | 1 | 0 |
| rc6 | 3 | 3 | 2 | 0 | 1 | 0 |
| sda2506 | 6 | 0 | 0 | 0 | 0 | 6 |
| sdq | 2 | 0 | 0 | 0 | 0 | 2 |
| sent | 1 | 0 | 0 | 0 | 0 | 1 |
| sirc | 2 | 2 | 2 | 0 | 0 | 0 |
| sle44xx | 5 | 0 | 0 | 0 | 0 | 5 |
| spi | 133 | 125 | 66 | 7 | 46 | 14 |
| swd | 28 | 0 | 0 | 0 | 0 | 28 |
| swim | 5 | 0 | 0 | 0 | 0 | 5 |
| t55xx | 1 | 0 | 0 | 0 | 0 | 1 |
| tdm_audio | 2 | 2 | 1 | 0 | 1 | 0 |
| uart | 189 | 185 | 135 | 18 | 18 | 18 |
| usb | 22 | 3 | 2 | 0 | 0 | 20 |
| usb_power_delivery | 9 | 9 | 0 | 0 | 9 | 0 |
| vpw | 1 | 0 | 0 | 0 | 0 | 1 |
| wiegand | 1 | 1 | 0 | 1 | 0 | 0 |
| xy2-100 | 2 | 2 | 2 | 0 | 0 | 0 |
| z80 | 2 | 0 | 0 | 0 | 0 | 2 |
| All | 805 | 651 | 439 | 31 | 124 | 211 |

</details>

## What went into each reader

The base is `d369219d12dfeaa5d33544c8aad8f9f680310ed1`.
[Signal preparation](../verif/real/signals.py) reads the capture before
either decoder runs. Settings in each result are samples per second,
zero-based probes in pad order, bit rate (channel count for TDM, zero
when unused), and inversion. Rates come from notes, labels or pulse
lengths. For an unnamed serial rate we use the tenth percentile of
interior pulse widths and the nearest standard rate. This can mistake a
glitch or a run of equal bits for one bit. No rate search uses the answers.

One reader gets the packed samples at their original rate. Its decoder
revision is `71f451443029322d57376214c330b518efd84f88`.
The other reader gets the corresponding levels on Mimic's pins. The
[runner](../verif/real/runner.cpp) replays setup transactions made by the
existing programs and drivers, checks setup reads, then reads the receive
queue, interrupts or capture memory. A queue holds words until the host
reads them. The host polls while samples last. An event still in flight
at the cut can be lost. We add no trailing idle.

The clock rounds an edge up to the next tick. Very short pulses can vanish.
The harness shortens long constant runs on selected buses, assuming the
program has settled, and skips repeated simulator states. Thus the cycle
counts describe replay time. We did not prove every shortened wait
equivalent over the original duration.

[Scoring](../verif/real/score.py) uses the interface each program exposes.
For example, SPI covers incoming mode 0 bytes with the most significant bit
first. I²C covers starts and bytes with the acknowledgement bit. UART
covers one line, bytes and framing interrupts. LIN covers breaks and bytes.
DMX counts levels after start code zero. One-wire covers the first command
after reset. USB covers address-zero endpoint-zero setup payloads and empty
OUT transactions. Full applies only to that interface.

Error coverage varies. Examples include PS/2 parity, sensor sums, rejected
CAN frames and packet checks. For Modbus we check the residue of the
reference bytes grouped by idle gaps against the receiver's verdict. The
higher-level decoder can interpret a request as a reply on a single
wire. File 1134 starts with `F7 03 00 00 00 02 D0 9D`. The stack objects
to the shorter prefix, but the eight-byte request has zero residue. The
extra LIN and Modbus annotations are retained separately in the work
directory. The score does not check every higher-level warning, incomplete
frame or driver status flag.

## When the readers disagree

[Wire evidence](../verif/real/wire.tsv) gives a window for every unequal
pair of streams. Read `24584=1` as “the line rose at sample 24,584”.
For a bus the number packs the pads with pad zero in the low bit.
The event index starts at zero. A window anchors a disagreement, which
can be downstream of the original fault.

Of 227 unequal streams, independent sampling matched the complete
reference on 122, the reference byte at the first difference on 52,
and Mimic's complete stream on ten. The other 43 are marked unresolved
by that check. The first score retains the reference decision unless the
whole independent stream supports Mimic. Both original hashes remain.

* **I²C 293.** At sample 16,360,240 the packed level is 2. Four samples
  later it becomes 3. Data rose while the clock was high, a stop. At
  16,551,477 it becomes 2, a new start. The reference joined the two
  transfers. Counting starts and nine rising clocks per word gives all
  6,184 Mimic events.
* **One-wire 640 and 653.** Both begin with the line already low for at
  least 480 microseconds. The reference missed the first reset. In 640
  the first eight command lows last 7, 7, 53, 52, 7, 7, 53 and 52
  microseconds. Short means one. Reading low bit first gives Mimic's `33`.
* **Tags 687–690, 692, 694 and 701.** Following mid-bit transitions from
  each nine-one header and checking all row and column parities confirms
  the extra complete repetitions. In 687 the reference stops at seven.
  Eight valid frames fit before sample 263,881.
* **UART 1048.** The falling edge is at 5. Bit two centres on sample
  65.76. Only sample 66 is high in that low stretch. Nearest-sample
  decoding gives the reference's `0E`, while Mimic reports `0A`. The
  recording cannot establish what the sender intended.

[Additional checks](../verif/real/spot.py) resolve individual events in
several otherwise unsettled streams. On CAN 117 and 118 the first frame
has just two samples per bit. Removing stuffing gives a recorded check
value of `01AE` and a computed `226B`. Mimic correctly rejected that
frame. The reference's validity function always returns true. We kept
both files wrong because that finding does not settle every frame.
In 124 nine low widths encode `0A` and an end bit, agreeing with the
reference. In 1133 the fourth byte is `03` with even parity. Mimic gives
`0D`. In 1033 the first 16 bits after frame sync give `1212`. In 1324
the first setup packet contains `80 06 00 01 00 00 40 00` with a valid
check. Mimic delivered no complete setup. The first Qi bytes in 678 and
680 are `03` and `01`. The one-packet listener rejected both.

## Damage and second attempts

[Damage tests](../verif/real/damage.tsv) held all inputs at their initial
level through one copy per compared protocol. All 31 failed to reproduce
the original nonempty reference. **26 lost a clean match.** The other
five already failed on clean input, so the test is inconclusive for
caliper, DCF77, Qi, USB power delivery and Wiegand. This checks loss of
the stream. A bus without a checksum need not raise an alarm.

[Second attempts](../verif/real/second.tsv) use the same input, clock
and reference hashes on all 370 runnable files for six programs.
Changes live under verification only. There were 46 newly full reads
and 17 lost full reads. No first score changed.

| Receiver | Trials | First full | Retry full | Lost full | Change |
|---|---:|---:|---:|---:|---|
| AM230x | 30 | 1 | 22 | 0 | Observe the recorded release instead of timing another request |
| Caliper | 14 | 0 | 14 | 0 | Read one rising-edge 24-bit measurement with flags in place of a falling-edge pair |
| SPI | 127 | 66 | 57 | 16 | Remove reply work in a passive listener |
| UART | 189 | 135 | 136 | 1 | Move sampling one eighth of a bit earlier |
| USB power delivery | 9 | 0 | 1 | 0 | Restore a missing initial zero on the alternating preamble and retain the packet checks |
| Wiegand | 1 | 0 | 1 | 0 | Push each bit so a partial 18-bit group survives |

The SPI experiment gained seven files but lost more. The UART change
broke 1142 and still missed the glitch in 1048. Keep both experimental.
The caliper and sensor programs change the operating profile. They are
useful for listening and do not replace the original active roles.
All six retries lost a clean match in a separate stuck-input check.

## Repeat the experiment

Use a little-endian machine with the repository's simulation toolchain,
a C++ compiler, Python 3 with NumPy, and the decoder command on PATH.
This run used CLI 0.7.2 and runtime 0.5.3 with the pinned decoder source.
The [download script](../verif/real/fetch.py) fetches the two revisions,
checks the inventory hashes and refuses a destination inside the checkout.
The recordings revision is `0ad13477abc959d37fc9a5acbd23901c371c9c76`.

For the short example, from the repository root run

```sh
cd verif/real
work=$(mktemp -d)
python3 fetch.py "$work"
make
python3 sample.py "$work"
```

The two original FIFO words should be `05A201DD` and `00000083`.
The retry should print `02D100EE` and `000000C1`.

For the full run, set `PIO_EXAMPLES` to the same external example directory
used by the main tests, at revision `0d62f75bafc2c8120d3276c3343d1a9195e909e9`.
Use the same shell in `verif/real`. Allow several GB for temporary files.

```sh
./run.sh "$work"
python3 totals.py "$work/results.tsv"
```

The script compares regenerated tables and the picture with the checked-in
copies. Use a fresh work directory each time. Some preparation and decoder
failures below are expected. For file 17 look under `$work/work` for
`17.npz` (edges), `17.ref` (annotations), `17.rtl` (clock and cycle count,
then cycle and word) and `17.second` (retry). A word of −1 denotes an
interrupt. Stream hashes cover the ordered Python representation of the
normalized events.

## What I did not check

I did not replay 112 selections. Twelve were unsupported exports (six CAN
and six SPI). The other 100 lacked a working adapter. These include 50
JTAG and SWD files whose targets do not expose a passive byte stream,
controller-driven exchanges, incompatible profiles and a serial GPIB
variant. The table keeps each as not read. SENT 739 produced 112 timing
words but has no pinned decoder. The VPW decoder raised an exception on
708. Neither received a score above not read.

I did not establish a winner for every differing event, test damage on
uncompared protocols, fix every failed program, check analogue voltage
margins, or run a physical chip.
