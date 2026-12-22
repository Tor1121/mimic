# Held-out round 4 · XMP

**Speaks it.** At both clocks the strict judge recovered all four fields of
all three presses and returned no reading for the altered program. The
input syntax matters. The jar needs its raw sequence delimiters around
the introduction and repeat on the same line. The flat version of each
capture gave a blank line, including for the correct program. Both forms
and every miss are retained in the test.

| Protocol | Transmitter | Receiver, scored separately |
| --- | --- | --- |
| XMP | SM0 drives the carrier and envelope through release. Three of three strict matches at 40 MHz and again at 4 MHz. | SM1 listened to the carrier. Host recovered three of three pairs of frames at each clock. |

## Source and inputs

Base commit `ae2ad2d47c53db8e519b83241db508e46aecd1e6`, branch
`heldout4/xmp`. The only protocol source was the `XMP` entry in
`IrpProtocols.xml` (2024-12-27) inside IrpTransmogrifier 1.2.14. Its
documentation is a link, left unopened. The IRP's `+` stream has two
variations. Send one frame with T = 0, then one with T = 8. Each ends
with a 210 µs mark and 80,400 µs space. There is no separate release
burst. The last space runs to completion and both outputs stay low.

Before the first decode I froze the following values. For each row hash
the UTF-8 string `round4:XMP:i:parameter` with SHA-256 using the row's
decimal i and the column name. Take the unsigned big-endian digest modulo
65,536 for F or 256 for D, S and OEM. All lower bounds are zero.
The first three tuples were distinct. OEM was drawn like the other fields.

| i | F | D | S | OEM | First half, both frames | Second half T = 0 | Second half T = 8 |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| 0 | 48639 | 96 | 92 | 159 | `52CF9F60` | `590CBDFF` | `518CBDFF` |
| 1 | 21731 | 98 | 78 | 51 | `41EF3362` | `440E54E3` | `4C8E54E3` |
| 2 | 11506 | 89 | 14 | 210 | `06EFD259` | `030E2CF2` | `0B8E2CF2` |

Each hex digit is one symbol, left to right. The first half sends high S,
C1, low S, 15, OEM and D. The second sends high S, C2, T, low S and F.
Multi-digit fields go most significant digit first. Each check digit makes
the sum of its eight digits zero modulo 16. The driver sums the other
seven digits. The test independently evaluates the IRP shift expressions
for C1 and C2 and checks both halves of both frames. A digit n has a
210 µs mark and a space of 760 + 136n µs except for digit 5, whose space
is **1,449 µs**. The first half ends in an extra 210 µs mark and 13,800 µs
space.

## Hardware and host work

| Machine | Instructions | Pads | Divider at 40 / 4 MHz | Store addresses, inclusive |
| --- | ---: | --- | --- | --- |
| SM0 TX | 20/32 | 12 carrier, 13 active-high envelope, 14 done | 10 / 1 | 0–71 via wide STREAM_TX |
| SM1 RX | 9/32 | 12 read through internal loopback | 20 / 2 | 128–415 via STREAM_RX |
| SM2, SM3 | 0 | unused | — | — |

The host assembles both programs, loads their instruction memories, computes
the digits and their check values, and packs 36 words. One word describes
one mark and its following space. In shift-out order, bits 0–6 hold the
seven carrier corrections, bits 7–30 hold the space in µs minus three,
and bit 31 is set only on the final word. For a gap of G µs, the loop runs
G − 2 times at four ticks each. Eight more ticks cover SET, the two OUTs,
the branch and preparation of the next symbol. At release a two-tick NOP
replaces PULL and SET Y. Pad 14 then rises and SM0 parks.

The bench starts with a reset chip. `Sim(spi=True)` charges eight chip
clocks per SPI bit (5 MHz or 500 kHz). The host preloads 72 halfwords,
starts the wide stream, sets up optional RX and enables both machines
in sync. No further host access occurs during transmission. Setup consumed
40,713 model clocks including the SPI model's final chip-select-high
interval. The first mark began at sample 40,715 at 40 MHz and 40,697 at
4 MHz, counting from zero. Capturing from setup retains those first
16 clocks even when the last host call has yet to return. The SPI model
approximates transaction cost without simulating individual SCK edges.

The store pairs halfwords low first into SM0's four-entry TX FIFO.
Even at 4 MHz the shortest interval between pulls for a correct
press is 3,880 clocks. SM1's four-entry RX
FIFO drains to 288 separate store words, one per pulse. Its shortest
pulse interval is 105 clocks at 4 MHz. The host reads back after done.
The FIFO stall, overrun and underrun flags stayed clear. Both roles
together occupy 360 of 1,024 store words. No lookup, addressed writes
by PIO, page swaps, CRC, PIN_MATCH, FIFO links or four-line FIFO transfers
are used. A new press requires rearming the machines and streams.

## Pad measurements

The bench counts consecutive equal values of `Sim.out` sampled every
chip clock. Pads 12–14 are dedicated outputs. The first carrier rise
coincides with the start of the first mark. The rising edge of pad 14
bounds the final space without inserting an assumed duration. Grouping
only by pad 13 gives 72 alternating runs. The joint trace has 612 runs
per press, including 288 carrier highs. The test checks every joint
level and duration, including darkness in all 36 spaces.

| i | Frame 1 / 2, µs | Correct, clocks at 40 / 4 MHz | Altered, clocks at 40 / 4 MHz |
| --- | --- | --- | --- |
| 0 | 129742 / 129742 | 10379360 / 1037936 | 7860840 / 786084 |
| 1 | 123205 / 125381 | 9943440 / 994344 | 7533900 / 753390 |
| 2 | 125381 / 127557 | 10117520 / 1011752 | 7664460 / 766446 |

All correct envelope run lengths and boundaries relative to the first
rise have **zero chip clocks of error**. The shortest symbol measured
970 µs, or 1,030.93 symbols/s locally. At both clocks the fastest frame
took 123.205 ms (8.117 frames/s) and the fastest complete press took
248.586 ms (4.023 presses/s equivalent). These reciprocals exclude setup
and rearming. The carrier target stays at 38 kHz.

The IRP specifies no duty cycle. TX approximates 50% with a high of
53 ticks. Each mark restarts carrier phase and rounds each successive
rise to the nearest quarter microsecond. The seven full periods in
4 MHz ticks are `105 106 105 105 105 106 105`. The eighth pulse occupies
53 high and 50 low ticks until the 840-tick mark ends. Pad 12 stays low
into the space. The measured frequency uses all 252 within-mark
rise-to-rise intervals, dividing their count times the chip clock by
their total length. This gives 37,991.859 Hz (−214.24 ppm), rounded to
**37992** for the judge. No cross-gap interval enters this estimate.

| Timing relative to 38 kHz | 40 MHz chip clocks | 4 MHz chip clocks |
| --- | ---: | ---: |
| Measured full periods | 1050 or 1060 | 105 or 106 |
| Period error | −2.632 or +7.368 | −0.263 or +0.737 |
| Maximum absolute rising edge error | 4.737 | 0.474 |
| High width error vs half period | +3.684 | +0.368 |
| Maximum absolute falling edge error | 8.421 | 0.842 |

## External judge

The test writes positive integer microseconds using
`(clocks * 1000000 + clk_hz // 2) // clk_hz` (nearest, halves up).
It runs the exact command below on every file. The two serializations
contain the same measured durations in the same order, each on one
whitespace-separated line.

1. `*-flat.txt` contains only the 72 numbers. All gave stdout `'\n'`.
   The jar put the whole input into its intro and had an empty repeat.
2. The jar's `decode --describe` says “Several raw format input sequences
   can be given by enclosing the individual sequences in brackets
   ("[]").” The test writes `[ … ] [ … ]` on one line, placing the
   boundary after the first occurrence of the longest measured space.
   The same rule applies to the fault. Stripping those four delimiters
   must recover every integer exactly. No expected field, timing,
   symbol count or sample from outside the press enters this split.
   Strict mode checks the intro and repeat together. The test requires
   exactly one XMP result with all four fields and checks the boundary
   and both frames independently on the pads.

The grouped capture for i = 0 follows.

```text
[ 210 1449 210 1032 210 2392 210 2800 210 1984 210 2800 210 1576 210 760 210 13800 210 1449 210 1984 210 760 210 2392 210 2256 210 2528 210 2800 210 2800 210 80400 ] [ 210 1449 210 1032 210 2392 210 2800 210 1984 210 2800 210 1576 210 760 210 13800 210 1449 210 896 210 1848 210 2392 210 2256 210 2528 210 2800 210 2800 210 80400 ]
```

The fault changes instruction 15 from `jmp x-- space_loop [3]` (0x034f)
to `jmp x-- space_loop [2]` (0x024f), then reassembles. All host words
stay identical. Each gap becomes 3G + 2 ticks instead of 4G ticks.
For example, the final space becomes 60,300.5 µs, written as 60301.
The carrier and marks are unchanged. The jar runs before any comparison
with the faulty timing formula. A nonzero exit, stderr, timeout, missing
tool, wrong hash or a surviving reading fails the test.

Both clocks produced the same raw stdout for the three grouped good
captures. The lines below are in counter order and each starts with a tab.

```text
	XMP: {F=48639,D=96,S=92,OEM=159}
	XMP: {F=21731,D=98,S=78,OEM=51}
	XMP: {F=11506,D=89,S=14,OEM=210}
```

Raw stdout for the three grouped faulty captures in the same order at
either clock was three blank lines, one per invocation.

```text



```

Every comparison exited 0 with empty stderr. There were no ambiguous
readings. The test also prints Python representations to make
whitespace visible. The flat inputs gave the same blank result for every
tuple and clock with both programs.

**Earlier runs.** Initial 4 MHz flat trials on all three correct presses
and the altered i = 0 each yielded `'\n'`. A separate diagnostic run
transmitted only the first frame for i = 0, through its full final space,
and also yielded `'\n'` on flat input. It was a new model run, never a
slice of a longer recording. It contributes no verdict evidence. Using
the documented delimiters on the four original two-frame captures
gave the three XMP lines above and `'\n'` for the altered program. All
these invocations exited 0 with empty stderr. No user hints or follow-up
messages arrived.

<details>
<summary>Diagnostic log for the initial flat i = 0 miss</summary>

A separate replay enabled only the tool's global `--loglevel FINE`
before `decode` to explain the blank line. It also exited 0 with stdout
`'\n'`. Its stderr is reproduced verbatim below. No diagnostic options
are used in the judge comparisons.

```text
[org.harctoolbox.irp.NamedProtocol recognize] FINE: Protocol: XMP: "{38k,136,msb}<210u,-760u|210u,-896u|210u,-1032u|210u,-1168u|210u,-1304u|210u,-1449u|210u,-1576u|210u,-1712u|210u,-1848u|210u,-1984u|210u,-2120u|210u,-2256u|210u,-2392u|210u,-2528u|210u,-2664u|210u,-2800u>([T=0][T=8],S:4:4,C1:4,S:4,15:4,OEM:8,D:8,210u,-13.8m,S:4:4,C2:4,T:4,S:4,F:16,210u,-80.4m)+{ C1=-(S+S::4+15+OEM+OEM::4+D+D::4), C2=-(S+S::4+T+F+F::4+F::8+F::12) }[F:0..65535,D:0..255,S:0..255,OEM:0..255=68]", actual data: Freq=37992Hz[+210,-1449,+210,-1032,+210,-2392,+210,-2800,+210,-1984,+210,-2800,+210,-1576,+210,-760,+210,-13800,+210,-1449,+210,-1984,+210,-760,+210,-2392,+210,-2256,+210,-2528,+210,-2800,+210,-2800,+210,-80400,+210,-1449,+210,-1032,+210,-2392,+210,-2800,+210,-1984,+210,-2800,+210,-1576,+210,-760,+210,-13800,+210,-1449,+210,-896,+210,-1848,+210,-2392,+210,-2256,+210,-2528,+210,-2800,+210,-2800,+210,-80400][][]
[org.harctoolbox.irp.BitspecIrstream decode] FINE: intro >Level 0: "<210u,-760u|210u,-896u|210u,-1032u|210u,-1168u|210u,-1304u|210u,-1449u|210u,-1576u|210u,-1712u|210u,-1848u|210u,-1984u|210u,-2120u|210u,-2256u|210u,-2392u|210u,-2528u|210u,-2664u|210u,-2800u>(T=0,S:4:4,C1:4,S:4,15:4,OEM:8,D:8,210u,-13.8m,S:4:4,C2:4,T:4,S:4,F:16,210u,-80m)+", IrSequence: [210,1449,210,1032,210,2392,210,2800,210,1984,210,2800,210,1576,210,760,210,13800,210,1449,210,1984,210,760,210,2392,210,2256,210,2528,210,2800,210,2800,210,80400,210,1449,210,1032,210,2392,210,2800,210,1984,210,2800,210,1576,210,760,210,13800,210,1449,210,896,210,1848,210,2392,210,2256,210,2528,210,2800,210,2800,210,80400]
[org.harctoolbox.irp.BareIrStream decode] FINE: >Level 1: "T=0,S:4:4,C1:4,S:4,15:4,OEM:8,D:8,210u,-13.8m,S:4:4,C2:4,T:4,S:4,F:16,210u,-80m"
[org.harctoolbox.irp.Assignment decode] FINE: >Level 2: "T=0"
[org.harctoolbox.irp.Assignment decode] FINE: <Level 2: "T=0", result: 0&1111111111111111111111111111111111111111111111111111111111111111
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "S:4:4"
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "C1:4"
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "S:4"
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "15:4"
[org.harctoolbox.irp.FiniteBitField decode] FINE: <Level 2: "15:4", result: 15&1111
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "OEM:8"
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "D:8"
[org.harctoolbox.irp.Duration decode] FINE: >Level 2: "210u"
[org.harctoolbox.irp.Duration decode] FINE: <Level 2: "210u"
[org.harctoolbox.irp.Duration decode] FINE: >Level 2: "-13.8m"
[org.harctoolbox.irp.Duration decode] FINE: <Level 2: "-13.8m"
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "S:4:4"
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "C2:4"
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "T:4"
[org.harctoolbox.irp.FiniteBitField decode] FINE: <Level 2: "T:4", result: 0&1111
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "S:4"
[org.harctoolbox.irp.FiniteBitField decode] FINE: <Level 2: "S:4", result: 12&1111
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "F:16"
[org.harctoolbox.irp.Duration decode] FINE: >Level 2: "210u"
[org.harctoolbox.irp.Duration decode] FINE: <Level 2: "210u"
[org.harctoolbox.irp.Duration decode] FINE: >Level 2: "-80m"
[org.harctoolbox.irp.Duration decode] FINE: <Level 2: "-80m"
[org.harctoolbox.irp.BareIrStream decode] FINE: <Level 1: "T=0,S:4:4,C1:4,S:4,15:4,OEM:8,D:8,210u,-13.8m,S:4:4,C2:4,T:4,S:4,F:16,210u,-80m"
[org.harctoolbox.irp.BitspecIrstream decode] FINE: <Level 0: "<210u,-760u|210u,-896u|210u,-1032u|210u,-1168u|210u,-1304u|210u,-1449u|210u,-1576u|210u,-1712u|210u,-1848u|210u,-1984u|210u,-2120u|210u,-2256u|210u,-2392u|210u,-2528u|210u,-2664u|210u,-2800u>(T=0,S:4:4,C1:4,S:4,15:4,OEM:8,D:8,210u,-13.8m,S:4:4,C2:4,T:4,S:4,F:16,210u,-80m)+"
[org.harctoolbox.irp.BitspecIrstream decode] FINE: repeat >Level 0: "<210u,-760u|210u,-896u|210u,-1032u|210u,-1168u|210u,-1304u|210u,-1449u|210u,-1576u|210u,-1712u|210u,-1848u|210u,-1984u|210u,-2120u|210u,-2256u|210u,-2392u|210u,-2528u|210u,-2664u|210u,-2800u>(T=8,S:4:4,C1:4,S:4,15:4,OEM:8,D:8,210u,-13.8m,S:4:4,C2:4,T:4,S:4,F:16,210u,-80m)+", IrSequence: []
[org.harctoolbox.irp.BareIrStream decode] FINE: >Level 1: "T=8,S:4:4,C1:4,S:4,15:4,OEM:8,D:8,210u,-13.8m,S:4:4,C2:4,T:4,S:4,F:16,210u,-80m"
[org.harctoolbox.irp.Assignment decode] FINE: >Level 2: "T=8"
[org.harctoolbox.irp.Assignment decode] FINE: <Level 2: "T=8", result: 8&1111111111111111111111111111111111111111111111111111111111111111
[org.harctoolbox.irp.FiniteBitField decode] FINE: >Level 2: "S:4:4"
[org.harctoolbox.irp.Decoder lambda$decodeIrSignal$2] FINE: Protocol XMP did not decode: FiniteBitField did not parse
[java.lang.Shutdown logRuntimeExit] FINE: Runtime.exit() called with status: 0
```

</details>

## Receiver and limitations

The receiver uses pad 12 alone, through SYSCFG.LOOPBACK and the normal
input synchronizer. SM1 waits for a pulse to fall, then counts down
from 32767 at one count per µs until the next rise or underflow. It pushes
the residual count. A timeout gives 0xffff in the store. The host groups
seven short lows (10–16 µs) followed by a long low. It subtracts 13 µs
for the last carrier low inside the mark, maps the gap to the nearest
digit within 50 µs and checks the midpoint within 100 µs. It requires
the timeout, both digit sums, fixed and repeated fields, T sequence
and equal contents. The independent RX test compares the recovered
fields with the inputs. Its result does not enter the TX assertion.

The RX thresholds are local choices. RX does not verify high widths or
the full 80.4 ms beyond its roughly 32.768 ms timeout. This is a
synchronous digital loopback with a known burst structure. It does not
measure oscillator mismatch, noise immunity, optical range or LED current.
No chip changes were needed. A physical link needs an IR LED with a
suitable current driver, and for this RX program a front end that
preserves carrier pulses. A demodulating receiver would need different
RX code. Neither RTL nor silicon was exercised here.

## Reproduce

From the pinned checkout with these four files added, use Java 21 and a
Python environment with pytest. The run used OpenJDK 21.0.13+9-1-deb13u2,
Python 3.12.14, pytest 8.4.2, and this commit's `mimic.asm` and
`mimic.sim.Sim`. The Pico SDK 2.3.1 `pioasm` (version string `ref`)
also agreed on every instruction for the original and altered sources.

```sh
set -e
d=verif/heldout/runs4/xmp
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
work=$(mktemp -d)
export IRP_JAR="$work/irp.jar"
(
  cd "$work"
  curl -fLsS https://repo.maven.apache.org/maven2/org/harctoolbox/IrpTransmogrifier/1.2.14/IrpTransmogrifier-1.2.14-jar-with-dependencies.jar -o irp.jar
  echo 'bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e  irp.jar' | sha256sum -c -
  java -jar "$IRP_JAR" list --irp --documentation 'XMP'
)
python -m mimic.asm "$d/xmp.pio"
python -m pytest -p no:cacheprovider -qs "$d/test_xmp.py" --basetemp="$work/captures"
```

The test prints the filename, measured frequency, return code and both
output streams. For any of the captured lines, run

```sh
hz=37992
file="$work/captures/test_transmit_40MHz_i0_0/40MHz-i0.txt"
java -jar "$IRP_JAR" decode --strict --keep-defaulted --protocol 'XMP' --frequency "$hz" --input "$file"
```

**Elapsed time.** About 15 minutes from checkout through verification
and reporting. All 18 tests passed. The four concurrent pytest processes
used separate temporary directories and disjoint `-k` selections. The
4 MHz suite took 183.22 s. At 40 MHz, `40MHz-i0`, `40MHz-i1` and
`40MHz-i2` took 470.11, 437.86 and 462.28 s respectively. Total test
wall time was about 7 min 51 s. The single command above runs them
serially. All 12 pairs of corresponding files across clock rates were
byte-identical, including the faulty captures and the flat misses.
