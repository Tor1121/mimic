# Esperanza EWS • round 5

## Declaration before simulation

One sensor report per burst. Send six copies of the same row. Channel 3,
72.3 °F (temperature code 1623), 54% humidity and healthy battery (flags
0) are fixed. The three ordered TX expectations, one list per call, are

```json
[{"model":"Esperanza-EWS","id":56,"channel":3,"battery_ok":1,"temperature_F":72.3,"humidity":54,"mic":"CRC"}]
[{"model":"Esperanza-EWS","id":58,"channel":3,"battery_ok":1,"temperature_F":72.3,"humidity":54,"mic":"CRC"}]
[{"model":"Esperanza-EWS","id":49,"channel":3,"battery_ok":1,"temperature_F":72.3,"humidity":54,"mic":"CRC"}]
```

The RX dictionaries use the same keys. `model` names the device, `id` is
its unsigned eight-bit identifier, `channel` is one-based, `battery_ok` is
1 when flag bit 2 is clear and 0 otherwise, `temperature_F` is degrees
Fahrenheit in tenths, `humidity` is integer percent and `mic` names the CRC
integrity check. No extra rounding. Multiple separate bursts give separate
list entries in wire order even for the same reading.

## Scope and reproduction

**TX** — Full profile submitted for independent judging. Three local waveform
matches and three mismatches with the faulty program. External verdict pending.

**RX** — All fields and ordered readings submitted for independent judging.
Three local synthetic recording matches and three mismatches with the faulty
program. External verdict pending. No subset claim, hardware bound or result
for the organiser's decoder or recordings in either direction.

The only reference was BRIEF5.md and the supplied clean Mimic export
`2e17f740fb854a58653172cb1c84a499c2916902`. Both fenced reference SHA-256
values matched. I read the four specified manuals, used the project's
assembler and store-enabled Sim, and worked alone offline. No external
decoder or captures. CPython 3.12.14 on Linux. From `mimic/` the checks are

```sh
d=verif/heldout/runs5/esperanza_ews
PYTHONPATH=sw python3 -B -m mimic.asm "$d/esperanza_ews.pio"
time python3 -B -u "$d/test_esperanza_ews.py"
```

I ran these from the run directory with the absolute `sw` path on PYTHONPATH
and bytecode writing disabled. The complete direct test run took 38.615 s
wall time (38.342 s user, 0.260 s system), exit 0. Overall work was about
eight minutes including inspection and reporting. Both `python3 -m pytest
--version` and `/usr/bin/python3 -m pytest --version` failed with
`No module named pytest`. No installation attempted. The script invokes
the same three plain test functions that pytest collects. With pytest
installed the equivalent command is
`python3 -m pytest -q -s "$d/test_esperanza_ews.py"`.

### Common configuration

A fresh chip per case, register bus (no SPI timing), four machines with
32 words each, store 2,048 × 16. `store_banks()` writes and reads back
**0x0** for both directions. All four selectors use the lower half
(writable mask 0xF). No changes while busy. No pages, addressed store
writes, lookup, TX stream, PIN_MATCH, four-line FIFO, coder, loopback,
watchdog, or FIFO joins. Ordinary 32-bit FIFO words and blocking links.
No host FIFO pop, hence no empty reads or competing reservations.
PIO_COMPAT = 0, including INPUT_STAGE and MEASURED clear. All used
dividers INT 1, FRAC 0. INPUT_SYNC_BYPASS = 0, two synchronizer clocks.
Default polarity, no inversion. Pad 0 high for mark, low for space and
pulled low when released. Only CRC unit 0 is used, with one owner per
fresh chip. CRC_EN goes low between packets. No host CRC result reads.

## TX evidence

The first three decimal SHA-256 inputs `5:esperanza_ews:0`,
`5:esperanza_ews:1`, `5:esperanza_ews:2` give 56, 58, 49 respectively
using big-endian digest modulo 63 plus 1. No duplicates. One row per line,
in the same order, each sent six times.

```text
000011100000100111010101100110001100001110
000011101000100111010101100110001100000111
000011000100100111010101100110001100000001
```

After the 00 prefix the 32 covered bits are 0x38275663, 0x3A275663,
0x31275663. This is ID, 00, channel code 10, digits 7 5 6 from 0x657,
then 6 3 from 0x36. Each digit goes high bit first. Flags 0000. The
zero-seeded polynomial 0x3 gives E, 7, 1 respectively, unchanged by XOR
with the flags. No reflection, padding clocks, inversion or other check.
The independent test computes the remainder by long division by 0x13.

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | pack_fields | 21 | Reorders the five digits and builds the covered word. Pushes six copies to SM1. |
| 1 | frame_bits | 31 | Adds framing and flags. Enables CRC A for exactly 32 one-bit shifts then uses CRC_SEND. Pushes 266 tokens to SM2. |
| 2 | pulse_train | 12 | Sets OE, generates the timed pulses and signals completion. |
| 3 | unused | 0 | Disabled. |

64 instructions on three machines. No store data. At TX_HZ = 4000, a
clock lasts 250 µs. Each token gives a two-clock mark with side-set.
Zero, one and separator have lows of 8, 16 and 28 clocks. The low includes
the next pull. Two separators precede each copy and one follows the last.
This gives 13 separators, 252 data pairs and the extra termination pair.
The final high is followed by 200 low clocks. The PIO holds low thereafter.
Every duration is integral in microseconds and within 1 to 100000 µs.

The test checks all clocks from setup. The input is always zero, OE is
zero for clocks 0–289 then 1 through the end and only pad 0 changes.
First rising edge at index 296. Exact full run-length equality includes
every mark, every data and separator gap and the last 50000 µs. The
table includes the 296 leading clocks in both complete Sim lengths.

| ID | Row ones | Wire µs | Good clocks | Fault clocks | IRQ reads good / fault |
|---:|---:|---:|---:|---:|---:|
| 56 | 18 | 994000 | 4272 | 4128 | 19 / 16 |
| 58 | 19 | 1006000 | 4320 | 4176 | 20 / 17 |
| 49 | 16 | 970000 | 4176 | 4128 | 17 / 16 |

290 setup clocks, 112 writes plus bank readback. This includes 64
instructions, three IMEM pointers, three CRC writes, three initializations
of 12 writes each, the bank write, four TX0 field words (ID, 2, 1623, 54)
and the enable write. Only service is observing IRQ 0. No host action
sets an edge or changes signal timing. The all-zero data duration would be
252 × 10 + 13 × 30 + 202 = 3112 clocks. Six copies add 48 clocks per one
in a row. After six startup clocks and the earliest possible duration,
polls therefore end at 3118 + 48k clocks from enable. The timer raises
its flag on low clock 199 and the direct read sees it on clock 200.
Fastest valid demonstrated burst 970 ms, 252 data bits / 0.970 s =
259.8 bit/s including overhead. Fastest bit cell 2.5 ms (400 bit/s).

**TX control.** SM1 PC 9 changes `set pins, 1` (E001) to `set pins, 0`
(E000). This leaves CRC off during the body and serializes a fresh zero.
The same full comparison failed for each. The resulting rows were

```text
000011100000100111010101100110001100000000
000011101000100111010101100110001100000000
000011000100100111010101100110001100000000
```

Each occurred six times with all other timing and payload checks intact.

**Development failure.** The first ID 56 smoke run was stopped by a
10 s shell timeout. A bounded rerun showed 266 zero symbols, no done
IRQ and SM2 waiting at PC 6 because OUT PC took the high two bits of
low-aligned tokens. SM2 now shifts right. A subsequent ID 56 loopback
through a new Sim returned the declared reading. The completion poll
was then spaced at 48 clocks and bounded to 43 reads. The timeout was
not counted as a control.

## RX evidence

RX_HZ = 40000, or 25 µs per clock. Four machines, 109 instructions.

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | gaps | 23 | Uses pad 0 and signals bit value, row ends and reset via IRQ flags. |
| 1 | rows | 32 | Checks prefix and exact length, drops partial or long rows and gates repeats. |
| 2 | validate | 31 | Checks flags, CRC and reserved bits. Sets IRQ 7 on acceptance. |
| 3 | extract_fields | 23 | Inverts the battery warning, separates ID and channel, restores digit order for temperature and humidity. |

A synchronized falling edge starts gap measurement. The last short and
long samples fall at 120 and 176 clocks (3000 µs midpoint and 4400 µs
limit). A longer space signals a separator. The last separator sample is
at 376 clocks (9400 µs), after which IRQ 7 is cleared for the next burst.
IRQ 4 carries data, 5 denotes a boundary, 0 strobes either event. The
first complete, CRC-valid matching-format row in a burst wins. Remaining
copies are suppressed on chip until reset. This permits recovery from
damaged copies. The six identical copies and empty-row pattern are
enforced by the sender and TX comparison. RX does not require a quorum
or compare the six rows, and uses marks as delimiters without rejecting
off-nominal widths. No claim about decoding arbitrary noise, borderline
edge quantization or a malformed burst with conflicting valid rows.

SM1 sends the high-aligned flags and check digit, then the body, via
TXLINK. SM2 uses CRC parameter A for flags 0 and B for 4, rejecting
other flags. Both have polynomial 0x3 (0x30000000 left-aligned) and
zero initialization. With body remainder R and flags F, stepping the
CRC through the four received bits of R XOR F cancels R and leaves the
remainder of F shifted left four places modulo 0x13. Thus the residues
are 0 and 0xC (0x40 XOR 0x4C = 0x0C). CRC_OK on pin 24 tests this
after 32 + 4 steps. The two zero bits after ID are also checked.
Valid flags and body pass through TXLINK to SM3. No raw symbols reach
the host.

**Traffic and drain.** 458 clocks to arm, 170 writes and one bank
readback. Writes are 109 instructions, four pointers, six CRC writes,
48 initialization writes, bank, RX stream and enable. No host service
during the recording. An ordinary RX stream stores five separate words
per accepted reading at addresses 0 through 1019, capacity 204 readings.
No claim past capacity. These words are battery OK, ID, channel offset,
temperature code and humidity. Host scaling adds one to channel and
subtracts 900 then divides by ten for °F. Fixed drain 3072 clocks
(76.8 ms) after every recording including empty results. Run idle 1024,
read stream remaining once, stop it at quiescence with one write, write
STORE_PTR before reading (two clocks) and read N completed words at
two clocks each. Then idle 2044 − 2N more. No length-dependent choice
of parser or answer. OE and pad output latch remained zero at every
clock, including setup and readout.

**Local synthetic recordings.** One row per distinct reading below.
Each burst has six copies and the full separator and termination profile.
The third recording uses two successive copies of burst C followed by B.
For C only, mark widths cycle over 400 to 600 µs and spaces vary by
−250 to +250 µs as specified in the test.

```text
A 000011100000100111010101100110001100001110
B 001101010100111011000000110000000001001001
C 001000000100001110100001110100011000001100
```

| Recording | Input clocks | Total clocks each | Good match | Fault match |
|---|---:|---:|---|---|
| A | 39760 | 43290 | yes | no |
| B | 38320 | 41850 | yes | no |
| C, C, B | 113972 | 117502 | yes | no |

Good results in order, also the local expectations

```json
[{"model":"Esperanza-EWS","id":56,"channel":3,"battery_ok":1,"temperature_F":72.3,"humidity":54,"mic":"CRC"}]
[{"model":"Esperanza-EWS","id":213,"channel":4,"battery_ok":0,"temperature_F":-12.1,"humidity":0,"mic":"CRC"}]
[{"model":"Esperanza-EWS","id":129,"channel":1,"battery_ok":1,"temperature_F":103.4,"humidity":100,"mic":"CRC"},{"model":"Esperanza-EWS","id":129,"channel":1,"battery_ok":1,"temperature_F":103.4,"humidity":100,"mic":"CRC"},{"model":"Esperanza-EWS","id":213,"channel":4,"battery_ok":0,"temperature_F":-12.1,"humidity":0,"mic":"CRC"}]
```

**RX control.** SM3 PC 1 changes `mov osr, !osr` (A0EF) to
`mov osr, osr` (A0E7). The same ordered comparisons rejected all three
results because every battery value was inverted. Actual control lists

```json
[{"model":"Esperanza-EWS","id":56,"channel":3,"battery_ok":0,"temperature_F":72.3,"humidity":54,"mic":"CRC"}]
[{"model":"Esperanza-EWS","id":213,"channel":4,"battery_ok":1,"temperature_F":-12.1,"humidity":0,"mic":"CRC"}]
[{"model":"Esperanza-EWS","id":129,"channel":1,"battery_ok":0,"temperature_F":103.4,"humidity":100,"mic":"CRC"},{"model":"Esperanza-EWS","id":129,"channel":1,"battery_ok":0,"temperature_F":103.4,"humidity":100,"mic":"CRC"},{"model":"Esperanza-EWS","id":213,"channel":4,"battery_ok":1,"temperature_F":-12.1,"humidity":0,"mic":"CRC"}]
```

An extra recording with wrong prefix, nonzero reserved field, invalid
flags, flipped CRC bit, short row and long row returned `[]` in 44970
total clocks. A flipped CRC followed by five good rows returned
`[{"model":"Esperanza-EWS","id":77,"channel":2,"battery_ok":0,"temperature_F":31.5,"humidity":89,"mic":"CRC"}]`
in 45130 clocks. Fastest observed data cell 2150 µs in C, about 465
bit/s locally. Each C burst lasted 945650 µs, about 266.5 data bit/s
including overhead.

## Physical limits of this evidence

Simulation only. No 40 MHz check, frequency sweep, RTL, SPI or board run.
Real hardware would need stable timing, a pulled-low compatible pad,
a suitable OOK transmitter and demodulated receiver for radio use, and
host access for configuration and retrieval. SPI would change setup,
completion observation and readout latency. The exact final trace length
and fixed readout budget above apply to the direct simulation bus.
