# Cotech weather · round 5

## Declaration before testing

I target full TX and full RX, separately, subject to independent judging.
One Cotech-367959 weather message per send, no paired copy. Use the
following ordered expected lists, one per seed. These are also my local
loopback expectations, independent of mutation. JSON keys are my declared
mapping to the description. Compare by meaning and unit.

```json
[{"model":"Cotech-367959","id":7,"battery_ok":1,"wind_dir_deg":275,"wind_avg_m_s":3.7,"wind_max_m_s":6.2,"rain_mm":123.4,"temperature_F":68.5,"humidity":57,"light_lux":72931,"uv":4.3,"mic":"CRC"}]
[{"model":"Cotech-367959","id":6,"battery_ok":1,"wind_dir_deg":275,"wind_avg_m_s":3.7,"wind_max_m_s":6.2,"rain_mm":123.4,"temperature_F":68.5,"humidity":57,"light_lux":72931,"uv":4.3,"mic":"CRC"}]
[{"model":"Cotech-367959","id":39,"battery_ok":1,"wind_dir_deg":275,"wind_avg_m_s":3.7,"wind_max_m_s":6.2,"rain_mm":123.4,"temperature_F":68.5,"humidity":57,"light_lux":72931,"uv":4.3,"mic":"CRC"}]
```

The RX API uses this same schema. Model names the device and mic the
validated integrity method. ID is unsigned, battery_ok is 1 for a clear
battery-low bit and 0 for a set bit. Direction is degrees, average and
maximum (gust) are metres per second, cumulative rain is millimetres,
temperature is Fahrenheit, humidity is percent, light is lux and UV is
the index. Tenths fields use division by ten after subtracting 400
for temperature only. No additional rounding. Omit light and UV together
above raw UV 150. Reserved bits are zero on send and carry no reading.

## Scope and reproduction

All claims await independent judging. **TX** has three local complete
waveform matches and three distinct CRC failures under the control.
**RX** has three local complete dictionary matches and three empty
lists under its control. These are local observations only. I have
neither the organiser's decoder nor real recordings. No partial subset
claim and no claim of a hardware limit.

I worked alone from the supplied export at
`2e17f740fb854a58653172cb1c84a499c2916902`. Both reference blocks,
including their last LF, matched the SHA-256 values in BRIEF5.md.
The coding, sync, fields, single-send profile and CRC are sufficient to
construct the message below. No repeat, extra separator, parity,
reflection, final XOR or extra CRC clocks are specified.

Python 3.12.14, Mimic 0.1.0 at that revision, bundled assembler,
`mimic.sim.Sim` with its default store and direct StoreBus. Every case
uses a fresh chip. Commands from the export root:

```sh
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
cd verif/heldout/runs5/cotech_36_7959
python3 --version
python3 -m mimic.asm cotech_36_7959.pio
python3 -u test_cotech_36_7959.py
```

The seven pytest functions also have a standalone entry point. Both
`python3 -m pytest --version` and `/usr/bin/python3 -m pytest --version`
reported `No module named pytest`. There was no pytest executable on
PATH. I installed nothing. With pytest available, run
`python3 -m pytest -p no:cacheprovider -q test_cotech_36_7959.py`.
The standalone run passed all seven tests, in 7.215 s wall time by
perf_counter (TX including controls 1.184 s, RX including its extra
cases 6.031 s). No test failure removed or skipped. The first RX control
tried in development forced the reject branch and returned three empty
lists. The delivered control exercises the unchanged CRC branch by
altering its input instead. The final measurements below use the
delivered programs.

### Shared settings

* Pad 0, positive logic, external low while released. No loopback or
  inversions. PIO_COMPAT = 0 (INPUT_STAGE and MEASURED off),
  INPUT_SYNC_BYPASS = 0 (two clocks). Divider fractions zero.
  SM initialization includes restart and divider restart.
* Four machines available, 32 instruction slots each. Both directions
  use the first CRC unit, parameter A, with SM1 its only owner.
  Polynomial 0x31000000, seed 0xC0000000, residue 0, CRC_CTRL = 4,
  CRC_ROUTE = 0. Virtual outputs 24–26 are EN, SEND and SET. No
  ownership change. EN is low between packets.
* STORE_BANK written and accepted as **0x0** in both directions.
  All clients select the first 1,024 of 2,048 16-bit words. No bank
  changes, page use, look-up, addressed PIO writes, PIN_MATCH,
  PIN_MATCH_B, fixed line coder, four-line FIFO transfer or host FIFO
  access. The four-entry TX and RX queues stay unjoined. The only FIFO
  traffic is on-chip. No host read reservations, empty gets or polling
  during either exchange. Bus counts below exclude test-only observations
  after return. The setup time includes sequenced register writes.

## Send

### Seed draw and wire evidence

For each UTF-8 input I took 1 plus the big-endian SHA-256 integer
modulo 63. No duplicate was drawn.

| Input | ID | SHA-256 |
|---|---:|---|
| `5:cotech_36_7959:0` | 7 | `ce6b1207c89fbf291fc968afea1e1dcc21bae9c70dce54d62d6e64baf7839888` |
| `5:cotech_36_7959:1` | 6 | `6343bdeaf886f5131e6631f9d1b7b7d25aa47a9a2b55eab7d7360dae2b426fb2` |
| `5:cotech_36_7959:2` | 39 | `008b7f00b696f3b0b67876359467ebc6ad77e841e8c7cc99b08aa30b3cd33081` |

Exact 124-bit TX messages in hex, MSB first, with leading zeros.
Each begins with 014. The last byte is the transmitted CRC.
The right column counts merged mark/space pairs.

| ID | Program | Message | Pairs |
|---:|---|---|---:|
| 7 | normal | `0140074253e1304d2843d391ce32b3d` | 96 |
| 7 | faulty | `0140074253e1304d2843d391ce32bff` | 98 |
| 6 | normal | `0140064253e1304d2843d391ce32beb` | 96 |
| 6 | faulty | `0140064253e1304d2843d391ce32bff` | 98 |
| 39 | normal | `0140274253e1304d2843d391ce32b65` | 94 |
| 39 | faulty | `0140274253e1304d2843d391ce32bff` | 97 |

The first four payload bits are zero. The next byte is the ID and the
next nibble is 4 (battery low 0, direction high 1, gust and average
high 0). Bytes 2–4 are 25 3e 13 hex. Rain occupies 04 d2, light high
and temperature 84 3d, humidity 39, light low 1c e3 and UV 2b.
The CRC-8 unit starts at C0 and shifts only the first 104 payload
bits, XORing 31 when input differs from the old top bit. SEND takes
eight top bits in order. The test independently uses polynomial long
division with divisor 0x131 and the seed XORed into the leading byte.
It compares every message bit and both levels of every half-bit.

### Implementation and costs

* TX_HZ = 32,000. SM0 `pack` 32 instructions, SM1 `transmit` 30,
  both divider 2. SM2 and SM3 unused. SM0 takes 11 wide logical
  scalars from STORE[0..21] via wide TX, low word first. In order
  these are ID, 0, 275, 62, 37, 37, 1234, 72931, 1085, 57 and 43.
  The second copy of average lets the chip take its two parts with
  both scratch registers occupied. SM0 combines and splits the fields
  and pushes 8 then 32, 32 and 32 significant bits through TXLINK to
  SM1. Stream end is 22, observed stopped with zero remaining and
  empty FIFOs after the frame.
* SM1 creates sync, clocks the CRC and drives the bit then its inverse.
  One tick is 62.5 µs. The first level takes 8 ticks. The second
  takes 3+1+3+1 ticks for sync, 4+1+2+1 for data and 6+1+1 for
  CRC. These include the next OUT or the final CRC disable. At loop
  boundaries the setup instructions consume the same branch budget.
  Fastest demonstrated TX is the specified 1,000 bits/s.
* Host setup uses 121 register writes and 2 reads including 62 IMEM
  data writes, one STORE_PTR and 22 STORE_DATA writes. Setup through
  enable takes 331 clocks including 20 silent clocks to prime the
  stream. Thereafter no host service. Each returned trace holds all
  5,917 clocks (184.90625 ms). External inputs stay zero. Pad 0 OE
  is zero for clocks 0–259, high from 260 through the end. The first
  bit starts low at index 349, the first mark at 365. Each half takes
  16 clocks. Every internal merged run is 500 or 1,000 µs after edge
  rounding. All six messages end in bit 1. Its last low half merges
  into 1,600 low clocks after the frame for a 50,500 µs final space.
* TX control changes only SM1 instruction 21 from `out x, 1` to
  `set x, 1`. This preserves Manchester coding and duration but sends
  FF in place of 3D, EB or 65. Each control fails the same independent
  CRC and exact-bit comparisons. No exceptions or timeouts.

## Receive

### Implementation and costs

RX_HZ = 40,000. Each machine runs at divider 1. The pad remains
released through setup, recording and readout. All four machines run
autonomously for the entire input. The testbench alone creates
synthetic samples and checks pad evidence.

| SM | Program | Slots | Work |
|---:|---|---:|---|
| 0 | manchester | 13 | Find the next Manchester midpoint, send rising zero or falling one via TXLINK |
| 1 | frame | 32 | Search sync, accumulate seven 16-bit words, gate delivery by CRC |
| 2 | wind | 30 | Discard rejected packets or extract battery, ID, average, gust, direction and rain high nibble |
| 3 | weather | 29 | Complete rain, temperature, humidity, lux and UV, emit a record to the store |

SM0 reads the first rise as zero. At 30 clocks (750 µs) from each
detected midpoint it branches on pad 0 and waits for the opposite
level. Sampling anew each bit avoids accumulating clock error.
The WAIT begins at +31. An exact watchdog on the 18th stalled tick
reaches +48 (1,200 µs). A transition seen on that tick wins.
Timeout sends the row boundary token. Repeated idle timeouts are
harmless. This is a midpoint tracking implementation of the stated
timing, with 25 µs resolution. I make no equivalence claim for
arbitrarily distorted or noisy input.

SM1 scans a sliding 12-bit history initialized to ones, so leading
zeros must actually arrive. Each match starts a fresh 112-bit
candidate. The 104 data bits followed by their unmodified 8-bit CRC
must leave zero residue at input 24. SM1 RX plus SM2 TX can hold
eight words, enough for all seven pending words. IRQ0 signals a
decision. On timeout during payload or bad CRC, IRQ4 tells SM2
to drain the candidate without forwarding it. On success the chip
forwards one record and waits for a gap before accepting another.
The description calls for one reading per event. I treat a gap over
the 1,200 µs reset limit, including 5,400 µs, as a new event, retaining
repeats. The search restarts on each row and can find the message in
either of two rows. It never splices a payload across a reset. Only
sync and CRC are specified as checks. Reserved positions are skipped.

SM3 outputs 11 words per reading in the order battery low, ID, average,
gust, direction, rain, temperature, humidity, lux (low then high)
and UV. The standard wide host read returns a single lux field. The
host applies engineering units, the battery inversion and the UV
reporting rule. It has no raw signal or packet processing role.

Setup takes 440 clocks, 164 writes including 104 IMEM data writes,
and one bank read. Ordinary STREAM_RX on SM3 starts at 0, exclusive
end 1,023. Capacity is 93 readings per call. After exactly the supplied
cycles, drain takes **2,806 clocks** (70.15 ms), including 200 silent
clocks for the last decision and store transfer, one stream progress
read and one stop write, then 28 clocks per reading (three STORE_PTR
writes and eleven STORE_DATA reads, each two clocks) padded with
28 silent clocks per unused record. All reads follow a pointer write.
There is no intervening host access. No assumption about stale store
data is needed.

### Local evidence

For each normal message in the TX table the test generated its own
corresponding input from the declared fields. The first sample is the
first rising edge. Each case uses 6,940 recording clocks, hence 10,186
total with setup and drain. All output and enable samples were zero.
The three returned lists were exactly the declarations at the top,
in order. The faulty runs on those identical inputs returned, in order:

```json
[]
[]
[]
```

RX control changes only SM1 instruction 22 from `in osr, 1` to
`in null, 1`. The sync, bit count and CRC decision are unchanged.
All 112 bits seen by CRC are now zero, with measured residue 0x2E in
each case. Every list differs from its unchanged target.

Other synthetic checks passed:

* Corrupt CRC, 100-bit truncation, two copies of ID 7 with extra
  leading zeros and ±75 µs midpoint shifts, then ID 39, separated
  by 5,400 µs extra low, yielded the ordered IDs 7, 7, 39.
* A low-battery ID 171, wind high bits, maximum rain, negative
  temperature and zero humidity exercised the remaining splits.
  Raw UV 150 kept both 4,660 lux and UV 15.0. Raw 151 omitted both.
* Two back-to-back copies without a reset produced one report.
  Splitting one frame with an extra 2,000 µs low produced none.
* Fixed 425 and 575 µs halves both decoded the complete ID 39
  message. Fastest synthetic RX demonstrated was therefore about
  1,176.47 bits/s. The nominal profile remains 1,000 bits/s.

## Boundaries

No 40 MHz run, RTL, SPI timing trial, RF transmission, independent
decoder comparison or hidden capture result is claimed. A board needs
a clock source or equivalent divider timing, an SPI host, common
ground, compatible logic levels, an idle pull-down, and appropriate
OOK TX and demodulated RX interfaces. Direct-bus setup and readout
times must be budgeted again for physical SPI. Actual radio polarity,
envelope distortion, noise, clocks and pad timing require measurement.
