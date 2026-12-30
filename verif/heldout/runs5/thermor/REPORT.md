# Thermor DG950 · frozen round 5

## Declaration before simulation

One ordinary weather burst, no repeats. Vary only logical ID. Fix whole
temperature 21, tenths 5, rain in tenths 17, direction code 7, speed
count 300, coefficient 45. The expected ordered lists are

```json
[{"model":"Thermor-DG950","id":20,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
[{"model":"Thermor-DG950","id":50,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
[{"model":"Thermor-DG950","id":59,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
```

These are also the RX key conventions. Model identifies the station type,
id is the unsigned logical transmitter ID, pairing is a 0/1 indicator,
mic names the integrity method. Pairing 1 has just those four keys.
temperature_C is Celsius (whole plus tenths), rain_rate_mm_h is mm/hour,
both to one decimal. wind_dir_deg is integer degrees. wind_avg_km_h is
the described wind speed in km/hour, clamped at zero then rounded to
nearest 0.001 (ties to even). Missing wind quantities have no key.
The brief specifies quantities, not literal JSON key spellings.

## Scope and reproducibility

Submission for both complete directions. No subset claim or hardware
impossibility claim. All verdicts await independent judging. No external
decoder, recordings, proof data or feedback used. All tests are mine.
I worked alone on the supplied export identified in the brief as
`2e17f740fb854a58653172cb1c84a499c2916902`. I read the four specified
manuals. The ZIP, description and timing table SHA-256 values matched
the supplied values. I found enough information for a complete message.

From the frozen `mimic/` root, using Python 3.12.14, its standard library
and the export's `mimic.asm.assemble`, `SMConfig` and `mimic.sim.Sim`

```sh
cd verif/heldout/runs5/thermor
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../../../../sw
python3 -V
python3 -u test_thermor.py
```

The same six functions are pytest tests. The offline environment returned
`No module named pytest` for both `python3 -m pytest --version` and
`/usr/bin/python3 -m pytest --version`. No installation attempted.
Where pytest is present, run `python3 -m pytest -s -q test_thermor.py`
with the same exports. The script runs the same assertions directly.

Every call starts on a fresh store-equipped Sim, direct register bus,
four 32-word machines, two 1024 × 16 store banks. No change to any
project file or to the simulated hardware. All active dividers INT=1,
FRAC=0. Both directions use PIO_COMPAT=0 (including MEASURED=0 and
INPUT_STAGE=0), INPUT_SYNC_BYPASS=0, normal two-clock synchronizer,
no loopback or inversion. No CRC engines or ownership changes, line
coding, PIN_MATCH, four-line FIFO transfers, watchdog, autopush,
autopull, FIFO join or host FIFO reads. No read reservations contend
with internal transfers. FIFO pairs are ordinary four-deep queues.
Each page request uses all five SET pins 27–31. All programmed data
and timing loops are in thermor.pio. The host never inspects the pad,
trace or model in the driver. Only the tests check traces.

## Send

### Message construction

I took SHA-256 of UTF-8 `5:thermor:0`, `5:thermor:1`, `5:thermor:2`,
big endian modulo 63 plus 1. Results in order are 20, 50, 59, with no
skips. The complete wire bytes in row order, before adding start zeros,
are below. Mutants follow the three intended messages.

```text
20    EB D8 EE D3 07 07 D3 FE D2 A5 FA FF E7
50    CD D8 EE D3 07 07 D3 FE D2 A5 FA FF E7
59    C4 D8 EE D3 07 07 D3 FE D2 A5 FA FF E7
20 W  14 D8 EE D3 07 07 D3 FE D2 A5 FA FF E7
50 W  32 D8 EE D3 07 07 D3 FE D2 A5 FA FF E7
59 W  3B D8 EE D3 07 07 D3 FE D2 A5 FA FF E7
```

SM0 uses the low byte of the complemented ID. The other bytes follow
from 21+195=216, 255−17=238, 5+245=250 and ((216+250) mod 256)+1=211.
The two directions are both 07, which maps to 90°. Count 300 splits
into 44 then 1. Their sum with 45 is 90 modulo 256. Inverting all
four gives D3 FE D2 A5. Speed is 0.11 × (300−45+45) = 33.000.
The unused byte is FF and the other rain byte is 255−(17+7)=231.
No CRC or parity fields are specified. SM0 adds by decrementing a
complemented accumulator. It prefixes the byte with zero by shifting
left one position. SM1 shifts out just nine low bits, rightward.

### Clock and pad checks

TX_HZ=500000. Each tick is 2 µs. Pad 0 is initially released with
an external zero. All input samples remain zero. Zero-based OE rises
at clock index 515 and stays asserted through the end. The first
driven high is at index 531. No other pad is asserted. The test checks
all clocks, retaining setup, and compares every run with an independently
built profile, including the entire last low. No edge rounding is needed.

* SM1 sends 96 sync pairs. High takes 14+1+22×32=719 ticks and low
  takes 16+1+15×32+1+2=500 ticks. The last two ticks are the row
  counter setup and pull on the last sync, a balancing delay otherwise.
* Thirteen rows of nine marks follow. A one is high for
  24+3+13×24+1=340 ticks and a zero for 24+2+32×32=1050.
  Low is 18+1+15×32+1=500 ticks. Each of twelve row separators adds
  1+2×(10+27×32)+1=1750 ticks to that low. Thus the low is 4500 µs
  there, inclusive of the normal bit space.
* After the last bit, SM1 signals IRQ 0 and parks low. SM2 sees the
  flag, waits through its nested loop, then raises IRQ 1. From the
  falling edge, 500+1+1+1+15+24×(27+31×32+1)+1+1=25000 clocks
  including the final host read. That gives 50000 µs of actual low.
  Each message has 213 high/low pairs, with lengths 680–50000 µs.

| ID | Fault | All clocks | First mark through final space, µs | IRQ reads | Local exact wire match |
|---:|:---:|---:|---:|---:|:---:|
|20|off|296835|592608|21315|yes|
|20|on|299675|598288|24155|no|
|50|off|297545|594028|22025|yes|
|50|on|298965|596868|23445|no|
|59|off|298965|596868|23445|yes|
|59|on|297545|594028|22025|no|

SM0 tx_fields PC 8 changes `mov isr, !osr` (A0CF) to
`mov isr, osr` (A0C7). This transmits a complete valid-looking burst
with a different logical ID each time. The same comparison with the
intended waveform rejects each one. The test additionally compares the
entire mutant with its predicted waveform. No decoder verdict asserted.

### Resources and traffic

Three machines. SM0 starts with 29 instructions then swaps to pages
1, 2, 3 with 25, 25, 26 instructions. SM1 uses 32 and SM2 uses 7.
SM3 is idle. STORE_BANK accepted 0. Lower addresses 0–8 are nine
logical operands (ID, whole, rain, digit, direction, count, coefficient,
digit, rain). The last two supply reused arithmetic inputs. Pages
occupy 32–127 inclusive, 96 padded words. No upper-bank use.
Narrow TX streams [0,9) into SM0 once. It has consumed every operand
before the last row. SM0 pushes one sync count and thirteen rows through
TXLINK to SM1. No stream reconfiguration, lookup, addressed writes by
PIO, or RX stream. SM0 may wait on backpressure during preamble.

Setup through enable takes 520 clocks, 224 bus writes and two reads.
This includes 68 program words plus three IMEM pointers, 105 store
words plus four STORE_PTR writes, three SM initializations, pin direction,
stream setup and enable. After 275000 silent clocks the only service
is reading IRQ until completion. There are no further writes. Polling
cannot change any edge. The shortest correct send took 592.608 ms
including final space, equivalent to 1.687 bursts/s, 359.43 pairs/s
or 197.43 row bits/s. A 680+1000 µs cell gives 595.24 bits/s locally.
These are profile rates, not a clock limit.

**Retained development failure.** First ID 20 run before correction
had 296836 clocks, 213 pairs and the expected bytes, but 50002 µs final
low. The SM2 outer counter initialization delay was [15]. I reduced
it to [14] to account for the completion read. The table uses the
corrected program for every case and both fault settings.

## Receive

### Acquisition and framing

RX_HZ=50000, one tick every 20 µs. SM0 uses WAIT GPIO and JMP PIN
on synchronized pad 0. The test supplies its own independently
constructed bursts from the first clock after arm and rounds cumulative
edge times to the nearest clock. No receive setup, acquisition or drain
clock has pad 0 enabled. Tests check all OE and output latches throughout.

SM0 samples near the midpoints between nominal mark widths. From the
observed rise, a fall seen by tick 52 gives a one, by tick 87 a sync,
and a longer mark a zero. It waits for the fall on a long mark.
With the final loop counts, the last low tests are 150 and 400 clocks
after the observed fall (3000 and 8000 µs). An earlier rise starts
another mark. Otherwise it sends gap then reset events. Polling
granularity is three ticks for short lows and five in the second
window, with a transition between loops. These are digital classifiers
with finite sample error. The brief gives no additional high-width
rejection windows. No noise immunity claim.

SM1 receives event tokens. The first zero and eight following data bits
enter the ISR from the top, shifting right. It requires exactly nine
bits at a gap and checks the zero prefix. Removing the prefix and
complementing the byte leaves a tagged row for SM2. Bad rows abort.
A sync opens a block and additional syncs before data keep it open.
RX accepts a run of one or more syncs to tolerate a partially recorded
preamble. TX always generates 96. SM2 counts down thirteen rows and
commits only at reset after row thirteen. A fresh sync can restart a
partial frame. SM3 grants one transfer at a time by IRQ 0. SM2 waits
for that grant before pushing. This keeps lookup returns and row data
separate in SM3's TX FIFO, including across page loads.

### Field and integrity work

SM3 stores complemented bytes `a[i] = 255 - b[i]` at addresses
`13 - i`. It first tests pairing by requiring a[0]=0 and equality
of a[1], a[2], a[4], a[5], a[6], a[7], a[8], a[10]. That path emits
the pairing indicator and a[1] alone. Otherwise it performs these
checks and extractions before publishing a weather record.

* Temperature requires `a[3] = (a[1]+a[10]) mod 256` with result 255
  excluded. This is the complement form of the check including the
  final +1, since 255−(b1+b10+1) and 510−b1−b10 agree modulo 256.
* Rain requires a[12]−7 = a[2] at full register width. Underflow
  cannot match and the largest matching rate is 248.
* Either a[4] or a[5] zero means missing direction. Otherwise both
  whole bytes must agree. PIO restores the low nibble and looks up
  the specified angle in the sixteen-word table starting at 16.
* The count is assembled as (a[7] << 8) | a[6]. PIO checks
  (a[6]+a[7]+a[8]) mod 256 against a[9], including when coefficient
  a[8] is zero. Zero coefficient suppresses speed. Byte 11 is unused.

The weather log contains pairing=0, logical ID a[0], biased temperature
components b[1] and b[10], rain a[2], degrees, count and coefficient.
FFFF indicates missing direction or coefficient. Only complete results
advance the log cursor. The host consumes this typed output and applies
the units specified above. Wind uses max(0,count−coefficient+45) times
(0.155−0.0001746×count) for counts under 256 or 0.11 otherwise.
Integer arithmetic in units of 10⁻⁷ avoids floating-point tie drift.
No wire bytes, timing or checksums are parsed in the host. The model
and mic strings identify this fixed protocol on both paths.

### Memory, machines and host work

All four machines are used. SM0, SM1, SM2 have 32, 31, 29 words.
SM3 starts with the 12-word collector and can reload it. The 14
upper-bank pages have 300 instructions in 448 padded words (0–447).

| Page | Function | Instructions |
|---:|---|---:|
|0|Collect|12|
|1|Pairing first tests|32|
|2|Pairing remaining tests|27|
|3|Temperature|27|
|4|Rain|16|
|5|Direction|30|
|6|Count and partial wind sum|22|
|7|Wind check|18|
|8|Speed presence|14|
|9|Header and ID|32|
|10|Temperature fields or pairing exit|27|
|11|Rain and direction fields|19|
|12|Speed fields|19|
|13|Publish cursor and return|5|

The accepted STORE_BANK masks are 9 for writing the upper pages,
then 8 before any engine runs. Host, TX and RX use the lower bank
and pages keep the upper. TXLINK joins 0→1→2→3. There is no store
TX or ordinary RX stream. SM3 uses word lookup with addressed writes
throughout, left enabled and unmodified. All reads follow initialization.
Lower address 0 holds the descending cursor, initialized to 1023,
1–13 the block, 14 degrees, 15 combined count and 16–31 the table.
Logs descend from 1023 while the next free index is at least 64.
Each ordinary seed uses 22 lookups and 24 addressed writes including
its cursor. Pairing takes 11 lookups and 16 writes. There is capacity
for 120 consecutive ordinary readings or 480 pairing readings before
a new arm on a fresh chip is needed. This implementation stops
appending when full. No unbounded recording claim.

Arm uses 1394 direct-bus clocks, 643 writes and two bank readbacks,
including 465 store data writes, sixteen pointer writes and 104 initial
instruction words. The host is silent for the entire recording. Drain
is exactly 10000 more clocks (200 ms) in every case. After 7952 quiet
clocks, two STORE_PTR writes precede two reads of ranges (cursor, then
N result words in ascending address order). Cost is 6+2N clocks,
including read-ahead spacing. Remaining clocks of the 2048-clock
budget are idle. The host returns records in append order. No host
timing assistance, mid-recording readout or model inspection.

### Local comparisons

The normal receive results for the three self-made inputs are the
three verbatim JSON lists above in order. Faulty RX changes page 9,
PC 23 from `mov osr, osr` (A0E7) to `mov osr, !osr` (A0EF) before
writing the eight-bit ID. All checks still run on the same input.
These are the three wrong readings for RX and also the predicted
logical content of the TX mutants, in seed order.

```json
[{"model":"Thermor-DG950","id":235,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
[{"model":"Thermor-DG950","id":205,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
[{"model":"Thermor-DG950","id":196,"pairing":0,"temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.000,"mic":"CHECKSUM"}]
```

| ID | Input clocks | Total per run | Correct RX ID | Mutant RX ID |
|---:|---:|---:|---:|---:|
|20|29630|41024|20|235|
|50|29701|41095|50|205|
|59|29843|41237|59|196|

The same complete field-list comparison accepted the three local
messages and rejected all three controls. Additional local runs follow.
The first supplied four of my bursts with ±80 µs mark perturbations
and compensating space changes. I cut the last idle so reset had to
come from the drain. The second used faulty RX on a pairing burst.
The third varied both speed regimes, the maximum count, omission
markers, clamp, rain limit, direction nibbles, negative whole degrees,
ID zero without pairing and the unused byte. Their outputs were

```json
[{"model":"Thermor-DG950","id":57,"pairing":1,"mic":"CHECKSUM"},{"model":"Thermor-DG950","id":50,"pairing":0,"mic":"CHECKSUM","temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.0},{"model":"Thermor-DG950","id":50,"pairing":0,"mic":"CHECKSUM","temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.0},{"model":"Thermor-DG950","id":57,"pairing":1,"mic":"CHECKSUM"}]
[{"model":"Thermor-DG950","id":198,"pairing":1,"mic":"CHECKSUM"}]
[{"model":"Thermor-DG950","id":30,"pairing":0,"mic":"CHECKSUM","temperature_C":0.8,"rain_rate_mm_h":24.8,"wind_dir_deg":0,"wind_avg_km_h":20.429},{"model":"Thermor-DG950","id":31,"pairing":0,"mic":"CHECKSUM","temperature_C":-5.0,"rain_rate_mm_h":0.0},{"model":"Thermor-DG950","id":0,"pairing":0,"mic":"CHECKSUM","temperature_C":12.3,"rain_rate_mm_h":2.5,"wind_dir_deg":292,"wind_avg_km_h":7185.75},{"model":"Thermor-DG950","id":32,"pairing":0,"mic":"CHECKSUM","temperature_C":18.4,"rain_rate_mm_h":0.1,"wind_avg_km_h":0.0}]
```

Their input clock counts were 118866, 30979 and 118806 respectively.
The shortest complete valid synthetic burst in the unit tests was
ID 31 at nominal 571308 µs including final space (1.750 bursts/s
equivalent). This tests the stated profile, with no sweep for maximum
speed. During development I changed low polling from 5/10-clock steps
to 3/5-clock steps to reduce edge uncertainty. The earlier RX passed
the same inputs, using 1385 setup clocks. Only the final 1394-clock
setup is delivered.

The final recovery test ran 444068 input clocks, 455462 total.
It changed each of bytes 1, 2, 3, 5, 6, 7, 8, 9, 10 and 12 in
separate messages, followed by a nonzero prefix, a lost row gap,
a short block, a long block and an intact block. The entire result was

```json
[{"model":"Thermor-DG950","id":20,"pairing":0,"mic":"CHECKSUM","temperature_C":21.5,"rain_rate_mm_h":1.7,"wind_dir_deg":90,"wind_avg_km_h":33.0}]
```

## Elapsed time and limits

The final direct run exited 0. Wall times in seconds from perf_counter
on this machine were

```text
test_seeds_and_programs PASS 0.005
test_send PASS 90.685
test_receive PASS 14.306
test_pairing_and_repeats PASS 10.019
test_units_and_omissions PASS 7.504
test_rejection_and_recovery PASS 26.128
Total seconds 148.646
```

Approximately twelve minutes elapsed from obtaining the input through
the final report. These are software simulation results only. No
40 MHz check, RTL or hardware run, RF tests, external decoder output
or real recording results. No other known local test failures.
The only TX message type attempted is ordinary weather, as selected
above. No claim of exact behavior on out-of-profile waveforms.

For hardware, provide the corresponding clock, a pulled-low pad and
compatible logic levels. An RF link would need an appropriate OOK
transmitter or demodulating receiver. Validate edge distortion, clock
error and noise on that link. Use the board's SPI timing for setup,
status and readout. The direct-bus polling and readout clock counts
are simulation measurements. A slower status read can extend observed
idle after completion, and a board needs sufficient post-burst readout
time. No SPI transfer is needed to sustain the pulse train or capture.
