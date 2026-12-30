# Vion C6500 • round 5

## Declaration before tests

I target both directions in full, subject to independent judging. One wind
reading per accepted burst. The two data rows belong to one reading.

The dictionaries use model for device type, mic for integrity, id for the
unsigned high-byte-first identifier, wind_avg_km_h, wind_max_km_h and
wind_speed_km_h for average, maximum and instantaneous speeds respectively.
The corresponding directions are wind_avg_dir_deg, wind_max_dir_deg and
wind_dir_deg, whole degrees. Each speed is exactly half its raw unsigned
byte, with no rounding. These names specify my mapping by meaning. The
brief gives no literal decoder key spellings for the wind fields.

For TX I fix the wind reading at 12.5, 26 and 18.5 km/h and 315, 123
and 359 degrees. In seed order the complete intended lists are

```json
[{"model":"Vion-C6500","id":42,"wind_avg_km_h":12.5,"wind_max_km_h":26.0,"wind_speed_km_h":18.5,"wind_avg_dir_deg":315,"wind_max_dir_deg":123,"wind_dir_deg":359,"mic":"CHECKSUM"}]
[{"model":"Vion-C6500","id":10,"wind_avg_km_h":12.5,"wind_max_km_h":26.0,"wind_speed_km_h":18.5,"wind_avg_dir_deg":315,"wind_max_dir_deg":123,"wind_dir_deg":359,"mic":"CHECKSUM"}]
[{"model":"Vion-C6500","id":4,"wind_avg_km_h":12.5,"wind_max_km_h":26.0,"wind_speed_km_h":18.5,"wind_avg_dir_deg":315,"wind_max_dir_deg":123,"wind_dir_deg":359,"mic":"CHECKSUM"}]
```

## Bench and registration record

I worked alone, offline in the supplied Mimic export identified as
`2e17f740fb854a58653172cb1c84a499c2916902`, using the four requested
manuals, project assembler, host and simulator. I verified the supplied
ZIP SHA-256 and both fenced UTF-8/LF reference hashes. Only the supplied
device description and timing table informed the device implementation.
The description specifies a complete send profile. Each octet, including
the checksum, travels bit 0 first. The ID's high octet precedes its low
octet. No parity or additional integrity field is specified.

Both directions use a new store-enabled Sim per case, default direct
register bus, 500,000 Hz, INT 1, FRAC 0 on each active machine, a 2 µs
tick. PIO_COMPAT = 0, including INPUT_STAGE = MEASURED = 0.
INPUT_SYNC_BYPASS = 0 with the ordinary two-clock synchroniser. No
inversion, loopback, edge sync, coder, CRC, PIN_MATCH, four-line FIFO,
SPI emulation, FIFO joins or host FIFO reads. CRC_EN stays low. The pad
is bit 0 with low external idle. Neither driver services the exchange.

The store is 2,048 × 16. Both setups read back STORE_BANK = 0x09 for
page installation and 0x08 for operation. Pages stay in the upper half.
The host, TX, RX and lookup data use the lower half during operation.
Bank changes precede engine starts. Every store_read writes STORE_PTR
first. No stream is aborted or repointed, and no FIFO read reservation
competes with a link or stream. An addressed read is a PIO PUSH followed
by a blocking PULL. An addressed write uses PUSH bit 26, a ten-bit
address and 16 data bits. Page requests always write all five virtual
pins from 27. PAGE_ORDER is at reset.

## Send evidence

For i = 0, 1, 2 the UTF-8 inputs `5:vion_c6500:0`, `5:vion_c6500:1`,
`5:vion_c6500:2` gave 42, 10, 4 under big-endian SHA-256 modulo 63
plus one. No duplicates were skipped. The seven host words at 0..6 are
ID, 25, 52, 37, 315, 123, 359. One narrow STREAM_TX from 0 to exclusive
7 supplies SM0. No STREAM_RX, lookup or addressed PIO writes on TX.

| Machine | Program and instructions | Work |
|---|---|---|
| 0 | fields 28 | Split ID, send raw speeds and three low direction octets, assemble byte 8 from fixed bit 3 and the three ninth bits. Send an internal end token. |
| 1 | pack 14 | Accumulate the inverted sum by decrementing once per unit of each low five-bit value. Invert back, append five bits, pad with zero. Autopush each 32 bits. |
| 2 | repeat_rows 28, second_row 14 | Generate preamble, retain three groups in X, Y, OSR and replay via one swap to upper page 1 (32 words at 32..63). Emit group lengths 8, 32, 32, 18, 32, 32, 17. |
| 3 | pwm 27 | Use the length words, continuation flag and shifted bits to time pad 0. Hold low on the final blocked pull. |

TXLINK passes 10, 3 and 14 entries respectively along 0→1→2→3. Total
97 initial instructions plus 14 on the extra page. No instruction memory
exceeds 32. Setup through enable takes 498 clocks, 198 register writes
and 3 reads, including two bank reads and one PINCTRL read. The following
61,440 clocks have no host traffic. No service depends on stream status.

Each of the six complete traces has 61,938 clocks (123.876 ms). Zero-based
OE first rises at 493 and stays high. The first mark starts at 509, the
last fall at 36,938. Every pad input is zero, every other output and OE
bit stays zero. The test checks every run of the resolved pad, including
the initial low, all lengths and the last 25,000 low clocks. A one has
71 high and 139 low clocks, a zero 139 high and 71 low. The high paths
take 32+32+7 and 32+7+5×20 ticks. The regular low paths take 20 plus
7×17 or 3×17 ticks, with equal overhead at continuation boundaries.
Low after pair 8 and 90 is 400 clocks each. Thus there are 171 pairs,
8 alternating bits starting at zero, then 82 and 81 bits. Their last
two and one added bits are zero. The final space is exactly 50,000 µs.
Each edge is integral in microseconds. The ordinary symbol rate is
1,000,000 / 420 = 2,380.95 bit/s.

Actual octets in each copy, after byte-wise LSB-first unpacking, follow.
The preamble is AA. The extra zeros are outside these ten bytes.

```text
id   normal                         wrong=True
42   00 2a 19 34 25 3b 7b 67 58 11  00 2a 19 34 25 3b 7b 67 58 0e
10   00 0a 19 34 25 3b 7b 67 58 11  00 0a 19 34 25 3b 7b 67 58 0e
 4   00 04 19 34 25 3b 7b 67 58 0b  00 04 19 34 25 3b 7b 67 58 14
```

The sums over octets 0..8 are 529, 497 and 491. TX wrong=True changes
only pack PC 10 from `mov osr, !y` (a0ea) to `mov osr, y` (a0e2).
This complements the five check bits in both copies without changing the
payload or timings. The independent test compared the entire two rows to
the same intended bytes and lengths. Three matched and three failed on
the final byte. The organiser's decoder comparison is pending.

## Receive evidence

SM0 classify (32 instructions) watches synchronised GPIO 0. SM1 collect
(31) takes one TXLINK token per event from SM0, left-shifts the bits of
each octet, then shifts right into the IRQ handshake. SM2 assembles MSB
first from IRQ1 on the IRQ0 strobe. IRQ2 distinguishes end events, IRQ3
indicates one or two residual bits and IRQ4 denotes reset. SM3 stays off.
OE and pad output were zero on every clock including arm and drain.

SM0 tests the mark at offsets 40 and 108 clocks from detection to enter
the short and long windows. It polls for a fall through offsets 101
and 169 respectively, allowing 82..202 µs for one and 218..338 µs for
zero. Idle and inter-row searches poll every two clocks, ordinary rising
edges use WAIT, falls in a window are polled every two clocks. Thresholds
therefore have sampling uncertainty, especially near endpoints. Marks
outside both windows, including a 414 µs sync, terminate a row. The
program does not distinguish sync from other invalid widths. It uses
low times for separation rather than requiring exact intra-bit periods.
Six ticks after a detected data fall SM0 starts WAIT with a 294-tick
watchdog. If still low at offset 300 (600 µs) it emits a gap. A fixed
OSR reload of 98 lets it poll 99 times at offsets 303 through 499 for
the next rise. Continuing low through this interval signals reset at
about 1,000 µs. The end of a recording can be the last falling edge.

SM2 uses STREAM_RX in word LOOK + WRITES mode, no regular RX stream
or STREAM_TX. Setup installs 320 upper words at 0..319, including
padding. SM2 starts with page 0 also loaded directly. There are 95
initial IMEM words, 219 useful page instructions including the duplicate
32 of page 0, hence 282 distinct program positions across the three
machines. At most 32 per machine are resident.

| Page | Words | Action |
|---|---:|---|
| 0 capture | 32 | Store ten octets at 9..0, retaining only bits 0..4 of the last. Short rows, including preamble, restart capture. |
| 1 compare_rows | 32 | Read back and compare exactly 77 bits. Both rows need ten octets followed by one or two bits. |
| 2 discard_row | 6 | Consume an overlong or mismatched row through its boundary. |
| 3 verify_sum | 23 | Sum low five bits at 9..1 with complemented accumulator, compare modulo 32 at 0. |
| 4..6 average, maximum, instant | 25 each | Read the high bit from address 1 and low byte from 4, 3 or 2. Reject if high and low byte shifted right three exceeds 12. Replace low byte with degrees. |
| 7 identifier | 15 | Join 9 and 8 into the unsigned ID at 8. |
| 8 save | 29 | Copy seven finished fields from 8..2 into descending RAM. Commit the new free cursor at 10. |
| 9 quiet | 7 | Suppress further reports until reset, then return to page 0. |

A successful pair uses 10 writes in capture, 10 reads in comparison,
10 reads in sum, 6 reads and 3 writes for directions, 2 reads and 1
write for ID, 8 reads and 8 writes for commit. Short preambles may
also write scratch. The host initialises only the cursor to 1023 in
lower RAM. Up to 144 complete records fit at 1023 down to 16. The
program stops committing when full. This is a chosen buffer size, with
no claim that the chip imposes this limit. Host reversal restores write
order. The host labels fields and divides the speed words by two.

Setup costs 1,044 direct-bus clocks (474 writes, two reads). The host
then runs exactly the given cycles followed by **6,118 drain clocks**.
There are 4,096 quiet clocks, two STORE_PTR writes and a cursor read
taking six clocks together, followed by two clocks per field read and
two idle clocks for each unused field slot out of 1,008. For N readings
that gives two writes and 1 + 7N reads during drain. The fixed total is
independent of the input and the accepted count.

The independent test source ends on the last fall. Each primary input
lasts 36,429 clocks. With arm and drain each run covers 43,591 clocks
(87.182 ms). The three local payloads, each sent twice with the normal
preamble, separators and tails, were

```text
81 23 00 ff 01 00 00 67 68 13
00 ff 0e 3c 1b 01 ff 5e 18 1a
de a5 79 c7 9b 67 66 65 78 08
```

The returned lists in order were

```json
[{"model":"Vion-C6500","id":33059,"wind_avg_km_h":0.0,"wind_max_km_h":127.5,"wind_speed_km_h":0.5,"wind_avg_dir_deg":0,"wind_max_dir_deg":256,"wind_dir_deg":359,"mic":"CHECKSUM"}]
[{"model":"Vion-C6500","id":255,"wind_avg_km_h":7.0,"wind_max_km_h":30.0,"wind_speed_km_h":13.5,"wind_avg_dir_deg":257,"wind_max_dir_deg":255,"wind_dir_deg":94,"mic":"CHECKSUM"}]
[{"model":"Vion-C6500","id":56997,"wind_avg_km_h":60.5,"wind_max_km_h":99.5,"wind_speed_km_h":77.5,"wind_avg_dir_deg":359,"wind_max_dir_deg":358,"wind_dir_deg":357,"mic":"CHECKSUM"}]
```

RX wrong=True changes only verify_sum PC 14, `mov osr, !y` (a0ea)
to `mov osr, y` (a0e2). It compares the complement of the computed
five-bit sum. All three controls completed and returned `[]`, `[]`,
`[]`. The same list comparison therefore rejected all three. No
hidden recording was used. The independent verdict is pending.

## Additional tests, limitations and reproduction

* The 110,603-clock continuous input returned the three lists above
  concatenated in order. It exercised 81/82, 81/81 and 82/82 bit rows,
  changes to bits 77..79, gaps of 720, 920 and 800 µs, and independent
  mark and space perturbations up to 48 µs. Its shortest data cell
  was 324 µs (an isolated equivalent of 3,086.42 bit/s). The sustained
  nominal rate demonstrated in both directions is 2,380.95 bit/s within
  a row. No rate sweep or 40 MHz run was made.
* A 110,131-clock input with 414 µs sync marks produced the second
  listed reading twice. Two pairs before reset gave one reading, then a
  further pair after reset gave the same reading again. Low idle alone
  for 1,000 clocks gave `[]`.
* A 371,440-clock input returned just the first listed reading at the
  end. The nine preceding invalid bursts tested a changed ID bit that
  leaves the sum unchanged, disagreement on bit 76, identical bad
  checksums, lengths 80 and 83, a reset between copies, and angle
  360 in each of the three positions separately.
* I interpreted the exact alternating preamble and byte 8 initial value
  as send conventions. RX treats short preambles as expendable and
  compares and sums all of byte 8 without a separate reserved-bit
  rejection. It does not require a particular preamble pattern or tail
  values. It seeks adjacent candidate rows and can lose a pair amid
  additional corrupt rows. Equivalence on arbitrary noise, malformed
  widths or exact threshold ties has not been established.
* Physical use needs a compatible clock, low bias when released, suitable
  digital levels and an OOK RF transmitter or demodulated receiver for
  radio use. A real host would need SPI access and allow its transfer
  times for setup and readout. No physical pads, RF path, RTL, hardware
  or outside decoder were tested. No hardware impossibility is claimed.

From the Mimic root, with CPython 3.12.14 and the frozen assembler and
model at the export revision above, the equivalent commands are

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/vion_c6500
python3 -m mimic.asm vion_c6500.pio
python3 -m mimic.asm -f json vion_c6500.pio
time python3 test_vion_c6500.py
```

The pytest entry point where installed is
`python3 -m pytest -p no:cacheprovider -q test_vion_c6500.py`.
Both `python3 -m pytest --version` and `/usr/bin/python3 -m pytest --version`
reported `No module named pytest`. I installed nothing. The direct runner
invoked the same six plain pytest functions with assertions active. Final
run exit 0, 72.161 s wall, 71.525 s user, 0.582 s system. About eleven
minutes elapsed from unpacking through reporting on the workspace clock.

During assembly the first capture page failed with
`program 'capture' has 33 instructions; the maximum is 32`. Its piped
JSON summary consequently failed with `JSONDecodeError: Expecting value:
line 1 column 1 (char 0)`. I replaced the two instructions for loading a
write flag with `mov isr, !null` before shifting in the ten address bits
and sixteen data bits. The assembled page now fits. The initial TX probe
and ID 42 loopback worked. I aligned the receive timing windows and
reduced inter-row polling delay before running the independent tests.
The first five-function run passed in 64.618 s. The final run added
the sync, repeat and idle test. There were no failed normal message
comparisons in these runs. All deliberate failures are recorded above.
No partial score or independent acceptance is asserted.
