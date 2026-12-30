# Bresser-3CH • round 5

## Declaration before local tests

For each id, send a Bresser-3CH temperature and humidity reading on
channel 2, good battery (low bit 0), button released (0), 70.0 °F
(encoded 1600), 55% RH. The three matching rows carry the same
40 bits and no trailer. One reading per burst. In order, the expected
logical messages are

```jsonl
[{"model":"Bresser-3CH","id":34,"channel":2,"battery_ok":1,"button":0,"temperature_F":70.0,"humidity":55,"mic":"CHECKSUM"}]
[{"model":"Bresser-3CH","id":9,"channel":2,"battery_ok":1,"button":0,"temperature_F":70.0,"humidity":55,"mic":"CHECKSUM"}]
[{"model":"Bresser-3CH","id":8,"channel":2,"battery_ok":1,"button":0,"temperature_F":70.0,"humidity":55,"mic":"CHECKSUM"}]
```

RX uses the same keys. Model names the sensor, mic the verification method.
id is the unsigned 8-bit identifier, channel is 1–3, battery_ok is 1 for
a good battery, button is the raw test flag (1 pressed), temperature_F is
(raw − 900)/10 in °F at native tenth-degree resolution, humidity is whole
percent RH. No further rounding. The checksum byte is a check, not a
measurement. The brief gives logical meanings rather than JSON spelling.

## Scope and reproducibility

TX and RX are each submitted for full comparison on all three cases.
There is no fallback subset and no claim of a hardware limit. Both
verdicts await independent judging. The supplied description and table
suffice for a complete nominal packet and its repetition. Their UTF-8
SHA-256 values, including the final LF, matched both entries in BRIEF5.md.
No external decoder or recordings were used.

Source was the supplied clean Mimic export identified in the brief as
`2e17f740fb854a58653172cb1c84a499c2916902`. Read start-here, tutorial,
isa and registers in docs. Worked alone offline after input transfer.
No changes to the assembler, simulated chip, store, bus or RTL. Run
from the root of mimic with Python 3.12.14 and its standard library.

```sh
cd verif/heldout/runs5/bresser_3ch
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../../../../sw
python3 -m mimic.asm bresser_3ch.pio
time python3 -u test_bresser_3ch.py
```

All six plain pytest test functions passed in the direct run, 30.335 s
wall time. Pytest itself was unavailable offline. Both
`python3 -m pytest --version` and `/usr/bin/python3 -m pytest --version`
reported `No module named pytest` (the latter interpreter was 3.13.5).
With pytest installed the equivalent command from the same directory is
`python3 -m pytest -p no:cacheprovider -s -q test_bresser_3ch.py`.
Assembler and Sim versions are those at the export revision above.

Each case starts with fresh store-equipped Sim and uses the direct host
bus. Both directions request all lower halves and check the accepted
STORE_BANK mask **0x00**. Neither reads STORE_DATA. PIO_COMPAT = 0x00,
INPUT_SYNC_BYPASS = 0x0000 (normal two clocks), no INPUT_STAGE or
MEASURED, CLKDIV = 0x00010000 (INT 1, FRAC 0) on each active machine.
These were also checked by separate direct register reads. Each SM
is initialized and restarted before synchronous enable. Both shifts go
left with thresholds 32 and automatic transfers off. Both FIFOs per
machine retain depth four. No streams in either direction, wide pairs,
look-ups, addressed writes, concurrent host/store reads, line coder,
CRC owners, PIN_MATCH, four-line FIFO or SPI transfers. No CRC or parity
is in the format. CRC_EN stays low. Instructions for negative controls
replace instructions one for one, with no extra memory used.

## TX evidence

The UTF-8 strings `5:bresser_3ch:0`, `5:bresser_3ch:1` and
`5:bresser_3ch:2` give 34, 9 and 8 respectively under big-endian
SHA-256 modulo 63 plus 1. No duplicate was skipped.

TX_HZ = 32,000. Two machines use 58 instruction words and zero store
words. SM0 compose (30) takes four FIFO values in order, id, 2, 1600,
55. It inserts the two constant zero flags, combines the fields with
IN lengths 8, 2, 2, 12, 8, and consumes the result one byte at a time.
Starting from all ones it decrements X once per unit of each of the
four bytes. Complementing gives their sum. It supplies the payload and
sum three times over TXLINK. SM1 waveform (28) keeps the low eight
bits of the sum by shifting away 24, and sends all bytes MSB first.
The last row is recognized by TX level below one after the checksum.
All six words can be buffered in the two linked FIFOs while SM1 sends.

Pad 0 starts released and pulled low. It is then enabled low and remains
enabled. All external inputs and all other pad outputs and enables stay
zero. Side-set drives four 24/24 tick sync pairs before each packet,
then 40 data pairs of 8/16 ticks for zero or 16/8 for one. Thus sync
is 750/750 µs and data is 250/500 or 500/250 µs. The normal final bit
space of each nonfinal row leads straight into sync. On the last row
the two bit paths equalize at 15 elapsed low ticks. Including completion
IRQ and its observation, the final low lasts
15 + 2 + 3 × (14 + 32 × 16 + 1) + 2 = 1,600 ticks, exactly 50,000 µs.
The chip stays low indefinitely after that. Tests retain all clocks,
check the complete OE and pad histories, round absolute edge times and
compare all 132 pairs, all 120 logical bits and all three checksums.

The control changes compose PC 17 from `mov x, ~x` (a029) to
`mov x, x` (a021). The payload is unchanged and all three copies
carry the complemented checksum. The same local comparison failed on
the checksum in each control. The table gives the five bytes **of each
of the three identical rows**, zero-based first mark, total clocks and
completion polls. OE first goes high at index 237 on every trace.

| id | ordinary ×3 | wrong ×3 | first mark both | clocks ordinary / wrong | polls ordinary / wrong |
|---:|---|---|---:|---:|---:|
| 34 | 22 26 40 37 BF | 22 26 40 37 40 | 657 | 5705 / 5697 | 460 / 452 |
| 9 | 09 26 40 37 A6 | 09 26 40 37 59 | 607 | 5647 / 5655 | 402 / 410 |
| 8 | 08 26 40 37 A5 | 08 26 40 37 5A | 605 | 5653 / 5645 | 408 / 400 |

Setup through enable is 94 writes and 2 reads, 245 clocks including
sequencing. The host then leaves 5,000 clocks silent and reads IRQ
until bit 0 indicates completion. No exchange writes or FIFO service.
Polling only observes termination. All pad timing comes from PIO.
The demonstrated data rate is 1,333⅓ bits/s during data, with one
36 ms row including sync. The three rows span 107.5 or 107.75 ms up
to the final falling edge. No higher speed or 40 MHz run was attempted.

## RX evidence

RX_HZ = 80,000. Four machines use 235 distinct instructions over time,
92 initially resident. The lower store half holds eight 32-word pages,
addresses 0–255 inclusive, with unused slots padded by store_page.
The upper half and remaining lower words are unused. Each page request
writes all five virtual outputs 27–31. The store performs swaps with
the other machines running. SM1 and SM3 wrap at 31 and resume at PC 0
after swaps. All inter-machine data use TXLINK from the previous RX FIFO.

| SM | program and instruction count | operation |
|---|---|---|
| 0 | widths 32 | WAIT GPIO and JMP PIN on input 0, then pulse and low interval classification |
| 1 | pages 0 hunt 13, 1 payload 22, 2 trailer_byte 19, 3 boundary 24 | count syncs, accumulate data, check row length, emit checksum and payload or burst reset |
| 2 | copies 31 | compare all 40 bits, remember second identical row with IRQ4 on virtual pin 20, emit one matching triple, suppress further rows until reset |
| 3 | pages 4 verify_sum 16, 5 limits 32, 6 edges 28, 7 fields 18 | add and verify, enforce physical ranges, split fields and invert battery low |

At 12.5 µs/clock, the nominal marks are 20, 40 and 60 clocks.
SM0 tests up to clock 30 for short, then through 49 for long, otherwise
waits for sync to fall. Thus the two decisions are near the midpoints
375 and 625 µs, with a sampled low gap test at 50 clocks (625 µs)
and reset at 100 (1,250 µs) after observed fall. The sync low may
cross the gap threshold. Tokens 8 and 9 carry the logical data in bit
zero, 10 denotes sync, 11 a data gap and 12 burst end. The two-clock
polling loops quantize the edge times, with additional instruction
latency around the thresholds. This is a nominal PWM receiver. It
does not implement an unspecified analog noise filter, validate every
low against an exact width or guarantee behavior at threshold ties.

Four sync marks arm a row. Further leading syncs are tolerated. A
partial row loses framing on a gap or new sync. At 40 bits the chip
holds both words until sync, gap or reset, ignoring up to two trailing
data bits and rejecting longer rows. At least three successive matching
complete rows in a burst are required. A different complete row becomes
the new candidate. No voting among interleaved senders is assumed.
A reset separates readings even if every field repeats. The checksum
sum is reduced to its low byte before comparison. SM3 rejects channel
zero, humidity above 110, and raw temperatures outside 700–2500.
For upper nibbles 2 and 9 it checks the low byte against 188 and 196
respectively. Valid output words are id, battery OK, button, channel,
biased temperature and humidity. Only the affine unit conversion,
fixed model and integrity labels and dictionary construction are on
the host.

Setup costs 411 writes and one read, 917 clocks, including 8 STORE_PTR
writes followed by 32 data writes each. Each complete 1,024 recording
clocks includes a 24-clock service slot. After the residual clocks the
fixed drain is **5,144 clocks** or 64.3 ms, including one final slot.
A slot costs one IRQ read then 23 idle clocks if empty. When ready it
uses 2 IRQ reads, 2 IRQ clears, 6 rx_empty checks, 6 gets and 8 idle
clocks. IRQ WAIT 0 protects the first four words, IRQ WAIT 1 the last
two. Only unlinked RX3 is read. Driver timing is independent of
recording content. The chip never drives pad 0. The test checks every
input sample against its own supplied stimulus, zero pad outputs and
enables throughout, and precise elapsed cycles.

The three local nominal recordings use exactly the declared TX logical
messages constructed separately by the test. The returned dictionaries
are the three one-entry lists at the top, in order. At 80 kHz the input
lengths were 12,620, 12,600 and 12,620 clocks. Each used 13 slots
including final drain, hence 26 reads and two writes beyond setup.
RX control changes verify_sum PC 12 from `mov y, osr` (a047) to
`mov y, ~osr` (a04f), both initially and on reload. It compares the
complemented received word with the computed byte. Each identical
stimulus then returned `[]` (13 reads, no writes after setup). The
unchanged local target comparison rejected all three. No control
crashed or skipped a recording.

With ±4-clock mark perturbations compensated in the low, 0–2 trailing
bits, a six-row burst among three-row bursts, and final low supplied
only in drain, the 55,622-clock recording returned

```json
[{"model":"Bresser-3CH","id":255,"channel":1,"battery_ok":0,"button":1,"temperature_F":-20.0,"humidity":0,"mic":"CHECKSUM"},
 {"model":"Bresser-3CH","id":255,"channel":1,"battery_ok":0,"button":1,"temperature_F":-20.0,"humidity":0,"mic":"CHECKSUM"},
 {"model":"Bresser-3CH","id":0,"channel":2,"battery_ok":1,"button":1,"temperature_F":-0.1,"humidity":80,"mic":"CHECKSUM"},
 {"model":"Bresser-3CH","id":202,"channel":3,"battery_ok":0,"button":0,"temperature_F":160.0,"humidity":110,"mic":"CHECKSUM"}]
```

With 900 µs between rows the 12,724-clock case returned

```json
[{"model":"Bresser-3CH","id":51,"channel":3,"battery_ok":0,"button":1,"temperature_F":134.5,"humidity":101,"mic":"CHECKSUM"}]
```

The same rows separated by 1,500 µs returned `[]`. A partial row
followed by one sync and insufficient valid repeats returned `[]`.
Each of the following also returned `[]` in a fresh case — wrong sum,
two rows, mismatching middle row, only three syncs, three trailing
bits, channel 0, humidity 111, −20.1 °F, 160.1 °F. The demonstrated
RX data rate is 1,333⅓ bits/s, without a speed sweep or 40 MHz test.

### Retained development failure

The first local RX smoke run replayed my own id 34 TX signal including
its initial idle (each run scaled by floor(5n/2) to RX clocks). With
917 setup clocks, 14,262 input clocks and the original 5,134-clock
drain it returned `[]` instead of the first declared list. A local
bench diagnostic on that stimulus found SM3 stalled on its fifth PUSH
at fields PC 12. The four-word FIFO filled before the original single
notification after six words. Splitting the notifications 4+2 and
budgeting 24 clocks per service fixed this. The rerun returned the
first declared list in 20,323 total clocks. The delivered tests also
exercise this readout with independently constructed messages.

## Physical scope

Simulation only. A board requires a stable clock or retimed dividers
and programs, the same store and virtual pin support, compatible I/O
levels, a low pull on the released line and a suitable demodulated
input or transmitter interface. Physical SPI setup and readout timing
would have to be budgeted separately. The direct-bus service slots here
are simulation costs. No RF, electrical measurements, RTL, gate-level
or physical silicon tests, and no independent judge results.

Elapsed project work from the first documentation command at 02:41:45
through packaging at 02:50:49 UTC on the bench clock was 9 min 4 s,
excluding input transfer and final delivery.
