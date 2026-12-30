# Esun EN2053 | round 5

## Commitments before simulation

One Esun-EN2053 dual probe burst per send, with probe 2 fixed at
72 °F. The message has nine identical rows with eight separators
between them, followed by the terminating mark and 50 ms low.
Each yields exactly one reading. The lists in seed order are

```json
[{"model":"Esun-EN2053","temperature_1_F":56,"temperature_2_F":72,"mic":"CHECKSUM"}]
[{"model":"Esun-EN2053","temperature_1_F":119,"temperature_2_F":72,"mic":"CHECKSUM"}]
[{"model":"Esun-EN2053","temperature_1_F":87,"temperature_2_F":72,"mic":"CHECKSUM"}]
```

The SHA-256 rule for i = 0, 1, 2 gives 56, 119, 87 without skips.
Expected wire bytes in hex are C0 03 80 48 B3, C0 07 70 48 97
and C0 05 70 48 B5 respectively. Receive uses the same dictionary
keys. The model names the device, mic identifies the integrity check
and the temperature keys give unsigned whole °F in probe order,
without rounding. An absent probe (0xFD6) has no key. Return
one dictionary per valid burst, in order, preserving repeated bursts.

## Scope and reproduction

TX and RX are submitted for full independent comparison. Neither is
claimed to have passed the organiser's judge. There is no partial
subset claim or hardware-limit claim. The description supplies a
complete message in both directions. I used no outside reference,
capture, decoder or judge. The RX cases below are synthetic.

The supplied export identifies Mimic revision
`2e17f740fb854a58653172cb1c84a499c2916902`. Input archive SHA-256 was
`c425a0960ed7f000de99e8e73ab3c30c202e3daaca7f32518c12616da90cd954`.
Rehashing the two fenced sections including their final LF matched
both digests in BRIEF5.md. Python 3.12.14, unmodified export assembler,
Sim(store=True), direct register bus, default four machines and 2,048
16-bit store words. I used these commands from the submission directory.

```sh
export PYTHONPATH=../../../../sw PYTHONDONTWRITEBYTECODE=1
python3 -V
python3 -m mimic.asm esun_en2053.pio
python3 -u test_esun_en2053.py
```

The tests are pytest-collectable unittest methods. For a machine
with pytest the equivalent invocation is
`python3 -m pytest -q -s -p no:cacheprovider test_esun_en2053.py`.
Neither python3 nor /usr/bin/python3 had pytest installed here.
I ran the same tests via their standard-library entry point offline.

Each case starts from a fresh chip. Both directions use integer
divider INT=1, FRAC=0 on all four machines, PIO_COMPAT=0
(INPUT_STAGE and MEASURED off), INPUT_SYNC_BYPASS=0 (two clocks),
no inversion, no loopback and no coder, watchdog, edge sync,
PIN_MATCH or four-line FIFO mode. FIFO widths are 32, depth
four per direction and machine. STORE_BANK was written and
checked as 0x0 in both directions, so every user selects the
lower half. No bank changes, ordinary streams, wide streams,
host STORE_DATA reads or mid-run instruction injection.
The host uses StoreBus access spacing. No host reads compete
for a FIFO with lookup or a link.

SM1 runs the same 31 instructions in both directions. It forwards
the payload and computes its check from scratch. Each of the four
bytes passes through the first CRC unit, parameter A, width 1,
polynomial 1 (x + 1), seed 1, no inversion. Every data OUT shifts
one bit. Pin 25 therefore supplies a one for even population.
The IN that samples it occurs after all eight bits. Its own CRC
step is discarded by dropping EN before the next byte. SM1 is
the only owner. The second unit stays off. Processing byte 3 first
and shifting the four results left places byte i's parity at 4+i.
Y starts at all ones. For each set bit in positions 0, 1 and 2 of
each byte the program decrements Y by 1, 2 and 4 respectively.
Complementing Y and taking three low bits gives the sum modulo 8.
A zero inserted between parity and sum fixes bit 3.

## TX evidence

| SM | Program | Slots | Role |
|---|---|---:|---|
| 0 | pack_fields | 15 | C0, two host values, terminal-space timer |
| 1 | integrity | 31 | Data and check |
| 2 | copies | 12 | Nine copies with a private countdown |
| 3 | ppm_send | 32 | Pad 0 and end-of-data flag |

90 resident instructions. No store words, pages, lookup or addressed
operations. TXLINK moves one payload from SM0 to SM1, two words
to SM2 and 18 words to SM3. The last eight transmitted bits of
each row come from the top byte of the second word. The countdown
in its next nibble selects a separator or the terminal mark.

TX_HZ = 250000. Each tick is 4 µs. All 369 highs take
32 + 32 + 32 + 13 = 109 ticks. Each path through the common
bit tail adds five ticks. Short lows take 26 + 1 + 7×32 + 5 = 256
ticks and long lows 19 + 1 + 15×31 + 10 + 5 = 500. Eight separator
lows take 22 + 1 + 30×32 + 2 + 3 = 988 ticks. Thus the four
durations are exactly 436, 1024, 2000 and 3952 µs. SM3 drives low
after the extra high, sets IRQ0 and waits for an empty FIFO to
refill. SM0 acknowledges IRQ0 and times completion. The first three
low clocks, 20-clock setup, 25×(2 + 16×31 + 1) timer clocks,
IRQ1 and the read that observes it total 12,500 clocks (50,000 µs).
Pad 0 stays low indefinitely. No host call sets the pulse lengths.

Setup uses 153 register writes and two reads over 402 clocks,
including two SM0 FIFO writes of the unencoded probe values.
The sole service thereafter is one direct-bus IRQ read per clock
until IRQ1. Thus poll count equals total clocks minus 402. The
one-second timeout was never reached. Tests retain setup through
idle, require external inputs identically zero, check outputs and
OE on every clock, then compare every run and all nine rows.
Indices start at zero. OE first asserts at 396, stays asserted,
and all other bidirectional outputs remain released.

The TX control changes integrity instruction 24 from `mov y, !y`
to `mov y, y`. This flips exactly the three sum bits. Each control
is timed and read back with the same comparator as its original.

Each entry below gives one 40-bit row in hexadecimal, repeated
exactly nine times. The local comparator returned the declared
seed list on each normal run and `[]` for every control.

| Seed | First high | Normal row | Clocks | Control row | Control clocks |
|---:|---:|---|---:|---|---:|
| 0 | 515 | C0038048B3 | 179652 | C0038048B4 | 177456 |
| 1 | 519 | C007704897 | 186244 | C007704890 | 179656 |
| 2 | 517 | C0057048B5 | 184046 | C0057048B2 | 181850 |

The first-high index applies to both versions. Normal sends have
108, 135 and 126 long data spaces respectively out of 360.

## RX evidence

| SM | Program | Slots | Role |
|---|---|---:|---|
| 0 | ppm_read | 32 | Timing and row length |
| 1 | integrity | 31 | Recompute and forward received check |
| 2 | validate / compare_rows / save_row / publish | 31 / 21 / 17 / 10 | Pages 1 / 2 / 3 / 4 |
| 3 | unpack_fields | 18 | Field separation and omission flags |

112 initial resident instructions, 160 distinct across all pages.
RX_HZ = 100000, or 10 µs per clock. No machine ever drives pad 0.
WAIT GPIO and JMP PIN use the same synchronized sample. Starting
with the observed falling edge at tick 0, the last early rise test
is at 7 + 24×6 = 151, the last late test at 162 + 23×6 = 300,
and the last separator test at 315 + 29×15 = 750. Thus the two
nominal data gaps fall on opposite sides of the 1512 µs midpoint
quantized to 151 ticks. Gaps over 300 ticks close rows and those
over 750 ticks reset burst matching. A one is sampled high on the
following tick. These are PPM gap decisions. The reference does
not specify a mark-rejection window. Marks must remain high long
enough for the polling and rearm instructions. Exact threshold
behavior on analog edges within a sample period is untested.

SM0 counts 32 then eight bits, saving the first word in OSR.
Only a count ending at exactly 40 forwards the two words. TXLINK
feeds SM1 and then SM2. SM2 compares the computed and received
bytes in full, and requires six zero and two set header bits.
IRQ4 marks initial or new-burst state. On the next valid row,
SM2 clears it, the published flag IRQ5 and all 32 history words.
The first repeated valid row wins. IRQ5 suppresses further
results in the burst. This assumes one reading per burst as
specified, with no tie rule given for competing repeated messages.

SM2 uses STREAM_RX in persistent word lookup mode with WRITES.
Page 1 is also loaded directly for startup. The host places pages
1–4 in store words 32–159, each padded to 32. SM2 alone requests
swaps by writing all five page bits. Its history occupies words
0–31. Slot j stores payload low half at j and high half at 16+j.
The first valid row triggers initialization before any lookup.
Each search reads two words per slot, from j=15 down until a
match or the first empty slot. Inserts use two addressed writes.
The zero word pair cannot match C0. All 32 payload bits must
match and the independently checked byte is deterministic, so
this tests equality of all 40 bits even for nonadjacent copies.
Capacity is 16 distinct valid rows per burst, beyond the nine
specified. A full table ignores further new values. SM2 finishes
its lookups between rows, with no pending reply before returning
to the input page. SM3 receives the low 24 bits LSB first via
IRQ1 with IRQ0 handshake, extracts probe 2 then probe 1, and
replaces each 0xFD6 with 0xFFFFFFFF. The host only pairs these
finished words and formats keys.

Setup uses 304 writes and one read over 724 clocks. This includes
four STORE_PTR writes, 128 page words, one setup word on SM3 for
the constant 0xFD6 and the lookup enable. Every 2048 input clocks
the host reserves the last four for two SM3 rx_empty() checks and
one get() or one idle clock after each. The final partial interval
runs followed by exactly 4096 additional clocks, including the
same four-clock readout at the end. All input clocks and drain
samples are checked in the test. Only complete pairs are returned.
The RX control changes validate instruction 13 from `set y, 3`
to `set y, 2`, including its stored copy. It requires 80 hex
instead of C0. Input recordings and comparisons are unchanged.

| Probe 1 | Input clocks | Total clocks | FIFO status reads | Good | Control |
|---:|---:|---:|---:|---|---|
| 56 | 71655 | 76475 | 70 | seed 0 | [] |
| 119 | 74290 | 79110 | 74 | seed 1 | [] |
| 87 | 73412 | 78232 | 72 | seed 2 | [] |

Each good result was exactly the corresponding list above (two
FIFO data reads), each control had no data reads. The local
generator uses its own byte arithmetic and rounds cumulative
microsecond edges to nearest tick, half up. It never reads TX.
Additional multi-burst case, 121901 input and 126721 total clocks,
including jitter, a nonadjacent match, duplicate bursts, zero,
omissions and no trailing silence on the last input, returned

```json
[{"model":"Esun-EN2053","mic":"CHECKSUM","temperature_1_F":0},
 {"model":"Esun-EN2053","mic":"CHECKSUM","temperature_2_F":389},
 {"model":"Esun-EN2053","mic":"CHECKSUM","temperature_2_F":389},
 {"model":"Esun-EN2053","mic":"CHECKSUM"},
 {"model":"Esun-EN2053","mic":"CHECKSUM","temperature_1_F":92,"temperature_2_F":61}]
```

A 275135-clock rejection recording (279955 with setup and drain)
returned `[]` for repeated C1 and 80 headers with recomputed
checks, 39 and 41 bits, every one-bit check-byte error twice,
unequal rows and singletons across resets. These checks concern
only my generated messages.

## Run log and limits

I checked the assembled mutations individually. TX changes only
0xA04A to 0xA042 at integrity PC 24. RX changes only 0xE043
to 0xE042 at validate PC 13. The local tests compare the
actual outputs in both directions. No independent verdict or
real recording was available. The final direct run printed

```text
Ran 4 tests in 126.320s

OK
Elapsed 126.327 s
```

Development failures and fixes are retained here.

* `python3 -m pytest --version` and `/usr/bin/python3 -B -m pytest --version`
  both failed with `No module named pytest`. No installation attempted.
* Initial assembly failed with
  `program 'ppm_read' has 33 instructions; the maximum is 32`
  during development.
  Moving the reset IRQ to the wrap target saved the slot.
* An initial smoke run looked for driver.pio and raised
  FileNotFoundError. The source is now explicitly esun_en2053.pio.
* A three-row smoke run returned the correct reading, but inspection
  showed the first shortening left a fall-through from the reset
  loop into the zero path during idle. An explicit wrap at PC 22
  fixes the reset. I also aligned the last late and separator
  samples to ticks 300 and 750. The smoke run then idled at
  WAIT GPIO. All reported tests above use this final version.

The only rates tested are the specified pulse profile at the
stated clocks in each direction. The shortest nominal data cell
is 1460 µs (about 684.93 bits/s). The fastest complete normal
burst, seed 0, carries 360 data bits in 716548 µs from first
rise through final idle (502.41 bits/s including repetitions).
Its RX recording spans 716550 µs after clock quantization.
No speed sweep, 40 MHz case, SPI timing, RTL or physical test
was run. This is a functional Sim result. A board needs a
suitable clock, logic-level one-wire interface and pull-down,
input conditioning or an RF demodulator for radio reception,
a transmitter front end for radio output, and host access for
setup and draining results. SPI polling would change the time
at which completion is observed. The chip itself holds idle
after the last mark. Clock tolerance, electrical levels, RF
performance and noise immunity need hardware validation.
