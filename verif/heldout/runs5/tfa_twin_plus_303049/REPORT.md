# TFA Twin Plus 30.3049

## Declarations before testing

The message is a TFA Twin Plus temperature and humidity reading. TX varies
only the logical sensor ID. Fixed channel 2 (two bits MSB first, no offset),
battery OK 1, temperature −12.3 °C and relative humidity 57%. Each call sends
two identical 36-bit rows with one separator and a final pulse. Each burst
is expected to produce **one** reading. The ordered TX expectations follow,
one list per seed, with no time or protocol.

```json
[{"model":"TFA-TwinPlus","id":25,"channel":2,"battery_ok":1,"temperature_C":-12.3,"humidity":57,"mic":"CHECKSUM"}]
[{"model":"TFA-TwinPlus","id":32,"channel":2,"battery_ok":1,"temperature_C":-12.3,"humidity":57,"mic":"CHECKSUM"}]
[{"model":"TFA-TwinPlus","id":23,"channel":2,"battery_ok":1,"temperature_C":-12.3,"humidity":57,"mic":"CHECKSUM"}]
```

RX uses those same keys. `model` identifies the device, `id` is its six-bit
integer ID, `channel` the two-bit channel value, `battery_ok` the inverse of
the low-battery flag (integer 0 or 1), `temperature_C` signed tenths divided
by ten without further rounding, `humidity` integer percent after subtracting
28 and `mic` the verified nibble sum's integrity label. A new burst can report
the same reading again. No deduplication across resets.

## Scope and reproduction

I submit both directions for the full comparison. No subset claim. Independent
judging is **pending** for both. Local evidence cannot establish the required
three official matches and three official rejections in either direction.
I used only the supplied description, timing table, manuals and frozen project
code, offline and alone. I found no missing detail needed to construct the
specified frames. All stimuli here are my own. No decoder or real recordings
were available or used.

Frozen export `2e17f740fb854a58653172cb1c84a499c2916902`, Python 3.12.14,
bundled `mimic.asm` and `mimic.sim.Sim` with the default store and direct
register bus. Fresh chip per exchange. Commands from the export root:

```sh
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
cd verif/heldout/runs5/tfa_twin_plus_303049
python3 --version
python3 -m mimic.asm tfa_twin_plus_303049.pio
python3 -m pytest --version
python3 -u test_tfa_twin_plus_303049.py
```

The pytest probe returned `No module named pytest` on the available Python
installations. No installation attempted. The test file uses pytest-discoverable
`unittest.TestCase` methods and runs the very same tests directly. With pytest
installed the command is `python3 -m pytest -q -s -p no:cacheprovider test_tfa_twin_plus_303049.py`.

Both directions use PIO_COMPAT 0 (MEASURED and INPUT_STAGE clear), divider
INT 1 FRAC 0 on every active SM, INPUT_SYNC_BYPASS 0 (two clocks), no pad
inversions, no loopback. STORE_BANK request and accepted mask 0x0 for both,
all four users in the lower 1,024-word half. No bank changes. Neither direction
uses CRC units, PIN_MATCH A/B, line coding, watchdog, lookup, addressed PIO
reads/writes, four-line FIFO, FIFO join, automatic shifts, or SPI. SYSCFG 0.
No host reads of RXF, reservations or empty FIFO reads. TXLINK carries 32-bit
words between neighbours, four FIFO entries per direction per SM. Instruction
addresses below are zero-based. Only ordinary host calls and elapsed model
clocks in the driver. Tests alone observe the traces.

## Send

The three SHA-256 inputs are UTF-8 `5:tfa_twin_plus_303049:0`,
`5:tfa_twin_plus_303049:1`, `5:tfa_twin_plus_303049:2`. Big-endian digest
modulo 63 plus one gives 25, 32, 23, with no skips. The independent test
writes fields as strings in temporal order. On the chip the earliest bit
occupies bit 0. This makes an OUT of four bits to the right exactly the
individual nibble reversal the brief requires.

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | compose | 26 | Pull ID, signed tenths and integer humidity. Insert channel MSB first between ID pieces. Invert battery OK, insert three zeros, take 12 bits of temperature, add 28 by decrementing the complement, append seven humidity bits and a one. |
| 1 | repeat_sum | 16 | Walk eight nibbles by OSR count, decrement X from all ones once per unit, invert X, forward the saved body and sum twice. |
| 2 | emit_ppm | 30 | Output 32 body bits then only the low four sum bits. TX level distinguishes the two end marks. |
| 3 | unused | 0 | Disabled. |

72 instructions. No store data, pages or streams. Host setup takes 304
clocks (116 writes, one bank read). Only the three logical data writes to
SM0 TXF vary or carry measurement data. Then the host reads IRQ once per
clock until flag 0 is visible, with no writes or feeding during the burst.
The read count equals total clocks minus 304. The flag cannot alter the
timing. SM2 will park low if nobody polls.

At 16,000 Hz all marks take 8 clocks. For body bits the short low takes
28 + 1 + 1 + 2 clocks including the branch back or the two instructions
loading the sum. For check bits it takes 30 + 1 + 1. Ones add 32 clocks.
The separator low takes 28 + 1 + 96 + 1 + 2 = 128. The final low takes
29 + 1 + 768 + 1 + 1 = 800 through the IRQ read, including one parked
clock. Thus each burst has 74 pairs, each with a 500 µs high. Low lengths
are 2,000 / 4,000 µs for 0 / 1, 8,000 µs after the extra mark at pair 37
and 50,000 µs after pair 74 (one-based). Maximum nominal bit rate 400
bit/s for consecutive zeros. No faster TX profile attempted.

Every captured external input is zero. OE is zero until clock index 304,
then exactly 1 throughout, including the last space. Output is low from
reset until the first high. Only pad 0 changes. The test checks each
sample, both copies, all fields, both constants, the sum and each duration
in clocks and by differences of rounded edge times. Setup idle is retained.

| ID | Reversed nibble values in order | Total | Sum mod 16 | First high index | Total clocks | Burst time incl. last low |
|---:|---|---:|---:|---:|---:|---:|
| 25 | 9 5 0 5 8 15 5 13 | 60 | 12 | 597 | 5573 | 311 ms |
| 32 | 0 9 0 5 8 15 5 13 | 55 | 7 | 582 | 5494 | 307 ms |
| 23 | 7 5 0 5 8 15 5 13 | 58 | 10 | 591 | 5631 | 315 ms |

Actual two rows in order for each TX case. The space between strings
denotes the extra separator pair, and the final pair follows the second row.

```text
25 100110100000101000011111101010110011 100110100000101000011111101010110011
32 000010010000101000011111101010111110 000010010000101000011111101010111110
23 111010100000101000011111101010110101 111010100000101000011111101010110101
```

**TX control.** SM1 PC 2 changes `mov x, !null` (0xa02b) to `set x, 0`
(0xe020), so both checksums are one too small modulo 16. The three control
traces have the same first high indices, 5637 / 5430 / 5631 clocks in total
and otherwise valid framing. The identical expected-pair comparison fails
on each. Actual faulty rows:

```text
25 100110100000101000011111101010111101 100110100000101000011111101010111101
32 000010010000101000011111101010110110 000010010000101000011111101010110110
23 111010100000101000011111101010111001 111010100000101000011111101010111001
```

## Receive

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | gaps | 23 | Observe only pad 0. Send 0 or 2 for the two bit values, 1 for a separator, 3 for reset. |
| 1 | collect | 32 | Count 32 data bits and four check bits, require a delimiter, mark short and long rows invalid. Emit a pair including reset status even for a bad row. |
| 2 | verify_sum | 31 | Recompute and compare the low four sum bits. Check length, bits 9–11 zero and bit 31 one. Pass valid bodies, plus a zero token on every reset. |
| 3 | match_rows, page 0 | 13 | Remember the last two valid bodies within a burst. Match a repeat, then request page 1. The checksum is determined uniquely by the body. |
| 3 | fields, page 1 | 31 | Extract channel, ID, battery OK, signed tenths and unbiased humidity, one push each. Suppress additional copies up to the reset token, then request page 0. |

130 instructions across the five programs. Initial live code 99 words,
117 with page 1. Each machine has at most 32. SM3 uses SET base 27 count
5 and full wrap for both pages. A page swap retains the payload in OSR.
Only SM3 shifts IN left. It reorders the two channel bits and combines the
ID pieces, inverts the battery flag and fills above the nine value bits
with ones whenever *any* sign bit is set. Sign extension implements
subtracting 512. It subtracts 28 unconditionally from humidity. The host
only interprets signed store words, scales temperature and names the fields
and protocol. No validity decisions by the host.

At 32,000 Hz (31.25 µs/clock) the nominal mark is 16 clocks, 0 and 1 lows
64 and 128, separator 256, final low 1,600. From the synchronized falling
edge at tick 0, JMP PIN probes at 33,35,…,95, then 99,102,…,192 and then
196,200,…,320. For ordinary marks this splits at the midpoint 3,000 µs
and respects low limits 6,000 and 10,000 µs. A high detected at the end
of a low is also the start of the next pulse. Continuous low past the
last window emits one reset, then waits for a new high. The mark itself
has no separate width test. Very narrow glitches, lows shorter than
the initial wait and ambiguous threshold edges are outside the tested
profile. Nominal peak 400 bit/s. The jitter case includes a 65-clock
symbol (about 492 bit/s instantaneous), not a sustained speed test.

Host setup takes 542 clocks (220 writes, one bank read). It writes the
two padded pages at words 0–63 and loads the initial four instruction
memories directly. Ordinary STREAM_RX from SM3 takes low halves to words
64–1023 inclusive (960 words, exclusive end wraps to 0). One burst uses
five words. Capacity is 192 readings per recording, with no mid-recording
service. No TX stream. One swap each way per reported burst. No bank or
page overlap with data. No output or OE bit ever set during setup,
recording or readout in the local cases.

The bench runs exactly the supplied clock count and then 4,096 more
(128 ms) regardless of the result. First 2,172 silent clocks allow final
low detection, validation, swaps and extraction. Then one STREAM_RX read
for the remaining count, one write to stop the quiescent stream, one
STORE_PTR write to 64 (two clocks), and one STORE_DATA read (two clocks)
per produced word. Pad with two idle clocks per unused slot. Total drain
2,172 + 1 + 1 + 2 + 2 × 960. No read of unwritten data.

### Local observations

Three independently constructed cases, each two copies of the indicated
row with the same separator and end as TX. Recording clocks and total
clocks include the same timing for ordinary and faulty programs.

| ID | Row, first bit at left | Recording | Total |
|---:|---|---:|---:|
| 1 | 100000001000000000000111001110011010 | 9056 | 13694 |
| 46 | 011111010000000000000000111111111110 | 9824 | 14462 |
| 63 | 111101111000111111111000111100110001 | 10720 | 15358 |

Actual good lists in order:

```json
[{"model":"TFA-TwinPlus","id":1,"channel":0,"battery_ok":0,"temperature_C":-51.2,"humidity":0,"mic":"CHECKSUM"}]
[{"model":"TFA-TwinPlus","id":46,"channel":3,"battery_ok":1,"temperature_C":0.0,"humidity":99,"mic":"CHECKSUM"}]
[{"model":"TFA-TwinPlus","id":63,"channel":1,"battery_ok":0,"temperature_C":51.1,"humidity":51,"mic":"CHECKSUM"}]
```

**RX control.** SM3 page 1 PC 11 changes `mov x, !x` (0xa029) to
`mov x, x` (0xa021). Every battery OK value is inverted relative to
the expected answer. The same field comparison fails on all three
unchanged inputs. Actual faulty lists:

```json
[{"model":"TFA-TwinPlus","id":1,"channel":0,"battery_ok":1,"temperature_C":-51.2,"humidity":0,"mic":"CHECKSUM"}]
[{"model":"TFA-TwinPlus","id":46,"channel":3,"battery_ok":0,"temperature_C":0.0,"humidity":99,"mic":"CHECKSUM"}]
[{"model":"TFA-TwinPlus","id":63,"channel":1,"battery_ok":1,"temperature_C":51.1,"humidity":51,"mic":"CHECKSUM"}]
```

The mixed-sign test uses sign group 010, three jittered copies per burst,
two identical bursts, then a distinct two-row burst cut at the end of the
terminal high. The drain completes it. In 36,442 input clocks (41,080 total)
the result was:

```json
[{"model":"TFA-TwinPlus","id":35,"channel":2,"battery_ok":1,"temperature_C":-0.1,"humidity":41,"mic":"CHECKSUM"},{"model":"TFA-TwinPlus","id":35,"channel":2,"battery_ok":1,"temperature_C":-0.1,"humidity":41,"mic":"CHECKSUM"},{"model":"TFA-TwinPlus","id":16,"channel":1,"battery_ok":0,"temperature_C":20.5,"humidity":68,"mic":"CHECKSUM"}]
```

The 85,760-clock rejection sequence (90,398 total) returned `[]` for
bad sums, independently re-summed bad constants, all-zero rows, 25/35/37
bits, distinct rows and isolated singletons. With one bad sum between
two good copies (14,192 clocks, 18,830 total) the result was exactly the
declared ID 25 list above. Separate complete TX-to-RX replays duplicated
each TX clock twice for the RX clock rate. All three good cases reproduced
the declared lists in order and all three faulty TX cases returned `[]`.
Total RX clocks in seed order, good then faulty, were 15784/15912,
15626/15498, 15900/15900.

## Run history and remaining evidence

* First development loopback, ID 25, 5573 TX clocks, 11146 RX input
  clocks and 15784 RX clocks overall, returned `[]` instead of the ID 25
  list. A diagnostic replay confirmed both rows failed the comparison.
  I had read the flags first in the tail word. Right shifting put the
  checksum in bits 0–3, invalid in 4, reset in 5. I corrected SM2 to
  read in this order. The same input passed and is in the regression test.
* First five tests passed in 30.268 s. With all six end-to-end replays
  added, the final suite ran six tests in 40.707 s, all passed. The tests
  check single-instruction mutations and compare complete signals or
  dictionaries, including the mismatches. These are local timings and
  comparisons only.
* No 40 MHz run, independent decoder result, hidden input, RTL, electrical
  or hardware test. No hardware limit claimed. A physical implementation
  needs the store-equipped core, suitable clocking, pull-down, logic-level
  conditioning or demodulated input and a host transport. Check pad timing,
  noise and clock tolerance on hardware. Direct-bus polling and drain costs
  are simulation figures. SPI needs its own time budget for setup and
  readout. The transmitter parks low regardless of host response time.
