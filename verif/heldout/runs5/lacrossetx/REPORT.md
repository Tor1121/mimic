# LaCrosse TX on frozen Mimic

## Declarations before simulation

I fixed type 0 and temperature 24.2 °C for every send. The three digits
are 742 (242 + 500), or 0x742 with five set bits, so parity must be 1.
Both copies have a 30,000 µs trailing space. There are no other independent
fields. My expected readings in transmission order, excluding time and
protocol, are as follows.

ID 35, row 0A04774274D twice

```json
[{"model":"LaCrosse-TX","id":35,"temperature_C":24.2,"mic":"PARITY"},
 {"model":"LaCrosse-TX","id":35,"temperature_C":24.2,"mic":"PARITY"}]
```

ID 27, row 0A03774274C twice

```json
[{"model":"LaCrosse-TX","id":27,"temperature_C":24.2,"mic":"PARITY"},
 {"model":"LaCrosse-TX","id":27,"temperature_C":24.2,"mic":"PARITY"}]
```

ID 53, row 0A06B742743 twice

```json
[{"model":"LaCrosse-TX","id":53,"temperature_C":24.2,"mic":"PARITY"},
 {"model":"LaCrosse-TX","id":53,"temperature_C":24.2,"mic":"PARITY"}]
```

I use the same field names for receive. Each accepted row yields a
dictionary. Model identifies the device, id is the unsigned seven-bit
identifier and mic is the integrity label PARITY. Type 0 gives
temperature_C in degrees Celsius. Type E gives humidity in percent with
one decimal place. Both use LaCrosse-TX. I interpret the 0x0FF omission
as no reading for that sentinel. Type A gives LaCrosse-TX5U with
rain_count in tips and rain_in in inches at 0.0105 per tip. I use exact
integer scaling before division into Python floats, with no further
rounding. The model and measurement keys identify the message type.
The brief gives field meanings but no literal JSON key spelling.

## Scope and method

**Send and receive are both submitted for full independent judging.**
There is no fallback subset or hardware-limit claim. Local results below
are simulations of my own messages. The external decoder comparison,
three real recordings and both sets of official control verdicts await
the organiser.

I used the supplied export identified in BRIEF5.md as
`2e17f740fb854a58653172cb1c84a499c2916902`. I checked the supplied ZIP
digest and verified both fenced reference blocks against their SHA-256
values including the final LF. I read docs/start-here.md, docs/tutorial.md,
docs/isa.md and docs/registers.md. The supplied description gives a
complete message and both integrity rules. I used no device reference
outside the brief.

The tests use the project assembler and a fresh, store-equipped
`mimic.sim.Sim` per case. Each machine has 32 program slots. All active
machines use divider INT 1, FRAC 0. PIO_COMPAT and INPUT_SYNC_BYPASS are
both explicitly zero. The input synchroniser has two clocks of latency.
INPUT_STAGE, MEASURED, loopback, edge sync, coder, both PIN_MATCH units,
SPI and four-line FIFO mode are off. The direct StoreBus accounts for
every setup, status and data access. No forced instructions during an
exchange. No simultaneous CRC owners. CRC unit 0, set A, width one,
polynomial 1, initial value and residue zero, no inversion, computes
even parity by XOR. Unit 1 is unused. There is no additional wire CRC.
Each run deasserts CRC_EN before starting another calculation.

In both directions FIFO links transfer entire 32-bit words between
adjacent machines. FIFOs have their original four-entry depths, with
no joins in operation. The host never reads a linked queue. The store
has two halves of 1,024 16-bit words. Neither direction uses STREAM_TX,
STREAM_RX, look-up, addressed reads or writes by a machine, or host
STORE_DATA reads. No reservation or stream completion is pending.

## Send

I obtained IDs by reducing the complete big-endian SHA-256 digests
modulo 63 and adding 1. No duplicates were encountered.

| UTF-8 input | SHA-256 | ID |
|---|---|---:|
| 5:lacrossetx:0 | 3ec39e8f873792e46a5fbe631ee90bb5ed4b5febeb66aa93efa87148c4486917 | 35 |
| 5:lacrossetx:1 | 188932932fcdeeff1e2f048bd7d7d792da737bf013cb54ea23b65c46e84bbf50 | 27 |
| 5:lacrossetx:2 | 4138815a4a6aaefbea056ebf82c0ae9fd3b00a215cef80fb6bc5ef9d9419e4d2 | 53 |

TX_HZ is 20,000 Hz, or 50 µs per clock. STORE_BANK returned 0x0.
No store words or pages were needed. Three machines use 73 instructions.

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | compose | 29 | Pull ID and BCD temperature separately. Count parity over 12 one-bit OUTs. Build two 20-bit blocks twice. |
| 1 | sum_tx | 17 | Forward left-aligned blocks and sum five nibbles per block. Append the low four sum bits. |
| 2 | pwm | 27 | Shift left, autopull at 20, emit 44 marks per row on pad 0 and generate both spaces. |

The host writes just ID and the fixed field 0x742 to TXF0 once. SM0
appends 0A (8 bits), 0 (4), ID (7) and CRC_BIT (1) in the first block.
The 7-bit ID stays in Y. SM0 builds the next block from the value (12)
and its upper byte (8), saves it in X and retrieves the original digits
for the repeat. IRQ 0 distinguishes the copies. SM1 shifts out right to
count the nibbles. It starts Y at all ones and decrements it once per
unit. Thus ~Y is the sum. IRQ 1 selects the second block. The ten nibbles
include the ID/parity byte and both copies of the high digits. Their sums
in order are 45, 44 and 51, yielding D, C and 3. A final 16-bit discard
after the checksum empties the last 20-bit container.

SM2 counts from 43 through 0. High takes 10 + 1 clocks for a one and
17 more for a zero. Within a row the low SET, counter branch and OUT
take 18 + 1 + 1 clocks. After the last bit the first 22 low clocks
include the way out of the loop, the discard and the IRQ 2 test. On
the first copy the remainder takes 1 + 3 + 19×30 + 1 + 3 = 578 clocks.
On the second, 6 + 19×30 puts IRQ 3 at low clock index 598. The direct
read sees it on index 599. The machine holds low indefinitely.

Setup takes 319 clocks through enable, with 121 register writes and
one bank read. The host then reads IRQ on each direct-bus clock,
4,820 reads on each good transmission. It only observes completion.
No host access determines an edge. The model retains all setup and
idle samples. The first 319 clocks have OE zero and external low.
OE becomes 1 on clock index 319, stays 1, and only pad 0 changes.
First rising edge is at 367. All external inputs stay zero throughout.

**Local TX result.** Three matches and three rejected controls. Every
trace had 88 high/low pairs. Every mark was 11 or 28 clocks (550 or
1,400 µs), every ordinary space 20 (1,000 µs), and both row-ending
spaces 600 (30,000 µs). Each good row has 18 ones and takes 119,300 µs
including its trailing space. This gives 368.82 wire bits/s including
both spaces, with a shortest bit of 1,550 µs (645.16 bits/s locally).

With wrong=True only SM0 instruction 14 changes from `in pins, 1`
(0x4001) to `in null, 1` (0x4061). The checksum follows the damaged
parity. All other checks, inputs and timing rules stay in place. The
independent pin comparison decodes all fields and validates the sum,
then omits both rows for odd parity. These are the complete local
wire messages in hexadecimal, first nibble first.

| ID | Control | Complete clocks | Row 1 | Row 2 | Readings |
|---:|---|---:|---|---|---|
| 35 | good | 5139 | 0A04774274D | 0A04774274D | as declared |
| 35 | faulty | 5207 | 0A04674274C | 0A04674274C | [] |
| 27 | good | 5139 | 0A03774274C | 0A03774274C | as declared |
| 27 | faulty | 5139 | 0A03674274B | 0A03674274B | [] |
| 53 | good | 5139 | 0A06B742743 | 0A06B742743 | as declared |
| 53 | faulty | 5207 | 0A06A742742 | 0A06A742742 | [] |

## Receive

RX_HZ is 80,000 Hz, or 12.5 µs per clock. All four machines are used.
The initial load takes 95 instructions. SM3 can replace its 24-word
program with either of two others. All six programs total 130 words.
STORE_BANK returned 0x9 (host and pages upper, streams lower). The host
writes three zero-padded 32-word pages into upper-bank offsets 0 to 95
using STORE_PTR before each page. SM3 SET base 27, count 5, names all
page bits on every request. SM3 wraps at 31 on all pages. No bank
changes or host page loads occur during reception.

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | slice_pwm | 31 | Slice highs and pass only complete 12 + 32 bit rows at a gap. |
| 1 | sum_rx | 23 | Check prefix and modulo-16 sum. Strip prefix and checksum. |
| 2 | verify_rx | 17 | Check even parity over the 13 relevant bits and compare the eight copied bits. |
| 3 | classify, page 0 | 24 | Accept types 0, E or A. Validate every decimal digit for 0/E or extract 12 binary rain bits. |
| 3 | decimal_value, page 1 | 25 | Convert digits into an integer using two multiply-by-ten and add operations. |
| 3 | publish, page 2 | 10 | Push type, seven-bit ID and amount as separate fields. Return to page 0. |

SM0 waits for high on GPIO 0. It checks the synchronised level every
three clocks out to clock 78 (975 µs, the midpoint of 550 and 1,400).
Low by then means one, otherwise zero. Long marks wait for the fall.
An exact watchdog of 235 stalled ticks plus instruction overhead
implements the 3,000 µs gap to within several clocks on ordinary
pulses. OSR state distinguishes the two sections. Y underflows at
completion and any extra rising edge before the gap invalidates that
row. A timeout sends exactly 44 bits onward only in the completed
state. The 8,000 µs reset interval is already beyond the row gap.
There is no burst-level history to reset and no merging or removal
of duplicate rows. The timing table gives no additional pulse
tolerance window. I do not claim the same decisions at ambiguous
thresholds or on arbitrary glitches.

SM1 shifts right and checks 0A explicitly. From the received checksum
it subtracts the type and all seven nibbles above the checksum in the
32-bit tail. The low four bits must then equal 10, the sum of 0 and A.
SM2 shifts left past type and ID, clocks the parity bit and the 12
value bits through CRC-1, tests CRC_OK and compares the two bytes.
SM3 validates decimal digits before conversion, excluding 0x0FF for E.
IRQ 4 counts the conversion passes. Page changes are 0→1→2→0 for
decimal and 0→2→0 for binary. Only complete validated readings reach
the host. The host names fields, converts units and adds model and
integrity labels.

Setup is 614 clocks, including 255 writes, one STORE_BANK read and
three final idle clocks. OE stayed zero for all clocks of every RX
test. The host reserves two clocks per 1,024 recording clocks to read
FSTAT then either get one available RXF3 word or idle one clock. It
never reads an empty queue. A three-word record takes at most 38.4 ms
of periodic service at this cadence. Even 44 short nominal bits with
ordinary 1 ms lows before the last bit already span 67.2 ms before
the separator. The FIFO holds four words. After the exact input
length, the drain is always **3,080 clocks** (38.5 ms). It includes
3,072 silent clocks and four two-clock service slots. This allows
for the gap, arithmetic, page swaps and readout even when the input
ends at the last fall. The final shift, sum and comparison work takes
under 600 clocks including the gap, decimal conversion under 1,300
clocks even for 999, and three uncontended swaps about 300 clocks.
Each main local case used 18 periodic and four final status reads,
with six data reads for a good run and zero for the control.

**Local RX result.** Three matches and three rejected controls.
Only SM1 instruction 4 changes, from `set y, 10` (0xe04a) to
`set y, 11` (0xe04b). This demands a 0B prefix. The identical
comparison against the full readings below yields a mismatch for
each faulty program, which returned [] each time. Each test starts
on a fresh chip. The three independent synthetic recordings use the
nominal pulse table, two copies and 30,000 µs after each.

0A092377370, 0A092377370, no initial idle, 19,088 clocks

```json
[{"model":"LaCrosse-TX","id":73,"temperature_C":-12.3,"mic":"PARITY"},
 {"model":"LaCrosse-TX","id":73,"temperature_C":-12.3,"mic":"PARITY"}]
```

0AEFF615619, 0AEFF615619, 347 idle clocks, 18,755 clocks

```json
[{"model":"LaCrosse-TX","id":127,"humidity":61.5,"mic":"PARITY"},
 {"model":"LaCrosse-TX","id":127,"humidity":61.5,"mic":"PARITY"}]
```

0AA03ABCABD, 0AA03ABCABD, 694 idle clocks, 19,374 clocks

```json
[{"model":"LaCrosse-TX5U","id":1,"rain_count":2748,"rain_in":28.854,"mic":"PARITY"},
 {"model":"LaCrosse-TX5U","id":1,"rain_count":2748,"rain_in":28.854,"mic":"PARITY"}]
```

The mixed test used those three rows once each (up to ±150 µs
mark variation) then 0AA04FFFFF3, 0A00000000A and 0A00499999B.
It returned the corresponding three readings above, then ID 2
with 4,095 tips or 42.9975 inches, ID 0 at −50.0 °C and ID 2 at
49.9 °C. Spaces between rows were 4 ms. The last row ended right
at the fall. The fastest demonstrated full interval here was
6,852 clocks for 0AA04FFFFF3 including the gap, or 513.72 bits/s.

The recovery test rejected 0A092377370 minus its final bit, the
same row with one extra zero, 0B092377371, 0A092377371, 0A093377371,
0A092377471, 0A51212312B, 0A0051A01A5 and 0AEC00FF0F1. A following
0A092377370 still returned the single expected −12.3 °C reading.

## Reproduction, limitations and hardware

Run from the supplied mimic root after extraction.

```sh
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
cd verif/heldout/runs5/lacrossetx
python3 -m mimic.asm lacrossetx.pio
time python3 test_lacrossetx.py
# Equivalent test entry point where pytest is installed
python3 -m pytest -p no:cacheprovider -q -s test_lacrossetx.py
```

I used CPython 3.12.14, unittest from that distribution and the frozen
project's assembler, direct host bus and Sim. The local unittest run
passed all four test methods in 18.532 s (18.726 s wall). The same
methods are pytest-discoverable. Importing pytest raised
`ModuleNotFoundError: No module named 'pytest'`. Both python3 and
/usr/bin/python3 reported `No module named pytest` on a pytest version
check. No packages were fetched. I ran the tests via unittest only.
No local protocol test failed. An initial loopback smoke check for
ID 35 also decoded both copies and dropped the parity mutation with
a store-stream prototype before switching to periodic readout to
avoid a finite recording buffer.

Elapsed work time was approximately nine minutes including reading,
implementation, simulation and packaging.

No 40 MHz, maximum speed, FPGA, RTL, silicon or RF check was made.
The demonstration uses the two specified slow simulation clocks.
A board needs a suitable clock, a pad-0 pull-down, compatible signal
levels and a demodulated OOK input or a keyed transmitter. A physical
host would need to load the programs, meet the FIFO service budget
and observe completion over the real port. Per-clock TX polling is
a direct-bus observation convenience. Slower polling leaves the pad
idle longer after the autonomous final gap. Analog signal quality,
oscillator error, receiver threshold behaviour and real bus timings
remain unverified.
