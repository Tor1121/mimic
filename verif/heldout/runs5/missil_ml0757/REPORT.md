# Missil-ML0757 | round 5

## Declarations before testing

Temperature TX only. Independent inputs are the seeded ID, good battery,
temperature +21.6 °C (integer 216). Flags 00 including type zero, unused
byte 00, terminal nibble F. Nine copies, one reading per burst. No MIC,
CRC, parity or checksum label. Expected lists, omitting time and protocol,
in seed order (indices 0 onward, retaining unique draws from 1..63).

```json
[{"model":"Missil-ML0757","id":59,"battery_ok":1,"temperature_C":21.6}]
[{"model":"Missil-ML0757","id":22,"battery_ok":1,"temperature_C":21.6}]
[{"model":"Missil-ML0757","id":61,"battery_ok":1,"temperature_C":21.6}]
```

RX returns a list in burst order, preserving repeated readings across
bursts. The keys above mean device name, unsigned eight-bit identifier,
integer 1 for battery OK or 0 for low, and signed temperature in °C.
For type bit 1 replace temperature_C with rain_mm (accumulated millimetres)
and wind_avg_km_h (the wind reading in km/h). These are my dictionary
names for the quantities in the brief. Exact decimal units before conversion
to Python floats, no display rounding. No integrity label. Acceptance is by
framing, fixed F and five identical rows. Unused bits participate in matching
but are not measurements.

## Scope and reproduction

The task message was

> Unpack the attached zip and follow BRIEF5.md in it exactly. Work alone, offline and only
> from the files in the zip. When you are done, send me the one zip file that BRIEF5.md
> asks for.

Verified input SHA-256
`8ab0bd7e6e40d475922724795dffd7c17a556f6e839caece639659a68207a874`
(5,560,078 bytes) before extraction. Worked alone on the supplied Mimic
export at `2e17f740fb854a58653172cb1c84a499c2916902`. Read the four
specified manuals. Only BRIEF5.md supplied the wire specification.
No external protocol information, other agents, test data, coaching,
network work on the solution, CI, publication or modifications to Mimic.

From mimic/ with Python 3.12.14, bundled mimic.asm and mimic.sim.Sim,
direct store bus, fresh Sim for each case, run

```sh
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
cd verif/heldout/runs5/missil_ml0757
python3 -B -m mimic.asm missil_ml0757.pio
time python3 -B test_missil_ml0757.py
# Equivalent pytest invocation in an environment with pytest
python3 -B -m pytest -q -p no:cacheprovider test_missil_ml0757.py
```

The test file uses plain pytest test functions, also directly callable.
Both `python3 -m pytest --version` and `/usr/bin/python3 -B -m pytest --version`
reported `No module named pytest`. No installation attempted. Used the
plain Python runner. Additional checks used Python here-docs to call
assemble(), compare normal and mutated instruction arrays, check SHA-256,
and inspect one locally generated send and one independent receive.

## Send — full local comparison, independent judging pending

A row has 8+8+12+8+4 = 40 bits, fields in that order, MSB first. The
three draws use 1 + big-endian SHA-256 modulo 63 on the UTF-8 strings
`5:missil_ml0757:0`, `5:missil_ml0757:1`, `5:missil_ml0757:2`.
No duplicates. There is no checksum calculation or coverage. The name,
ID, battery and temperature are the only reported fields for this type.
Each hex string in the table is sent nine times in a single burst.

| ID | Good row | Total clocks | Faulty row | Total clocks |
|---:|---|---:|---|---:|
| 59 | 3b000d800f | 29476 | 3b0000000f | 28072 |
| 22 | 16000d800f | 28774 | 160000000f | 27370 |
| 61 | 3d000d800f | 29476 | 3d0000000f | 28072 |

Only SM0 make_rows PC 4 changes for wrong=True, `in osr, 12` (40ec)
to `in null, 12` (406c). All three controls decode locally to the
declared JSON with temperature_C 0.0 in place of 21.6. The external
local check decodes all 40 bits and compares the same dictionaries for
both builds. It sees a different reading in each control, with valid
timing, framing and repeats.

SM0 make_rows (16 instructions) takes just two host words, ID and 216.
It inserts flags, padding and F and feeds 18 words through TXLINK to
SM1 modulate (31 instructions). SM1 shifts left, with explicit pulls,
threshold 32, IRQ0 selecting the row tail. SM2/3 are idle. No store
words, addressed operations, streams or page swaps. STORE_BANK readback
0x0, two 1,024-word halves available. 77 direct register writes and one
bank read through enable, 201 clocks including setup. After that, one
read of IRQ per clock until bit 1 is visible, i.e. total clocks minus
201 reads. This is passive observation of PIO completion. No host writes
or FIFO service in flight. The SM stays low indefinitely.

TX_HZ 40000, one tick = 25 µs. On every trace inputs are zero. OE is
zero at indices 0–200 and 1 thereafter. Pad 0 starts low by pull-down,
drives low from index 201, first rises at index 213 and stays enabled
through the final space. No other output changes. The tests verify all
clocks including setup. Each of 370 pairs has a 20-tick high (500 µs).
Before each row comes a separator with 11+1+4×32 = 140 low ticks
(3500 µs). This gives the initial empty row and eight inter-row gaps.
The 360 data spaces take 39 ticks for zero, 78 for one (975 and 1950 µs).
The branch paths spend the same final six ticks even on a word or row
boundary. The additional terminal high ends in 2000 low clocks
(9+1+2×(1+31×32+1)+1+1 through the IRQ read), exactly 50000 µs.
All edge times are integral microseconds. The shortest symbol is
1475 µs (678.0 bit/s locally). Fastest good full burst from first
rise to end is ID 22, 28561 ticks, 360 data bits in 714.025 ms,
504.18 bit/s including framing, repetition and final idle.

## Receive — full local comparison, independent judging pending

RX_HZ 80000, 12.5 µs/tick. Sim receives only a pad callback. No machine
drives any pad, checked for the entire setup, recording and drain. The
driver reads only the bank acknowledgment, FIFO status and decoded
SM2 FIFO words. The number of cycles only schedules running the bench.

| SM | Initial program | Other pages | Work |
|---|---|---|---|
| 0 | gaps 31 | none | classify spaces |
| 1 | collect 31 | none | require exactly 40 bits between boundaries |
| 2 | p0 validate 17 | p1 submit 22, p2 fields 29 | validate F, present key, extract fields |
| 3 | p3 ballot 25 | p4 scan 29, p5 matched 19, p6 insert_row 20 | count exact matches |

SM0 waits for a high, then the falling edge. From the falling edge,
the last pin checks at ticks 69, 86, 147, 164, 200 and 360 partition
low lengths in clocks. A rising edge at 70–86 yields zero (875–1075 µs),
148–164 yields one (1850–2050 µs), 201–360 a separator (>2500 through
4500 µs). Earlier or intermediate gaps invalidate the row. Staying low
past 360 resets the burst and also commits a pending complete row.
Marks delimit spaces, as in PPM. There is no separate high-width test.
The sampling loops assume marks long enough to observe, as with the
specified 500 µs marks. There is no claim about arbitrarily short glitches.

SM0 to SM1 and SM1 to SM2 use TXLINK. SM1 starts out of frame, opens
on a separator and invalidates excess, broken and incomplete rows.
Its complete-row transfers are tail then tagged head. SM2 discards
non-F rows before voting. Its IRQ1 request distinguishes reset (IRQ3)
from data. IRQ0 carries the 36 remaining bits with 12 zero pad bits,
IRQ2 strobes each bit. SM3 acknowledges after sampling. IRQ4 means
decision ready, IRQ5 identifies a fifth match. The host sees no raw row.

STORE_BANK readback 0x9 selects upper half for host and pages, lower for
TX and RX. The host loads seven padded 32-word pages at upper addresses
0–223, using STORE_PTR before each write sequence. No host STORE_DATA
reads. 224 page words plus 40 lower scratch/table words. Only the SM3
continuous STREAM_RX look-up with WRITES runs. No linear RX or TX stream,
wide mode, byte mode or bank change during operation. The lookup stays
enabled. There is no host access to either SM3 FIFO. Both paged machines
write all five virtual pins from 27 for each request. SM2 follows
0 → 1 → [2 if publishing] → 0 and SM3 follows 3 → 4 → 5 or 6 → 3
for each candidate. Blocking handshakes accommodate page arbitration.

At lower address 4i+3 a zero marks a free slot. Setup and reset write
these ten zeros on chip. Slot 0 holds the arriving key in words 2,1,0.
Slots 9 down to 1 each hold a key at offsets 2,1,0 and a countdown at
offset 3. Each addressed write sets bit 26 and encodes its word address
in bits 25–16. Each read pushes a ten-bit address and pulls the replicated
16-bit answer. Each candidate costs three scratch writes, one count
read per visited slot, two reads per compared chunk, then either three
scratch reads and four writes on insertion, or one count reread and
one count write on a match. Only initialized words are read. A new
key requires four more votes. Reaching zero publishes once and reloads
31 to suppress further copies within the stated nine rows. This exact
comparison includes unassigned flag bits and unused data. The table
fits nine distinct keys, and at most one can reach five in nine rows.
No claim for arbitrary extended bursts beyond that profile.

SM2 emits battery OK (inverted bit 7), type (bit 2), ID, second byte,
and first value, each in its own FIFO word. It sign-extends temperature
on chip. The host interprets that word as signed and divides by ten,
or uses unsigned first × 45/100 for rain. Wind steps are 0,1,2 for
bytes 0,128,192 respectively and byte+2 otherwise, times 14/10.
Only the selected measurements are reported. Controls replace the
single fields PC 0 instruction `mov osr, !y` (a0ea) by `mov osr, y`
(a0e2). This flips battery_ok in every complete answer, leaving the
measured values, ID, input and comparisons untouched.

Setup including the 96-clock initialization wait is 983 clocks, with
390 register writes and one bank read. For every full 2048 recording
clocks the last 10 are five two-clock FIFO service slots. A remainder
runs silently. Drain after the recording is exactly 4096 further clocks
(51.2 ms), including two identical service rounds. Each slot reads
rx_empty(2) then gets one field or idles one clock. Thus
5×(floor(cycles/2048)+2) FSTAT reads and five RXF reads per result.
No concurrent reader or link takes SM2 output. The four-deep FIFO can
stall the fifth PUSH until service. Waiting PULLs also set stall flags.
The tests check no watchdog, underread or TX overflow, empty queues
and cleared IRQs at completion. Test-only status checks follow receive
and are outside the returned bench duration.

### Independent local stimuli and outputs

Each line below is a separate fresh case, normal then control for
each input. The comparisons use identical signal bytes in each pair.
No real recording was used.

```text
RX False 62738 [{'model': 'Missil-ML0757', 'id': 198, 'battery_ok': 0, 'temperature_C': -7.3}]
RX True 62738 [{'model': 'Missil-ML0757', 'id': 198, 'battery_ok': 1, 'temperature_C': -7.3}]
RX False 64844 [{'model': 'Missil-ML0757', 'id': 7, 'battery_ok': 1, 'rain_mm': 1842.75, 'wind_avg_km_h': 2.8}]
RX True 64844 [{'model': 'Missil-ML0757', 'id': 7, 'battery_ok': 0, 'rain_mm': 1842.75, 'wind_avg_km_h': 2.8}]
RX False 56632 [{'model': 'Missil-ML0757', 'id': 90, 'battery_ok': 0, 'rain_mm': 90.45, 'wind_avg_km_h': 26.6}]
RX True 56632 [{'model': 'Missil-ML0757', 'id': 90, 'battery_ok': 1, 'rain_mm': 90.45, 'wind_avg_km_h': 26.6}]
```

The numbers after the booleans are input clocks. Total clocks including
setup and drain are 67817, 69923 and 61711 respectively. Inputs were
nine c680fb700f rows, nine 0704fffc0f rows with alternating +100/−100 µs
gap offsets, then four pairs (5a840c912f, 5a840c911f) and one more
5a840c911f. That last recording ends just after the final mark so the
drain supplies reset. Fastest demonstrated receive symbol is 1375 µs
(727.27 bit/s) at the short tolerance edge. Nominal rates match TX.

### Additional results, settings and limits

Repeated calm bursts and subsequent wind and negative-temperature bursts
returned four ordered readings, including both identical calm reports.
Four valid rows plus malformed or differing rows, another four after
reset, and nine bad trailers returned []. A fifth distinct candidate
after four distractors reached five matches and returned +204.7 °C.
Outside-window checks at 69, 87, 147, 165 and 200 clocks together
with four good rows, followed by nine distinct weather keys, returned [].
These tests also cover −204.8 °C and all three special wind codes.

For both directions, fresh chip, four 32-word instruction memories,
default split four-word FIFOs, PIO_COMPAT 0, divider INT 1 FRAC 0
on every active machine, synchronizer bypass 0 (two stages), INPUT_STAGE
and MEASURED clear. No fractional ticks, forced operations in flight,
automatic shifting transfers, coder, CRC ownership, PIN_MATCH, loopback,
four-line FIFO mode or SPI simulation. SM initialization includes restart.
No same-clock host/store competition for decoded FIFO words.

Failure log and elapsed time

- Initial assembly failed with `mimic.asm.AsmError: program 'scan' has 33 instructions; the maximum is 32`.
  Moved the full-table test to the insertion page and kept scratch slot
  zero's count clear. The resulting search is 29 words. The final CLI
  assembly passed for all eleven programs.
- Pytest runner unavailable as recorded above. The first plain run
  passed five tests in 54.758 s. The expanded final run passed all
  six in 67.254 s wall, 66.499 s user and 0.676 s system. Roughly
  ten minutes of workspace time on design, local checks and reporting.
  No failed wire comparisons on normal programs. All six primary
  negative controls completed normally and differed from their targets.

No 40 MHz test, FPGA, RTL or physical measurements. The chosen low
simulation clocks make it practical to keep every sample. A board
would need a stable clock, pulled-down compatible logic or OOK front
end, a suitable transmitter and receiver, and a host transport budget.
The one-clock direct register polls are simulation-specific. A real
host could observe latched TX completion later without moving edges.
RX would need enough time for SPI service or buffering, with page
and processing latency rechecked for any clock or divider change.
No maximum hardware rate or impossibility claim.

Both directions are submitted for full judging with no partial subset.
The local three matches and three rejected controls per direction are
simulation evidence only. The organiser's exact TX decoder and three
held-out RX recordings remain untested. No verdict is assumed.
