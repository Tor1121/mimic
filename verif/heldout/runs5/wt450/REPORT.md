# WT450-TH • round 5

## Declaration before simulation

I interpret a normal send as three separately reset 36-bit events. For each
seed I use channel 2, battery OK, humidity 55%, temperature 22 °C and
successive sequence numbers 1, 2, 3. The leading field is C and the fixed
pair following the channel is 11. The host supplies only the house ID.

For both directions these are the JSON keys I use. The brief names the
model and logical fields but does not give a literal JSON schema. `model`
is the device name, `id` the numerical house ID, `channel` the one-based
channel, `battery_ok` 1 for OK and 0 for low, `humidity` integer percent,
`temperature_C` degrees Celsius in exact multiples of 1/16 without rounding,
and `sequence` the unsigned two-bit sequence. Integrity is even parity in
each of two columns. No integrity label is emitted. Each accepted event
makes one reading, even if another gave the same values.

Expected messages in send order, one group per call (no time or protocol)

```json
[[{"model": "WT450-TH", "id": 3, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 1},
  {"model": "WT450-TH", "id": 3, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 2},
  {"model": "WT450-TH", "id": 3, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 3}],
 [{"model": "WT450-TH", "id": 1, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 1},
  {"model": "WT450-TH", "id": 1, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 2},
  {"model": "WT450-TH", "id": 1, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 3}],
 [{"model": "WT450-TH", "id": 5, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 1},
  {"model": "WT450-TH", "id": 5, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 2},
  {"model": "WT450-TH", "id": 5, "channel": 2, "battery_ok": 1, "humidity": 55, "temperature_C": 22.0, "sequence": 3}]]
```

## Scope and status

I worked alone and offline in the supplied Mimic export
`2e17f740fb854a58653172cb1c84a499c2916902`. The two blocks in
BRIEF5.md, encoded with their final LF, matched both listed SHA-256
digests. The description suffices to construct complete messages. The
table gives OOK_PULSE_DMC, short 976 µs, long 1,952 µs, reset 18,000 µs,
tolerance 100 µs. No external data, decoder or generator was used.

| Direction | Local observation | Independent verdict |
|---|---|---|
| Send | 3/3 complete series matched clock for clock, 3/3 controls differed | Pending exact decoder |
| Receive | 3/3 self-made series matched, 3/3 controls differed | Pending three hidden recordings |

I submit both full directions for judging. No partial claim, hardware
limit or independent pass is claimed. Local controls show different
outputs on identical inputs. Only the organiser can establish the six
required comparisons per direction.

## Bench and accounting

Each invocation begins with a fresh `mimic.sim.Sim` with store enabled,
four 32-slot machines, separate four-word TX and RX FIFOs per machine
and 2,048 × 16-bit store. Ordinary direct register bus, no SPI simulation.
The project assembler loads each program at address zero. Reset settings
include PIO_COMPAT = 0 (INPUT_STAGE = MEASURED = 0), INPUT_SYNC_BYPASS =
0 (two clocks), no loopback, inversion, line coding, edge sync, FIFO
joining during operation, PIN_MATCH, PIN_MATCH_B or four-line FIFO mode.
Every used divider is INT 1, FRAC 0. SM initialization restarts each
machine and divider. Enable restarts the active dividers together.
Both directions use 62,500 Hz, hence one clock and tick per 16 µs.
Pad 0 has a low pull when released. High means mark. All trace indices
below start at zero.

In each direction `store_banks()` requested and read back **0x0**
(host, TX, RX/lookup, pages all lower bank). No bank changes in flight.
No page swaps, TX streams, lookups or machine-addressed store reads or
writes. The only data store use is the ordinary RX stream below and its
host readback. FIFO links run forward in SM order. The host never
competes for a linked or streaming FIFO, makes no FIFO reservations and
never calls get(). No host service during either exchange.

| SM | TX program / words | RX program / words |
|---|---|---|
| 0 | packet / 22 | widths / 32 |
| 1 | parity / 20 | decode / 32 |
| 2 | modulate / 30 | bounds / 30 |
| 3 | unused | fields / 26 |
| Total | 72 across 3 | 120 across 4 |

### Integrity in both directions

Only SM1 owns the first CRC unit, set A. Width 2, polynomial 1
(left-aligned 0x40000000, implicit x²), zero start, zero residue,
no inversions. Second unit unused. For state (a,b), one bit u produces
(b,a XOR u). Two bits u,v therefore give (a XOR u,b XOR v). Starting
at (0,0), exactly 17 pairs give the two parity bits in order. Feeding
those two bits back gives zero. This covers every bit from the C
through the sequence. SM1 lowers CRC_EN between rows. No owner change.
The test oracle counts ones in the two columns separately.

## Send

Big-endian SHA-256 of the UTF-8 strings `5:wt450:0`, `5:wt450:1`,
`5:wt450:2`, reduced modulo 15 plus 1, gives 3, 1, 5. No duplicate.
The only host FIFO traffic is one 32-bit TX0 write per call, the logical
ID. SM0 shifts left to form the first 32 bits, then the sequence in
the top two bits of a second word, three times. Field widths in wire
order are 4,4,2,2,1,7,12,2,2, all MSB-first. In particular 01 encodes
channel 2, 11 is fixed, 0 means battery OK, 0110111 is 55 and
0x480 = (22 + 50) × 16. SM1 takes six words through TXLINK. For each
row it shifts 32 + 2 bits left with CRC_EN, then two more with CRC_SEND.
It passes 108 single-bit values to SM2 through the second link.
Backpressure can stall those pushes while SM2 emits a bit or reset.

SM2 starts at PC 18 and toggles at every bit start, initially to high.
It dispatches through OUT PC on the data bit and toggles again at tick
61 for a one. Both paths meet at tick 63. Each bit lasts 122 clocks.
The two parity columns have even weight, so the number of runs is
36 plus an even number. Thus every complete event ends its data low.
SM2 drives a 183-clock mark, then low. The next first edge is
1 + 3 + 4 × (1 + 24 × 32 + 1) + 32 + 9 = 3,125 clocks after
that falling edge. After the third event it waits for another word
with the pad held low. Run length just bounds the recording.

Setup costs 120 register writes and two reads, including 72 IMEM_DATA
writes, 98 sequenced writes in total and a bank access with one extra
clock. This takes 319 clocks. First mark after 33 more clocks.
All six traces have 23,452 clocks. External inputs are zero throughout.
OE is zero during clocks 0–313 and exactly 1 thereafter. The line is
low before clock 352. Event starts are at 352, 8,052 and 15,752.
Each has 4,392 data clocks, 183 trailer clocks and 3,125 low clocks,
including the final space. Rounded edge differences equal exact times
976, 1,952, 2,928 and 50,000 µs. The test compares the entire ordered
run list and verifies pad levels, enables, input, duration and pair bounds.

| ID | Three normal words in hex | Pairs | Three control words in hex | Pairs |
|---|---|---:|---|---:|
| 3 | C37374805 C3737480A C3737480F | 82 | D37374804 D3737480B D3737480E | 83 |
| 1 | C17374807 C17374808 C1737480D | 80 | D17374806 D17374809 D1737480C | 81 |
| 5 | C57374806 C57374809 C5737480C | 81 | D57374807 D57374808 D5737480D | 83 |

Send control changes only packet PC 1, `set x, 12` → `set x, 13`
(0xe02c → 0xe02d). Every row has the wrong leading nibble D and
consistently recomputed parity. The comparison still expects C.

**Retained failure.** An initial ID 3 smoke run had 23,453 clocks,
with gaps of 3,124, 3,124 and 3,128 clocks. Its three readings survived
replay into a fresh RX Sim but the reset timing failed the profile. I increased the PIO
gap setup delay by one tick and corrected the pipeline fill count from
34 to 33. All results in the table use the corrected timing.

## Receive

The callback is used by Sim alone. The driver arms during low idle,
runs the supplied clock count without inspection and reads only decoded
fields from the store. No pad is driven. SM0 starts at PC 8 and tests
for a first high every clock. Each sensed edge is a fresh time origin.
It checks the old level at tick 53 and waits for the edge at 54–68.
The exact watchdog fires on stall 16, dispatching via X to the second
window. After checking the old level at 114 it accepts an edge at
115–129. Both polarities use the same schedule. These are the outward
integer bounds of (976 ± 100)/16 and (1952 ± 100)/16. This accommodates
edge quantization and can accept up to 12 µs beyond the nominal
tolerance on this clock grid. It does not promise glitch rejection
between samples.

SM0 autopushes five-bit tokens 13 (short), 24 (long) or 2 (boundary).
An early transition or timeout beyond the long window ends the row.
For valid input this occurs during the three-half trailer. The receiver
does not require an exact trailer width. Before another start, it looks
for low and qualifies the reset over 1,125 clocks, sampling every 35
clocks in the loop and checking again at tick 1,124. It can finish
the prior reading before this rearm. A qualifying reset is needed
between events. It never infers a missing data run.

SM1 starts at PC 2. A long gives zero, two shorts give one. A long
following an unpaired short discards the row. SM1 checks the first
four shifted bits for C, shifts the remaining 32 bits over them,
tests CRC_OK on pin 24 after all 36 bits and waits for the boundary.
Incomplete or excess data fail. The all-zero discard marker cannot
be a valid payload because the channel must be followed by 11.
SM2 rejects humidity above 100 and offset temperatures above 125 °C,
including nonzero fractions at 125. SM3 requires 11 and at least 15 °C
offset, then outputs six separate words for ID, zero-based channel,
low battery, humidity, temperature code and sequence. The host converts
the three encoded scales and names the fields. It never unpacks bits,
checks validity or deduplicates events.

Setup takes 485 clocks with 179 writes and one read, including 120
IMEM_DATA writes, 152 sequenced writes total and one extra bank clock.
STREAM_RX takes the low halves of SM3's words into [0,1020), capacity
170 complete events per arming. No claim beyond that buffer.
For N input clocks, receive takes exactly N + 3,644 clocks. After N it
allows 1,600 silent clocks for completion. The trailer timeout, links,
comparison loops and pushes fit within that interval even for humidity
100 and offset temperature 125. The bus then reads stream progress
(one clock), stops the quiescent stream with a zero count (one),
writes STORE_PTR before any STORE_DATA read (two), reads W written
words (2W), then idles 2 × (1020 − W) clocks. No uninitialized reads.
For a normal series W = 18. For the control W = 0.

Local RX results for IDs 3, 1, 5 were exactly the three JSON groups
above, in order. Each fresh callback started immediately after arm.
Each series occupied 23,100 input clocks. Tests verify all external
samples and zero output and OE across setup, input and drain. The
control changes only decode PC 17, `set y, 12` → `set y, 13`
(0xe04c → 0xe04d). It expects D instead of C and returned `[]`,
`[]`, `[]` on the identical series.

Additional self-made tests covered exact −35 and +75 °C, −7.0625 °C,
zero and 100% humidity, all channels and sequence codes across tests,
battery low, identical repeats, ±6 and ±7 tick width excursions,
1,125-clock reset, suppressed start after 1,124 clocks, zero recorded
final idle with drain, and empty input. A separate recording included
bad magic, bad fixed pair, each parity column corrupted, changed data,
humidity 101, temperatures one sixteenth outside each bound, truncated
and overlong rows, malformed runs and a final valid row. Only the final
valid reading emerged.

## Reproduction and limits

From the exported mimic root, using Python 3.12.14 and the supplied
assembler, host, store and Sim from the revision above

```sh
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/wt450
python3 -m mimic.asm wt450.pio
python3 -B -u test_wt450.py -v
```

The test module uses unittest.TestCase and is also collectable with
`python3 -m pytest -p no:cacheprovider -q test_wt450.py`.
Both `python3 -B -m pytest --version` and
`/usr/bin/python3 -B -m pytest --version` reported
`No module named pytest`. No installation was attempted. The built-in
runner executed all six tests successfully in 34.655 s. An earlier
five-test run passed in 38.035 s before adding the final reset sample
and reset/drain test.

The only demonstrated nominal data rate in either direction is
1,000,000 / 1,952 ≈ 512.30 bit/s. A complete TX event occupies
123.2 ms including reset, about 8.12 events/s. RX also accepted a
synthetic boundary case with all short and long widths reduced by
seven ticks (36 bits in 4,042 clocks, 556.66 bit/s on average over
that data portion, the fastest local RX example). No frequency sweep, 40 MHz run, RTL, SPI or board test.
Hardware would need a stable clock or a revalidated divider, a low
pull, suitable logic-level OOK transmitter and receiver interfaces,
and a real host respecting SPI timing and the buffer limit. The
direct-bus setup and drain clock counts apply only to this simulation.

Elapsed workspace time from reading the brief to packaging was about
10 minutes (02:43:59 to approximately 02:54 UTC).
