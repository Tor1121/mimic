# GT-WT02 · round 5

## Preregistered messages

One temperature and humidity burst per call. Each burst has two identical
37-bit rows and produces one reading. In seed order the complete expected
JSON lists, excluding only time and protocol, are

```json
[{"model":"GT-WT02","id":53,"battery_ok":1,"button":0,"channel":2,"temperature_C":-4.2,"humidity":55,"mic":"CHECKSUM"}]
[{"model":"GT-WT02","id":29,"battery_ok":1,"button":0,"channel":2,"temperature_C":-4.2,"humidity":55,"mic":"CHECKSUM"}]
[{"model":"GT-WT02","id":23,"battery_ok":1,"button":0,"channel":2,"temperature_C":-4.2,"humidity":55,"mic":"CHECKSUM"}]
```

The same dictionary schema applies to reception, in burst order. `model`
names the sensor, `id` is its unsigned eight-bit ID, `battery_ok` is 1
for a good battery and 0 for low, `button` is the button bit, `channel`
is one-based, `temperature_C` is signed degrees Celsius in steps of
0.1, `humidity` is integer percent RH (10 maps to 0 and 110 to 100),
and `mic` identifies a verified additive checksum. No additional rounding.

## Scope and reproducibility

Full-profile submission for both directions. TX and RX each matched
3/3 local cases and differed on all 3 corresponding controls. Both
independent verdicts are pending. No partial claim or hardware-limit
claim. The exact decoder and hidden recordings were unavailable by design.

I used only the supplied export at `2e17f740fb854a58653172cb1c84a499c2916902`,
offline, alone. The input ZIP SHA-256 matched the supplied digest. Both
reference blocks, hashed as UTF-8 with one final LF, matched BRIEF5.md.
I read the four named manuals. Python 3.12.14, project `mimic.asm`,
`mimic.sim.Sim` and StoreBus from that export. From the mimic root:

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/gt_wt_02
python3 -m mimic.asm gt_wt_02.pio
time python3 -u test_gt_wt_02.py
```

The six pytest-collectable unittest methods ran in 27.657 s (27.910 s
wall time). No failed simulation cases. The offline environment returned
`No module named pytest` for `python3 -m pytest --version` and the
system Python check. I ran the same tests with unittest. To run under
pytest where installed, use `python3 -m pytest -p no:cacheprovider -q -s test_gt_wt_02.py`.
Other checks used Python with hashlib, itertools and the same driver to
verify hashes, compare assembled instructions and inspect local waveforms.

## Common bench settings

Fresh store-equipped Sim per case, direct register bus, one clock per
tick (INT 1, FRAC 0) on each used machine. PIO_COMPAT = 0, including
INPUT_STAGE and MEASURED clear. INPUT_SYNC_BYPASS = 0, normal two-clock
input synchronizer, no edge sync. SM initialization restarts machines
and dividers. No loopback, line coder, CRC attachment or ownership
(CRC_EN stays low), PIN_MATCH, four-line FIFO transfers, autopush,
autopull, FIFO join, look-up, addressed store writes or TX streams.
Ordinary four-word FIFOs, 32-bit host transfers. No host RXF reads or
reservations. All input and output clocks retained, including setup,
direct-bus transactions and idle. The two clocks below are simulation
choices. No 40 MHz run, SPI timing test, RTL test or physical measurement.

## Send

For i = 0, 1, 2 the big-endian SHA-256 of UTF-8
`5:gt_wt_02:i` with i replaced by unpadded decimal, modulo 63 plus 1,
gave 53, 29, 23. No duplicate. I fixed the fields above before testing.
The host puts three logical words (ID, signed −42 as a 32-bit word,
55). SM0 supplies flags and channel. Wire order is MSB first, widths
8/1/1/2/12/7/6. The 12 low bits of −42 are FD6 hex. For each ID the
following row is sent **twice**, separated by one extra mark and 10000 µs
space, followed after the second data gap by one extra mark and 50000 µs
space. The two rows yield just the one dictionary above.

| ID | Padded hex | Nibble sum | Check | Each 37-bit row |
|---:|---|---:|---:|---|
| 53 | 351FD66E | 63 | 63 | `0011010100011111110101100110111111111` |
| 29 | 1D1FD66E | 69 | 5 | `0001110100011111110101100110111000101` |
| 23 | 171FD66E | 63 | 63 | `0001011100011111110101100110111111111` |

SM0 `compose` (26 instructions) concatenates the fields in ISR and
appends a calculation-only zero. It shifts a copy out in eight nibbles.
For each unit in each nibble it decrements Y starting at all ones.
Complementing Y recovers the sum. The payload and sum travel twice over
TXLINK to SM1 `emit` (29 instructions). It emits 31 bits, skips the pad,
then sends the low six bits of the sum, which performs reduction modulo
64. TX FIFO status distinguishes the separator from the final mark.
Two machines, 55 instructions, STORE_BANK requested and accepted 0x0.
No store data, streams or pages.

TX_HZ = 10000. Pad 0 is externally low throughout, with all supplied
inputs zero. OE is 0 for samples 0–230, then 1 through the end. The
driver enables the output while its latch is low. Every high is 5 ticks
(500 µs). The two low paths take 25 and 50 ticks (2500 and 5000 µs),
including branches at field ends. The separator low takes 100 ticks,
the final low 500 ticks. All 76 pairs use integral microseconds, within
the judge limits without edge-rounding error. The test checks every
level and OE sample, both complete rows, their gaps and their decoded
fields against the independent construction and messages.

Setup through synchronous enable takes 238 clocks (91 writes and two
reads, including 55 IMEM_DATA writes and three TXF writes). Then 4000
silent clocks and read-only IRQ polls, one clock each, during final low.
PIO times the wire independently and raises IRQ0 near the end of the
space. No host data or control writes while sending. First high is
zero-indexed. Totals include every clock of the returned Sim.

| ID | First high | Total clocks | IRQ reads | Fault total | Fault reads |
|---:|---:|---:|---:|---:|---:|
| 53 | 468 | 4548 | 310 | 4498 | 260 |
| 29 | 486 | 4366 | 128 | 4316 | 78 |
| 23 | 468 | 4548 | 310 | 4498 | 260 |

TX control changes only SM0 address 10, `mov y, !null` (a04b) to
`mov y, null` (a043). Both rows still transmit normally with the same
payload, but checks 62, 4, 62 respectively. The same independent pad
reader returns `[]` on each, differing from all three expected lists.
The full faulty rows, each repeated twice, are

```
0011010100011111110101100110111111110
0001110100011111110101100110111000100
0001011100011111110101100110111111110
```

Fastest nominal symbol observed was 3 ms (333.33 bits/s). The shortest
good seed burst from first high through final low was 388 ms for ID 29,
or 190.72 transmitted data/check bits/s including framing and idle.

## Receive

RX_HZ = 32000. All four machines run. The bench checks zero output and
zero OE on every clock, including setup and drain. Only SM0 reads the
wire. Each subsequent machine takes its input over TXLINK.

| Machine | Program(s) and instruction counts | Work |
|---|---|---|
| 0 | gaps 20 | Classify spaces from synchronized falling edges |
| 1 | collect 29 (page 0), alignrow 25 (page 1) | Count bits and align payload/check |
| 2 | verify 20 | Recompute all eight nibbles and compare low six bits |
| 3 | selectrow 29 (page 2), temperature 18 (3), limits 21 (4), humidity 28 (5), report 18 (6) | Validate, select, extract and publish |

98 initially resident instructions, 208 across all programs. The host
writes seven full 32-word pages (224 words, zero-filled tails) to
bank 0 addresses 0–223 with STORE_BANK accepted 0x0. It then selects
and reads back 0x5, leaving pages in bank 0 and using bank 1 for host
and RX. Only SET base 27 count 5 on SM1/3 requests swaps, always with
all five page bits. Both use wrap 0–31. No bank change while active.
Ordinary STREAM_RX from SM3 uses bank 1 addresses 0–5, exclusive end 6,
one word per extracted field. No other store regions are used.

At 31.25 µs per clock, nominal mark, zero gap, one gap, separator gap
and end low occupy 16, 80, 160, 320 and 1600 clocks. SM0 tests the pad
through tick 119 for zero, 255 for one and 383 for a separator. No
rise by then means burst reset. This uses the 3750 µs midpoint, 8000 µs
gap limit and 12000 µs reset limit, putting equality in the next interval.
The fixed synchronizer delay affects both edges equally. The loop
detects a sustained mark at its next poll. There is no separate mark
width filter. Narrow glitches or very short marks are outside the
demonstrated profile.

SM1 saves the first seven bits while retaining the rolling low 32 in
ISR. For length 37 it combines those seven with 24 payload bits from
the tail. For 39 it takes only the low five of the seven and 26 from
the tail, removing two prefix bits. In both cases the last six are the
received check. Other nonempty lengths produce a zero pair. IRQ0 marks
a nonempty group and IRQ4 remembers burst end across page changes.
SM2 performs the same complemented countdown as TX and compares modulo
64. Its output is 0 for failure or all-zero, an even nonzero padded
payload on success, or 1 for burst end.

SM3 counts nonempty rows with IRQ5 and IRQ3. It rejects channel code 3,
temperatures outside raw 0–600 or 3896–4095 and humidity outside
20–90 except 10 and 110. It retains the first passing payload until
reset and publishes only with at least two rows. No equality requirement.
Separate words represent ID, inverted battery-low, button, channel
code, temperature and humidity. The host converts these to the declared
units, including two's-complement interpretation, and supplies the
constant device and integrity labels. It never receives bit strings,
timings or row validity decisions to interpret.

Setup takes 876 clocks, 387 writes and two bank readbacks. After arm,
the bench consumes the supplied cycles plus exactly 6144 clocks (192 ms)
including all host traffic. In each complete 512-clock block it runs
496 silent clocks and reads STREAM_RX once. If still running it waits
15 clocks. On completion it writes STORE_PTR = 0, reads the six stored
words (two clocks per access including prefetch), and rearms the stream
in one clock. A final fraction of a block runs silently. No service
depends on the pad or expected message. The seed runs take 37, 36,
37 status reads respectively with one result transfer each, also for
the controls. Buffer reuse permits repeated bursts without a fixed
record count.

The three locally generated inputs used the TX rows above with the
stated timings, independently constructed in the test. They lasted
13056, 12416 and 13056 clocks, and gave the three expected lists verbatim.
RX control changes only page 6 address 4, `mov x, !x` (a029) to
`mov x, x` (a021). The same comparison rejected each completed list:

```json
[{"model":"GT-WT02","id":53,"battery_ok":0,"button":0,"channel":2,"temperature_C":-4.2,"humidity":55,"mic":"CHECKSUM"}]
[{"model":"GT-WT02","id":29,"battery_ok":0,"button":0,"channel":2,"temperature_C":-4.2,"humidity":55,"mic":"CHECKSUM"}]
[{"model":"GT-WT02","id":23,"battery_ok":0,"button":0,"channel":2,"temperature_C":-4.2,"humidity":55,"mic":"CHECKSUM"}]
```

Additional synthetic tests cover jitter, 39-bit prefixes, damaged and
malformed rows, zeros, singletons, selection across different rows,
repeated bursts, truncation immediately after the final high, field
limits and special humidity values. Threshold probes include 119/120,
255/256 and 383/384 clocks. The shortest tested jittered bit was 87
clocks (about 367.82 bits/s over that one symbol). These observations
establish neither a maximum sustainable rate nor analog noise immunity.

## Remaining work outside simulation

Use a stable clock and suitable divider, pull-down, compatible voltage
levels and an OOK transmitter or demodulated receiver front end. A real
SPI host needs a service budget for six result words before the next
result, with status and chip-select timing respected. The direct-bus
clock counts do not model that transport. Verify pin timing, drift,
electrical behavior and actual recordings independently.

Elapsed offline work from extraction to packaging was approximately 9 min 1 s, including test runs.
