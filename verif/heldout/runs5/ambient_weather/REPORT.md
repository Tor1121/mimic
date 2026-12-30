# Ambient Weather F007TH · round 5

## Declarations before bench tests

One temperature/humidity message per burst. The three contiguous copies
give one reading, the first valid one. All send cases have battery OK,
channel 3 (wire 2), 72.5 °F (wire 1125), 54% relative humidity.
The expected lists, in seed order, are

```json
[{"model":"Ambientweather-F007TH","id":20,"channel":3,"battery_ok":1,"temperature_F":72.5,"humidity":54,"mic":"CRC"}]
[{"model":"Ambientweather-F007TH","id":1,"channel":3,"battery_ok":1,"temperature_F":72.5,"humidity":54,"mic":"CRC"}]
[{"model":"Ambientweather-F007TH","id":25,"channel":3,"battery_ok":1,"temperature_F":72.5,"humidity":54,"mic":"CRC"}]
```

Receive uses these same keys. Model and mic identify the device and
integrity check. The integer id is the transmitted unsigned byte,
channel is one-based, battery_ok is 1 for good and 0 for low,
temperature_F is (raw − 400) / 10 in degrees Fahrenheit and humidity
is integer percent. No additional rounding. No time or protocol.

## Scope and reproduction

**Send** — Full profile submitted for independent judging. Three local
matches and three local controls rejected by the same field comparison.
**Receive** — Full profile submitted for independent judging. Three local
matches and three rejected controls on independently constructed signals.
No subset claim or hardware-limit claim in either direction. The exact
external decoder and hidden recordings remain untested. The field spellings
above are my JSON mapping of the description. I found no missing wire
detail preventing a complete message.

I worked alone from the supplied export at
`2e17f740fb854a58653172cb1c84a499c2916902`. Both fenced blocks matched
their registered SHA-256 values including LF. I used CPython 3.12.14 and
the export's mimic.asm, mimic.host and mimic.sim.Sim with the default
direct StoreBus. From mimic/ these reproduce the listing and checks.

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/ambient_weather
python3 -V
python3 -m mimic.asm ambient_weather.pio
time python3 -u test_ambient_weather.py
```

The last command ran all seven pytest-style test functions directly.
It printed `All checks passed` and exited 0 in 17.620 s wall time
(17.445 s user, 0.173 s system). No failed simulation assertions.
Runner availability checks failed verbatim as follows.

```text
$ python3 -m pytest --version
/opt/codex/runtimes/codex-primary-runtime/dependencies/python/bin/python3: No module named pytest
$ /usr/bin/python3 -m pytest --version
/usr/bin/python3: No module named pytest
```

No installation attempted. With pytest available, the equivalent command
is `python3 -m pytest -s test_ambient_weather.py` in the same environment.
The direct run includes the PIO word comparison, seed and message checks,
both directions, search and limits, rejection and recovery, and reset tests.
Development also included an ID 20 TX-to-RX smoke test and separate
reset checks. Total hands-on time was about 12 minutes including reading,
design, direct simulations and reporting.

## Common chip setup and integrity

Fresh four-machine chip per case with 2,048 × 16-bit store. The host
wrote STORE_BANK and read back **0x0** each time. All selectors are
lower half. Zero store words used. No STORE_DATA reads or writes, streams,
look-ups, addressed accesses or pages. No PIN_MATCH, four-line FIFO,
FIFO join, line coder, edge sync, loopback or SPI model. Each FIFO
has its default depth of four 32-bit words. TXLINK on SM1, SM2 and SM3
moves complete words forward. PIO_COMPAT = 0, INPUT_STAGE and MEASURED
clear, INPUT_SYNC_BYPASS = 0 (two synchronizer stages). All dividers
INT 1, FRAC 0. Both shifts left, no automatic pushes. Only the TX
modulator uses autopull. SM initialization includes FIFO clear, SM and
divider restart, then a forced jump to PC 0. All machines start together.

The digest uses CRC unit 0, set A, width 8, polynomial 0x31, initial
value 0x57, residue 0 and no inversion. The other unit is idle.
SET pins 24–26 select run (1), send (3) or off (0). Only TX SM1 or
RX SM2 owns it in its respective fresh chip. There is no owner change.
RX turns it off between candidates.

To see why this implements the specified XOR, let L be one zero-bit
step on a byte, left shift with truncation and XOR 0x31 if the old MSB
was set. Its inverse is precisely the right shift with conditional XOR
0x98 from the brief. An input one contributes 0x31 by linearity.
After 123 additional zero steps the last data bit's weight is
L^123(0x31) = 0x10. Each preceding bit has one more L, so the first
weight is L^39(0x10) = 0x3e and successive weights follow the given key
recurrence. L^163(0x57) = 0x64 supplies the fixed final XOR. The 123
zeros are internal shifts only. The covered 40 bits are the second byte
through humidity inclusive. TX shifts the register out MSB first.
RX clocks the actual digest byte through the same register after the
zeros. A matching byte cancels all feedback and gives zero. Since L
is invertible this comparison is exact. The tests independently use
the right-shifting key and XOR from the brief.

## Send evidence

The test hashes the UTF-8 strings `5:ambient_weather:0`,
`5:ambient_weather:1`, `5:ambient_weather:2` with SHA-256 and maps
the big-endian integers by 1 + remainder modulo 63. The results are
20, 1, 25 with no duplicates.

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | compose | 20 | Build 01 45, append ID, good battery, decrement channel, pack raw temperature and humidity |
| 1 | sign_frame | 30 | Forward the first 24 bits and extend the other 24 with digest |
| 2 | repeat_frame | 20 | Repack as two top-aligned 28-bit words and push the pair three times |
| 3 | modulate | 13 | Count 168 bits, autopull at 28 and drive pad 0 |

Total 83 resident instructions. The host writes four scalar TX0 values
(id, 3, 1125, 54) before enabling. Setup takes 377 clocks, 145 writes
and one read including program loads and enable. No host service after
enable. TX_HZ = 8,000. The whole trace has 2,415 clocks (301.875 ms).
External inputs stay zero. All bidirectional enables are zero for setup,
then only pad 0 drives, including final idle. The line is low for 294
more clocks before the first symbol. The first rising edge is at sample
675, zero-based. Each bit drives its value for four clocks and the
inverse for four, giving 500 µs halves and 1,000 bit/s. Three contiguous
56 ms copies have no intervening separator. The last half is followed
by 400 low clocks (50 ms). Equal levels merge. The test checks every
line sample, enable and external input, pulse bounds, copy equality,
constants, fields and digest. Multiples of 125 µs require no edge rounding.

| ID | Each of three copies in hex | Pairs | Last low µs | Faulty copy, also ×3 | Pairs | Last low µs |
|---:|---|---:|---:|---|---:|---:|
| 20 | 014514246536d8 | 123 | 50000 | 014514a465368a | 117 | 50000 |
| 1 | 01450124653615 | 123 | 50500 | 014501a4653647 | 126 | 50500 |
| 25 | 0145192465365b | 120 | 50500 | 014519a4653609 | 123 | 50500 |

TX wrong=True changes only compose PC 9, 0x4061 to 0x4021,
`in null, 1` to `in x, 1`. X still holds 1. These are validly
signed low-battery frames. The intended comparisons reject all three.
Retained faulty readings in order, one list per burst, are

```json
[{"model":"Ambientweather-F007TH","id":20,"channel":3,"battery_ok":0,"temperature_F":72.5,"humidity":54,"mic":"CRC"}]
[{"model":"Ambientweather-F007TH","id":1,"channel":3,"battery_ok":0,"temperature_F":72.5,"humidity":54,"mic":"CRC"}]
[{"model":"Ambientweather-F007TH","id":25,"channel":3,"battery_ok":0,"temperature_F":72.5,"humidity":54,"mic":"CRC"}]
```

## Receive evidence

| SM | Program | Words | Work |
|---|---|---:|---|
| 0 | midpoints | 32 | Acquire and track mid-bit edges, shift a rolling 56-bit window |
| 1 | candidates | 28 | Check prefix and temperature, suppress further candidates after success |
| 2 | verify_frame | 32 | Check digest on-chip using JMP PIN on CRC_OK (24) |
| 3 | fields | 27 | Check humidity, set IRQ 4 and push the five extracted scalar values |

Total 119 resident instructions. RX_HZ = 80,000. One clock is 12.5 µs.
PAD_IN_INV bit 0 is set, so the first physical rise reads zero. Each
midpoint supplies its new inverted level. SM0 checks the pin before
and after the possible bit boundary, at about 350 and 750 µs from the
midpoint. It waits for the next transition after the boundary window.
The watchdog restarts at PC 0 on the 132nd stalled tick. For a low
midpoint the wait begins 61 clocks after the edge, giving a timeout
at 192 clocks (2,400 µs). If a high midpoint was followed by a low
boundary, a polling loop watches for a rise and delays the start of
that wait by about 40 clocks. This accounts for the low starting half
a bit later. Timing has clock and polling granularity, and this second
path assumes a nominal half for the boundary position. No exact
cutoff claim under jitter. With either final bit, a 2,350 µs low between
local frames yielded one report and a 2,450 µs low yielded two.

SM0 reloads the constant 55 by PULL PEEK on reset, discards the first
55 incomplete windows and clears the previous success flag during
priming. It forwards every full rolling window as two words, so a bad
candidate cannot consume the start of a later one. SM1 accepts top
six bits all zero or all one then 010100, i.e. 01 or FD followed by
high nibble 4. The low nibble participates in the digest. The send
profile always uses 45. SM1 rejects raw temperature with top nibble F.
SM3 counts humidity down against 100 and rejects any excess. Only
after validation does it raise IRQ 4, visible to SM1 on pin 20.
It pushes battery low, channel minus one, raw temperature, humidity
and ID separately. The host converts units and names those values.

Setup is 488 clocks, 180 writes and one read, including the one TX0
constant and enable. Thereafter the driver runs every recording clock
and **1,024 extra clocks** (12.8 ms) including readout. Each full block
of 2,048 recording clocks ends with five status/read slots. The final
20 drain clocks have ten more slots. Each slot spends one direct bus
clock on rx_empty(3) and one on get(3) or idle. Thus there are
5 × floor(cycles / 2048) + 10 status reads, and five data reads per
reading. A full FIFO stalls the fifth push until service. Input stays
connected through all service clocks. No host access to the callback,
pad values, timing data or traces. The separate test bench verifies
the full supplied input and low drain, exact clock count and all output
enables zero from the first setup clock.

The local primary inputs are independent Manchester renderings of the
three normal messages above with the initial low half trimmed, three
copies per burst. Each has 17,400 clocks, 18,912 including setup and
drain. The three normal lists equal the declarations verbatim. RX
wrong=True changes only fields PC 4, 0xa0e6 to 0xa0ee,
`mov osr, isr` to `mov osr, !isr`. It corrupts restored fields after
the humidity sample was saved for checking. All three comparisons
reject the returned data. The full faulty lists are

```json
[{"model":"Ambientweather-F007TH","id":20,"channel":6,"battery_ok":0,"temperature_F":257.0,"humidity":201,"mic":"CRC"}]
[{"model":"Ambientweather-F007TH","id":1,"channel":6,"battery_ok":0,"temperature_F":257.0,"humidity":201,"mic":"CRC"}]
[{"model":"Ambientweather-F007TH","id":25,"channel":6,"battery_ok":0,"temperature_F":257.0,"humidity":201,"mic":"CRC"}]
```

Additional local results follow. The first signal has three bursts,
off-byte alignment, an FD prefix, a distinct second good copy in the
first burst, edge offsets up to four clocks and time scales 0.92, 1.08
and 1. The second has invalid temperature, humidity, prefix, type
nibble and digest. The third has a truncated burst, then a damaged
copy and two good ones. Only the first good reading of each valid
burst emerged.

```json
[{"model":"Ambientweather-F007TH","id":205,"channel":8,"battery_ok":0,"temperature_F":-40.0,"humidity":100,"mic":"CRC"},{"model":"Ambientweather-F007TH","id":0,"channel":1,"battery_ok":1,"temperature_F":343.9,"humidity":0,"mic":"CRC"},{"model":"Ambientweather-F007TH","id":255,"channel":5,"battery_ok":0,"temperature_F":-5.3,"humidity":31,"mic":"CRC"}]
[]
[{"model":"Ambientweather-F007TH","id":66,"channel":3,"battery_ok":1,"temperature_F":72.5,"humidity":54,"mic":"CRC"}]
```

## Limits and hardware

Fastest demonstrated send rate was the profile's 1,000 bit/s.
The fastest local receive example used 920 µs nominal bits (about
1,087 bit/s) with jitter. No rate sweep, 40 MHz run, RTL run, physical
board or RF test. For hardware, provide a stable clock, pad 0 pull-down,
compatible logic levels and an OOK front end for radio operation.
Preserve low idle through setup. Direct register access timing here
does not model SPI. A board needs a host able to drain the decoded FIFO
before backpressure reaches acquisition, with actual SPI timing budgeted
or a faster chip clock and suitably scaled dividers. Verify the input
pulse shape, clock accuracy, noise tolerance and readout margin there.
The receiver relies on a usable first rising edge and distinguishable
half and whole runs. No guarantees for arbitrary noise or malformed
signals outside the stated profile. Both verdicts await independent judging.
