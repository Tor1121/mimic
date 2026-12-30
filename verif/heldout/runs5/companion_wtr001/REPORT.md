# Companion-WTR001 · round 5

## Declarations before simulation

Companion temperature burst. Only temperature varies. No other independent fields.
Each listed row occurs five times, bracketed and separated by sync (six syncs).
Each burst reports once. Keys are model (device name), mic (integrity method)
and temperature_C (degrees Celsius, exact decimal tenths, no rounding).

| i | Input °C | Row in time order | Entire expected list |
|---|---|---|---|
| 0 | 26 | 01010000110010 | `[{"model":"Companion-WTR001","temperature_C":26.0,"mic":"PARITY"}]` |
| 1 | 17 | 01010011010101 | `[{"model":"Companion-WTR001","temperature_C":17.0,"mic":"PARITY"}]` |
| 2 | 8 | 01010011100000 | `[{"model":"Companion-WTR001","temperature_C":8.0,"mic":"PARITY"}]` |

## Scope and reproducibility

Both directions are submitted for full comparison. Local tests pass for the
complete profile. Independent verdicts pending. No subset claim or hardware
limit claim. The organiser's decoder and three real recordings were unavailable
by design. Local rejections below describe the comparison in the tests only.

Used only the supplied export, base `2e17f740fb854a58653172cb1c84a499c2916902`,
including its assembler and store-enabled Sim. Read the four specified manuals.
Python 3.12.14, direct register bus, fresh four-machine chip per case. Worked
alone offline. Verified the input ZIP with `sha256sum` and unpacked it with
`python3 -m zipfile -e`. Hashing each fenced reference block including its
last LF with Python hashlib matched both hashes in BRIEF5.md. No missing
detail prevented construction of a complete message.

Commands from the export root, with the first four lines also setting up the
environment for the optional pytest invocation.

```sh
cd verif/heldout/runs5/companion_wtr001
export PYTHONPATH=../../../../sw
export PYTHONDONTWRITEBYTECODE=1
python3 -m mimic.asm companion_wtr001.pio
python3 -u test_companion_wtr001.py
# Where pytest is installed
python3 -m pytest -p no:cacheprovider -q test_companion_wtr001.py
```

Tooling failure retained. Both `python3 -m pytest --version` and
`/usr/bin/python3 -m pytest --version` reported `No module named pytest`.
No package installation. Ran all seven pytest functions directly with assertions
enabled. No failed waveform, field or rejection tests. Initial six-function
run took 38.99 s. Added a gap/reset test and ran the complete file again.

Seed bytes are UTF-8. For each string below, take its SHA-256 as a big-endian
integer, reduce modulo 31 and add 5. There were no duplicates.

```text
5:companion_wtr001:0  28ca68e74f56a51d5a86892d0ef13d85b2f68fce4d77ee9c23607aa0a9b8b4b4  26
5:companion_wtr001:1  5ba7627c1fc0c277c4b4b8313217a688c21333a70327b34d8786a56ade070b79  17
5:companion_wtr001:2  5e3f63447b0baba2cb88a936b5ded390cbbb62724baca3e42183928ea772f6b7   8
```

## Send

TX_HZ = 250000 Hz. SM0 pack_row uses 32 words at divider 1, SM1 pwm
15 at divider 61, both FRAC 0. SM2 and SM3 disabled. TXLINK 0 to 1.
Two unjoined 4-word FIFOs per machine. STORE_BANK accepted 0x00, no
store words, pages, streams, look-up or addressed writes. Host setup takes
210 clocks, 80 register writes and one bank read, including 47 IMEM_DATA
writes and two TX FIFO writes to SM0 (tenths digit and floor in signed °C).
The enable write starts both dividers together. No host activity thereafter.

SM0 increments the digit by 10 and the whole part by 41 via complement
and decrement. Right IN packs d0..d4, a zero and whole bits 4,5,0,1,2,3,6.
For the three inputs the digit code is always 10, whole codes 67, 58, 49.
The chip replays those 13 bits by single-bit OUTs into CRC unit 0, set A,
width 1, polynomial 1 (x + 1), initial 1. Its top bit on input 25 is
1 XOR all 13 data bits. SM0 appends that bit to ensure odd parity and
pushes the 14-bit word. No additional checksum. The control changes
pack_row PC 26 from `mov x, pins side 0` (0xb020) to
`mov x, !pins side 0` (0xb028), complementing only the parity bit in
the transmitted row. All five rows then have even parity.

SM1 sets the output direction itself, retains the row in ISR and reloads
OSR for each copy. The pull threshold is 14, with autopull off.
At 244 µs per tick the bit paths take 3 high + 9 low for zero and
9 high + 3 low for one. Sync takes 6 high + 6 low. In µs the whole burst is

```text
(1464,1464) + 4 × [row, (1464,1464)] + row + (1464,50000)
row = 14 successive pairs, 0 -> (732,2196), 1 -> (2196,732)
```

All six runs retain 68342 clocks. All external inputs zero. Pad 0 alone
driven starting at zero-based clock 210, initially low, with first mark
at 576. The last sync falls at 55842. SM1 parks low, still enabled, for
the remaining 12500 clocks. Tests check the full OE and output vectors,
all 76 pairs including every space, separators and repeat positions,
constant, field order, ranges and parity. Every edge falls on a whole µs.
In each control the physical profile still passes and parity fails.

## Receive

RX_HZ = 50000 Hz. All four dividers INT 1, FRAC 0. Arm during low idle.
Pad 0 input only, no pad output or OE activity including setup and drain.
SM0 classify uses 32 instructions. SM1 and SM2 each load 30 instructions
of candidate. SM3 starts with 16 instructions of decide. TXLINK connects
0 to 1 to 2 to 3, with unjoined 4-word FIFOs.

SM0 waits for each rise and polls for a fall. The last early and middle
checks are at +55 and +92 clocks, near the midpoints between the three
nominal widths. Low by 1100 µs means zero, low only by 1840 µs means
sync, otherwise one after the fall. Low intervals separate marks. The
stall watchdog counts 192 waiting ticks including the firing tick. With
about eight ticks to reach WAIT after a fall, one expiration acts as a
4000 µs separator, two as an 8000 µs burst reset. Polling every three
ticks and different dispatch paths give several clocks of uncertainty at
these boundaries. The demodulator uses mark widths and low timeouts.
It does not independently validate each complementary low or implement
an unspecified noise filter. Timeouts can close a last row without sync.
Only exactly 14 bits reach the vote. An extra leading one distinguishes
even a zero row from reset, and the low bit tags a winning row.

Each voting machine remembers its first distinct row and uses its own
relative IRQ flag (1, 2, 3) for a second sighting. It recognizes a third
even with intervening mismatches. SM1 and SM2 pass mismatches downstream
and propagate a certified winner. With five rows at most two can differ
from a triple, so the winning row is among the first three distinct rows.
The comparison includes parity. One winner per burst, rearmed by reset.
The argument covers the specified five copies. No guarantee for arbitrarily
many different rows or several competing triples in a single burst.

SM3 changes pages via SET at base 27, count 5. Bank 0 words 0..159
hold five 32-word pages including padding. Page 0 decide (16), 1 validate
(25), 2 ranges (28), 3 scale (18), 4 drain (5). Page 1 checks CRC unit 0
set A, width 1, polynomial 1, initial 0, residue 1, over all 14 bits.
It checks bit 5 is zero and rearranges the whole bits. Page 2 accepts
digit 10..19 and whole 11..111, subtracting 10 and 11 respectively.
Page 3 pushes ten times the whole remainder plus the digit remainder.
Page 4 waits for reset. The control changes ranges PC 12 from
`set y, 10` (0xe04a) to `set y, 9` (0xe049). This subtracts one
less, raising the result by 1 °C, or rejecting whole code 111 as out of
range. Same signal, parity, vote and external comparison in both runs.

Arm takes 790 clocks including eight silent clocks. 333 writes and two
bank reads, including 108 IMEM_DATA writes and five STORE_PTR writes
followed by 32 STORE_DATA writes apiece. STORE_BANK accepted 0x00 during
page setup then 0x05 before the stream (host and RX in bank 1, TX and
pages in bank 0). No bank changes while busy. Ordinary RX stream from
SM3 to bank 1 addresses 0..1022, capacity 1023 decoded readings. No TX
stream, look-up or addressed writes. No host service during the recording.
The host runs exactly the supplied cycles, then a fixed 6145 clocks.
After 4096 quiet clocks for timeout, page loads, scaling and stream writes,
one STREAM_RX read gives the committed count via stream_left. No further
push is due at this point. STORE_PTR write takes two clocks, then N
STORE_DATA reads take 2N clocks. Padding takes 2(1023 − N) clocks.
Only written words are read. No FIFO reads or reservations. Host conversion
of each separate scalar is (word − 300) / 10 °C.

## Local evidence

Final run, verbatim. True selects the faulty program. RX counts are the
stimulus lengths in clocks, excluding arm and drain.

```text
test_seed_inputs passed
TX 26 False 01010000110010 [{'model': 'Companion-WTR001', 'temperature_C': 26.0, 'mic': 'PARITY'}]
TX 17 False 01010011010101 [{'model': 'Companion-WTR001', 'temperature_C': 17.0, 'mic': 'PARITY'}]
TX 8 False 01010011100000 [{'model': 'Companion-WTR001', 'temperature_C': 8.0, 'mic': 'PARITY'}]
TX 26 True 01010000110011 []
TX 17 True 01010011010100 []
TX 8 True 01010011100001 []
test_send passed
RX 26 False 13553 [{'model': 'Companion-WTR001', 'temperature_C': 26.0, 'mic': 'PARITY'}]
RX 17 False 13553 [{'model': 'Companion-WTR001', 'temperature_C': 17.0, 'mic': 'PARITY'}]
RX 8 False 13553 [{'model': 'Companion-WTR001', 'temperature_C': 8.0, 'mic': 'PARITY'}]
RX 26 True 13553 [{'model': 'Companion-WTR001', 'temperature_C': 27.0, 'mic': 'PARITY'}]
RX 17 True 13553 [{'model': 'Companion-WTR001', 'temperature_C': 18.0, 'mic': 'PARITY'}]
RX 8 True 13553 [{'model': 'Companion-WTR001', 'temperature_C': 9.0, 'mic': 'PARITY'}]
test_receive passed
test_vote_and_rearm passed
test_limits_and_fraction passed
test_gaps_and_drain passed
test_rejection passed
elapsed 44.57 s
```

All RX stimuli came from local messages with cumulative edges rounded
to the nearest clock. Additional tests returned [8.0, 8.0, 17.0] °C
with up to ±180 µs mark variation and nonconsecutive matches, and
[−30.0, −0.1, 0.5, 70.9] °C for endpoint and fractional cases.
Gaps inside rows broke them. Two copies plus one across an 8400 µs
reset gave no reading. Across 7600 µs they gave 26.0 °C even with the
recording ending immediately after the last mark. Bad parity, wrong row
lengths, a nonzero fixed bit, out-of-range codes and insufficient repeats
gave no readings.

## Shared settings and limits

Both directions keep reset PIO_COMPAT = 0, INPUT_STAGE and MEASURED off,
INPUT_SYNC_BYPASS = 0 (two-stage synchroniser), loopback off. SM init
restarts each machine and divider. No coder, PIN_MATCH, PIN_MATCH_B,
four-line FIFO transactions or auxiliary CRC. Single CRC owner per
fresh chip, CRC_EN dropped after use, no handoff. All clock counts
include direct-bus setup. Neither case uses SPI timing in simulation.

Fastest demonstrated nominal rate in each direction is one symbol per
2928 µs (341.53 symbols/s), with 732 µs shortest nominal interval.
No speed sweep or 40 MHz run. About eight minutes elapsed from unpacking
through reporting. No synthesis, RTL changes, external decoding or
hardware test. A board would need a stable clock with suitable dividers,
a compatible logic-level demodulated input or keyed transmitter, low
pull-down on pad 0, and SPI setup/readout with time allowed for real
transactions. Check electrical levels, RF front end, timing margins,
noise and rearming on hardware before use.
