# Held-out round 4 · Epson

| Protocol | Transmitter verdict | Receiver, scored separately |
| --- | --- | --- |
| Epson | **Not done**. The modulated pad and envelope pass the local checks. Strict external matches are 0/3 at each clock. | Carrier loopback recovered 3/3 original tuples at both clocks and different contents for all three mutations. |

Every judge process exited successfully and returned a single line feed.
There was no named reading, no parameter set and no ambiguity to resolve.
The mutation changed the pad data, but the external result stayed blank.
That fails the required positive comparison and cannot demonstrate loss
of an existing reading. The six external pytest assertions are left failing.
I could not establish the cause of the blank output under the specified command.
The experiment shows no hardware exclusion.

## Reproduce

Base commit `ae2ad2d47c53db8e519b83241db508e46aecd1e6`, branch
`heldout4/epson`. Run from the repository root with these four added files,
Python 3.11 or later, pytest and Java 21. The run used PyPy 7.3.19 (Python
3.11.11), pytest 8.4.2, OpenJDK 21.0.13, the checkout's `mimic.asm` and
`mimic.sim.Sim(spi=True)`, and IrpTransmogrifier 1.2.14 (database 2024-12-27).
PyPy speeds up the per-clock simulation.

```sh
root=$PWD
tmp=$(mktemp -d)
cd "$tmp"
curl -fLsS https://repo.maven.apache.org/maven2/org/harctoolbox/IrpTransmogrifier/1.2.14/IrpTransmogrifier-1.2.14-jar-with-dependencies.jar -o irp.jar
export IRP_JAR="$PWD/irp.jar"
echo 'bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e  irp.jar' | sha256sum -c - || exit 1
java -jar "$IRP_JAR" list --irp --documentation 'Epson'
cd "$root"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/sw"
run=verif/heldout/runs4/epson
python3 -m mimic.asm "$run/epson.pio"
python3 -m pytest -p no:cacheprovider -q -s --tb=short --basetemp="$tmp/traces" "$run/test_epson.py"
```

The test checks the digest and Java version before each simulation and invokes

```sh
java -jar "$IRP_JAR" decode --strict --keep-defaulted --protocol 'Epson' --frequency "$hz" --input "$file"
```

The file is `epson-MHz-i-b.txt` in the pytest temporary directory for that
case, with b = 0 for the original and 1 for the changed program. The test
uses the same input tuple in both. No other decoder, signal generator or
signal processing step supplies data to this command.

## Specification and inputs

The jar check printed `irp.jar: OK`. The list output was

```text
name=Epson
irp={38.4k,577}<2,-1|1,-2|1,-1|2,-2>((4,-1,D:8,T1:2,OBC:6,T2:2,S:8,1,-75m)*,(4,-1,D:8,~F1:2,OBC:6,~F2:2,S:8,1,-250m))
               [D:0..255,S:0..255,OBC:0..63,T1:0..3,T2:0..3,F1:0..3,F2:0..3]
documentation=[Forum thread](http://www.hifi-remote.com/forums/viewtopic.php?t=17051)
```

The documentation has only a link, which I did not follow. The normal form
lists `lsb`, an empty introduction, a repeat and an ending. Each press sends
two copies of the repeat then the ending once. In each, the leader is
2308 µs high and 577 µs low. Read each field low dibit first, in the order
D, T1, OBC, T2, S. On release replace T1 and T2 with the two-bit complements
of F1 and F2 respectively. Symbols 0, 1, 2 and 3 use (mark, space) lengths
(2,1), (1,2), (1,1) and (2,2) in 577 µs units. The last mark lasts 577 µs.
The low times after it are 75,000, 75,000 and 250,000 µs. There is no CRC,
parity or additional check field.

Frozen before the first decode. Each value is the unsigned big-endian
SHA-256 digest of UTF-8 `round4:Epson:i:parameter`, with unpadded decimal i
and the exact column name, reduced modulo the inclusive range size. All
lower bounds are zero. No duplicates were skipped.

| i | D | S | OBC | T1 | T2 | F1 | F2 | Hold symbols, sent twice | Release symbols |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 211 | 155 | 7 | 0 | 0 | 3 | 0 | `3013031003212` | `3013031033212` |
| 1 | 246 | 22 | 21 | 2 | 0 | 1 | 2 | `2133211102110` | `2133211112110` |
| 2 | 140 | 173 | 37 | 1 | 1 | 0 | 1 | `0302111211322` | `0302311221322` |

## Implementation and service

| Machine | Program | Instructions | Role |
| --- | --- | --- | --- |
| 0 | epson | 28/32 | Drives envelope 12, starts and gates carrier 13 and raises DONE 14 |
| 1 | carrier | 26/32 | Generates the rest of each burst on 13 |
| 2 | detect | 5/32 | Optional receiver, converts 13 to a detected envelope on 15 |
| 3 | measure | 12/32 | Optional receiver, counts runs on 15 |

All four pads are dedicated outputs. The driver assumes a reset chip,
an exact 40 or 8 MHz clock and exclusive use of internal loopback.
The host packs fields, complements the release fields, maps each dibit to
two length flags and duplicates the hold frame. It preloads six 32-bit
words into SM0's eight-entry joined TX FIFO. Each frame has a 28-bit flag
word (leader space, 13 mark-space pairs, trailer mark) and a gap word
(loop count minus one in bits 15..0, final flag in bit 16). Hold gap word
`0x0bb6`, release gap word `0x1270e`. At each clock the host loads programs
and data over single-line SPI at chip clock / 8, then enables the machines
together with aligned dividers. There is no host service during the press.
SM0 parks after the last gap. Starting a fresh test uses a fresh Sim.

SM0 ticks once per µs. One unit costs 19 × 29 ticks in the inner loop,
two ticks to set and branch on the counters and 24 ticks of overhead.
The initial mark splits those 24 as 23 before and one after, the space as
21 and three. Extra units use a 24-tick NOP. The gap loop costs 25 ticks
per trip plus 25 including the next frame setup or final strobe.

SM1 reads pad 12 by internal loopback with just that input's synchronizer
bypassed. SM0 raises 12 and 13 together. One clock later SM1 sees 12.
It runs three periods in 3125 clocks at 40 MHz or 625 at 8 MHz, checking
the gate before each rise. The IRP specifies no duty cycle. I used 50%
and restarted phase at every mark. Half-period boundaries are rounded
from the start of the burst to the nearest clock, halves up. SM0 forces
both pads low together at the end, truncating a high pulse if necessary.

The transmitter uses no store. For RX only, SM2 samples at 1 MHz. Its
17-tick stall watchdog drops the detected level after a carrier pulse
fails to arrive. SM3 counts in 4 µs steps, with a preloaded timeout word
for long silence. STREAM_RX drains 90 low halfwords to store addresses
0..89. The host reads them after the press, checks widths within 40 µs,
checks the two hold gaps and final timeout, and recovers all fields from
the three frames. It checks hold equality and common release fields. RX
sees the carrier, with no input from pad 12 or the expected tuple. This
is a loopback test for one clean press, with no optical path, noise or
clock offset. The final silence is a timeout indication on RX. Its exact
TX duration is measured separately. No STREAM_TX, store lookup, addressed
writes, pages, CRC hardware, PIN_MATCH, FIFO links or four-line FIFO mode
are used.

## Measurements

The capture walks every clock of Sim's output trace in bounded blocks.
It timestamps both pads from the first mark up to the rising edge of
DONE, the first clock after the final space. Consecutive envelope edge
differences, including the final interval to DONE, give 90 lengths.
For a count n and chip clock M MHz the file gets
`floor((2*n + M)/(2*M))` µs. No gap is inferred or appended.
The pad checker independently visits the fields of each frame and compares
all lengths. All original envelope run errors and cumulative boundary
errors were **0 chip clocks**. All carrier edges matched the rounded
gated reference, including the ends of partial pulses and all spaces.
The largest absolute carrier edge error against continuous time was
**0.5 chip clocks**. Full periods alternate between 1041 and 1042 clocks
at 40 MHz or 208 and 209 at 8 MHz, within 2/3 clock of ideal.

The frequency estimate divides the chip rate times the number of complete
rise-to-rise intervals by their combined clock count, using every such
interval within all 45 marks. The nearest integer Hz goes to the judge.
Finite burst ends explain the small differences from 38,400 Hz.

| MHz | i | Program | Press clocks | Pulses | Periods | Period clocks | Measured Hz | Judge Hz | RX tuple in input order |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 40 | 0 | original | 19277360 | 1761 | 1716 | 1787499 | 38400.021483 | 38400 | 211 155 7 0 0 3 0 |
| 40 | 0 | changed | 18723440 | 1233 | 1188 | 1237515 | 38399.534551 | 38400 | 89 153 37 2 2 1 2 |
| 40 | 1 | original | 19046560 | 1475 | 1430 | 1489591 | 38399.802362 | 38400 | 246 22 21 2 0 1 2 |
| 40 | 1 | changed | 18792680 | 1233 | 1188 | 1237515 | 38399.534551 | 38400 | 86 150 21 2 2 1 2 |
| 40 | 2 | original | 18977320 | 1519 | 1474 | 1535423 | 38399.841607 | 38400 | 140 173 37 1 1 0 1 |
| 40 | 2 | changed | 18677280 | 1233 | 1188 | 1237515 | 38399.534551 | 38400 | 166 165 37 1 1 2 1 |
| 8 | 0 | original | 3855472 | 1761 | 1716 | 357501 | 38399.892588 | 38400 | 211 155 7 0 0 3 0 |
| 8 | 0 | changed | 3744688 | 1233 | 1188 | 247485 | 38402.327414 | 38402 | 89 153 37 2 2 1 2 |
| 8 | 1 | original | 3809312 | 1475 | 1430 | 297909 | 38400.988221 | 38401 | 246 22 21 2 0 1 2 |
| 8 | 1 | changed | 3758536 | 1233 | 1188 | 247485 | 38402.327414 | 38402 | 86 150 21 2 2 1 2 |
| 8 | 2 | original | 3795464 | 1519 | 1474 | 307077 | 38400.791984 | 38401 | 140 173 37 1 1 0 1 |
| 8 | 2 | changed | 3735456 | 1233 | 1188 | 247485 | 38402.327414 | 38402 | 166 165 37 1 1 2 1 |

Both 40 and 8 MHz demonstrated the nominal 38.4 kHz carrier. The shortest
original press at either clock (i = 2) lasted 474,433 µs including release,
equivalent to 2.108 presses/s before rearming. Its hold frame took 99,811 µs
including the gap (10.019 frames/s). The other presses lasted 481,934 and
476,164 µs. These are observed timings, with no sustained-rate or maximum
clock claim.

## Decoder comparison and control

The changed program replaces SM0 instruction 26, `mov y, x` (0xa041),
with `set y, 0` (0xe040) in the assembler input. This forces every data
mark to one unit and preserves the spaces, leader, trailer and FIFO inputs.
The test compares both decoder results with the **original** tuple. A
successful control requires a match followed by a miss. The judge gave
no Epson fields to compare on either program.

Raw output for every invocation, using Python repr to make the single LF
visible. Each row is one invocation in the pytest run. There was also an
initial 8 MHz run through the same capture and judge functions for every
tuple and both programs. All six gave exactly the same files, frequency
arguments and results as the corresponding 8 MHz rows below.

```text
40 MHz  i=0  original  exit=0 stdout='\n' stderr=''
40 MHz  i=0  changed   exit=0 stdout='\n' stderr=''
40 MHz  i=1  original  exit=0 stdout='\n' stderr=''
40 MHz  i=1  changed   exit=0 stdout='\n' stderr=''
40 MHz  i=2  original  exit=0 stdout='\n' stderr=''
40 MHz  i=2  changed   exit=0 stdout='\n' stderr=''
 8 MHz  i=0  original  exit=0 stdout='\n' stderr=''
 8 MHz  i=0  changed   exit=0 stdout='\n' stderr=''
 8 MHz  i=1  original  exit=0 stdout='\n' stderr=''
 8 MHz  i=1  changed   exit=0 stdout='\n' stderr=''
 8 MHz  i=2  original  exit=0 stdout='\n' stderr=''
 8 MHz  i=2  changed   exit=0 stdout='\n' stderr=''
```

Pytest ran in four concurrent groups (`-k 40MHz-0`, `-k 40MHz-1`,
`-k 40MHz-2`, `-k '8MHz or freeze'`). Across the groups 13 passed and
6 failed. Every external failure had the same comparison message.

```text
E   assert (False, False) == (True, False)
E
E     At index 0 diff: False != True
E     Use -v to get more diff
```

The groups took 118.07, 118.04, 120.26 and 82.84 seconds respectively.
Elapsed time from the initial fetch through report checks was about 10 minutes.
No RTL, physical board or optical tests were run. Driving an emitter
would need an IR LED and suitable current driver on pad 13. An optical
receiver would need a front end and input routing in place of internal
loopback. No silicon change was needed for these model waveforms. The
remaining issue is obtaining the required external reading.

<details>
<summary>Complete envelope files, in µs, identical at both clocks</summary>

i = 0, original

```text
2308 577 1154 1154 1154 577 577 1154 1154 1154 1154 577 1154 1154 577 1154 1154 577 1154 577 1154 1154 577 577 577 1154 577 577 577 75000 2308 577 1154 1154 1154 577 577 1154 1154 1154 1154 577 1154 1154 577 1154 1154 577 1154 577 1154 1154 577 577 577 1154 577 577 577 75000 2308 577 1154 1154 1154 577 577 1154 1154 1154 1154 577 1154 1154 577 1154 1154 577 1154 1154 1154 1154 577 577 577 1154 577 577 577 250000
```

i = 0, changed

```text
2308 577 577 1154 577 577 577 1154 577 1154 577 577 577 1154 577 1154 577 577 577 577 577 1154 577 577 577 1154 577 577 577 75000 2308 577 577 1154 577 577 577 1154 577 1154 577 577 577 1154 577 1154 577 577 577 577 577 1154 577 577 577 1154 577 577 577 75000 2308 577 577 1154 577 577 577 1154 577 1154 577 577 577 1154 577 1154 577 577 577 1154 577 1154 577 577 577 1154 577 577 577 250000
```

i = 1, original

```text
2308 577 577 577 577 1154 1154 1154 1154 1154 577 577 577 1154 577 1154 577 1154 1154 577 577 577 577 1154 577 1154 1154 577 577 75000 2308 577 577 577 577 1154 1154 1154 1154 1154 577 577 577 1154 577 1154 577 1154 1154 577 577 577 577 1154 577 1154 1154 577 577 75000 2308 577 577 577 577 1154 1154 1154 1154 1154 577 577 577 1154 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 1154 577 577 250000
```

i = 1, changed

```text
2308 577 577 577 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 577 1154 577 577 577 577 577 1154 577 1154 577 577 577 75000 2308 577 577 577 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 577 1154 577 577 577 577 577 1154 577 1154 577 577 577 75000 2308 577 577 577 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 577 577 577 250000
```

i = 2, original

```text
2308 577 1154 577 1154 1154 1154 577 577 577 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 1154 1154 577 577 577 577 577 75000 2308 577 1154 577 1154 1154 1154 577 577 577 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 1154 1154 577 577 577 577 577 75000 2308 577 1154 577 1154 1154 1154 577 577 577 1154 1154 577 1154 577 1154 577 577 577 577 577 1154 1154 1154 577 577 577 577 577 250000
```

i = 2, changed

```text
2308 577 577 577 577 1154 577 577 577 577 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 577 1154 577 577 577 577 577 75000 2308 577 577 577 577 1154 577 577 577 577 577 1154 577 1154 577 1154 577 577 577 1154 577 1154 577 1154 577 577 577 577 577 75000 2308 577 577 577 577 1154 577 577 577 577 577 1154 577 1154 577 1154 577 577 577 577 577 1154 577 1154 577 577 577 577 577 250000
```

</details>
