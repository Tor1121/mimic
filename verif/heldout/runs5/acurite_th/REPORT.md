# Acurite temperature and humidity • round 5

## Declaration before testing

One Acurite-609TXC reading per valid 40-bit row, with no deduplication.
TX sends one row, no repeat or intervening separator, with status 2,
−12.3 °C and 54% RH. The only variable is the ID. In seed order, the
entire expected list for each call (omitting only time and protocol) is

```json
[{"model":"Acurite-609TXC","id":26,"battery_ok":1,"status":2,"temperature_C":-12.3,"humidity":54,"mic":"CHECKSUM"}]
[{"model":"Acurite-609TXC","id":11,"battery_ok":1,"status":2,"temperature_C":-12.3,"humidity":54,"mic":"CHECKSUM"}]
[{"model":"Acurite-609TXC","id":10,"battery_ok":1,"status":2,"temperature_C":-12.3,"humidity":54,"mic":"CHECKSUM"}]
```

RX uses these same keys. `model` is the device type, `id` the unsigned
8-bit sensor ID, `status` the entire unsigned 4-bit value, `battery_ok`
the integer inverse of its high bit, `temperature_C` signed degrees Celsius
in tenths (divide by ten, no further rounding), `humidity` integer percent
relative humidity and `mic` the integrity method. The checksum byte is
consumed during verification. No other payload field is specified.

UTF-8 SHA-256 of `5:acurite_th:i`, i = 0, 1, 2, unsigned big-endian
modulo 63 plus 1 yields 26, 11, 10 with no duplicates. −123 encodes as
0xf85. Status occupies the top nibble of byte 1. Each byte travels
MSB first in the order shown. No CRC or parity applies.

| i | ID | Covered bytes | Full sum | Final byte |
|---|---:|---|---:|---|
| 0 | 26 | 1a 2f 85 36 | 260 | 04 |
| 1 | 11 | 0b 2f 85 36 | 245 | f5 |
| 2 | 10 | 0a 2f 85 36 | 244 | f4 |

## Bench and reproducibility

The supplied export identifies Mimic revision
`2e17f740fb854a58653172cb1c84a499c2916902`. I used its assembler,
direct register bus and whole-chip `mimic.sim.Sim` under Python 3.12.14,
offline, alone. Each case starts from reset on a fresh chip. I read
`docs/start-here.md`, `docs/tutorial.md`, `docs/isa.md` and
`docs/registers.md`. The only device reference was BRIEF5.md. The
description suffices for all three sends. No outside decoder, captures
or organiser cases were used.

Commands from the root of the export, with bytecode writing disabled:

```sh
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
cd verif/heldout/runs5/acurite_th
python3 -V
python3 -B -m mimic.asm acurite_th.pio
python3 -B test_acurite_th.py
```

The final direct run took 9.752 s wall time inside the test runner.
All five pytest-style functions passed. An earlier 10.199 s run also
passed with ID 26 after malformed rows. I changed that final valid
row to ID 11 so it is distinct from the damaged ID 26 rows.
`python3 -B -m pytest --version` and `/usr/bin/python3 -B -m pytest --version`
both returned `No module named pytest`. No package was fetched. With
pytest installed, the collection command is
`python3 -B -m pytest -p no:cacheprovider -q -s test_acurite_th.py`.
I did not run pytest itself. No simulation test failed.

Both directions use the store-equipped four-machine chip with 32 slots
per machine and 2,048 × 16 bits of store. `store_banks()` writes and
checks **0x0** (host, TX, RX/lookup and pages all select the lower half).
No store words, STORE_DATA reads, addressed accesses, streams, wide
transfers, lookups or pages are used. The host never reads a linked FIFO.
Both CRC units stay disabled. No PIN_MATCH, coder, watchdog, loopback,
four-line FIFO transfers, FIFO joins or SPI emulation. Each queue has four
32-bit entries. Each active SM has INT 1, FRAC 0, manual shifts, threshold
32 and no automatic transfers. PIO_COMPAT = 0, including INPUT_STAGE and
MEASURED clear. INPUT_SYNC_BYPASS = 0, standard two-clock input
synchronisation. There is no pad inversion. All setup clocks are retained.

## Send — local result

Three complete local matches and three rejected controls. The independent
decoder verdict is pending. No partial claim.

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | compose | 9 | Pack four logical values by shifting left 8, 4, 12, 8 |
| 1 | append_sum | 12 | Forward payload, add bytes and left-align the low sum byte |
| 2 | emit | 24 | Drive pad 0 and signal completion |
| 3 | unused | 0 | Disabled |

Three machines, 45 instructions total. TXLINK carries one word from SM0
to SM1 and two from SM1 to SM2. SM1 starts X at all ones and decrements
once per unit in each byte, using Y as the countdown. Inverting X gives
the full sum. Shifting left 24 keeps exactly the eight required bits.
The calculation overlaps the first 32 bits. For this profile, the sum is at most 297
for any allowed ID. The check word is ready in fewer than 620 ticks,
well before the earliest possible 32-bit boundary at 960 ticks. All three measured boundary spaces are exact.

TX_HZ = 20,000. A mark is 9 SET clocks plus one OUT. For the body the
low time is 16 + 1 + 1 + 2 clocks, with 20 more for a one. The last
two clocks are either a delayed jump or PULL and SET. The checksum
loop uses 18 + 1 + 1 with the same optional 20. Thus every mark is
500 µs and spaces are 1,000 or 2,000 µs. The shortest bit takes 1.5 ms
(666.67 bit/s instantaneous). Each frame ends with another ten clocks
high and exactly 1,000 clocks low. The final low comprises 5 + 1 +
31 × 32 clocks, an IRQ instruction and the first parked clock.
The program stays low indefinitely.

Setup costs 90 writes and one read, including four puts to SM0 for
ID, 2, −123 as a 32-bit word and 54. Every external input is zero.
Zero-based clocks 0–223 have OE off and the pull-down holds low.
OE0 asserts at clock 224 and stays asserted. The first rise is at
240. Every recorded clock was checked against the driven or released
level. There are 41 pairs per case. After enabling, the host leaves
2,200 clocks idle then reads only IRQ until bit 0 is visible. These
reads never control the output. There is no FIFO service in flight.

`wrong=True` changes only SM1 PC 9 from `mov isr, !x` (a0c9) to
`mov isr, x` (a0c1). This complements the transmitted checksum.
All other fields and timing checks stay the same. Each good frame
decodes locally to its exact declared list above. Each faulty frame
decodes to `[]` because the sum fails.

| ID | Good bytes | Clocks / IRQ reads | Faulty bytes | Clocks / IRQ reads |
|---:|---|---|---|---|
| 26 | 1a2f853604 | 2770 / 346 | 1a2f8536fb | 2890 / 466 |
| 11 | 0b2f8536f5 | 2870 / 446 | 0b2f85360a | 2790 / 366 |
| 10 | 0a2f8536f4 | 2830 / 406 | 0a2f85360b | 2790 / 366 |

## Receive — local result

Three complete synthetic matches and three rejected controls. The
independent real-recording verdict is pending. No partial claim.

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | classify | 19 | Detect marks and classify low gaps into 0, 1 or end |
| 1 | frame | 30 | Enforce exactly 32 payload and 8 check bits per row |
| 2 | validate | 30 | Reject zero full sum, wrong check byte and RH above 100 |
| 3 | fields | 21 | Emit ID, status, battery OK, sign-extended temperature and RH |

Four machines, 100 instructions total. TXLINK connects successive stages.
RX_HZ = 40,000, one clock per 25 µs. SM0 waits for a high then a fall.
Relative to the observed fall it tests for a rise at ticks 2, 4, …, 60
and 64, 66, …, 120. The first window gives zero, the second gives one.
I used the midpoint of the two nominal widths (1,500 µs) as the last
zero tick. A gap exceeding 3,000 µs closes the row. The machine then
waits for a fresh high, so a 10,000 µs reset or longer idle also leaves
the next row clean. There is no burst-level state to retain or deduplicate.
Mark width is not a data classifier. Marks must persist through the
short return path to WAIT. No tolerance for arbitrary glitches or exact
agreement at sub-clock threshold boundaries is claimed.

SM1 shifts left into ISR and tests the delimiter flag by shifting OSR
right. A partial row before bit 32 is discarded. After 32 it always
pairs its payload with either a check byte or an impossible all-ones
32-bit sentinel. An extra bit discards through the next delimiter.
SM2 consumes bytes low first, which preserves the sum. It checks the
full sum before masking, compares the companion to the low byte, and
counts down RH against 25 shifted left twice. SM3 only receives valid
rows. It splits fields MSB first, inverts the one battery bit and
extends the sign above the low 11 temperature bits. The host labels
five already separated values and converts signed tenths to °C.

Setup costs 154 writes and one read, 412 clocks. Pad 0 is never
driven. In all cases every OE and output sample was zero. The recording
starts immediately after setup. For each full block of 512 recording
clocks the host idles for 500 and spends 12 clocks on six SM3 RX
status checks, each followed by GET when nonempty or one idle clock.
It runs the remaining recording clocks silently, then exactly **4,096
more clocks** (102.4 ms), eight identical service blocks including
readout. Total FSTAT reads are 6 × (floor(cycles / 512) + 8), plus
five FIFO reads per valid reading. Each direct read takes one clock.
SM3 can stall safely on its fifth word. A final delimiter needs about
125 ticks, addition at most 2 × 1020 plus fixed instruction overhead,
RH at most 101 countdown passes of three clocks, and up to two
service blocks for output. These fit the drain at the stated rate.

`wrong=True` changes only SM3 PC 8 from `mov x, !y` (a02a) to
`mov x, y` (a022). The receiver then reports the low-battery bit as
battery OK. The normal comparison rejects the resulting reading
regardless of battery polarity.

| ID | Synthetic input clocks | Total clocks incl. setup and drain | FSTAT / GET |
|---:|---:|---:|---:|
| 26 | 5060 | 9568 | 102 / 5 |
| 11 | 5260 | 9768 | 108 / 5 |
| 10 | 5180 | 9688 | 108 / 5 |

Each normal result equals the corresponding declared list verbatim.
The faulty outputs, in order, are

```json
[{"model":"Acurite-609TXC","id":26,"battery_ok":0,"status":2,"temperature_C":-12.3,"humidity":54,"mic":"CHECKSUM"}]
[{"model":"Acurite-609TXC","id":11,"battery_ok":0,"status":2,"temperature_C":-12.3,"humidity":54,"mic":"CHECKSUM"}]
[{"model":"Acurite-609TXC","id":10,"battery_ok":0,"status":2,"temperature_C":-12.3,"humidity":54,"mic":"CHECKSUM"}]
```

Additional synthetic recording with variable widths and 4 ms row
separators, ending immediately after the closing mark, used 16,137
input clocks. Shortest demonstrated data interval was 56 ticks
(1.4 ms, about 714.29 bit/s). Messages ff00010000, ff00010000,
00880064ec, 8077ff01f7, ffffff6461 returned

```json
[
 {"model":"Acurite-609TXC","id":255,"battery_ok":1,"status":0,"temperature_C":0.1,"humidity":0,"mic":"CHECKSUM"},
 {"model":"Acurite-609TXC","id":255,"battery_ok":1,"status":0,"temperature_C":0.1,"humidity":0,"mic":"CHECKSUM"},
 {"model":"Acurite-609TXC","id":0,"battery_ok":0,"status":8,"temperature_C":-204.8,"humidity":100,"mic":"CHECKSUM"},
 {"model":"Acurite-609TXC","id":128,"battery_ok":1,"status":7,"temperature_C":204.7,"humidity":1,"mic":"CHECKSUM"},
 {"model":"Acurite-609TXC","id":255,"battery_ok":0,"status":15,"temperature_C":-0.1,"humidity":100,"mic":"CHECKSUM"}
]
```

A 29,400-clock recording contained all-zero bytes, 0130c8655e
(RH 101), 1a2f853605 (bad check), 17-, 32-, 39-, 41- and 80-bit
rows, then 0b2f8536f5. Only the declared ID 11 list was returned.

## Scope

These are local simulation results only. Independent matches and
control rejections remain unjudged in both directions. No hardware
limit is claimed. No 40 MHz, RTL, electrical or SPI check was run.
Real deployment would need a stable clock and suitable integer
dividers, pad 0 with a pull-down, level-compatible sensor or radio
interface and adequate host bandwidth. At 40 MHz, divisors 2000 for
TX and 1000 for RX would give the selected tick rates. A physical
host would need to budget actual SPI transaction times for readout
and completion polling. The direct-bus clock counts do not describe SPI.
