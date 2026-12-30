# TS-FT002 · round 5

## Declared readings and local comparison contract

Before testing, I fixed a TS-FT002 depth and temperature reading at 347 cm,
22.3 °C (code 623), flags 5, interval nibble 8 (30 s), unused byte 0.
Each burst has two identical packets separated once. Only its first row
yields a reading. The intended ordered lists for seeds i = 0, 1, 2 are

```json
[{"model":"TS-FT002","id":38,"depth_cm":347,"temperature_C":22.3,"flags":5,"interval_s":30,"mic":"CHECKSUM"}]
[{"model":"TS-FT002","id":24,"depth_cm":347,"temperature_C":22.3,"flags":5,"interval_s":30,"mic":"CHECKSUM"}]
[{"model":"TS-FT002","id":57,"depth_cm":347,"temperature_C":22.3,"flags":5,"interval_s":30,"mic":"CHECKSUM"}]
```

I used the specified SHA-256 rule with range 1–63. No duplicate was
skipped. In byte order, with bit 0 sent first in every byte, I expect

```text
38   fa 26 11 15 5b 8f 26 00 2a
24   fa 18 11 15 5b 8f 26 00 14
57   fa 39 11 15 5b 8f 26 00 35
```

The same keys describe reception. `model` is the device type, `id` the
unsigned ID byte, `depth_cm` integer centimetres, `temperature_C`
(code − 400) / 10 in °C, `flags` the unsigned high nibble of byte 4,
`interval_s` the decoded seconds and `mic` the integrity label.
No additional rounding. The brief specifies meanings but no JSON key
spellings. Compare by these meanings, omitting only time and protocol.

## Scope and reproduction

I submit both directions for full comparison. Neither has an independent
verdict yet. I make no partial or hardware-limit claim. All comparisons
below are local, using only my messages and the frozen simulator. The
organiser's decoder, answers and real recordings were unavailable.

I used the supplied clean Mimic export identified in BRIEF5.md as
`2e17f740fb854a58653172cb1c84a499c2916902`. Both fenced reference
blocks matched their declared SHA-256 digests including LF. I used
Python 3.12.14 and this export's `mimic.asm.assemble`, `mimic.sim.Sim`
and direct StoreBus. Run from the export root with the directory in
its requested location.

```sh
cd verif/heldout/runs5/ts_ft002
export PYTHONPATH=../../../../sw PYTHONDONTWRITEBYTECODE=1
python3 -V
time python3 -B -u test_ts_ft002.py
```

For an environment with pytest, the corresponding command is
`python3 -B -m pytest -q -s test_ts_ft002.py`. I ran the same five test
functions through their direct Python entry point. The environment had
no pytest executable and importing pytest with both python3 and
/usr/bin/python3 gave `ModuleNotFoundError: No module named 'pytest'`.
I did not install packages or use a network. An initial local loopback of
the full 55,561-clock ID 38 send into a fresh armed Sim also returned
the first declared list, finishing at clock 57,070 including setup and drain.

## Common resources

Both clocks are fixed at 250,000 Hz. Every active machine uses divider
INT 1, FRAC 0, one tick per 4 µs. PIO_COMPAT is explicitly 0, including
INPUT_STAGE and MEASURED. INPUT_SYNC_BYPASS remains 0, giving the ordinary
two-clock input synchroniser. No inversion, loopback, line coding, edge
sync, watchdog or side-set. The simulated bench uses fresh chips with
four 32-word instruction memories and the 2,048 × 16 store. On both paths
`store_banks()` writes and reads back 0x0, selecting the lower half for
all users. Neither half stores data or pages. There are no STORE_DATA
accesses, addressed operations, streams, look-ups, page loads or swaps.
PIN_MATCH and PIN_MATCH_B are off. No four-line FIFO mode, narrow host
words or FIFO joins. TXLINK connects successive four-word FIFO pairs.
Only the last RX machine's output is read by the host. No shared read
reservations or pending store transfers.

The primary CRC unit uses set A, width 8, polynomial 0x01 (x⁸ + 1),
residue zero and no inversion. Each bit rotates the eight positions by
one and XORs the incoming bit into the wrapped position. Eight steps
restore the old orientation and XOR in that byte in wire order.
Consequently the top eight register bits contain the bit reversal of
the running byte XOR. Sending them top first is LSB-first byte order.
There is one owner per direction, no handoffs, and CRC_EN goes low
between rows. The auxiliary unit stays idle. No other CRC or parity
field is specified.

## Send

Three machines use 82 instructions. SM0 `pack_fields` (31) takes three
ordinary FIFO inputs, 623, 347 and the seed ID. It splits and places the
two 12-bit quantities, inserts the flags, interval, unused zero, type
0x11 and sync 0xFA, then queues the two 32-bit words twice. SM1
`serialize` (24) shifts right, clocks the CRC unit from zero on 64
one-bit OUTs, then selects CRC_SEND for eight more. Both rows include
the sync and unused byte in the XOR. Each shift precedes a separate
blocking push, so waiting for downstream room never repeats a CRC step.
SM1 inserts one separator token between packets and one terminal token
after the second. SM2 `ppm` (27) is the only pad writer. SM3 is unused.

Each high takes 125 ticks. The four low paths take 116, 237, 469 and
12,500 ticks including loop transitions. For the terminal low, the PIO
counts 12,498 ticks before IRQ 0, then issues it and stays low. The
next direct read observes it. No host action controls a pad transition.
The completion poll timeout is above even a burst of all ones.

Setup through enable takes 347 clocks, 131 register writes including
82 IMEM_DATA writes, and one STORE_BANK read. Host silence follows for
47,000 clocks, then one IRQ read per clock until completion. No writes
or FIFO service follow enable. Times below include all clocks and use
zero-based trace indices. For all six runs pad 0 OE is off until index
347 and stays on thereafter. Its first high starts at 378. Every external
input and all other output bits remain zero. Each recording has exactly
146 pairs. The tests round absolute edge times to µs, check all 146
highs at 500, the bit lows at 464 or 948, pair 73 at 1876 low, pair 146
at 50000 low, and both packet images. Pad 0 rests low when released.

| ID | Program | Total clocks | IRQ reads | Packet hex, each of two | Local result |
|---:|---|---:|---:|---|---|
| 38 | normal | 55561 | 8214 | fa2611155b8f26002a | declared list 1 |
| 24 | normal | 55077 | 7730 | fa1811155b8f260014 | declared list 2 |
| 57 | normal | 56045 | 8698 | fa3911155b8f260035 | declared list 3 |
| 38 | faulty | 54835 | 7488 | fa2611155b8f260000 | [] |
| 24 | faulty | 54593 | 7246 | fa1811155b8f260000 | [] |
| 57 | faulty | 55077 | 7730 | fa3911155b8f260000 | [] |

The only send mutation is SM1 address 8, `set pins, 3` → `set pins, 1`
(0xe003 → 0xe001). It leaves CRC_SEND low. The depleted OSR supplies
eight zeros, and the same local comparison rejects all three XORs.
The shortest valid burst, ID 24, takes 218,796 µs from first rise through
the entire final space, about 658.15 data bits/s counting both packets.
The shortest data symbol takes 964 µs, equivalent to 1037.34 bits/s
for consecutive zeros.

## Receive

Four machines use 120 instructions. SM0 `gaps` (27) alone observes
pad 0. After the synchronised fall, an observed rise by tick 176 is a
zero, by tick 300 a one, otherwise the first row ends. A rise by tick
500 keeps the receiver inside this burst, suppressing later rows.
Beyond tick 500 it rearms. These are 704, 1200 and 2000 µs on the
sample grid. The short/long midpoint is 706 µs, between samples.
The longest polling interval in the classification loops is 16 ticks
on the first row and 20 ticks when skipping. This assumes marks span
the polling gap as they do in the specified profile. It does not
independently qualify high widths or remove glitches.

SM1 `sync_suffix` (32) recognises 01011111, 1011111 or 011111 in
time order. For 71 bits the omitted first bit is 0. For 70 the missing
low two bits are binary 10, hence 0 then 1 on the LSB-first wire.
These three strings are prefix-free. SM1 checks five leading bits and
the exact remaining run of ones, then forwards data and the row-end
token. SM2 `check_row` (29) requires precisely 64 further bits before
that token, enforcing the corresponding original lengths of 72, 71
or 70. Initialising the CRC to 0x5F accounts for the restored 0xFA
sync starting from zero. Each one-bit IN contributes, including all
unused and checksum bits. The two-bit OUT dispatches do not. Only
CRC_OK at the exact boundary releases both buffered words to SM3.

SM3 `fields` (32) checks type 0x11 before any host output and drops
the other word too on mismatch. It emits five separate FIFO words
in order, ID, depth, flags, temperature code and seconds. It joins the
two depth parts and two temperature parts on chip. Interval codes 7
and 15 give 5 s, 8–14 give 30 s, 0 gives 180 s and 1–6 give 0 s.
The host labels these complete values and converts temperature units.

Arming takes 485 clocks, 179 writes including 120 IMEM_DATA words and
one STORE_BANK read. External low idle covers setup. For each complete
4096-clock block the last 16 clocks serve eight slots. Each slot reads
FSTAT with rx_empty(3), then takes one clock for a get(3) if available
or a silent clock otherwise. This drains decoded fields only. After
the recording remainder the fixed drain is 1024 clocks (4096 µs),
1008 silent and 16 for the same service. Even a last falling edge at
the boundary has time for the two synchroniser clocks, row-end decision
at tick 308 and downstream processing. The five-word output can pause
at the four-word FIFO until service. No host reads other FIFOs.
There are 8 × (floor(cycles / 4096) + 1) status reads and five data
reads per returned reading. No timing depends on the returned fields.

For each local case I generated a separate burst with a full second
packet. Both programs saw identical inputs. In every RX test the exact
callback samples were present and OE and pad output were zero for the
entire run, setup and drain included.

| ID | First row bits | Recording clocks | Total clocks | Normal | Faulty |
|---:|---:|---:|---:|---|---|
| 38 | 72 | 55183 | 56692 | declared list 1 | [] |
| 24 | 71 | 54458 | 55967 | declared list 2 | [] |
| 57 | 70 | 55064 | 56573 | declared list 3 | [] |

The only receive mutation is SM3 address 4, `set y, 17` → `set y, 16`
(0xe051 → 0xe050). It compares against 0x10, discarding each valid
0x11 reading. The same list comparison detects all three omissions.

## Further checks, elapsed time and limits

I compared the two assembled variants in each direction word by word.
The changes listed above were the only differences. The direct test
run printed the following timings.

```text
test_inputs PASS 0.004 s
test_send PASS 17.243 s
test_receive PASS 19.686 s
test_fields_and_repeats PASS 65.37 s
test_bad_rows_and_recovery PASS 39.409 s

real    2m21.942s
user    2m20.793s
sys     0m1.069s
```

Elapsed work from unpacking to packaging was about nine minutes on
the bench clock. The direct run had no unexpected simulation failures.
The six deliberate failures and the unavailable pytest runner are
recorded above.

The extended RX test returned 20 readings in four five-burst recordings.
It exercised all 16 interval nibbles, nonzero unused bytes, temperatures
on both sides of zero, field extremes, repeated identical bursts,
a 37-clock idle prefix and a last mark ending at the recording boundary.
Marks varied by up to 60 µs and nonterminal gaps by up to 72 µs.
The fastest observed local RX symbol was 440 + 392 = 832 µs
(1201.92 bits/s equivalent). These rates are demonstrations only.
The malformed-row test changed a covered unused bit, sent a different
type or sync with recomputed XOR, and tried first rows of 3, 7, 28,
71 (tail missing), 73 and 69 bits. Each of three recordings contained
three bad first rows with intact second rows followed by a good first
row with a damaged second. Each returned just the ID 38 reading.

No 40 MHz run, SPI timing simulation, RTL run, RF tests or physical
measurements. Hardware needs a stable clock, common ground, pad 0
pull-down and a compatible digital interface to an OOK transmitter
or demodulated receiver. A real controller needs to load the programs
and drain the decoded FIFO at a sustainable rate. The simulated
one-clock register accesses are not SPI timings. With slower real
polling the terminal low continues indefinitely after completion.
Clock tolerance, noisy edges and electrical levels remain unverified.
