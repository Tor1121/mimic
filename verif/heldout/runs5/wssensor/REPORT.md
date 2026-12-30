# Hyundai weather · round 5 · wssensor

## Declaration made before simulation

Target both full directions in frozen Mimic 2e17f740fb854a58653172cb1c84a499c2916902.
No subset claim. All verdicts await the organiser. The given reference specifies
a complete burst. I use 23 equal 24-bit MSB-first rows, 22 intervening
separators, then a final mark and 50,000 µs low. A separator precedes another
row. The last mark ends the last data gap. A valid burst yields one reading.
There are no constant data bits, checksum, parity, CRC or separate integrity
label. Require at least four equal nonuniform rows.

I use these JSON keys in both directions. The fixed model is Hyundai-WS.
`id` is an unsigned 8-bit identifier. `temperature_C` is signed 12-bit tenths
of a degree Celsius divided by 10, with no further rounding. `battery_ok` is
1 for OK and 0 for low. `button` is the startup bit, 1 for asserted and
0 for clear. `channel` is the logical channel 1–4. All except temperature
and model are integers. No duplicate startup or low-battery key.

For TX I fix a Hyundai-WS weather reading at −5.7 °C (−57 tenths), battery
OK, startup clear and channel 3. The first three distinct SHA-256 selections
for i = 0, 1, 2 are 44, 56, 23 in that order. Only the ID changes. Expected
complete ordered outputs, one JSON list per case, with time and protocol omitted:

```json
[{"model":"Hyundai-WS","id":44,"channel":3,"battery_ok":1,"temperature_C":-5.7,"button":0}]
[{"model":"Hyundai-WS","id":56,"channel":3,"battery_ok":1,"temperature_C":-5.7,"button":0}]
[{"model":"Hyundai-WS","id":23,"channel":3,"battery_ok":1,"temperature_C":-5.7,"button":0}]
```

The two's complement field is 0xFC7. The following nibble is 10 10
(battery, startup, channel index), followed by the full eight ID bits.
The three rows in hex are FC7A2C, FC7A38, FC7A17.

## Bench and reproduction

I worked offline from the export. Both fenced texts, as UTF-8 with one
terminal LF, matched the SHA-256 values printed in BRIEF5.md. I used the
project's Python assembler and full default Sim with the store, direct
register bus, four 32-word machines and 2,048 16-bit store words. All tests
use a fresh chip per case. The driver reads only its own PIO source and
uses the public host, register bus and run interfaces. Trace checks are
in the test bench.

Commands from mimic/ with CPython 3.12.14, assembler and Sim at the revision
above (no packages installed):

```sh
cd verif/heldout/runs5/wssensor
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../../../../sw
python3 -V
python3 -m mimic.asm wssensor.pio
python3 test_wssensor.py
```

The same five test functions are discoverable with
`python3 -m pytest -p no:cacheprovider -s test_wssensor.py`. Pytest itself
was unavailable. Both `python3 -B -m pytest --version` and
`/usr/bin/python3 -B -m pytest --version` reported `No module named pytest`.
I ran the tests directly. The first assembly attempt reported
`wssensor.pio: program 'weather_tx' has 33 instructions; the maximum is 32`.
I folded the terminal hold into the completion instruction with IRQ WAIT.
No profile parameters changed. I used short inline Python checks for the
hashes, seed calculation, assembly differences, one TX trace, and four
self-generated rows at ID 44 before the full suite.

For both directions, the clock is 125,000 Hz, divider INT=1, FRAC=0 for
each used machine. One tick is 8 µs. PIO_COMPAT=0, including INPUT_STAGE
and MEASURED clear. INPUT_SYNC_BYPASS=0 leaves the two-clock synchroniser
on. No inversion, loopback, edge sync, watchdog, line coding, CRC owner
or PIN_MATCH. CRC_EN remains low. No four-line FIFO transfers, no SPI,
no narrow or wide TX store streams, no ordinary RX store stream.
The bank is selected and read back before use. No host STORE_DATA reads
in the driver. Every host store block write begins with STORE_PTR.
The clock counts below include all setup, signal, idle and readout clocks.
Test-only post-run register diagnostics are outside the measured interval.

## Send · full candidate, independent verdict pending

SM0 uses 32 instructions. The other three machines are disabled. STORE_BANK
accepted 0x0. No store data, lookups, addressed writes or pages. Joined TX
FIFO (eight entries) takes five 32-bit values before enabling, in order
−57 represented modulo 2^32, 1, 0, 3, ID. The SM selects widths, subtracts
one from channel, aligns the row in ISR and reloads OSR per copy. The
left-shifting OUT threshold of 24 ends a row. Counter Y starts at 22.

The 28-tick data mark includes the bit extraction. A short low costs
1 + 1 + 1 + 5×25 + 1 = 129 ticks. The one path adds 1 + 7×17 = 120.
The extra mark costs 27 + 1. Between rows its low costs
1 + 19 + 20×24 + 1 + 1 = 502 including OSR reload. The last mark
instead leads to permanent driven low and a latched completion IRQ.

Setup takes 141 clocks (56 writes and two reads, including bank readback
and the direction helper). Pad 0 is released and pulled low for samples
0–131, driven low starting at sample 132 and first high at sample 156
(zero based). All inputs are zero. OE remains 1 until the end. The only
service after enable is one read of IRQ every 2,760 clocks until set,
without clearing it. Each one bit in the repeated row adds 23×120 = 2,760
clocks. From enable, the base offset to the last fall is
15 + 23×24×157 + 22×530 + 28 = 98,367, congruent to 1,767 modulo
2,760. Thus the poll has already recorded 993 low clocks. Continuing
for 5,257 more keeps exactly 6,250 low samples. Polling only ends the
recording. It cannot change the waveform.

For each run the test checks every retained sample and enable, all 575
pairs (552 data, 22 separators, one terminator), 224 µs highs and only
1,032/1,992 µs data lows, 4,016 µs separators and 50,000 µs final low.
There is no edge rounding error. It also checks all copies identical,
both bit values present and all five fields against the declaration.

| ID | Row ones | IRQ reads | Total clocks | Elapsed µs | Fault clocks | Fault reads |
|---:|---:|---:|---:|---:|---:|---:|
|44|14|50|143398|1147184|140638|49|
|56|14|50|143398|1147184|140638|49|
|23|15|51|146158|1169264|143398|50|

The single TX control change at PC 3 is `in osr, 1` → `in null, 1`
(0x40E1 → 0x4061). It forces battery OK low. All 23 copies change.
These are the observed local control readings, with identical pad checks
and the same intended lists as above:

```json
[{"model":"Hyundai-WS","id":44,"channel":3,"battery_ok":0,"temperature_C":-5.7,"button":0}]
[{"model":"Hyundai-WS","id":56,"channel":3,"battery_ok":0,"temperature_C":-5.7,"button":0}]
[{"model":"Hyundai-WS","id":23,"channel":3,"battery_ok":0,"temperature_C":-5.7,"button":0}]
```

The three normal traces yielded exactly the declared lists locally.
The three controls differed in the battery field. No external decoder
was used. The fastest normal burst from first mark through final idle
lasted 1.145936 s (481.70 repeated data bits/s including gaps and tail).
The shortest data pair took 1,256 µs, equivalent to 796.18 symbols/s.

## Receive · full candidate, independent verdict pending

* SM0, 24 instructions, measures the low following each high on pad 0.
  The falling-edge WAIT and subsequent JMP PIN see the same synchroniser.
  From low tick 0, high by tick 187 means zero, by 300 means one,
  otherwise close the row. Still low through tick 550 ends the burst.
  These implement the 1,500 µs midpoint of 1,000/2,000 µs and the
  2,400/4,400 µs limits at 8 µs resolution. The midpoint lies between
  ticks 187 and 188. End-of-row is delivered even without another rise.
  SM0 sends only dispatch codes 0,4,12,7 through the FIFO link.
* SM1, 31 instructions, counts from 24 while shifting left. Exactly
  zero at the boundary qualifies. Underflow rejects overlong rows.
  It rejects all-zero and all-one data. A valid row goes to SM2 by
  FIFO link and to SM3 in reverse bit order via IRQ0 data, IRQ1 request
  and IRQ3 strobe. Burst reset sends a zero token to SM2 and sets IRQ2
  to rewind SM3 at the next row.
* SM3 uses 28 instructions on page 0 and 26 on page 1. STORE_BANK
  accepted 0x9. Upper half words 0–63 contain the two zero-padded pages.
  SM3 starts with page 0 loaded directly. It writes all five virtual
  page pins 27–31 on each change, twice per accepted row. Lower half
  word 0 holds the current length in words. Pairs grow down from 1023,
  low half first. Lookup with WRITES stays enabled on SM3. Its FIFO
  requests write two halves and the length, then read back each pair
  newest first and reload the length. Only written locations are read.
  The bijective reversal preserves 24-bit equality. Each full equality
  strobes IRQ4, including the new entry itself. IRQ4 with IRQ5 high
  means the scan is complete. For 23 eligible rows that is 47 distinct
  data words, 69 addressed writes, 575 addressed reads and 46 swaps.
* SM2, 30 instructions, counts four hits for one row. Matches need not
  be adjacent. It publishes the first to reach four once per burst,
  ignoring further hits until reset. It shifts out ID, channel index,
  startup, battery and temperature, increments channel by complement,
  decrement and complement, and sign-extends temperature. It sends one
  whole field per FIFO word in that order. Only the signed 32-bit host
  representation and division by ten remain. The model is constant.

RX setup takes 602 clocks (236 writes and one read, plus sequencing,
store spacing and 16 idle clocks). The only host input word is the SM0
loop settings 92, 55, 122 packed into successive low bytes. All FIFOs
have normal four-word depth. SM2 spaces the five pushes with delays.
In each complete 128 clocks of recording plus fixed 4,096-clock drain,
the driver runs 126 silent clocks, reads RXEMPTY and either reads one
decoded word or idles for one clock. A residual partial period is silent.
This costs floor((cycles+4096)/128) status reads and five gets per reading.
All accesses are included in the 32,768 µs drain budget and recording.
No host FIFO access competes with a link or lookup. Setup, recording
and drain keep OE zero and all physical output latches low.

For the three locally synthesised profile inputs, the normal outputs in
order were exactly the three JSON lists declared at the top. These
stimuli were built independently in the test, starting on the clock
immediately after arm. Their input and clock counts apply to the controls
as well.

| ID | Input clocks | Status reads | Total clocks | Elapsed µs |
|---:|---:|---:|---:|---:|
|44|143242|1151|147940|1183520|
|56|143242|1151|147940|1183520|
|23|146002|1172|150700|1205600|

The single RX control change at SM2 PC 14 is
`jmp x-- logical_channel` → `jmp logical_channel`
(0x004F → 0x000F). Removing the decrement leaves channel one too low
for every reading. Same comparisons, all three different:

```json
[{"model":"Hyundai-WS","id":44,"channel":2,"battery_ok":1,"temperature_C":-5.7,"button":0}]
[{"model":"Hyundai-WS","id":56,"channel":2,"battery_ok":1,"temperature_C":-5.7,"button":0}]
[{"model":"Hyundai-WS","id":23,"channel":2,"battery_ok":1,"temperature_C":-5.7,"button":0}]
```

Additional artificial RX tests passed. A 184,691-clock input with uniform
rows, short and long rows, three copies each of three closely related
values and another three after reset gave `[]`. A 106,558-clock input
tested interrupted matches, threshold neighbours (187/188, 300/301 and
550/551 clocks), repeated readings in separate bursts, sign limits,
zero and a final low supplied solely by drain. Its ordered output was

```json
[{"model":"Hyundai-WS","id":255,"channel":4,"battery_ok":0,"temperature_C":204.7,"button":1},
 {"model":"Hyundai-WS","id":255,"channel":4,"battery_ok":0,"temperature_C":204.7,"button":1},
 {"model":"Hyundai-WS","id":0,"channel":1,"battery_ok":1,"temperature_C":-204.8,"button":0},
 {"model":"Hyundai-WS","id":129,"channel":2,"battery_ok":0,"temperature_C":0.0,"button":1}]
```

The fastest complete profile RX matched TX. The additional boundary
test included a 143-tick data pair (1,144 µs, 874.13 symbols/s equivalent)
and 96 data bits in 17,485 clocks (686.30 bits/s including gaps and tail).
These are observations only. No speed limit claim. RX assumes resolvable
marks, a single reading per burst and the described burst size. It does
not validate high duration or correct glitches. It uses low duration
for PPM as specified. Storage for one burst needs 2n+1 lower words for n
eligible rows, with no overflow guard for arbitrary unbounded inputs.

## Scope and elapsed time

The direct Python suite passed all five functions in 136.276 s wall time.
Cumulative times were 0.002 s for the input/program checks, 42.026 s
through send, 112.807 s through profile receive and 127.824 s through the
rejection test. The local checks cover the three complete intended
messages and three differing controls in each direction. I have no
organiser verdict, external JSON or real recordings. No omissions from
the declared fields, no partial claim and no hardware-limit claim.

No 40 MHz, SPI, RTL or physical run. A board needs a stable clock,
compatible digital levels, shared reference, pull-down on pad 0 and a
suitable OOK front end for radio. TX can signal completion by interrupt.
RX needs adequate FIFO service. Direct single-clock register reads are
a simulation convenience. The 128-clock service period cannot be copied
literally to ordinary SPI at this clock. Hardware would need a suitable
bus schedule, for example using FIFO interrupts and draining the five
words during the much longer interval between bursts. Any change of core
clock needs timing and readout verification, including page and divider
timing. No real-world sensitivity, oscillator tolerance or radio
performance is established.
