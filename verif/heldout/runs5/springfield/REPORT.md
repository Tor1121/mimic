# Springfield soil sensor

## Declaration before testing

TX sends one burst per fresh chip. Each has three identical 36-bit rows,
two separators and a terminal mark with 50 ms of low. One reading per
burst. Only the ID changes. In order, expected JSON arrays excluding
time and protocol are

```json
[{"model":"Springfield-Soil","id":42,"battery_ok":1,"button":1,"transmit":"MANUAL","channel":3,"temperature_C":23.4,"moisture":60,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":15,"battery_ok":1,"button":1,"transmit":"MANUAL","channel":3,"temperature_C":23.4,"moisture":60,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":50,"battery_ok":1,"button":1,"transmit":"MANUAL","channel":3,"temperature_C":23.4,"moisture":60,"mic":"CHECKSUM"}]
```

RX uses the same dictionary schema. The model names the sensor, id is
the unsigned 8-bit identifier, battery_ok is 1 for good and 0 for low,
button is the button bit, transmit is MANUAL for 1 and AUTO for 0,
channel is one-based, temperature_C is signed degrees Celsius in tenths,
moisture is percent in tens and mic names the successful XOR check.
No rounding. Unused and optional bits carry no reported field. The brief
specifies meanings but no literal JSON key for mode. Here it is "transmit".

## Scope and reproduction

* TX submitted for full comparison. Three local full matches and three
  different decoded controls. External decoder verdict pending.
* RX submitted for full comparison. Three local full matches and three
  different decoded controls on my own messages. Results on the three
  organiser recordings are unknown. No partial or hardware-limit claim.

I used only the supplied export at `2e17f740fb854a58653172cb1c84a499c2916902`
and BRIEF5.md. Input archive SHA-256 was
`55e29c2358717dcc5d892f5729b1a52aa9dd8b02e258dc9814ad083589bbadb1`.
Both UTF-8 blocks, including final LF, matched their stated SHA-256
digests. I read start-here, tutorial, isa and registers under docs.
The packet description specifies an entire message. No external data,
decoder, network or other agent was used for the work.

From the export root, with Python 3.12.14 and that export's mimic.asm
and mimic.sim, the reproduction commands are

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/springfield
python3 -m mimic.asm springfield.pio
time python3 -u -m unittest -v test_springfield
```

The final run passed all five methods in 21.731 s (21.938 s wall).
An earlier four-method run passed in 22.864 s before adding the threshold
case. I also used inline Python for digest, assembly, seed, pulse and
single-message checks. No local protocol test failed. Both
`python3 -m pytest --version` and `/usr/bin/python3 -B -m pytest --version`
reported `No module named pytest`. I used unittest.TestCase for pytest
collection, without installing anything. Where pytest is available use
`python3 -m pytest -p no:cacheprovider -q -s test_springfield.py` in
the same directory. Pytest itself was not run here.

## Common configuration

Each case starts with a fresh four-machine Sim including the store.
The direct bus counts every transaction in the trace. PIO_COMPAT is
reset 0, including INPUT_STAGE and MEASURED clear. Every active divider
is INT 1, FRAC 0. INPUT_SYNC_BYPASS is 0, giving two clocks of input
synchronisation, no inversion, loopback or edge resync. Pad 0 only,
active high, external idle pulled low. No side-set, coder, watchdog,
PIN_MATCH A/B, four-line FIFO, host width reduction or FIFO joining.
All FIFOs have four entries in each direction. SM init restarts each
machine and divider. Enable is synchronous.

STORE_BANK write 0 read back 0x0 in both directions. Both 1,024-word
halves are present. Zero of 2,048 words used. No STORE_DATA access,
stream, paired transfer, addressed read/write, lookup or page load.
Programs go directly to IMEM. No host and link share an RX reader.

The main CRC unit implements the XOR. Set A, width 4, poly 1
(register 0x10000000), initial value and residue zero, no inversion.
Each input bit rotates the four-bit state left and XORs the incoming
bit into bit 0. Four shifts therefore XOR one MSB-first nibble into
the old state. Seven nibbles give the check, eight including the
check give zero. Only one owner per fresh chip, no handoff, auxiliary
unit idle. Virtual SET pins 24–26 control the unit. No payload checksum
or assembled wire word crosses the host bus in either direction.

## Send evidence

For i = 0, 1, 2 the big-endian SHA-256 integers of UTF-8
`5:springfield:i` with i replaced by its decimal representation,
modulo 63 plus 1, give 42, 15, 50 without duplicates. The host supplies
three separate words (id, 234, 6). SM0 build_row (27 instructions)
assembles 8 ID bits, battery low 0, button 1, channel code 2, 12 bits
0x0EA, and four bits 6. It feeds 28 single-bit OUTs to the CRC then
uses CRC_SEND to append four bits. A push and TXLINK transfer the
32-bit prefix to SM1 pulse_tx (27 instructions). Total 54 words on
two machines. SM1 replays from ISR, adding four zero bits each time.

At TX_HZ = 8000, ticks are 125 µs. The first 32 symbols use 3+1 high
ticks and 14+1+1 low with an extra 16 for a one. Padding uses 4 high
and 15+1 low. The two between-row gaps are 1+1+26+27+1 = 56 low
ticks each. The terminal mark also lasts four ticks. The last low
spans 1+1+1+18×21+17+1+1 = 400 clocks through the observed IRQ.
SM1 stays low indefinitely. Every run had 111 pairs, 444 high clocks,
500 µs marks and gaps of 2000/4000, 7000 and 50000 µs respectively.
The tests check raw clocks, rounded absolute edge differences, full
input and OE, identical rows, prefix exclusions, fields, unused bits
and the XOR before comparing the entire reading list.

The first 232 clocks are setup (88 register writes, one bank read).
For every run, zero-based clocks 0–231 have OE 0, then OE is 1 through
the end. First high is clock 326. External inputs and all other outputs
remain zero. After enable the host is silent for 2000 clocks, then
reads IRQ once per clock until bit 0 is visible. No service controls
a transition. All three copies of each row are identical. Counts below
include setup, polling and final idle.

| ID | Row hex ×3 | Clocks | IRQ reads | Fault row hex ×3 | Fault clocks | Fault IRQ reads |
|---:|---|---:|---:|---|---:|---:|
| 42 | 2A60EA6C0 | 3682 | 1450 | 2A20EA680 | 3586 | 1354 |
| 15 | 0F60EA6B0 | 3778 | 1546 | 0F20EA6F0 | 3778 | 1546 |
| 50 | 3260EA650 | 3682 | 1450 | 3220EA610 | 3586 | 1354 |

The ordinary outputs matched the declaration verbatim. For wrong=True
only SM0 PC 3 changes, `set x, 1` to `set x, 0` (E021 → E020).
The chip recomputes a valid check for the false button. Same comparisons,
three mismatches, with these readings in order

```json
[{"model":"Springfield-Soil","id":42,"battery_ok":1,"button":0,"transmit":"AUTO","channel":3,"temperature_C":23.4,"moisture":60,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":15,"battery_ok":1,"button":0,"transmit":"AUTO","channel":3,"temperature_C":23.4,"moisture":60,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":50,"battery_ok":1,"button":0,"transmit":"AUTO","channel":3,"temperature_C":23.4,"moisture":60,"mic":"CHECKSUM"}]
```

## Receive evidence

RX_HZ = 40000, or 25 µs per clock. Four machines, 114 instructions
total, TXLINK between each adjacent pair.

| SM | Program | Words | Function |
|---:|---|---:|---|
| 0 | gaps | 23 | WAIT for high then low. Classify the low by the next high or timeout. |
| 1 | rows | 32 | Count bits, check CRC_OK on pin 24, check length, suppress zero prefix and send reset tokens. |
| 2 | temperature | 27 | Check signed range and forward original candidates or reset tokens. |
| 3 | fields | 32 | Check moisture, extract and push six separate words and suppress further rows until reset. |

SM0 checks at four-clock intervals within each window. Last checks
at 120, 200 and 368 clocks from the falling edge give the short/long
midpoint 3000 µs, gap limit 5000 µs and reset limit 9200 µs. High on
a boundary belongs to the shorter interval. Marks are edge delimiters,
without a separate high-width test. SM0 emits 1/3 for data 0/1, 0 for
separator, 2 for reset. The timing assumes marks long enough for polling
and rearming. No general glitch rejection is claimed.

SM1 shifts only the first 32 data values into the CRC. It consumes
four or five more bits, requiring a boundary immediately after them.
The first 32 bits cannot be zero. The all-ones case necessarily fails
the moisture test. SM2 checks positive magnitudes against 700 and
complemented negative magnitudes against 299. SM3 checks moisture
against 10, inverts the low-battery bit and sign extends temperature.
A reset token is a zero word, impossible as a valid prefix. I interpreted
three matching rows as a send requirement and one reading per valid
burst as taking the first valid row, allowing damaged copies. No voting
or required minimum copy count on RX. Identical bursts separated by
reset each give a reading.

Setup is 463 clocks (171 writes and one bank read). After arm, total
run time is exactly cycles + 3072 clocks, including reads. The fixed
76.8 ms drain covers the reset wait, up to 701 three-clock magnitude
iterations, control and FIFO latency and readout. The host idles for
the remainder modulo 128 then services the field FIFO in each 128-clock
block. Each visit takes one FSTAT read per successful pop and one final
empty check unless six words were taken. Each get is preceded by a
nonempty test. Each read costs one clock. The rest of the block is
silent. Six pops per reading, no writes during receive. A full FIFO
stalls SM3 until service. The driver maps the six whole words to keys,
converts channel origin, signed representation and units, and labels
the button mode. It never reads the pin or a trace.

I supplied independent local pulses starting immediately after arm.
OE and output stayed zero on every clock including setup and drain,
and the test checked every input sample. Counts apply to both variants.

| ID | Row hex ×3 | Input clocks | Total clocks | Service visits |
|---:|---|---:|---:|---:|
| 42 | 2A60EA6C0 | 16780 | 20315 | 155 |
| 15 | 0F8ED4000 | 16300 | 19835 | 151 |
| 50 | 3232BCAD0 | 17260 | 20795 | 158 |

Expected and observed arrays, one per local recording

```json
[{"model":"Springfield-Soil","id":42,"battery_ok":1,"button":1,"transmit":"MANUAL","channel":3,"temperature_C":23.4,"moisture":60,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":15,"battery_ok":0,"button":0,"transmit":"AUTO","channel":1,"temperature_C":-30.0,"moisture":0,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":50,"battery_ok":1,"button":0,"transmit":"AUTO","channel":4,"temperature_C":70.0,"moisture":100,"mic":"CHECKSUM"}]
```

For wrong=True only SM3 PC 14 changes from `mov x, !x` to `mov x, x`
(A029 → A021). The unchanged comparisons rejected these three arrays

```json
[{"model":"Springfield-Soil","id":42,"battery_ok":0,"button":1,"transmit":"MANUAL","channel":3,"temperature_C":23.4,"moisture":60,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":15,"battery_ok":1,"button":0,"transmit":"AUTO","channel":1,"temperature_C":-30.0,"moisture":0,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":50,"battery_ok":0,"button":0,"transmit":"AUTO","channel":4,"temperature_C":70.0,"moisture":100,"mic":"CHECKSUM"}]
```

Additional tests returned [] for idle, a flipped check bit, both constant
prefixes, 35 or 38 bits, −30.1 or 70.1 °C and moisture code 11.
Recovery after a failed row, two identical bursts with nonzero unused
bits and a 37th bit followed by a different burst, and near-threshold
gaps with no recorded final low on the last row yielded respectively

```json
[{"model":"Springfield-Soil","id":77,"battery_ok":1,"button":0,"transmit":"AUTO","channel":3,"temperature_C":-12.7,"moisture":20,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":201,"battery_ok":0,"button":1,"transmit":"MANUAL","channel":2,"temperature_C":-0.1,"moisture":100,"mic":"CHECKSUM"},{"model":"Springfield-Soil","id":201,"battery_ok":0,"button":1,"transmit":"MANUAL","channel":2,"temperature_C":-0.1,"moisture":100,"mic":"CHECKSUM"},{"model":"Springfield-Soil","id":255,"battery_ok":1,"button":0,"transmit":"AUTO","channel":4,"temperature_C":70.0,"moisture":10,"mic":"CHECKSUM"}]
[{"model":"Springfield-Soil","id":8,"battery_ok":1,"button":1,"transmit":"MANUAL","channel":2,"temperature_C":70.0,"moisture":100,"mic":"CHECKSUM"},{"model":"Springfield-Soil","id":8,"battery_ok":1,"button":1,"transmit":"MANUAL","channel":2,"temperature_C":70.0,"moisture":100,"mic":"CHECKSUM"}]
```

## Rates and physical work remaining

Both directions demonstrated the specified fastest symbol (500 + 2000 µs,
400 symbols/s), with 108 data symbols in the shortest ordinary TX burst
of 419.5 ms from first high through final low. Only the declared chip
clocks were tested. No 40 MHz check, speed limit, physical, RF, SPI,
Verilog or external judging result is claimed. A board would need a
stable timebase, pad pull-down, compatible levels and a demodulated
OOK input or transmitter interface. Scale dividers for a faster core
clock and verify real SPI service, input jitter, voltage and OE on a
scope. The single-clock direct reads are simulation bus timings.
