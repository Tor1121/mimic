# Held-out round 4 · Humax 4Phase

**Verdict — Not done.** The simulated pads carry both 95 ms frames, and
the loopback receiver reads both. The required judge returned a blank
line even for the originals. There is no positive reading to lose in
the negative control. This result establishes no hardware bound.

| Role | Clocks | Contents | Result |
| --- | --- | --- | --- |
| TX, with modulation | 40 and 5.6 MHz | All three | Exact envelope and extent on both clocks. No named decode on either clock. |
| RX, separate check | 40 and 5.6 MHz | Same three | Both frames recovered on all six original presses via envelope loopback. |

## Reproduce

Base `ae2ad2d47c53db8e519b83241db508e46aecd1e6`, branch
`heldout4/humax_4phase`. The delivery commit is the single commit on
that base (`git log -1 --format=%H -- verif/heldout/runs4/humax_4phase`).
Tests used the checkout's assembler and full `mimic.sim.Sim(spi=True)`,
PyPy 7.3.19 (Python 3.11.11), pytest 8.4.2, OpenJDK 21.0.13 and
IrpTransmogrifier 1.2.14 (database 2024-12-27). Also checked assembly
with the SDK's `pioasm` (reports version `ref`).

Run from the repository root with Python, pytest and Java 21.

```sh
set -e
run=verif/heldout/runs4/humax_4phase
tmp=$(mktemp -d)
export IRP_JAR="$tmp/irp.jar"
(
  cd "$tmp"
  curl -fLsS https://repo.maven.apache.org/maven2/org/harctoolbox/IrpTransmogrifier/1.2.14/IrpTransmogrifier-1.2.14-jar-with-dependencies.jar -o irp.jar
  echo 'bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e  irp.jar' | sha256sum -c -
  java -jar "$IRP_JAR" list --irp --documentation 'Humax 4Phase'
)
export PYTHONDONTWRITEBYTECODE=1
PYTHONPATH=sw python3 -m mimic.asm "$run/humax_4phase.pio"
python3 -m pytest -p no:cacheprovider -s -q "$run/test_humax_4phase.py" --basetemp="$tmp/captures"
```

The test checks the hash and Java version, saves one line per file and runs
this command on every original and altered press, with the measured Hz.

```sh
java -jar "$IRP_JAR" decode --strict --keep-defaulted --protocol 'Humax 4Phase' --frequency "$hz" --input "$file"
```

## Inputs and interpretation

The sole entry gave this output. The documentation link was not followed.

```text
name=Humax 4Phase
irp={56k,105, msb}<-2,2|-3,1|1,-3|2,-2>(T=0,(2,-2,D:6,S:6,T:2,F:7,~F:1,^95m,T=1)+)  [D:0..63, S:0..63, F:0..127]
documentation=[Forum thread](http://www.hifi-remote.com/forums/viewtopic.php?t=14219).
```

Before decoding, I froze the first three tuples. For each column P, hash
UTF-8 `round4:Humax 4Phase:i:P` with decimal i and P exactly D, S or F.
Reduce the unsigned big-endian SHA-256 by 64, 64 or 128 respectively.
All lower bounds are zero. There were no duplicates or defaulted inputs.

| i | D | S | F | SM0 words in order (hex) | RX original (D,S,F) | RX changed (D,S,F) |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 20 | 27 | 50 | 51b19631 51b59631 | 20,27,50 | 20,24,50 |
| 1 | 23 | 62 | 70 | 5fe23631 5fe63631 | 23,62,70 | 20,2,64 |
| 2 | 44 | 30 | 106 | b1e35631 b1e75631 | 44,30,106 | 32,18,10 |

Each frame starts with two 105 µs units on and two off. Take 22 bits
MSB first in order D, S, T, F and the complement of F bit 0. T starts
at 0 and becomes 1 for the second iteration. The four dibits 00, 01,
10, 11 mean `--++`, `---+`, `+---`, `++--` respectively. Thus the
leader and 11 dibits take 48 units or 5,040 µs. The extent supplies
89,960 µs more silence to reach 95 ms from each leader. Adjacent equal
levels coalesce. The entry has no extra introduction or ending. Release
leaves both outputs low after the second complete extent.

## What ran

* SM0 uses 31/32 instructions. At 5 µs per tick, a unit is 21 ticks.
  The leader shares the 11 path. The OSR shifts left with threshold 22,
  autopull off. Each OUT PC takes two bits, selecting a branch at 0–3.
  Each path spends 84 ticks including loop and dispatch. OUT Y takes
  the remaining ten bits for the final gap. Its duration is
  `6 + (561+1) × 32 + 2 = 17,992` ticks including the next pull or its
  balancing NOP. IRQ 5 carries the envelope and IRQ 7 signals completion.
* SM1 uses 2/32 instructions. IRQ 6 alternates at twice carrier frequency,
  free-running through spaces. The host rounds the half-period divider
  to the nearest 1/256 clock, 357 + 37/256 at 40 MHz or 50 at 5.6 MHz.
* SM2 uses 9/32 instructions. MOV PC reads IRQs 5–7 together, with virtual
  inputs 24 and 25 zero. The selected branch writes pads 12 (envelope),
  13 (envelope AND carrier), 14 (done) via side-set in the same clock.
  Gate reads occur every other clock. The carrier can start or finish
  with a partial pulse. The IRP specifies no phase or duty, so I chose a
  continuous nominal 50% square wave gated exactly to the envelope.
* Optional SM3 uses 5/32 instructions. It waits for the rising edge of
  the looped-back envelope, then samples near the middle of each unit,
  starting three 15 µs ticks after detection and stepping seven ticks.
  Two 24-bit autopushes per frame fill the four-word RX FIFO. The host
  reads after the press and checks leader, symbols, complement, T order
  and agreement. This assumes a clean active-high demodulator output.
  It does not measure gap length or demodulate optical input.
* From reset, the host loads programs and settings over ordinary SPI
  at chip clock / 8, packs the fields, check bit and gap count, preloads
  two of four SM0 TX slots, then enables the machines in sync. No service
  during a press. Reinitialize before another. No store words, streams,
  lookup, addressed writes, pages, CRC, PIN_MATCH or four-line FIFO.
  The branch tables are instructions. Physical use would need an IR LED
  driver and, for RX, a demodulator. No silicon or optical test was run.

## Measurements

The test copies pads every clock from the start of setup, retaining the
first mark through the clock before DONE rises. DONE comes from the
program's own extent loop. The test also checks idle before and after.
No run is added or split for the judge. Durations and Hz are rounded to
nearest integer, halves up. Frequency is chip Hz times the number of
complete rising-edge periods divided by their total clocks, over all marks.
Only edges strictly inside a mark measure period. The level check includes
even clipped pulses and every space.

| Chip MHz | Capture [start,end) in clocks | Unit | Frame | Final space | Worst envelope error |
| --- | --- | --- | --- | --- | --- |
| 40 | [28977,7628977) | 4200 | 3800000 | 3598400 | 0 clocks |
| 5.6 | [28633,1092633) | 588 | 532000 | 503776 | 0 clocks |

Both clocks demonstrated the same maximum protocol rate here, 2,380.95
dibits/s (4,761.90 bit/s during data), 10.526 frames/s within the press.
No test of back-to-back press rate. The inverse pad check recovers all
48 cells per frame, including any space merged into the extent, and
checks D, S, both T values, F and its check bit at exact clock boundaries.

| i | Program | 40 MHz periods / clocks | Hz given | 5.6 MHz periods / clocks | Hz given |
| --- | --- | --- | --- | --- | --- |
| 0 | original | 166 / 118574 | 55999 | 166 / 16600 | 56000 |
| 0 | changed | 166 / 118570 | 56001 | 166 / 16600 | 56000 |
| 1 | original | 199 / 142138 | 56002 | 198 / 19800 | 56000 |
| 1 | changed | 201 / 143572 | 56000 | 200 / 20000 | 56000 |
| 2 | original | 186 / 132856 | 56000 | 186 / 18600 | 56000 |
| 2 | changed | 186 / 132860 | 55999 | 186 / 18600 | 56000 |

At 40 MHz complete periods were 714 or 716 clocks against 714.285714
ideal, worst absolute error 1.714286 clocks. SM2 observes changes on
clock 2k or 2k+1 at its read on 2k+2 and drives on 2k+3. Relative to
the leader and an ideal free-running 56 kHz oscillator, interior edges
ranged from −1.714286 to +18.571429 clocks, including divider drift
during the gap. At 5.6 MHz every period was 100 clocks and edge error
was zero. There were zero pad mismatches against the quantized divider
and gate timing at either clock.

Measured files in µs, identical between chip clocks. Lines are in table
order, original then changed for each i.

```text
210 525 105 315 105 210 210 315 210 315 210 420 210 315 210 630 105 315 105 89960 210 525 105 315 105 210 210 315 210 315 210 525 105 315 210 630 105 315 105 89960
210 525 105 315 105 210 210 315 210 525 210 210 210 315 210 630 105 315 105 89960 210 525 105 315 105 210 210 315 210 525 210 315 105 315 210 630 105 315 105 89960
210 525 105 315 315 210 210 210 210 210 105 525 315 525 420 525 105 89960 210 525 105 315 315 210 210 210 210 210 105 630 210 525 420 525 105 89960
210 525 105 315 105 210 210 210 210 210 315 525 315 525 210 210 210 315 105 89960 210 525 105 315 105 210 210 210 210 210 315 630 210 525 210 210 210 315 105 89960
210 210 105 315 210 420 210 315 315 210 105 525 420 525 105 315 105 315 105 89960 210 210 105 315 210 420 210 315 315 210 105 630 315 525 105 315 105 315 105 89960
210 210 105 525 210 210 210 315 105 210 315 525 210 210 210 315 105 315 105 315 105 89960 210 210 105 525 210 210 210 315 105 210 315 630 105 210 210 315 105 315 105 315 105 89960
```

## Judge, control and misses

The changed program redirects instruction 3 from `jmp sym11` to
`jmp sym00` before assembly. It changes transmitted dibits 11 to 00.
The leader still uses the original path by fall-through, and neither
the frame count nor the host words change. All six received tuples
differed from their originals on that control.

Every decode command exited 0. For **each** row above, on **each** clock, raw
stdout was exactly one LF (hex `0a`), shown between the fences below.
Stderr was zero bytes. There was no named result, alternative reading
or reported ambiguity.

```text

```

The escaped printout was identical on every invocation.

```text
stdout '\n' stderr ''
```

The final pytest run covered all 18 cases in three processes (one
`-k '[0-'`, `-k '[1-'` or `-k '[2-'` per process). 12 passed and 6
failed. Each failure below occurred at both clocks.

```text
AssertionError: expected tuple (20, 27, 50): original=False, changed=False
AssertionError: expected tuple (23, 62, 70): original=False, changed=False
AssertionError: expected tuple (44, 30, 106): original=False, changed=False
```

The comparison requires the named fields and complete, unambiguous
frame coverage. Its nonempty-output parsing path remains unverified.
The local checks and the altered data at RX cannot establish external
rejection. I could not establish why the judge gave no reading. The
tool's `list --irp --normalform --warnings 'Humax 4Phase'` printed the following warnings.

```text
warnings=Warning: Protocol not interleaving.
WARNING: The name "Humax 4Phase" is not a valid C name.
```

All earlier comparisons also returned the identical LF and empty stderr.

* Six initial 5.6 MHz comparisons (three originals, three altered).
* Twelve in the first two-clock pytest run. Its 40 MHz carrier assertion
  also gave `assert 1 == 3` for all three contents. I had omitted odd-clock
  changes between SM2 reads in the local calculation. Correcting that
  calculation left the measured files and judge results unchanged.
* Six additional 5.6 MHz single-frame diagnostic presses. To reproduce,
  substitute `set x, 0` for `set x, 1` in the source passed to `transmit`
  for both programs, then call `measure` and `decode` as in the fixture.
  SM0 then consumes only the first word, and DONE ends each fresh
  recording at clock 560633. These files each contained the first 95 ms
  pattern in the corresponding line above, generated separately.
  All measured 56000 Hz. This omitted the second iteration and yielded
  no partial success.

No follow-up messages or hints were received. Elapsed time about nine
minutes from opening the task to preparing delivery. The modeled chip
had enough resources for these waveforms. No chip change is indicated
by the evidence available here.
