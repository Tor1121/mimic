# Philips AJ3650 | round 5

## Declaration before tests

Send a Philips temperature burst, three identical copies, channel 1
(code 2), battery low 0. One result per burst. Expected lists in seed
order, omitting time and protocol only, are

```json
[{"model":"Philips-Temperature","channel":1,"temperature_C":20.0,"battery_ok":1}]
[{"model":"Philips-Temperature","channel":1,"temperature_C":19.0,"battery_ok":1}]
[{"model":"Philips-Temperature","channel":1,"temperature_C":14.0,"battery_ok":1}]
```

RX uses the same keys. Model is the device identifier. Channel is a
logical integer (0 for other codes), temperature_C is degrees Celsius
in tenths, exactly (raw minus 500, divided by 10, no further rounding),
battery_ok is 1 for healthy, 0 for low. Check CRC-4 but include no
integrity label. Report every valid burst once, in arrival order.

## Scope and reproducibility

Both directions are submitted for the full comparison. Each matched three
locally specified lists and differed on all three controls. These are
local results. Both independent verdicts are pending. No partial claim,
reference gap or hardware-limit claim. No external decoder, captures,
network, other submissions, other agents, model changes or CI were used.
I read the four requested manuals and used the provided Python API and
assembler at export 2e17f740fb854a58653172cb1c84a499c2916902.

From the supplied mimic directory, using CPython 3.12.14, these are the
reproduction commands.

```sh
cd verif/heldout/runs5/philips_aj3650
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../../../../sw
python3 -V
python3 -m mimic.asm philips_aj3650.pio
time python3 -m unittest -v test_philips_aj3650
```

The timed run passed 7 tests in 8.967 s (9.075 s wall). A repeat to capture
the messages below passed all seven in 9.362 s. Tests use
unittest.TestCase for pytest collection. With pytest installed use
`python3 -m pytest -q -s test_philips_aj3650.py`. Both
`python3 -m pytest --version` and `/usr/bin/python3 -m pytest --version`
reported `No module named pytest`. I used unittest offline and did
not execute the pytest runner. The first assembly attempt failed with
`philips_aj3650.pio: line 240: jmp target must be in the range 0..31, got 32`.
Moving the OSR copy to the previous page fixed it. An earlier RX design
polled the falling edge in a counting loop. I changed it before formal
local tests to time the low from a per-clock falling-edge check. No local
message comparisons failed apart from the deliberate mismatches below.

Every invocation starts with a fresh four-machine Sim with the 2,048 × 16
store. The direct register bus is used. In both directions STORE_BANK
readback was 0x0 (all selectors low, writable mask 0xF). PIO_COMPAT is
0x00. Every used divider is INT 1, FRAC 0. INPUT_SYNC_BYPASS stays zero
(two clocks), no extra INPUT_STAGE, MEASURED, edge sync, coder, loopback,
inversion, PIN_MATCH, four-line FIFO, FIFO join or autopush/autopull.
Both use the first CRC unit only, set A, polynomial 0x90000000, seed
0x10000000, residue zero, no reflection, inversion or final XOR. One
owner per fresh instance, with EN dropped between runs. Both leave
streams, look-up and addressed PIO store accesses unused. No host reads
of STORE_DATA, no competing readers or outstanding stream transfers.
Host FIFO words are 32 bits. Program sizes below count every loaded
instruction, including padding.

## Send

Two machines at TX_HZ = 4,000 Hz. No store words or page swaps.
SM0 compose uses 23 slots. SM1 pwm uses 28. Host setup costs 233 clocks
(88 register writes and two reads including the bank and PINCTRL reads).
The only host application data is one TX0 word, the logical temperature
converted to biased tenths. SM0 builds the prefix byte, appends that
ten-bit value, seven zeros and 001. It keeps the 28 bits in ISR and
feeds a left-aligned copy through 28 single-bit OUTs to the CRC. Four
INs from CRC_BIT append the remainder MSB first. Feeding back the current
top bit makes each of these steps shift in zero without a polynomial XOR.
SM0 pushes the completed body three times via RX0 to TX1 by TXLINK.

SM1 emits eight zeros first and four before each subsequent body.
One tick is 250 µs. Ordinary high/low lengths are 8/24 ticks for zero and
24/8 for one. The last bit branches after the falling edge to a 116-tick
low between copies. On the third copy the linked queue is empty. IRQ 7
is set 198 ticks after the final fall and the pin parks low indefinitely.
After enable the host is silent for 3,900 clocks, already into the final
space, then reads IRQ once per clock until it sees completion on low tick
200. The reads only determine when to end the trace. No host operation
times an edge. The test checks the complete trace, all enables, input
and output levels, every rounded edge difference, all three bodies and
prefixes, constants, CRC and fields. External inputs are zero throughout.
Pad 0 is pulled low until driven low at index 228. It stays enabled
throughout transmission and final idle. First high is index 312.

SHA-256 of UTF-8 `5:philips_aj3650:i` as a big-endian integer modulo 31
plus 5 gives 20, 19, 20, 14 for i = 0 through 3. The second 20 is skipped.
Bodies below are hexadecimal, in transmission order (MSB first). Each
entry is sent as 0000 followed by three copies of 0000 plus the body.
Counts and timing apply to both programs.

| i | °C | TX0 | Body | Fault body | IRQ reads | Total clocks | First rise to end |
|---|---|---|---|---|---|---|---|
| 0 | 20 | 700 | 12AF0015 | 10AF001F | 171 | 4304 | 998 ms |
| 1 | 19 | 690 | 12AC8012 | 10AC8018 | 123 | 4256 | 986 ms |
| 3 | 14 | 640 | 12A00012 | 10A00018 | 123 | 4256 | 986 ms |

112 pairs each. At zero-based bit indices 39, 75 and 111 the lows are
29,000, 29,000 and 50,000 µs. Including setup, runs take 1.076, 1.064,
1.064 simulated seconds. The demonstrated modulation rate is 125 bits/s
between gaps, with a shortest complete burst of 986 ms including idle.
The control changes compose PC 1 from `set x, 0x12` to `set x, 0x10`
(0xE032 to 0xE030). It preserves timing and computes a valid CRC over
channel code 0. The same list comparison rejects channel 2 in each case.

## Receive

Four machines at RX_HZ = 8,000 Hz. SM0 edges uses 11 slots, SM1 frame
32, SM2 transpose 32, SM3 vote and fields 32 each (two pages). Initial
resident total 107 slots. The host writes page 0 at 0..31 and page 1 at
32..63, setting STORE_PTR for each. These 64 lower-bank words are all
the store used. Vote is also loaded directly into SM3. Two autonomous
swaps per CRC-valid body, to fields then back to vote. A failed residue
restarts vote in place.

- SM0 signals a rise on IRQ 0. JMP PIN checks every tick for the fall.
  WAIT starts one tick later. The watchdog fires on stalled tick 239,
  so a 240-clock low (30 ms) ends the burst while 239 clocks do not.
  IRQ 1 marks the delimiter strobe. A long idle generates no extra readings.
- SM1 samples pad 0 at the midpoint between the two nominal widths.
  With rise at t, the IRQ is raised at t+1, consumed at t+2, tested for
  delimiter at t+3, then 28 ticks precede IN at t+32 (4 ms).
  The first rise immediately after a reset can be serviced a few clocks
  late during rearming. The first four bits must be zero. Exactly three
  groups of 4 skipped prefix bits and 32 data bits must precede reset.
  Only the initial nibble is mandated as a separate zero check. Extra
  marks or truncation invalidate the burst. SM1 pads incomplete groups
  to three FIFO words, tags failures on IRQ 4 and signals ready on IRQ 3.
- RX1 feeds TX2. SM2 discards flagged triples or reverses the three words
  and takes one low bit from each per column. RX2 feeds TX3. SM3 dispatches
  via a table at PCs 24..31 indexed by 11abc in binary. Exactly the
  combinations 011, 101, 110, 111 vote high. IRQ 6 acknowledges each
  column and IRQ 5 marks the last. Only the voted INs step the CRC.
- After zero residue over all 32 voted bits, SM3 checks type nibble 1,
  seven reserved zeros and tail 01. It maps channel codes 0, 2, 4 to
  2, 1, 3 respectively and all others to 0. It pushes channel, ten-bit
  thermometer reading and inverted battery flag individually. The host
  only groups these fields, converts temperature and supplies the model name.

Setup takes 597 clocks including 233 writes, one bank read and 16 idle
clocks. The simulated pad is never driven on RX, including setup and drain.
Every 2,048 recording clocks the last two are a host RX3 empty check and
a get if available, otherwise an idle clock. After all input clocks, the
fixed drain is 1,600 clocks (200 ms), including 1,584 silent clocks and
eight more two-clock service slots. On each nominal test this is three
in-record checks plus eight drain checks, three successful gets in all.
No accesses to linked FIFOs. The 3-word output requires at most 6,144
clocks of periodic service, below a nominal burst. Timing evidence below
applies to both normal and faulty programs.

| °C | Recording clocks | Total clocks | Simulated seconds |
|---|---|---|---|
| 20 | 7984 | 10181 | 1.272625 |
| 19 | 7888 | 10085 | 1.260625 |
| 14 | 7888 | 10085 | 1.260625 |

Local stimuli were built independently from the description at 125 bits/s
within copies. Each nominal RX input is the corresponding good body above,
with the same prefixes and spaces as TX. The control changes fields PC 28
from `mov osr, !osr` to `mov osr, osr` (0xA0EF to 0xA0E7). All three
lists differ in battery_ok. No fault requires an exception or missing output.

Additional synthetic checks passed for 31/33-clock marks bracketing the
decision point, idle, jitter of ±4 ticks, 239/240-clock lows, separate
copy errors in columns 1, 16 and 31 (each copy fails individually),
repeated identical bursts, channel mapping, extremes and end at the final
fall. The multi-burst output was
`[{"model":"Philips-Temperature","channel":3,"temperature_C":-4.8,"battery_ok":0},{"model":"Philips-Temperature","channel":3,"temperature_C":-4.8,"battery_ok":0},{"model":"Philips-Temperature","channel":2,"temperature_C":-50.0,"battery_ok":1},{"model":"Philips-Temperature","channel":0,"temperature_C":52.3,"battery_ok":0}]`.
The malformed sequence (initial one, 39/74/111/113 bits, majority CRC
error, CRC-correct type/reserved/tail errors, reset between copies)
returned just the following valid 19 °C reading. Idle returned [].

## Local comparisons verbatim

```text
RX 20 False 7984 [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 20.0, 'battery_ok': 1}]
RX 20 True 7984 [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 20.0, 'battery_ok': 0}]
RX 19 False 7888 [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 19.0, 'battery_ok': 1}]
RX 19 True 7888 [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 19.0, 'battery_ok': 0}]
RX 14 False 7888 [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 14.0, 'battery_ok': 1}]
RX 14 True 7888 [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 14.0, 'battery_ok': 0}]
TX 20 False 12AF0015 (228, 312, 4304) [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 20.0, 'battery_ok': 1}]
TX 20 True 10AF001F (228, 312, 4304) [{'model': 'Philips-Temperature', 'channel': 2, 'temperature_C': 20.0, 'battery_ok': 1}]
TX 19 False 12AC8012 (228, 312, 4256) [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 19.0, 'battery_ok': 1}]
TX 19 True 10AC8018 (228, 312, 4256) [{'model': 'Philips-Temperature', 'channel': 2, 'temperature_C': 19.0, 'battery_ok': 1}]
TX 14 False 12A00012 (228, 312, 4256) [{'model': 'Philips-Temperature', 'channel': 1, 'temperature_C': 14.0, 'battery_ok': 1}]
TX 14 True 10A00018 (228, 312, 4256) [{'model': 'Philips-Temperature', 'channel': 2, 'temperature_C': 14.0, 'battery_ok': 1}]
```

## Limits and hardware

Only the stated clocks and modulation rate were demonstrated. No 40 MHz,
maximum-rate, SPI timing, RTL, physical radio or real recording check.
TX would need a stable clock and a compatible logic input on an OOK
transmitter. RX needs a demodulated active-high logic signal, a shared
reference and a pull-down on the released pad. On a board verify levels,
clock accuracy, pulse distortion and service latency. The direct-bus
clock counts include register accesses and do not budget serial framing.
SPI firmware must allow for setup and readout time and can observe the
latched completion later, while TX remains idle. RX uses a single decision
sample per bit and assumes separated marks near the described widths.
It has no independent analog noise or glitch filter. No claim is made
about marginal pulses, unstated tolerances or hidden recordings.
