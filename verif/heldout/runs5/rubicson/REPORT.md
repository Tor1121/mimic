# Rubicson temperature · round 5

## Declaration before simulation

One burst per seed, one result per burst, in the order below. The twelve
wire rows are copies, with eleven separators. No other message types.
The Python and JSON conventions in both directions are the same. The
model names the device, mic names the integrity check, id is the unsigned
transmitter ID, channel is one-based, battery_ok is 1 for OK and 0 for low,
temperature_C is the signed Celsius reading in tenths divided by ten.
There is no additional rounding. Constant bits and the numeric CRC are
wire checks, not separate payload fields. No time or protocol keys.

```json
[
  {"model":"Rubicson-Temperature","id":1,"channel":3,"battery_ok":1,"temperature_C":21.5,"mic":"CRC"},
  {"model":"Rubicson-Temperature","id":41,"channel":3,"battery_ok":1,"temperature_C":21.5,"mic":"CRC"},
  {"model":"Rubicson-Temperature","id":48,"channel":3,"battery_ok":1,"temperature_C":21.5,"mic":"CRC"}
]
```

## Scope and reproducibility

I submit both directions for full independent comparison. Neither is a
judged success yet. There is no partial claim or hardware-limit claim.
All comparisons below are local, against my own signals and expected
fields. No external decoder, generator, recordings or other submissions
were used. The supplied description and timing blocks, encoded with the
final LF, matched both SHA-256 digests in BRIEF5.md. I found the information
needed to construct complete messages in both directions.

I used the supplied Mimic export at the stated base
`2e17f740fb854a58653172cb1c84a499c2916902`, CPython 3.12.14,
`mimic.asm`, and `mimic.sim.Sim` with store enabled, four machines,
32 slots each and the direct StoreBus. Every case, including a control,
gets a fresh chip. To reproduce from the root of that export, put this
directory under `verif/heldout/runs5/` and run

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$PWD/sw
cd verif/heldout/runs5/rubicson
python3 -m mimic.asm rubicson.pio
python3 -u test_rubicson.py
```

The tests are unittest cases discoverable by pytest. On a system with
pytest the equivalent command is
`python3 -m pytest -p no:cacheprovider -q -s test_rubicson.py`.
Here `python3 -m pytest --version` and `/usr/bin/python3 -m pytest --version`
both reported `No module named pytest` (the latter interpreter was 3.13.5).
I ran the tests directly without installing anything. My first assembly
reported `rubicson.pio: program 'payload' has 33 instructions; the maximum is 32`.
I folded CRC disable into the discard PULL and removed the redundant ISR
clear. The next boundary clears ISR. No chip or assembler change.

Both directions use divider INT 1, FRAC 0 on every active SM,
PIO_COMPAT 0 (including INPUT_STAGE and MEASURED off), input synchroniser
bypass mask 0, two synchroniser clocks, no inversion, loopback, special
coder, edge sync, watchdog, PIN_MATCH, four-line FIFO mode or SPI.
All FIFO transfers are 32 bits, manual PUSH/PULL, no autopush/autopull.
CRC unit 0, parameter A, belongs only to SM1. Polynomial 0x31 and
initial 0x6C are left aligned (0x31000000, 0x6C000000), USE_INIT set,
no reflection, inversion, appended clocks beyond the specified calculation,
or final XOR. CRC_EN goes low between rows. No ownership handoffs.

## Send

The independent fields were fixed above. Hashing the unpadded UTF-8
strings `5:rubicson:0`, `5:rubicson:1`, `5:rubicson:2` with SHA-256,
interpreting each digest big endian, reducing modulo 63 and adding 1
gave 1, 41, 48. No duplicates were skipped.

SM0 uses 20 instructions (compose), SM1 uses 30 (emit). SM2 and SM3
stay disabled. The accepted STORE_BANK mask is 0. No store data, pages,
streams, look-ups or addressed writes. SM0 pulls four words, the ID, 1,
3 and 215. It shifts in 8 ID bits, battery OK, a zero, the decremented
two-bit channel, 12 temperature bits, F and four calculation zeros.
It pushes this word twelve times through TXLINK. SM1 pulls each word
and shifts left, MSB first. The first 28 single-bit OUTs determine the
gaps and step CRC. Four OUT NULLs step CRC without making pulses.
Eight OUTs in CRC_SEND mode use the register from the top down. The
FIFO level check after these bits distinguishes another copy from the
end. SM0 fills ahead, with ordinary backpressure, well before that check.

TX_HZ is 16,000. The pad is pulled low before enable, then actively
driven throughout the burst and final idle. All samples on every
external input were zero. In every local trace OE first became 1 at
zero-based clock 225 and the first high was at 255. No other pad was
asserted. Every mark lasted 8 clocks (500 µs). Body lows cost 9 + 1 + 6
clocks, check lows 12 + 1 + 3, with an extra 16 clocks for a one.
The last iteration in each loop spends the same time changing modes.
Thus the data spaces were 16 or 32 clocks (1000 or 2000 µs). Each of
eleven intervening separator lows cost 48 + 13 + 3 = 64 clocks (4000 µs).
The last data gap led directly to a final high and 800 low clocks
(50000 µs). The local checker walked every sample, checked every
rounded edge difference, all 444 pairs, equality of all twelve rows,
field order, constants and an independent bytewise CRC.

| ID | Good 36 bits × 12 (hex) | Good clocks | Wrong 36 bits × 12 | Wrong clocks | Local good / wrong |
|---:|---|---:|---|---:|---|
| 1 | 01A0D7F5D | 15679 | 01A0D7FB6 | 15679 | declared reading / [] |
| 41 | 29A0D7F31 | 15679 | 29A0D7F80 | 15295 | declared reading / [] |
| 48 | 30A0D7F8E | 15679 | 30A0D7F47 | 15679 | declared reading / [] |

The wrong program changes emit PC 7 from `out null, 1 side 0` (6061)
to `nop side 0` (a042). The CRC gets only three zero clocks.
The local comparison rejected all three with the payload, constants
and timing rules unchanged. The good cases took 0.964 s each from
first high through final low, or 0.9799375 s including setup.

Setup through enable took 233 clocks, 90 writes and two reads, including
four FIFO puts. During transmission the host is silent for 9600 clocks,
then reads IRQ once per clock until it sees bit 0 (5048 reads, 4664 for
the shorter ID 41 control). PIO sets that bit on the first clock of
permanent low. The successful read is the second low clock. The bench
records another 798 clocks and returns the intact Sim. No polling action
changes timing or drives the pad. The fastest data symbols demonstrated
are 1500 µs per zero, about 667 symbols/s. Each good row took 72 ms
without its separator, 500 data bits/s.

## Receive

RX_HZ is 40,000. Pad 0 is input only. The observer found all OE and
output samples zero, including setup and drain. An independent callback
supplied only the locally constructed pad data, starting immediately
after arm and returning zero outside it. The tests verified input
history and total clocks after receive. The driver never reads pads,
trace arrays or model state.

| Machine | Resident program at arm | Other pages | Role |
|---|---|---|---|
| 0 | gaps 23 | none | PPM classification, joined eight-word RX FIFO |
| 1 | payload 32 (page 0) | residue 30 (page 1) | length, constants and CRC |
| 2 | count_rows 32 (page 2) | log_row 28 (page 3), winner 13 (page 4) | matching and duplicate suppression |
| 3 | fields 24 | none | field extraction and sign extension |

* SM0 waits for a high, then times from the synchronised falling edge.
  It tests for the next mark through tick 59, then through 119, then
  through 191. These correspond to low durations below 1500, 3000 and
  4800 µs at 25 µs resolution. The respective results are zero, one
  and row boundary. Reaching 192 low clocks gives burst reset without
  waiting for another high. The first boundary is the midpoint of the
  stated short and long gaps. As appropriate to PPM, mark width conveys
  no data. Highs must be long enough to be observed and allow rearming.
  This is a sampled classifier, with no claim about malformed spikes or
  exact analog behaviour at thresholds.
* SM1 receives tokens on TXLINK. It shifts in 28 bits one by one,
  checks the low nibble for F, skips the 12 temperature and two channel
  bits, and requires the next bit to be zero. That one-bit OUT steps
  the CRC with the first calculation zero. Three IN NULLs add the other
  three zeros. A page change preserves the CRC and saved 28 bits. The
  next eight single-bit INs feed the received check byte MSB first.
  A correct byte cancels the current register bit by bit, ending at
  residue zero on pin 24. Early ends discard the row. After the CRC,
  zero, one or two additional bits are ignored, a third discards it.
  Only checked rows and burst reset (word zero) go to SM2 via TXLINK.
* SM2 compares the 28-bit word with all preceding valid rows in the
  burst until two match. Valid checksums are determined by the first
  28 bits so this compares all 36 meaningful bits. F makes zero an
  unambiguous sentinel. IRQ 4 remembers a match in the current scan.
  IRQ 5 suppresses any further reports until reset. The first value
  reaching three wins, including nonconsecutive matches. On reset the
  table is logically emptied, allowing identical bursts in succession.
  At most twelve rows are needed for the profile. No claim is made for
  unbounded candidate counts, pathological input rates or ambiguous
  bursts containing multiple distinct qualifying groups.
* SM2 drops F and sends 24 bits via internal IRQ 2 with IRQ 1 request
  and acknowledgement. SM3 splits out ID, battery, two channel bits
  and signed 12-bit temperature, skipping the reserved zero. It
  sign-extends temperature to 32 bits. The host reads four complete
  field words in order, represents the signed word as a Python integer,
  converts channel code to one-based and tenths to °C, and adds the
  fixed labels. No host filtering, bit recovery, integrity or voting.

### Memory and service

The accepted mask is initially 4 for writing pages and finally 5 for
host and look-up in the upper half. Lower words 0–159 hold five padded
32-word pages. Page requests use SET base 27 count 5. There are no
host page swaps. Only STREAM_RX in word LOOK + WRITES mode runs, on
SM2, left enabled. No linear stream in either direction and no host
STORE_DATA reads. The host initialises upper addresses 1022 and 1023
to zero via STORE_PTR and two writes before enabling look-up.
SM2 scans from 1023 down in pairs, high half first. It writes the
candidate into the sentinel pair and creates a new sentinel just below.
This reserves the upper half for up to 512 pairs, with no wrap required
for twelve rows. The other entries need no initial values. A fresh
twelve-copy run uses only addresses 1018–1023. Scans of the first three
rows make 2, 4 and 4 addressed reads. Two insertions make four writes
each and reset makes two. IRQ 0 holds SM1 until SM2 has finished with
the shared input FIFO, keeping linked words out of look-up replies.

Setup costs 798 clocks, 340 writes and two bank reads. The driver runs
the recording plus exactly 4096 drain clocks (102.4 ms) including all
readout. Each full 256-clock interval contains 254 idle clocks, one
rx_empty(3) read and one get(3) if available, otherwise one idle
clock. The final fraction is silent. Reads of SM3 never contend for
SM2 FIFO words. Only this status and decoded-data service occurs
during the exchange. One reading adds four FIFO reads, with the same
total clocks. No host writes occur during reception.

### Local results

Each of the following three independent messages was sent to the
receiver as twelve copies followed by a real final high and 50000 µs
low. Times include setup and drain in the total column. The fastest
nominal symbols in the tests were 1500 µs, with the third listed
message carrying 36 data bits in 66 ms per row (545.45 bits/s).

| Row (hex) | Input clocks | Total clocks | Status reads | Local good / wrong |
|---|---:|---:|---:|---|
| 01A0D7F5D | 38560 | 43454 | 166 | match / mismatch |
| FC0F85FAE | 40480 | 45374 | 174 | match / mismatch |
| 00B800F5A | 35680 | 40574 | 155 | match / mismatch |

Good returns in order, one list per case

```json
[{"model":"Rubicson-Temperature","id":1,"channel":3,"battery_ok":1,"temperature_C":21.5,"mic":"CRC"}]
[{"model":"Rubicson-Temperature","id":252,"channel":1,"battery_ok":0,"temperature_C":-12.3,"mic":"CRC"}]
[{"model":"Rubicson-Temperature","id":0,"channel":4,"battery_ok":1,"temperature_C":-204.8,"mic":"CRC"}]
```

The wrong program changes fields PC 5 from `mov osr, isr` (a0e6)
to `mov osr, !isr` (a0ee). This complements the payload after
validation. It preserves the count and yields these wrong returns

```json
[{"model":"Rubicson-Temperature","id":254,"channel":2,"battery_ok":0,"temperature_C":-21.6,"mic":"CRC"}]
[{"model":"Rubicson-Temperature","id":3,"channel":4,"battery_ok":1,"temperature_C":12.2,"mic":"CRC"}]
[{"model":"Rubicson-Temperature","id":255,"channel":1,"battery_ok":0,"temperature_C":204.7,"mic":"CRC"}]
```

The same comparison on unchanged input rejected all three. Further
local cases accepted interspersed and jittered copies, 36–38 bits,
an all-zero payload before F, consecutive identical bursts, and a
third match on row twelve followed by another burst after 5025 µs low.
The fixed drain handled a recording ending at the final high.
No reading was returned for silence, two copies, a two-plus-one split,
damaged data, 35 or 39 bits, a bad constant nibble or a nonzero reserved
bit even with recomputed CRC.

## Evidence limits

The preliminary five-test run passed in 34.393 s. After joining SM0's RX
FIFO, aligning service to the start, and adding the late-match and
silence tests, all six test methods passed in 49.650 s wall time on the
local Python bench. No signal comparison failures occurred outside the
deliberate controls. These results do not include an organiser verdict.
The exact external decoder and three hidden recordings remain untested.

No 40 MHz run, maximum-rate sweep, RTL, FPGA, physical or RF test was
performed. A board would need a suitable clock, low bias and logic-level
interface on pad 0, an OOK front end for radio operation, and validated
SPI timing and service capacity. The direct bus read schedule is a
simulation choice. A real host could service complete readings on FIFO
interrupts and leave the final low asserted. Changing the chip clock
would require rechecking divider, page, polling and drain timing.
