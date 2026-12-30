# Opus XT300 soil sensor

## Declaration before simulation

One 48-bit row per send. Fixed channel 2 and moisture 47 percent.
The keys in each direction are model (device type), channel (integer
0–3), moisture (whole percent), temperature_C (whole degrees Celsius,
code minus 40) and mic (integrity method). All quantities are exact,
without rounding. One dictionary per valid row, preserving duplicates.

Expected arrays in order for i = 0, 1, 2

```json
[{"model":"Opus-XT300","channel":2,"moisture":47,"temperature_C":19,"mic":"CHECKSUM"}]
[{"model":"Opus-XT300","channel":2,"moisture":47,"temperature_C":26,"mic":"CHECKSUM"}]
[{"model":"Opus-XT300","channel":2,"moisture":47,"temperature_C":30,"mic":"CHECKSUM"}]
```

I used the given spelling temperature_C and the keys moisture and mic
for percent and integrity. The device description specifies meanings and
labels without spelling every JSON key. I map channel directly to 0–3.

## Scope and reproducibility

Both directions are submitted for the full comparison. Each matched all
three local examples and rejected all three local controls. The external
verdict for each is **Not done** pending independent judging. No subset
claim, no claimed hardware limit. No external decoder, captures or hidden
test results were used.

I used the supplied Mimic export at `2e17f740fb854a58653172cb1c84a499c2916902`
as identified by BRIEF5, CPython 3.12.14, the export's mimic.asm and
mimic.sim.Sim with default store and direct StoreBus. I verified both
fenced text hashes from the brief as UTF-8 with a final LF. I ran the
following from the export, with no installation or network access.

```sh
cd verif/heldout/runs5/opus_xt300
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../../../../sw
python3 --version
python3 -m mimic.asm opus_xt300.pio
python3 -u test_opus_xt300.py
```

The same unittest cases are collected by
`python3 -m pytest -q -p no:cacheprovider test_opus_xt300.py` where
pytest is available. The local version probe `python3 -m pytest --version`
failed with `No module named pytest`. The alternate interpreters also lacked
pytest. I ran the suite with the standard library. No simulated test failed.
The first full run took 39.878 s. The final run adds a truncated row at
the 32-bit save point after making the two counter paths equal in length.

## Send

Each seed is 5 plus the big-endian unsigned SHA-256 digest of the UTF-8
string in the table modulo 31. No duplicates or skips. Hex bytes are in
wire order. Bit 7 of each precedes bit 0. Each case has one row with no
repeat, preamble beyond FF, inter-row separator, parity or CRC.

| Seed string | °C | Good bytes | Faulty bytes | Good clocks | Faulty clocks | Good / faulty IRQ reads |
|---|---:|---|---|---:|---:|---:|
| 5:opus_xt300:0 | 19 | FF 56 2F 3B FF BF | FF 56 2F 3B FF BE | 26189 | 26286 | 1984 / 2081 |
| 5:opus_xt300:1 | 26 | FF 56 2F 42 FF C6 | FF 56 2F 42 FF C5 | 26771 | 26771 | 2566 / 2566 |
| 5:opus_xt300:2 | 30 | FF 56 2F 46 FF CA | FF 56 2F 46 FF C9 | 26674 | 26674 | 2469 / 2469 |

SM0 compose uses 29 slots. Host FIFO inputs are channel, moisture and
temperature converted to code by adding 40. The program inserts the
constant bits, including 21 in six bits followed by channel in two.
It sends the upper 24 bits of the first word via TXLINK and retains a
copy. Three rightward OUTs take b3, b2, b1. Each loop subtracts the
byte plus one from Y, since the zero iteration also counts. From a
bias of 3, Y ends at minus their sum. Inverting it gives their sum
minus one, equivalent to adding FF modulo 256. The next linked word
contains b3, FF and the low eight checksum bits, again top aligned.
SM1 pwm uses 19 slots. It shifts left, autopulls at 24 and tests !OSRE
after the low delay. The second word takes under 500 clocks from the
first push for these inputs. The earliest 24 symbols need 6264 clocks.

**Timing evidence.** TX_HZ = 250000. For all six traces the test checks
every clock. External inputs stay zero. Zero-based clocks 0–204 have OE
clear with a low pull, 205 onward have only OE0 set. Output is zero until
the first high at clock 219. There are 48 high/low pairs. The common mark
path costs 32 + 6 + 4×24 + 1 = 135 clocks. For one add 1, for zero add
2 + 3×32. This gives exactly 544 and 932 µs. The low path costs
32 + 1 + 3×30 + 1 = 124 clocks plus the next OUT for 500 µs. On the
last low the PIO adds 14 + 20×(9 + 19×32 + 1) clocks, raises IRQ0 in
one more and remains parked low. Including the read seeing IRQ0 gives
12500 clocks of final low, exactly 50000 µs. All edge times are integral
microseconds. Good rows take 103880, 106208 and 105820 µs from first
mark through final idle. Fastest of these is 462.07 row bits/s including
that idle, 890.87 bits/s up to the last falling edge. Shortest normal
symbol in both directions is 1044 µs, equivalent to 957.85 symbols/s.

Setup uses 79 writes and one read in 205 clocks. The host stays silent
for the next 24000 clocks, then reads only the completion flag each
clock until set. No host write affects the exchange. No clocks are
trimmed. Changing compose PC 14 from SET Y,3 (E043) to SET Y,4 (E044)
subtracts one from each transmitted checksum. The same pulse and OE
checks still pass. The same field and sum comparison rejects all three
because none of the computed sums is zero.

## Receive

RX_HZ = 250000. Each local recording starts immediately after arm on a
fresh Sim. Stimuli come from independently specified bytes in the test.
Every clock including setup and drain has pad 0 released and all output
latches zero. The three nominal results are exactly the arrays declared
above. These are the complete faulty returns in the same order.

```json
[{"model":"Opus-XT300","channel":1,"moisture":47,"temperature_C":19,"mic":"CHECKSUM"}]
[{"model":"Opus-XT300","channel":1,"moisture":47,"temperature_C":26,"mic":"CHECKSUM"}]
[{"model":"Opus-XT300","channel":1,"moisture":47,"temperature_C":30,"mic":"CHECKSUM"}]
```

| Local °C | Input clocks | Total clocks per run including setup and drain | Good equality | Faulty equality |
|---:|---:|---:|---|---|
| 19 | 25970 | 36409 | true | false |
| 26 | 26552 | 36991 | true | false |
| 30 | 26455 | 36894 | true | false |

The PIO programs run concurrently. Three one-way TXLINKs carry data
from SM0 through SM3. Each IN shifts left. Each OUT shifts left on RX.

* **SM0 sample_pwm, 32 slots.** Start with Y = 48. On a rise clear X
  and wait for low. This WAIT starts two ticks after detection. A fall
  through tick 184 (736 µs) gives a one. If still high on that tick,
  the 183-stall watchdog takes PC 11 with X zero, giving a zero, then
  the program waits for the fall. This places the nominal decision
  between 736 and 740 µs, around the 738 µs midpoint. Each bit costs
  one decrement of Y. At Y = 16 save the head in OSR. At a boundary
  only Y = 0 releases both words, with the final 16 shifted to the top.
  Extra bits underflow Y. Truncated and overlong rows get discarded.
* **Low timer.** After either ordinary mark, the first wait for high
  starts 14 clocks after detecting low. X counts 13 windows of 183
  waiting ticks, with nine intervening ticks per retry. The last check
  is at 14 + 12×192 + 182 = 2500 ticks. A low longer than 10000 µs
  closes the row. Each row stands alone, so a reset gap over 31000 µs
  already has the same effect. Subsequent idle timeouts see no row.
  A rise during bookkeeping can be recognized a few clocks late
  (up to 16 clocks around a row handoff). Narrow glitches, arbitrary
  noise and exact off-profile threshold equivalence are unverified.
* **SM1 verify_sum, 28 slots.** Drop an all-zero head and consume
  its tail. Otherwise four inclusive loops on bytes 1 through 4 give
  Y = 3 − (sum + 4). The low byte of its inverse is the checksum.
  A zero passes unconditionally. Any other result must equal byte 5.
  Byte 4 participates as received. FF is the stated format value and
  the description gives no separate rejection rule for that byte.
* **SM2 bounds, 26 slots.** Parallel decrements compare the unsigned
  fields with 101 and 140 inclusive. Only passing heads reach SM3.
* **SM3 extract, 22 slots.** Reject a non-FF start when the high six
  bits of byte 1 equal 21. For the declared channel encoding its low
  two bits are the channel. I apply that same mask if other high bits
  arrive, with no extra rejection beyond the stated condition. The
  program pushes channel, moisture and code separately. The mutation
  changes PC 11 from MOV OSR,ISR (A0E6) to MOV OSR,!ISR (A0EE).
  Only channel is extracted from that copy. Both bits flip for every
  accepted row and all other fields remain unchanged. Assembled word
  comparisons confirmed one instruction differs per direction.

**Host traffic.** Setup takes 439 clocks, 163 writes and one read.
Every 2048 recording clocks finish with a seven-clock service slot.
A shorter remainder runs silently. There are two further slots in the
fixed 10000-clock (40 ms) drain, the first and last seven clocks.
Each slot reads FLEVEL once. For a complete triple it then does three
rx_empty checks and three gets, otherwise six idle clocks. No other
reader can remove an SM3 word. Thus each nominal case uses 14 level
reads, three status reads and three FIFO reads after setup. Even a
row of all short symbols with a separating gap takes over 14000 clocks.
From a final falling edge, synchronization and timeout take about 2500
clocks, four inclusive checksum loops at most 2048 loop ticks, and
the range loops at most 3×(101+140) successful decrement ticks.
Including all other instructions, links and service leaves room in
the drain even when the last mark ends at EOF.

**Additional local checks.** The gap test used 74147 recording clocks
and 84586 total. A 32-bit fragment was discarded. The valid 19 and 26
rows above each ended in 10004 µs low and came back in order. The
next two rows joined by exactly 10000 µs low were rejected together.
The mixed test used 205599 recording clocks and 216038 total. It
varied high times by ±120 µs with compensating lows. It included 47
and 49 bits, a bad sum, out-of-range moisture and temperature, a bad
start, a zero head, duplicated valid rows, a computed zero with AB
transmitted, both upper bounds and a final row with no trailing low
inside the recording. Its entire return was

```json
[
  {"model":"Opus-XT300","channel":3,"moisture":0,"temperature_C":-40,"mic":"CHECKSUM"},
  {"model":"Opus-XT300","channel":3,"moisture":0,"temperature_C":-40,"mic":"CHECKSUM"},
  {"model":"Opus-XT300","channel":0,"moisture":101,"temperature_C":32,"mic":"CHECKSUM"},
  {"model":"Opus-XT300","channel":1,"moisture":101,"temperature_C":100,"mic":"CHECKSUM"},
  {"model":"Opus-XT300","channel":2,"moisture":47,"temperature_C":30,"mic":"CHECKSUM"}
]
```

## Shared resources and limitations

Four machines with 32 slots each available. TX uses 48 instructions
on two machines and RX uses 108 on four, in separate runs. All FIFOs
are unjoined four-word queues. PIO_COMPAT = 0 at reset, including
MEASURED and INPUT_STAGE clear. Divider INT = 1, FRAC = 0 on each
used machine. INPUT_SYNC_BYPASS = 0 keeps both synchronizer stages.
No loopback, inversion, line coding, edge sync or forced instruction
during the signal. Pad 0 needs a low pull when released. A fresh
Sim with the store is used every time. STORE_BANK accepted mask 0x0
in both directions. Neither 1024-word half is used. Zero data words,
no STORE_DATA reads, streams, lookups, addressed store accesses or
page swaps. No CRC ownership, PIN_MATCH, four-line FIFO or SPI mode.

Final run, including both control sets and the extra vectors

```text
Ran 5 tests in 41.158s

OK
```

Only the declared clocks were tested. No 40 MHz run, physical rate
limit, RTL, board or RF test. Hardware would need a suitable clock,
a logic-level OOK input or transmitter interface, compatible levels
and polarity, low bias, and a host able to drain full triples before
the next results. Direct register clock costs differ from SPI. The
end flag can be observed later on SPI while the output stays low.
Wall time above measures local simulation tests, not the wire duration.
