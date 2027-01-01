# Receiver fixes on a file split

**76 more recordings are read in full, 372 of 556 instead of 296, and none was lost.** Half of the files were kept
apart to check the changes, and 36 of the 76 come from that half.

See the [original replay](real-recordings.md) for the input rules and
the sensor waveform. The comparison here starts from the
[unchanged first attempt](../verif/real/results.tsv). We call the new
run the second attempt. The earlier experimental variants are a
separate comparison below.

Mimic read **372 of 556 hardware files in full** on the second
attempt, up from **296**. The evaluation half gained 36 of those 76
files. A full read needs exactly the right bytes and error events in
order. A partial read has only some of them, in order. An extra or
different event makes the read wrong. An empty stream on either side
or a missing test counts as unread.

| Hardware | Files | Full first | Full second | Gain | Lost full |
|---|---:|---:|---:|---:|---:|
| Development | 278 | 141 | 181 | 40 | 0 |
| Evaluation | 278 | 155 | 191 | 36 | 0 |
| Both | 556 | 296 | 372 | 76 | 0 |

| Hardware outcome | First | Second |
|---|---:|---:|
| Full | 296 | 372 |
| Partial | 19 | 5 |
| Wrong | 86 | 42 |
| Unread | 155 | 137 |

Fourteen partial, 46 wrong and 16 unread files became full. Two unread
sensor files became wrong. On 29 the chip returned ten checksum-valid
replies and the reference reported six. On 44 the counts were three
and two. Independent pulse counting agrees with the extra replies in
both cases. We kept both failures under the frozen rule.

Across all 805 files the full count rose from 439 to 551. The 221 files
of unclear origin went from 116 to 152. The 28 synthetic files stayed at
27. All 439 original full streams retained their event hashes. All 31
original partial streams retained their events in order or became full.

## How the split worked

Commit `19d0033` fixed the [rule](../verif/real/followup/PLAN.md) and
[file assignments](../verif/real/followup/split.tsv). Within each origin,
sort by protocol, then by file hash, then by ID. Alternate files between
development and evaluation. Keep identical hashes together. That gives
278 hardware files on each side. Related devices and shorter excerpts can
appear on both sides. The earlier study already exposed both halves, so
this checks the new development choices on different files. It cannot
measure performance on wholly unfamiliar devices.

We used the development half to reproduce faults, write failing
[wire tests](../verif/real/followup/test_patterns.py), then implement
and compare fixes. Commit `67b05af` froze the [choices](../verif/real/followup/CHOICE.md)
before the evaluation run. No receiver selection uses decoded data.
The first and second attempts share the same probe mapping, sampling
rate, clock, recorded transitions, reference events and wire rulings.

A previous full read must stay full with the same event hash. A partial
read must keep the old events in order or become full. A violation on
either half, including a synthetic or unclear file, rules out the entire
protocol change. The [development](../verif/real/followup/choose.tsv)
and [evaluation](../verif/real/followup/evaluate.tsv) logs distinguish
an unchanged implementation, a timing limit, and a rerun that returned
the same events. They include event counts and hashes.

## What caused the first misses?

| Primary cause | Development | Evaluation | Total | Inferred |
|---|---:|---:|---:|---:|
| Our test adapter | 66 | 59 | 125 | 1 |
| Receiver program | 54 | 48 | 102 | 37 |
| Driver setting | 10 | 11 | 21 | 5 |
| Recording too coarse | 3 | 3 | 6 | 6 |
| Reference decoder | 4 | 2 | 6 | 4 |
| All initial misses | 137 | 123 | 260 | 53 |

Of these, 131 had a directly observed blocker, 76 became full after a
change and 53 have a likely explanation. The receiver category includes
the packet parser. The driver setting category covers configuration such
as clock rate or word length.

Each [hardware miss](../verif/real/followup/causes.tsv) gets one
primary cause. The ID joins to the exact path in the first results.
The [comparison](../verif/real/followup/comparison.tsv) includes the
successes too. The [totals](../verif/real/followup/totals.tsv) break
down both scores by origin, half and protocol.

* **Observed** means a specific blocker, such as a missing file reader,
  prevented the test. A missing adapter does not tell us how good a
  receiver is. File 697, for example, had the coil on probe 1 while the
  original adapter used a constant probe 0.
* **Reproduced** means a change recovered the complete ordered stream.
  The change can involve both setup and program timing.
* **Inferred** means the wire or interface suggests that cause, with
  other explanations still possible. For instance, two samples per bit
  can hide timing detail. A reference limitation can be a deliberate
  timing check. We do not credit a file just because the reference has
  no output.

The 48 MHz full-speed setting exceeds the experiment's 40 MHz cap.
Those files count under driver setting. A recording with no usable
transaction for our chosen interface counts under our adapter. So does
a host that stops polling before a queued word can be read. This explains
11 recovered UART files. The other 65 hardware gains were in the
receiver program category. Of the 125 adapter misses, 99 had no
working replay path or importer.

On files 1141 and 1143, repeated 78 µs runs fit nine bits near 115200 baud,
while the label gave 106000. We left that rate alone.

## What changed on the chip?

The table follows gains on development hardware. Each column counts
complete reads. The last column combines both halves.

| Protocol | Development first | Second | Evaluation first | Second | Gain |
|---|---:|---:|---:|---:|---:|
| UART | 35/48 | 46/48 | 39/48 | 47/48 | 19 |
| SPI | 22/38 | 32/38 | 23/39 | 32/39 | 19 |
| AM230x | 0/15 | 9/15 | 1/15 | 13/15 | 21 |
| I²C | 56/67 | 60/67 | 57/67 | 61/67 | 8 |
| DMX | 3/7 | 7/7 | 5/8 | 8/8 | 7 |
| USB power delivery | 0/4 | 2/4 | 0/5 | 0/5 | 2 |

Caliper had no confirmed hardware files. On files of unclear origin,
it went from 0/7 to 7/7 on each half. The other protocols kept their
first results. Of 805 entries, 483 went through the new receivers or
parser. We carried over 66 outside the timing limits and 256 with no
change or no comparison. On hardware alone those counts were 326 run,
34 outside timing and 196 unchanged or without a comparison. For power
delivery we passed the original Verilog output to the updated parser.

The [programs](../sw/examples/passive_rx.pio) and
[driver](../sw/mimic/drivers/passive.py) are opt-in listeners for a
fresh chip with undriven pads. Existing active interfaces remain available.

* **UART** waits for high before accepting a falling edge. After a
  finite capture, one idle tick and the disable write let the two input
  stages deliver their last samples. The host then drains the stopped
  queue. A long initial low can no longer invent a framing error.
* **SPI** waits for low then high. It latches the data before checking
  select and skips transmit work. Five ticks per bit are needed. With
  select and at least twelve ticks it also remembers the pending edge
  while checking for deselection during a long wait. The faster loop
  assumes whole-byte bursts. A clipped byte can survive a clockless
  deselection there. Below five ticks we keep the original implementation.
  The period estimate is the fifth percentile of rising-edge spacings.
* **AM230x** observes the end of the external request. It can follow
  both short and long requests. It requires a host trigger on the long
  low, as in the original replay.
* **I²C** reads clock and data together. A start needs the pair to go
  from 11 to 10, clock first. This avoids confusing a simultaneous clock
  rise and data fall with a start. If either side of any start is shorter
  than six chip ticks we keep the original edge watcher. The new watcher
  serves the passive start and byte interface only.
* **DMX** waits for a high mark before accepting a slot. Starting
  halfway through a low slot used to produce levels before the break.
* **USB power delivery** keeps the original chip output. The driver
  recognizes a missing first zero only on the alternating preamble.
  It ignores an empty timeout marker while preserving markers that end
  a packet. The existing parser still checks the ordered set, length,
  payload and CRC. Both gains came from the development half. On
  file 1330 the original parser rejected all 54 packets for a short
  preamble. On 1331 there were 42 short preambles and 43 empty markers.
  The evaluation files also had other errors, including invalid symbols
  and failed checksums.
* **Caliper** reads one 24-bit word on rising edges and converts the
  sign and unit flags. The existing two-word receiver serves a different
  scale format. All 14 files here have unclear origin.

## Did SPI keep the earlier reads?

Yes for every first-attempt full read, including all 16 that the
[earlier experiment](../verif/real/second.tsv) lost. Eight of those
16 were hardware. We replayed all 16 with the new listener and each
produced its original event hash. Of the seven extra matches that
experiment reported, six are full here. The new profiles also read 13 other hardware files
in full. This brings hardware SPI from 45/77 to 64/77.

The exception is file 777. It starts selected with clock already high.
Count the rising edges between changes of select. There are seven, then
eight, eight and eight. The first group is missing its leading edge.
The last edge is at sample 498 and the file ends at 500. Only four chip
ticks remain to sample the bit, push a byte and read it back.

| Stream | First byte | Second byte | Third byte |
|---|---:|---:|---:|
| Reference start, source samples | 139 | 279 | 418 |
| Reference start, replay ticks | 246 | 494 | 739 |
| Earlier experiment output, replay ticks | 149 | 397 | 644 |

Every byte is `35` in hex. The earlier experiment returned three equal
bytes, but each came out before the corresponding byte even began. It
counted the initial high level as a rising edge. Both the original and
the new listener read two bytes. We kept the partial score and did not
tune on this evaluation file. The only other earlier experimental full
match absent here is file 1342. The original 18-bit reader still
returns 54 of 68 bits. Its family had no development example.

## Reproduce the comparison

Use the external work directory from the [first run](real-recordings.md).
It holds the original samples, annotations and FIFO words. From the
repository root run

```sh
cd verif/real/followup
make -C ..
FIRST=1 python3 test_patterns.py
python3 test_patterns.py
./reproduce.sh "$work"
```

The command with `FIRST=1` intentionally shows 11 failures in 13
cases. Two SPI cases protect behavior that already worked. All 13 pass
on the new profiles. The full command checks the split and both replay
tables against the committed copies, then rebuilds and compares the reports.
[Checks](../verif/real/followup/verify.py) also cover the SPI timing
above, the two extra sensor streams and a damaged copy of one clean
development gain per changed family. Inverting data, holding inputs
constant or flipping a power packet bit broke all seven clean matches.
Only the power packet check requires an explicit error.

## What I did not check

I did not test unseen devices, a physical chip, active replies or
electrical margins. I did not confirm every inferred cause or fix every
miss. The second attempt still leaves 184 hardware files short of full,
including all five power delivery files on the evaluation side.
