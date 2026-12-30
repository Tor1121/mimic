# Funkbus remote · held-out round 5

## Declarations before testing

Send one row without optional preamble for each ID, in the given order.
These are my expected readings, one list per call.

```json
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":25,"battery_ok":1,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":3,"battery_ok":1,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":31,"battery_ok":1,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
```

Receive uses the same key conventions. Model names the device. Type and subtype
are the two checked header constants. ID is the unsigned 20-bit identifier.
Battery OK is one minus the low-battery bit. Command, group and action are
the unsigned 3-, 2- and 2-bit codes respectively. Repeat and longpress are
independent one-bit repeat and long-press indicators. All are dimensionless
exact integers, without rounding. The mic label means both parity and the
four check bits passed. No reserved bits are published. The brief gives
logical fields, without a literal JSON schema. I use these names for their
meanings, including the checked type and subtype for clarity.

The TX control changes command 5 to 4. The RX control reports battery low
in place of battery OK. Each comparison uses unchanged expected values.

## Scope and local verdicts

- **Send** — Full profile submitted. Three exact local waveform matches
  and three mismatches with the faulty program. External verdict pending.
- **Receive** — Full field set submitted. Three exact local list matches
  and three mismatches with the faulty program. External verdict pending.

These are local results only. No hidden recordings or organiser decoder
were available or used. No partial claim, hardware limit claim, omitted
payload field or inferred repeat suppression. The optional preamble is
omitted on send. The description and table have the two stated SHA-256
digests. I found enough information to build a complete nominal message.

## Setup common to both directions

I worked alone from the supplied export of Mimic
`2e17f740fb854a58653172cb1c84a499c2916902` and BRIEF5.md, offline.
I read docs/start-here.md, docs/tutorial.md, docs/isa.md and docs/registers.md.
I used `mimic.asm.assemble`, `mimic.sim.Sim(store=True)` and the direct
register bus. Fresh chips have four machines of 32 instructions each and
2,048 16-bit store words. No change to the implementation.

All active machines have INT 1, FRAC 0, with simultaneous divider restart
and enable. PIO_COMPAT = 0, including INPUT_STAGE = MEASURED = 0.
INPUT_SYNC_BYPASS = 0, normal two-clock input synchronisation. No pad
inversion, loopback, line coder, edge sync, watchdog or PIN_MATCH.
Pad 0 is the only wire, pulled low when released. High is mark.

Accepted STORE_BANK readback **0x0** on every setup, all four selectors
in the lower 1,024 words. Only program pages use the store. Each
`store_page` writes STORE_PTR then 32 words including zero padding.
There are no host STORE_DATA reads, ordinary or wide streams, look-ups,
addressed machine reads or writes, bank changes during operation, or
four-line FIFO transfers. No reads from linked FIFOs by the host.
All pages run from 0, with wrap 0..31, and the page select is SET 27..31.
The first programs are installed directly in instruction memory. No
host page requests. Only SM1 (TX) or SM2 (RX) attaches to CRC unit 0.
No ownership handoff, CRC_ROUTE = 0, unit 1 unused. Control is optional
three-bit side-set from 24. All CRC starts and residues are zero, no
inversion. Each new run has an intervening disabled interval.

### Why the check works

SM0 on TX or SM1 on RX supplies two words, first 32 bits then 16 bits,
earliest bit in position zero. The common `fold` program feeds exactly
32 + 11 single OUTs, then a zero, to parameter A (width 4, polynomial 1,
i.e. x⁴ + 1). Each step rotates the high bit back to the bottom, XORed
with the incoming bit. Four steps XOR a whole MSB-first nibble into the
previous state. Thus the result n is the specified XOR of eleven nibbles,
with no contribution from the transmitted parity bit. Its population
parity equals the parity of all 43 data bits.

In SEND mode the program reads virtual input 25 before each shift,
collecting the four bits of n, then disables the CRC. It branches on
2n. Zero bypasses the table with X already zero. For n = 1..15, page 1
at address 2n sets X to the parity bit in position 0 followed by the four
check bits in wire order. The table is the XOR map with columns 12, 2, 8,
3 from high to low. The tests compute that map separately and exercise
every n on RX. No host code in the driver computes a message check.

## Send evidence

Seed indices 0, 1, 2 give 25, 3, 31 by big-endian SHA-256 of the stated
UTF-8 strings modulo 63, plus 1. No duplicates. The one host FIFO write
is the logical ID. The PIO builds type, subtype, ID and flags, including
the five reserved zeros. The two zero bits before battery are at 28–29,
battery low at 30, then zeros 31–32. Command is 33–35, group 36–37,
reserved 38, action 39–40, repeat 41, long press 42, parity 43 and
check 44–47. Everything through bit 43 is LSB first.

| Machine | Initial instructions | Store continuation |
| --- | --- | --- |
| 0 | fields_tx 21 | none |
| 1 | fold 25 | page 1 suffix 32, page 2 finish_tx 14 |
| 2 | modulate 32 | none |
| 3 | disabled | none |

Three active, 78 initial instructions, 46 more in 64 store words
at 32..95. FIFO links 0 → 1 → 2 each transfer two words. The finish
page combines X and the last eleven data bits and computes the parity
of just the check nibble with parameter B (width 1, polynomial 1).
The first 44 bits have even weight. There are 48 plus the number of
ones runs, so the last data level is high iff that nibble has odd
weight. In that case IRQ 4 (virtual input 20) requests a 30-clock
start delay. Otherwise the modulator appends a 30-clock high. Either
path has the same last falling edge. The chip generates every edge.

TX_HZ = 20,000. One half takes 10 clocks. The two modulator paths
hold one level for 20 clocks or switch after 10 and again at 20,
consuming exactly one bit per 1,000 µs. Autopull at 32 crosses the
word boundary. Fastest demonstrated TX data rate 1,000 bit/s.

Setup costs 192 writes and one read, 470 clocks including enable.
There is no host service after enable. The fixed observation of 2,510
further clocks includes all preparation, the frame and final space.
In all six tests the 2,980 samples include external input zero throughout,
OE zero on clocks 0..986, then exactly 1 from 987 through 2979. Output
equals resolved line throughout. Last falling edge at sample 1980.
Final low is driven for 1,000 clocks (50,000 µs). All mark and space
durations are exact integer microseconds. Each test compares every
sample from first mark through final space, including pair count and
timing limits. No setup clocks are removed from the returned Sim.

| ID | Fault | 48 bits, earliest first | n | First high sample | Pairs |
| --- | --- | --- | --- | --- | --- |
| 25 | off | 001011001001100000000000000000000101010100111101 | 13 | 1020 | 32 |
| 25 | on | 001011001001100000000000000000000001010100101111 | 9 | 990 | 32 |
| 3 | off | 001011001100000000000000000000000101010100100000 | 0 | 990 | 30 |
| 3 | on | 001011001100000000000000000000000001010100110010 | 4 | 1020 | 30 |
| 31 | off | 001011001111100000000000000000000101010100110111 | 11 | 1020 | 33 |
| 31 | on | 001011001111100000000000000000000001010100100101 | 15 | 990 | 32 |

The sole TX mutation is SM0 address 9, `set x, 5` → `set x, 4`
(0xe025 → 0xe024). Each trace fails the same nominal comparison.
A second check confirms complete command-4 waveforms with recomputed
integrity, corresponding to the following messages.

```json
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":25,"battery_ok":1,"command":4,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":3,"battery_ok":1,"command":4,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":31,"battery_ok":1,"command":4,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
```

## Receive evidence

| Machine | Initial instructions | Store continuation |
| --- | --- | --- |
| 0 | intervals 31 | none |
| 1 | rows 32 | none |
| 2 | fold 25 | page 0 fold 25, page 1 suffix 32, page 2 finish_rx 19 |
| 3 | validate 29 | page 3 validate 29, page 4 publish 21 |

Four active, 117 initial instructions. Pages 0..4 contain 126 instructions
including reload copies, occupying 160 words at 0..159. All three links and
page swaps are autonomous. SM0 → SM1 transfers one token per run or
boundary. SM1 → SM2 transfers two words per complete candidate. SM2 → SM3
transfers two words per integrity pass. All FIFO depths are four per
direction with blocking operations.

RX_HZ = 80,000. SM0 starts waiting for a rising edge on GPIO 0. It
classifies both polarities relative to the last edge. Short and long
nominals are 40 and 80 clocks. The two-tick polling loops split at
about 60 clocks (750 µs, the midpoint in the overlapping tolerance
bands). Very short runs below about 16 clocks and overlong runs beyond
about 104 clocks break the row. A long run waits for the other level
before posting the boundary. This also separates the 1,500 µs high
tail, 2,000 µs or longer resets and 4,000 µs preamble. It does not
distinguish the causes of a boundary. This is an implementation choice
for the supplied profile. Sampling phase and branch latency affect
borderline widths by several clocks. Exact behaviour at noise, tolerance
overlaps or gap thresholds is unverified against the external decoder.

SM1 maps a double to 0 and two singles to 1. A single followed by a
double loses the row. It saves the first 32 and then 16 bits, ignoring
extra bits until a delimiter. SM2 compares received and calculated
five-bit suffixes by feeding them in the same order through B (width 5,
polynomial 1, x⁵ + 1). Their XOR must be zero. SM3 checks both header
nibbles and all five reserved bits before extracting seven unsigned
values with OUT and inverting battery low. Only these finished fields
reach the host. The dictionary supplies constant labels for the verified
type, subtype, model and integrity. Each valid row is published separately,
even for repeats.

Setup is 342 writes and one read, 811 clocks including enable. The
driver runs exactly the recording plus 1,024 drain clocks (12.8 ms),
including all bus accesses. Every complete 32-clock interval contains
30 silent clocks, one FSTAT read via rx_empty(3), then one get(3) if
nonempty or one silent clock. The final remainder is silent. One valid
record costs seven FIFO reads. The service cadence does not depend on
wire timing. No host read competes for a linked FIFO or inspects the pad.

The local input is separately generated from the nominal messages
declared above, one row per fresh chip, starting immediately after arm.
At 1,000 nominal bit/s the three recordings take 7,840, 7,960 and
7,840 clocks including the 50 ms low. With setup and drain the totals
are 9,675, 9,795 and 9,675, with 277, 280 and 277 status reads. All
six nominal/control runs kept OE zero on every clock. The three
unmodified lists matched the declarations verbatim. The sole RX
mutation changes SM3 page 4 address 4, `mov osr, ~x` → `mov osr, x`
(0xa0e9 → 0xa0e1). Actual control lists, all rejected against those
same declarations, were

```json
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":25,"battery_ok":0,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":3,"battery_ok":0,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
[{"model":"Funkbus-Remote","type":4,"subtype":3,"id":31,"battery_ok":0,"command":5,"group":2,"action":1,"repeat":0,"longpress":1,"mic":"CHECKSUM"}]
```

Additional self-generated cases passed with four ordered rows including
repeat and long-press changes, a preamble, jitter up to ±150 µs and a
final falling edge at drain start. Sixteen rows covered all fold indices
with extra bits after bit 48. A damaged sequence exercised both header
nibbles, every reserved position (with integrity recomputed), a data
error, parity, all four check positions, truncation and an unpaired
short. The following valid row was recovered on its own. Fastest
nominal RX rate tested was 1,000 bit/s. No speed sweep.

## Reproduction and limitations

Python 3.12.14, project assembler and simulator from the frozen export.
From the Mimic root, the following runs the pytest-compatible unittest
cases without an external dependency.

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/funkbus_remote
time python3 test_funkbus_remote.py
```

I also used inline Python to verify the brief hashes and seeds, inspect
assembled lengths and words, and exercise send and three round trips
using the TX samples repeated four times at the RX clock. All round
trips returned the declared messages. The independent test run printed

```text
Ran 6 tests in 20.856s

OK
```

Wall time 21.146 s. For pytest use `python3 -m pytest -q -s test_funkbus_remote.py`
in the same directory. Pytest itself was unavailable offline.
The two version checks and the initial assembly failure were

```text
$ python3 -m pytest --version
/opt/codex/runtimes/codex-primary-runtime/dependencies/python/bin/python3: No module named pytest
$ /usr/bin/python3 -m pytest --version
/usr/bin/python3: No module named pytest
mimic.asm.AsmError: line 144: jmp target must be in the range 0..31, got 32
```

The first modulator draft used 33 instructions. Wrapping on the idle
low SET removed the separate parking jump and fit 32. No failed
simulation cases were excluded. No 40 MHz, RTL, FPGA, SPI or physical
radio test. Real hardware needs a stable clock and dividers giving
the specified tick rates, a low pull and compatible logic levels,
an OOK transmitter or demodulated receiver interface, plus host
bandwidth for the decoded FIFO. The direct-bus polling schedule is
not an SPI timing measurement. A board using a faster chip clock
would also need page and drain latency rechecked.

Elapsed local work from unpacking to report verification was about
8 minutes 35 seconds on the workspace clock. Before packaging, an
inline Python check parsed all nine report records and the six waveform
rows and matched them to the independent test reference. I used Python
zipfile with DEFLATE on the four named files under funkbus_remote/ and
checked archive CRCs and byte-for-byte readback.

The initial exclusive-create packaging command protected the input
archive with the same basename. It returned
`FileExistsError: [Errno 17] File exists: '/workspace/funkbus_remote.zip'`.
The output uses a separate delivery directory.
