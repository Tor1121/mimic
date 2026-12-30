# Martec-MPLCD • round 5

## Declaration before simulation

Fan command, two identical 22-bit rows, one reading per valid burst.
Only ID varies. Dimmer level 25 (code 17) and medium speed (code 2)
are fixed. In seed order the complete expected TX lists are

```json
[{"model":"Martec-MPLCD","id":2,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
[{"model":"Martec-MPLCD","id":15,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
[{"model":"Martec-MPLCD","id":14,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
```

RX uses these same keys. Model identifies the fan, id is the unsigned
logical four-bit identifier, dimmer is a unitless level (0 off, otherwise
42 minus the code), speed is off/high/medium/low for 0/1/2/3, and mic
names the verified integrity check. No field rounding. These are semantic
key names chosen for the brief. The exact outside JSON spelling is not
specified. A repeat within a burst gives no additional reading. A new
valid burst, even identical, gets another entry in time order.

## Scope and reproducibility

TX and RX are both submitted for the full comparison, with no subset
claim. Each matched three local messages and produced three mismatching
controls. **Independent verdicts pending in both directions.** I had no
outside decoder or real recording. All signals used here are my own.

The supplied archive matched SHA-256
`1ebb5849ee870786c1e72ebf9e359becd849ba5e81e2169f42b71830f03b9d1d`.
I used the supplied export identified by the brief as
`2e17f740fb854a58653172cb1c84a499c2916902`, its Python assembler and
store-equipped Sim, and CPython 3.12.14. No changes to the base.
From the mimic root after placing this directory under verif/heldout/runs5/

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/martec_mplcd
python3 -B -m mimic.asm martec_mplcd.pio
time python3 -B -u -m unittest -v test_martec_mplcd
```

The six tests passed in 21.156 s (21.342 s wall, 21.055 s user,
0.280 s system). Development and local checks took approximately
nine minutes. The test module uses pytest-discoverable unittest cases.
The default and system Python probes both returned
`ModuleNotFoundError: No module named 'pytest'`. I stayed offline and
ran those same cases via unittest. The pytest command for an equipped
environment is `python3 -B -m pytest -p no:cacheprovider -q -s test_martec_mplcd.py`.

## Encoding

The seeds came from UTF-8 `5:martec_mplcd:0`, `5:martec_mplcd:1`,
`5:martec_mplcd:2`, taking big-endian SHA-256 mod 15 plus one.
These give 2, 15 and 14 with no duplicates. Counting in transmission
order, bits 0–3 are 1000. Bits 4–7 are the complement of ID, low
bit first. Bits 8–14 are the dimmer code, 15–16 the speed, 17 zero,
and 18–21 the checksum, all remaining multibit numbers MSB first.
Only bits 1–16 enter the sum. Reject zero across all 16. Add the four
consecutive big-endian nibbles and take the low four bits. No parity or
CRC. Each row below was observed twice, with exactly the same bits.

| ID | Covered nibbles in decimal | Sum mod 16 | TX row | TX faulty row |
|---:|---|---:|---|---|
| 2 | 1 + 6 + 4 + 6 | 1 | `1000101100100011000001` | `1000101100100011000000` |
| 15 | 0 + 0 + 4 + 6 | 10 | `1000000000100011001010` | `1000000000100011001001` |
| 14 | 1 + 0 + 4 + 6 | 11 | `1000100000100011001011` | `1000100000100011001010` |

## Shared setup

Fresh Sim for every case. Each chip has four 32-instruction machines
and 2,048 16-bit store words. Both configurations call store_banks()
and check accepted STORE_BANK = 0x00. No store words used, STORE_PTR
or STORE_DATA accesses, streams, addressed reads/writes, lookup or page
requests. No CRC attachment or ownership, PIN_MATCH, coder, loopback,
FIFO joining, four-line transfers, autopull or autopush. PIO_COMPAT =
0x00 including MEASURED and INPUT_STAGE clear. INPUT_SYNC_BYPASS =
0x0000, normal two-clock synchronizer. Active dividers INT 1 FRAC 0.
Left shifts both ways with threshold 32 except SM1 OUT threshold 17
for the checksum loop. Ordinary four-word FIFOs and 32-bit transfers.
TXLINK feeds SM1 from SM0 and SM2 from SM1. The host only reads the
unlinked SM2 output on reception. No competing reads or reservations.

## TX evidence

TX_HZ = 250000. SM0 build_fields 18 words, SM1 append_sum 22,
SM2 emit_pwm 31, SM3 disabled. Total 71. The host writes three
logical field words (ID, 17, 2) to SM0 before synchronized enable.
SM0 makes the prefix, complements and reverses ID, inserts the fields
and zero, then sends the 18 bits left aligned. SM1 retains a copy,
skips one bit and subtracts each nibble from an accumulator initially
all ones by counting down. Its complement is the sum. Only the low
nibble is appended. The count ends at OSR position 17. SM0 raises
IRQ0 after a fixed wait of 256 loop ticks, comfortably beyond even
four nibbles of 15 at two ticks per decrement plus loop overhead.
SM1 waits for this release and passes the complete row to SM2.

SM2 drives pad 0 high for marks, low for spaces, and repeats from
its own ISR. One tick is 4 µs. The short high takes 8 + 1 + 2×32 =
73 ticks, the long high 1 + 1 + 5×32 = 162. The ordinary spaces
include two ticks for low and branch, a delayed SET, counted hold,
return jump and next OUT and branch. That gives 2 + 4 + 64 + 3 =
73 or 2 + 2 + 155 + 3 = 162. Each zero is 648/292 µs, each one
292/648 µs. The separator takes 4 + 5 + 23×32 + 1 + 4 = 750 ticks
(3000 µs). Both terminal lows replace their ordinary spaces.

The host performs 115 writes (1 bank, 3 program pointers, 71 program
words, 36 init writes, 3 FIFO writes, 1 enable) and one bank read
in 301 setup clocks. No subsequent service or timed host change.
SM1 inserts 178 extra pre-transmission ticks when the check ends in
one, balancing two marks that are each 89 ticks shorter. Thus the
fixed simulation horizon provides exactly 12,500 final low clocks
(50000 µs) in every case. SM2 remains low.

Local tests check every clock including setup. All external inputs
were zero. OE was zero through index 300, then exactly 1 until the
end, with no high while released. Pad 0 is pulled low when released.
All other outputs stayed low. Each trace has 24,028 clocks (96.112 ms),
44 pairs, first high indices 762, 584, 762 in seed order and last
fall at index 11528. The controls start at 584, 762, 584. Every edge
is on an integral microsecond. Each valid trace gives the declared
list for that seed.

TX wrong changes only append_sum PC 3 from `mov y, !null` (0xa04b)
to `mov y, null` (0xa043). It yields sum minus one mod 16.
The same trace reader checked every duration and returned `[]`, `[]`,
`[]` for the three checksum failures. The traces completed normally.

## RX evidence

RX_HZ = 200000. SM0 sample_pwm 24 words, SM1 validate 29,
SM2 unpack_fields 28, SM3 burst_reset 3. Total 84. Setup on low
idle takes 373 clocks including three warmup clocks. There are
140 writes (1 bank, 4 pointers, 84 instructions, 48 init writes,
2 exact watchdog limits, 1 enable) and one bank read. No pad is
driven in setup, reception or drain. Tests compare the complete
input trace with each synthetic stimulus and both OE and output
with zero. The driver only uses Sim.run and public host calls.

SM0 uses a 5 µs tick and an 81-tick stall watchdog. After the
observed rise, WAIT for low runs at offsets 14 through 94. A fall
by 470 µs (the midpoint) selects one. Timeout takes the long path
and waits for the fall to insert zero. From a detected fall the
first rising-edge wait spans offsets 5–85 and the second 90–170.
Continued low past 850 µs ends the row. X begins at 21, decrements
on every bit and must be all ones at the gap. Excess bits keep
decrementing across wrap. Only a complete 22-bit row goes onward.
SM1 checks the preamble, nonempty sum input, fixed zero and exact
checksum with the same countdown arithmetic, then checks IRQ4 via
input 20. SM2 accepts dimmer 0 or 1–41, computes the logical level
by subtraction, reverses and complements the ID, separates speed
and emits three FIFO words in speed, ID, level order. It sets IRQ4
to suppress further rows in that burst. SM3 clears it after 2400
stalled ticks waiting for high, i.e. when low exceeds 12000 µs.
A later burst can carry the same message. One valid row suffices.
The brief specifies two rows for sending and one reading per valid
burst, with no mandatory RX repeat count.

During the supplied cycles the direct host checks rx_empty(2)
once per full 1024 clocks, using one more clock for get(2) or idle.
After any remaining clocks, drain is fixed at 4096 clocks (20.48 ms),
4088 silent plus four two-clock read slots. No empty get. Every
complete reading costs three data reads. No wire timing, bit recovery,
field slicing, checksum or deduplication by the host. It only groups
the already extracted values and labels the speed, device and check.
The three nominal local inputs lasted 18612, 18756, 18612 clocks
respectively (each row's cumulative edges rounded to nearest 5 µs).
Each used 22 status and 3 data reads, and gave the corresponding
declared list above. Total RX traces including setup and drain were
23081, 23225, 23081 clocks.

RX wrong changes only unpack_fields PC 23 from `mov osr, !x`
(0xa0e9) to `mov osr, x` (0xa0e1). Every four-bit ID becomes its
complement, so identical inputs and comparisons gave these mismatches

```json
[{"model":"Martec-MPLCD","id":13,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
[{"model":"Martec-MPLCD","id":0,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
[{"model":"Martec-MPLCD","id":1,"dimmer":25,"speed":"medium","mic":"CHECKSUM"}]
```

Additional local RX checks passed for ±75 µs alternating mark skew,
all speeds, levels 0, 1, 7 and 41, repeated independent bursts and
a recording ending at the final fall. The five ordered (ID, level,
speed code) triples were (1,0,0), (1,0,0), (8,1,1), (10,41,3),
(3,7,2). The threshold test exercised 850/855 and 12000/12005 µs
and returned IDs 14 then 2. Bad preamble, fixed bit, empty coverage,
checksum, first/last covered nibble and 21/23-bit rows produced no
extra reports. A valid repeated row after a corrupt row gave ID 15 once.

## Development failures and limits

* The first TX probe, all three IDs, gave 12,501 terminal low clocks
  (50004 µs) in 24,029 clocks. I corrected the fixed simulation
  horizon by one clock. The pad program and profile were unchanged.
* The first ID 2 receive probe gave
  `[{'model': 'Martec-MPLCD', 'id': 2, 'dimmer': 25, 'speed': 'off', 'mic': 'CHECKSUM'}]`.
  Its control gave
  `[{'model': 'Martec-MPLCD', 'id': 13, 'dimmer': 25, 'speed': 'off', 'mic': 'CHECKSUM'}]`.
  The extraction had skipped too few bits. Adding OUT NULL, 7 before
  the speed extraction fixed it. The first five-test suite passed
  in 20.142 s. I then replaced the short-mark polling loop with the
  two-stage watchdog above to remove falling-edge polling uncertainty,
  added the threshold test and reran the suite.
* Fastest demonstrated nominal in-row rate in each direction is
  1 / 940 µs ≈ 1063.83 bits/s. No frequency sweep, 40 MHz check,
  RTL, SPI-throughput, RF or real hardware test. The 5 µs RX grid,
  watchdog recovery instructions and synthetic skew checks do not
  establish arbitrary noise or near-midpoint tolerance. No additional
  analog tolerance limits are specified. Hardware would need compatible
  pad levels, pull-down, stable timing, an OOK transmitter and demodulated
  receiver for radio use, and a host able to load and drain the part.
  The two-clock host slots describe the direct simulation bus. A physical
  SPI host needs its own transfer budget and buffering.
