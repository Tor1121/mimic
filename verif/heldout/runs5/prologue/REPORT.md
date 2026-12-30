# Prologue on frozen Mimic

Commit supplied as an export, `2e17f740fb854a58653172cb1c84a499c2916902`.
Both fenced references match the two SHA-256 values in BRIEF5.md, including final LF.
This submission targets full send and full receive separately. Independent results are pending.

## Declared readings and units

One reading per qualifying burst, in time order. `model` is the device name,
`subtype` the 4-bit type (9 for TX, 9 or 5 on RX), `id` the unsigned 8-bit ID.
`battery_ok` is 1 for OK and 0 for low. `button` is the transmitted flag,
1 for pressed. `channel` is one-based (1–4). `temperature_C` is the signed
12-bit two's complement value divided by ten in °C, without further rounding.
`humidity` is integer percent, absent for wire value 0xCC. There is no
checksum, CRC, parity or MIC label. Four matching 36-bit words are required.
The seven transmitted copies give one dictionary. Time and protocol are omitted.

### TX intentions in seed order

```json
[{"model":"Prologue-TH","subtype":9,"id":17,"battery_ok":1,"button":0,"channel":2,"temperature_C":21.5,"humidity":53}]
[{"model":"Prologue-TH","subtype":9,"id":11,"battery_ok":1,"button":0,"channel":2,"temperature_C":21.5,"humidity":53}]
[{"model":"Prologue-TH","subtype":9,"id":43,"battery_ok":1,"button":0,"channel":2,"temperature_C":21.5,"humidity":53}]
```

### RX local intentions

```json
[{"model":"Prologue-TH","subtype":9,"id":17,"battery_ok":1,"button":0,"channel":2,"temperature_C":21.5,"humidity":53}]
[{"model":"Prologue-TH","subtype":5,"id":255,"battery_ok":0,"button":1,"channel":4,"temperature_C":-12.3}]
[{"model":"Prologue-TH","subtype":9,"id":0,"battery_ok":0,"button":0,"channel":1,"temperature_C":0.0,"humidity":0}]
```

## Reproduction and scope

Work was offline and solo in the supplied export. The only additions in
Mimic are these four files. From the Mimic root, with CPython 3.12.14
(x86_64 Linux) and the project's own assembler, Host, StoreHost and Sim
from the commit above, the reproduction commands are

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
cd verif/heldout/runs5/prologue
python3 -m mimic.asm prologue.pio
python3 -m pytest -q -p no:cacheprovider test_prologue.py
python3 -u test_prologue.py
```

The pytest command failed with `No module named pytest`. The system
Python also lacked that module. No install attempted. The last command
runs the same six plain pytest functions directly. All passed in 32.917 s
wall time on the final run (2.865 s send, 13.696 s main receive,
16.356 s additional receive). A prior five-test direct run passed in
21.570 s before joining RX0 for additional buffering, interleaving
the matching rows in the order test and adding the gap boundary test.
No failed protocol comparisons in local testing beyond the requested
negative controls. No real input data or external decoder used.

Each call starts with a fresh store-equipped four-machine Sim, direct
register bus, standard 32 instruction slots per machine and 2,048 × 16
store. Both directions explicitly select PIO_COMPAT 0, integer divider
1 with fraction 0 on every active SM, default two-stage input synchronizer
(INPUT_SYNC_BYPASS 0), no inversion, no loopback, INPUT_STAGE and MEASURED
off. Normal SM init includes FIFO clear, SM and divider restart. No coder,
CRC owner or CRC steps, watchdog, PIN_MATCH, PIN_MATCH_B, four-line FIFO,
SPI emulation, or TX stream. Only pad 0 is used, high for mark and low
for space, external low when released. All host FIFO transfers are 32-bit.

## Send evidence

Three intended readings above matched locally. All three controls gave a
different valid button field. This is a claim for the entire TX profile
pending the organizer's exact JSON comparison.

For i = 0, 1, 2 the UTF-8 strings `5:prologue:0`, `5:prologue:1`,
`5:prologue:2` yield these SHA-256 digests in big-endian order.

```
8dcbf26a62b0d4948d6c7e2f1e943490c2aa1d6ad20dc8f9764d19705040250e
c094773704f84d8d4a89ec3eb4cf23146135c896d6f4963dbbab2a9b7a49a055
f361af09065a647b7544f01bf7cc5cedcbd4dec4a383f2ee7f385f6be9f4fa2d
```

Modulo 63 plus one gives 17, 11, 43. No duplicates. The host supplies
only ID, tenths 215 and humidity 53. SM0 (`pack`, 10 instructions) inserts
battery, button and channel code 1001 in binary and combines the fields by
left shifts. TXLINK sends the result once to SM1 (`transmit`, 29
instructions). Both FIFOs on each machine have depth four. SM1 inserts
the subtype and repeats using Y = 6 through 0. Left OUT takes the high bit
first. Consuming the 28 leading zeros of the subtype word gives the same
loop termination test as the full 32-bit body. IRQ4 distinguishes the two.
No store data, RX stream, addressed requests or pages used. STORE_BANK
accepted 0x08 (unused page selector high). Two machines, 39 words total.

At 8,000 Hz one tick is 125 µs. TX pad inputs are all zero. Output and OE
start zero. OE goes to 1 at clock index 202 and stays there, with no other
OE or output bits set. First high is index 203. For each copy one
separator takes 4 high and 32 + 32 + 6 + 1 + 1 = 72 low ticks.
Each of 36 bits takes 4 high, then 1 + 10 + 1 + 4 = 16 low for zero or
16 additional ticks for one. All three continuations (next bit, switch
to body, finish copy) take the same four ticks. This gives exactly
500/9000, 500/2000 and 500/4000 µs. One extra high and the final low
take 4 and 400 clocks (500 and 50000 µs). The last low includes two SETs,
18 × 22 loop clocks, IRQ0 and the subsequent observation clock.
The resulting 260 pairs have integer-microsecond edges.

Host setup takes 179 clocks (71 writes, including 39 IMEM words, and one
bank read). After enable the host only reads IRQ once every 16 clocks.
The PIO start delay aligns completion to that cadence. All row lengths
differ by multiples of 16 clocks. IRQ0 signals completion, with the line
held low indefinitely even if the host is late. No host actions pace
edges. No trace clocks removed.

| ID | 36-bit row × 7, hex | Total clocks | IRQ reads | First high through end | Faulty row × 7 | Faulty clocks / polls |
|---|---|---:|---:|---:|---|---:|
| 17 | 91190d735 | 7971 | 487 | 971 ms | 911d0d735 | 8083 / 494 |
| 11 | 90b90d735 | 8083 | 494 | 985 ms | 90bd0d735 | 8195 / 501 |
| 43 | 92b90d735 | 8195 | 501 | 999 ms | 92bd0d735 | 8307 / 508 |

The fastest local nominal TX burst delivered 252 repeated data bits in
0.971 s, 259.53 bit/s including gaps and final idle, with shortest data
symbol 2.5 ms (400 bit/s). The independent test inspects every run and OE
sample, requires seven equal rows and checks the recovered bits and fields.
The sole mutant instruction is SM0 PC 2, `set x, 9` → `set x, 13`
(0xe029 → 0xe02d). Observed controls, in the same order, were

```json
[{"model":"Prologue-TH","subtype":9,"id":17,"battery_ok":1,"button":1,"channel":2,"temperature_C":21.5,"humidity":53}]
[{"model":"Prologue-TH","subtype":9,"id":11,"battery_ok":1,"button":1,"channel":2,"temperature_C":21.5,"humidity":53}]
[{"model":"Prologue-TH","subtype":9,"id":43,"battery_ok":1,"button":1,"channel":2,"temperature_C":21.5,"humidity":53}]
```

## Receive evidence

Three complete synthetic matches and three rejected synthetic controls.
This submission targets the full RX comparison. Hidden recordings and
published answers remain unjudged.

At 24,000 Hz a tick is 1/24 ms. All four machines run together.
The pad callback starts immediately after arm. OE and output remain
zero throughout setup, recording and drain. Only SM0 samples the wire.

| SM | Instructions | Function |
|---|---|---|
| 0 | gaps 32 | Poll low interval, classify, guard first row, RX FIFO joined to depth 8 |
| 1 | rows 32 | TXLINK from 0, check length, collect 4 + 32 bits |
| 2 | 7 initially, 158 across 8 pages | TXLINK from 1, subtype, exact matching, burst suppression, forward winner |
| 3 | fields 24 | Extract seven individual fields, joined RX FIFO depth 8 |

SM0 measures falling edge to next rising edge. At nominal timing the mark
is 12 clocks. The two synchronization clocks apply to both edges.
The midpoint of 2000 and 4000 µs is 3000 µs. For the discrete boundary
convention used here, rising edges through tick 71 are zero, 72–168
are one, 169–240 separator and longer lows reset the burst. The
three-clock polling loops end at 71, 168 and 240. This implements
the 7000 and 10000 µs limits and uses the low, without imposing a
separate mark-width test. A high has to persist until sampled.
IRQ4 records an empty or completed first row or the ninth data bit.
If the first separator arrives after 1–8 bits, IRQ5 vetoes every row
until a new burst. A short row ending at reset alone cannot qualify.

SM1 uses the low token bit as a branch and the other bit as data or
delimiter type. It shifts MSB first, holds the header in Y, permits one
surplus bit and skips longer rows through the next delimiter. X underflows
on the second surplus bit. A separate zero command marks reset, including
when the last gap ends only in idle. IRQ0 grants one command at a time,
so the linked input cannot mix with SM2's lookup responses.

SM2 uses SET base 27 count 5 for page changes. The accepted STORE_BANK
sequence is 0x08, 0x09 while loading the upper half, then 0x08 for
operation. The driver writes STORE_PTR before each page's data. Upper
words 0–255 contain eight padded pages. Lower words 0–2 hold the
current subtype and the low and high halves of the payload. Word 3 is
unused. Slots 1–15 occupy lower addresses 4–63, four words each. The
first three words are compared exactly and the fourth holds the count
of additional matches needed after the next match. On insertion it is
2, then 1, then 0, then the fourth occurrence qualifies. Only subtypes
9 and 5 enter the dictionary. Slots need no adjacency of matching rows.
Clearing the subtype marks an empty slot. All slots are invalidated on
startup and reset before use. No uninitialized data are consulted.

| Upper page | Program | Used / 32 |
|---|---|---:|
| 0 | clear_rows | 7 |
| 1 | accept_row | 31 |
| 2 | scan_rows | 19 |
| 3 | compare_words | 31 |
| 4 | insert_row | 18 |
| 5 | tally | 14 |
| 6 | forward_row | 31 |
| 7 | suppress | 7 |

There are 95 initial instruction words and 246 distinct program positions
including all pages, with at most 32 resident per SM. STREAM_RX is
continuous LOOK + WRITES for SM2, no BYTES or ordinary linear stream.
An addressed write sets bit 26 and places address in 25:16 and data in
15:0. Questions have bit 26 clear, address in the low ten bits. Answers
duplicate the 16-bit word. Repeated halves are compared directly or
trimmed with OUT. No host store data reads, live bank changes, stream
restarts or host FIFO reservations on the links. Lookup remains enabled.
A winning row is sent once, LSB first within each of the three words,
on virtual IRQ1 with IRQ2 acknowledgment. IRQ3 and IRQ6 track the word.
SM3 receives on input 17, restores numeric order by right shifting,
then uses left OUT to ISR and PUSH for widths 4, 8, 1, 1, 2, 12 and 8.
Further rows are consumed silently until the reset command.

Arm takes 1189 clocks including 417 writes, three bank reads and 256
idle clocks. During each full 1024 recording clocks the last 16 are
eight two-clock service slots, each an RX3 empty check and a get or
idle. The recording remainder runs silently. Drain is exactly 6144
clocks (256 ms) including six more identical windows and all readout.
There are no additional bus accesses in the driver. Only the test reads
diagnostic registers afterwards. The host groups seven separate numeric
outputs per reading and applies the declared conversions and absence
code. No waveform or timing data reach it.

| Synthetic RX | Input clocks | Total through drain | Status reads / gets | Correct result |
|---|---:|---:|---:|---|
| A | 23304 | 30637 | 224 / 7 | first RX intention |
| B | 25992 | 33325 | 248 / 7 | second RX intention |
| C | 18600 | 25933 | 192 / 7 | third RX intention |

Each of these tests constructs seven copies independently from the
intended fields. Traffic and clocks are identical in the controls.
Fastest of these nominal RX bursts was C at 252 bits in 775 ms,
325.16 bit/s including all gaps, with 400 bit/s inside its zero runs.
SM3 PC 11 changes from `mov osr, isr` to `mov osr, !isr`
(0xa0e6 → 0xa0ee). The subtype stays unchanged and all payload bits
invert before the same extraction. The three actual control outputs were

```json
[{"model":"Prologue-TH","subtype":9,"id":238,"battery_ok":0,"button":1,"channel":3,"temperature_C":-21.6,"humidity":202}]
[{"model":"Prologue-TH","subtype":5,"id":0,"battery_ok":1,"button":0,"channel":1,"temperature_C":12.2,"humidity":51}]
[{"model":"Prologue-TH","subtype":9,"id":255,"battery_ok":1,"button":1,"channel":4,"temperature_C":-0.1,"humidity":255}]
```

Additional direct-run results follow in test order. The order test uses
interleaved disagreements in each stored word, jitter, 37-bit rows, an
identical repeat burst and a final burst ending on the last high.
The rejection test includes too few matches, 38 bits, a short first
row, an unsupported subtype and truncation. The gap test includes
71/72, 168/169 and 240/241 clocks. The limits test covers a nine-bit
first row, both temperature extremes and jitter. Input and total clocks
are respectively 63695/71028, 69576/76909, 16163/23496 and 28366/35699.

```json
[{"model":"Prologue-TH","subtype":9,"id":17,"battery_ok":1,"button":0,"channel":2,"temperature_C":21.5,"humidity":53},{"model":"Prologue-TH","subtype":5,"id":255,"battery_ok":0,"button":1,"channel":4,"temperature_C":-12.3},{"model":"Prologue-TH","subtype":5,"id":255,"battery_ok":0,"button":1,"channel":4,"temperature_C":-12.3},{"model":"Prologue-TH","subtype":9,"id":0,"battery_ok":0,"button":0,"channel":1,"temperature_C":0.0,"humidity":0}]
[]
[{"model":"Prologue-TH","subtype":9,"id":17,"battery_ok":1,"button":0,"channel":2,"temperature_C":21.5,"humidity":53}]
[{"model":"Prologue-TH","subtype":5,"id":128,"battery_ok":1,"button":1,"channel":3,"temperature_C":-204.8,"humidity":100},{"model":"Prologue-TH","subtype":9,"id":127,"battery_ok":0,"button":0,"channel":4,"temperature_C":204.7,"humidity":1}]
```

## Limits and hardware

No 40 MHz run, speed sweep, RTL, SPI timing, analog or RF validation.
The rates above are demonstrated points. No hardware limit is claimed.
The 15 distinct-row slots exceed the seven-copy profile but are finite.
The first qualifying value wins per reset interval. The brief gives no
separate noise rejection windows or exact tie policy at the midpoint.
Sub-clock glitches, non-profile noise and arbitrary sequences of damaged
rows have no general guarantee. On a board use a stable clock, appropriate
level conversion, a pull-down and an OOK transmitter or demodulated
receiver as appropriate. A real SPI host would need slower polling and
FIFO service budgeted for complete transactions. The direct-bus cadence
is simulation-specific. Recheck divider, page latency, input sampling
and end-idle capture at the chosen board clock.
