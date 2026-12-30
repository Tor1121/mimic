# TR-502MSV · round 5

## Declarations fixed before testing

The type is TR-502MSV. Each TX call sends a single packet, socket code
4 (socket “2”), on/off 1 and command bit 1 (DIM), with check bits 01.
There are no inter-row separators or extra packets. The 21st high
ends in 90,000 µs low. In seed order, the three intended lists are

```json
[{"model":"TR-502MSV","id":10,"socket":"2","command":"DIM","mic":"CHECKSUM"}]
[{"model":"TR-502MSV","id":24,"socket":"2","command":"DIM","mic":"CHECKSUM"}]
[{"model":"TR-502MSV","id":8,"socket":"2","command":"DIM","mic":"CHECKSUM"}]
```

For both directions, model is the device name, id the unsigned 12-bit
integer, socket the string label (“1”, “3”, “2”, “4” for codes 0, 2, 4,
6 respectively and “ALL” for any odd code), command the action string
(00 OFF, 01 BRIGHT, 10 ON, 11 DIM in on/off then command order), and
mic the validated integrity label. No dimensional quantities or rounding.
These are the dictionary key names used here. The description gives the
field meanings and labels but does not prescribe JSON key spelling.
RX reports one dictionary per valid 21-bit burst, retaining duplicate
readings in arrival order.

## Scope and common setup

Both directions are submitted for full comparison. **Independent verdicts
are pending.** Local evidence below covers the three intended TX readings
and three self-generated RX inputs. It cannot certify the external decoder
or unseen recordings. No subset or hardware-limit claim.

Used only the supplied export at `2e17f740fb854a58653172cb1c84a499c2916902`
after input delivery. Its ZIP was 5,559,904 bytes, SHA-256
`b54a6cd6461a3fab68255d0f8de4d962601d0e631bbb2f758fa9b45a16b4f9d8`.
Both UTF-8 blocks including the final LF matched the digests in BRIEF5.
I read the four requested manuals, used the exported assembler and
store-enabled Sim, and worked alone offline. No other submissions,
recordings, decoder or generator were used.

Each case starts on a fresh four-machine chip. Every active divider is
INT 1, FRAC 0. PIO_COMPAT = 0, including INPUT_STAGE and MEASURED off.
INPUT_SYNC_BYPASS = 0, so pad inputs pass through the normal two clocks.
Pad 0 is active high with a pull-down when released. No inversion,
loopback, edge sync or line coder. The configuration test reads back
dividers, compatibility, bypass, SYSCFG and idle storage and match registers.

In each direction store_banks() writes and reads **0x0** accepted, all
four selectors on the lower half. Neither 1,024-word half of the 2,048 ×
16-bit store is used. No STORE_DATA/STORE_PTR access, streams, look-up,
addressed store operations, page requests, PIN_MATCH comparators, FIFO
joins or four-line transfers. Direct bus, full-width FIFO, one reader
per queue. No host read competes with a link. No automatic shifts.
SM initialization performs restart with machines stopped. The driver
only reads its own PIO source from disk.

### Why the parity works

Use the first CRC unit with parameter A, width 2, polynomial x² + 1
(register 0x40000000), zero initial state, zero target residue, no
inversion. The second unit stays idle. One input d changes (u,v) to
(v,u XOR d). For socket bits a,b,c, on/off p and command q, the steps
a,b,c,p,q,0 leave (a XOR c XOR q, b XOR p). Reversing the five data
bits to q,p,c,b,a before the trailing zero gives the same two lanes.
Feeding the two check bits in order brings both lanes to zero iff both
checks are correct. Start and ID are outside the check. RX enforces the
zero independently. Output 24 gates CRC_EN. Each run has one owner,
with CRC_EN cleared between packets and no handoff.

## Send

* TX_HZ = 50,000 Hz. SM0 build_frame uses 18/32 words and SM1 drive_pwm
  uses 15/32. SM2 and SM3 are off. SM0 builds start, ID and five control
  bits with IN, takes the five parity steps from a right-shifting OSR,
  then appends the zero. SET 3 on pins 24–26 enables CRC_SEND. Two INs
  from input 25 separated by one OUT NULL read the two CRC bits. SM0
  PUSH passes one word via TXLINK to SM1. SM1 discards eleven padding
  bits, shifts left, and times 21 cells with no further data.
* Setup takes 167 clocks, 65 writes and one bank read. Writes comprise
  1 bank, 3 CRC, 2 IMEM pointers, 33 instructions, 24 SM initialization
  writes, 1 logical ID FIFO write and 1 synchronized enable. No host
  service during output. External input remains zero for every clock.
* The trace has 6,875 clocks (137.5 ms) including setup. Zero-based
  clocks 0–166 are released low. OE = 1 from 167 through 6874 and
  the first rise is at 198. Each ordinary cell lasts 107 ticks. For 1
  the mark takes 32 + 5 and space 32 + 32 + 1 + 4 + 1. For 0 the mark
  adds 32 + 1, leaving 32 + 4 + 1 low. Thus all 20 ordinary pairs are
  740/1400 or 1400/740 µs. The last 1 falls at 2375. SM1 parks low and
  the observation ends after 4,500 low ticks. Exactly 21 pairs, integer
  µs edges without rounding error, all durations in range. Nominal and
  fastest demonstrated ordinary cells run at 467.29 bits/s. First rise
  to trace end takes 133.54 ms.
* Seed calculation used SHA-256 of UTF-8 `5:tr_502msv:0`, `5:tr_502msv:1`,
  `5:tr_502msv:2` as big-endian integers modulo 63 plus 1. No duplicates.
* wrong=True changes SM0 PC 13 from IN PINS,1 (0x4001) to IN X,1
  (0x4021). X still holds 19, so the first check becomes 1. All other
  instructions, inputs, pair counts and comparison rules stay fixed.

| ID | Good wire order | Faulty wire order |
|---:|---|---|
| 10 | 100000000101010011001 | 100000000101010011011 |
| 24 | 100000001100010011001 | 100000001100010011011 |
| 8 | 100000000100010011001 | 100000000100010011011 |

Local TX comparison checked every pad sample, enable, run, constant,
field, check and count. The good interpretations were the three declared
lists verbatim. Each faulty interpretation was `[]` due to failed parity.

## Receive

* RX_HZ = 100,000 Hz. SM0 qualify uses 16/32 instructions. Relative to
  a synchronized rise it checks high at tick 66 and low at 81 for 1,
  or high through 132 and low at 147 for 0. These are the inclusive
  sampled windows 670–810 and 1330–1470 µs. IRQ0 carries data and IRQ1
  means qualified. The carrier envelope must present distinct marks
  with ordinary intervening spaces. As PWM, data depend on mark width.
  The receiver uses spaces for edge separation and reset, without a
  second tolerance filter on ordinary spaces. It does not deglitch
  arbitrary sub-cell transitions. Resolution is 10 µs.
* SM1 collect uses 18/32 instructions. It sees the same pad via WAIT
  GPIO and consumes IRQ0 and IRQ1 via virtual pins 16 and 17 at the
  following rise or timeout. It clears validity for each new mark.
  X starts at 20. An unqualified pulse or excess count prevents delivery.
  After the fall at F the first possible stalled tick is F+1. A rise on
  F+8399 still succeeds. Otherwise the 8,399th stall vectors to gap,
  executing at F+8400 (84,000 µs). The watchdog is an intentional
  timer, including during idle. Only a qualified 21st mark at reset
  completes a row. Short rows are discarded.
* TXLINK moves one candidate from SM1 RX to SM2 TX. SM2 unpack uses
  27/32 words, SM3 off. It saves the candidate, checks the start and
  zero and branches on CRC_OK (input 24) after all eight protected
  positions. On success three OUT ISR and PUSH pairs deliver ID,
  socket code and action separately. The host groups the three words
  and translates enumeration labels. No signal observation, field
  slicing, deduplication or integrity decisions in the host.
* Setup uses 106 writes (1 bank, 3 CRC, 3 IMEM pointers, 61 instructions,
  36 ordinary initialization, 1 extra watchdog limit and 1 enable),
  1 bank read, then 5 idle clocks, totaling 285 clocks. OE and output
  stay zero through setup, all input clocks and the drain.
* For every full 8,192 clocks of input the final eight are four status
  reads, each followed by a FIFO read if nonempty or one idle clock.
  Run the remaining input clocks silently. Drain exactly 8,500 more
  clocks (85 ms), with the same service in the first and last eight,
  leaving 8,484 silent clocks. A row needs a reset gap longer than a
  service period, and yields only three words. Even a final falling
  edge at the end of the recording has time for synchronization, reset,
  link and validation before final service. Traffic for N clocks and M
  readings is 4 × (floor(N / 8192) + 2) status reads plus 3M FIFO reads.
  Every get follows a nonempty test. For each seed N = 13,354, giving
  12 status and 3 FIFO reads, 22,139 total clocks including setup.
* wrong=True changes only SM2 PC 19 from MOV OSR,Y (0xa0e2) to
  MOV OSR,!Y (0xa0ea) after validation. All twelve ID bits invert,
  guaranteeing a different ID even for other legal payloads. The same
  samples and same external field comparison are used for both versions.

Good local RX lists matched the declaration in order. Faulty local RX
lists were

```json
[{"model":"TR-502MSV","id":4085,"socket":"ALL","command":"OFF","mic":"CHECKSUM"}]
[{"model":"TR-502MSV","id":4071,"socket":"ALL","command":"OFF","mic":"CHECKSUM"}]
[{"model":"TR-502MSV","id":4087,"socket":"ALL","command":"OFF","mic":"CHECKSUM"}]
```

The local RX tests also cover all 32 socket/action combinations,
ID endpoints, four identical consecutive packets with 84 ms resets
(128.2 ms per burst, 7.80 readings/s), mixed ordered results,
an input ending at the final high, idle, both edges of the tolerance
windows and out-of-window pulses. Fastest exercised ordinary cells
are 2070 µs (483.09 bits/s) with marks 70 µs short. Tests reject short
and long rows, a gap one clock too short, bad start, bad zero, either
check flipped and individual control bit errors. A second bad-zero
test compensates its parity so only the fixed-bit check can reject it.

## Reproduction, timing and limitations

Mimic 0.1.0 (assembler and simulator in the given export), CPython
3.12.14. From the root of mimic, run

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/tr_502msv
python3 -m mimic.asm tr_502msv.pio
python3 -u test_tr_502msv.py
```

The six test functions are pytest-discoverable with
`python3 -m pytest -p no:cacheprovider -q test_tr_502msv.py` when pytest
is present. I used their standalone entry point. Environment checks
`python3 -m pytest --version` and `/usr/bin/python3 -m pytest --version`
(Python 3.13.5 for the latter) both returned `No module named pytest`.
The shell reported `pytest: command not found` for `pytest --version`.
No installation was attempted.

An initial inline smoke test converted the TX pad trace for ID 10 to
two RX samples per TX clock. Normal loopback matched. With both faults
active the invalid TX packet yielded `[]`. That combined check is
excluded from the independent controls. The first direct suite took
87.35 s and passed. I added the parity-compensated bad-zero case and
five single-bit corruptions of the covered control fields. Final run
exit 0, cumulative wall seconds as printed below.

```text
test_send passed 4.07 s
test_receive passed 16.42 s
test_configuration passed 16.82 s
test_repeats_and_boundaries passed 25.94 s
test_fields_and_width_windows passed 58.41 s
test_reject_and_recover passed 86.65 s
```

About seven minutes elapsed from brief extraction through final testing
and report preparation. No local waveform or field comparison failed
on a good program. No faulty program matched a declared seed. External
matches and rejections are unmeasured in both directions. There was no
40 MHz run, RTL, silicon or RF test. Only the two specified simulation
rates were exercised. For hardware use an accurate tick source, suitable
logic levels, pull-down and an active-high OOK transmitter or demodulated
receiver with adequate pulse fidelity. A physical host needs to load
the programs and drain complete field words over the actual bus with
enough FIFO headroom. The eight-clock direct-bus service cost does not
describe SPI timing.
