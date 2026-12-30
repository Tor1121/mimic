# WL-TH6R • round 5

## Pre-test declaration

Both directions target the full description. No subset claimed. The message is a WL-TH6R environmental reading. Each separate send uses a fresh chip, one alternating preamble, five identical copies and six stops. Exactly one reading per burst. In seed order, the three expected lists are

```json
[{"model":"WL-TH6R","id":18,"temperature_C":25.0,"humidity":50,"battery_pct":96,"cycle":1,"mic":"CHECKSUM"}]
[{"model":"WL-TH6R","id":62,"temperature_C":25.0,"humidity":50,"battery_pct":96,"cycle":1,"mic":"CHECKSUM"}]
[{"model":"WL-TH6R","id":9,"temperature_C":25.0,"humidity":50,"battery_pct":96,"cycle":1,"mic":"CHECKSUM"}]
```

For both directions I use model for device type, mic for integrity method, id for the unsigned 24-bit sensor identifier, temperature_C for signed tenths divided by ten (°C), humidity and battery_pct for integer percentages, cycle for the low seven key bits capped at 64. No rounding. Include pairing as integer 1 only when set and battery_ok as integer 0 only for battery below 20%. Both are absent in these sends. The reference specifies meanings rather than literal JSON spelling for all keys. These are my declared names. All verdicts await independent comparison.

## Basis and scope

Frozen export 2e17f740fb854a58653172cb1c84a499c2916902. I used the four required manuals, the included assembler, host and simulator, and the two device-reference blocks in BRIEF5.md. The two blocks with their final LF hashed to the two registered digests. Work was offline and solo. No judge data, decoder or external references used. I found enough information for a complete message. Neither the exact decoder nor the three real recordings are available here.

Both clocks are 200,000 Hz. Each SM uses INT 1 and FRAC 0, hence 5 µs per instruction tick. PIO_COMPAT = 0 (including INPUT_STAGE and MEASURED clear). INPUT_SYNC_BYPASS = 0, ordinary two-clock synchroniser. No input inversion, loopback, PIN_MATCH, line coder, FIFO join, four-line FIFO transfers, SPI emulation, auxiliary CRC or divider tricks. All cases use fresh four-machine Sim with the 2,048 × 16-bit store. Both hosts use the direct register bus. All program words are assembled with mimic.asm. No changes to the project outside this run directory.

## Send — local results

Three exact pulse matches and three rejected controls against my independent profile builder. Independent decoder verdict pending. For each row the following hex bytes are sent MSB first, with no bit reversal on the wire.

| i | id | seven clear bytes | ordinary sum | nine transmitted bytes |
|---|---|---|---|---|
| 0 | 18 | 00 00 12 00 FA 32 60 | 019E | 01 01 13 01 FB 33 61 01 80 |
| 1 | 62 | 00 00 3E 00 FA 32 60 | 01CA | 01 01 3F 01 FB 33 61 01 F8 |
| 2 | 9 | 00 00 09 00 FA 32 60 | 0195 | 01 01 08 01 FB 33 61 01 90 |

The tests reproduce the specified SHA-256, big-endian modulo 63 plus one, with no duplicates in the first three. Byte 7 is 01. Byte 8 is A5 XOR each clear byte XOR the low and high bytes of the full sum. Neither masking key nor check byte participates in its construction. There is no additional protocol CRC or parity. The local test independently constructs all bytes from logical values, checks the hex vectors, then compares the entire measured sequence of marks and spaces to this profile.

| SM | program | instructions | work |
|---|---|---:|---|
| 0 | source_fields | 20 | Peek at the logical ID without consuming it. Generate all seven clear bytes five times. |
| 1 | add_check | 32 | Forward each clear byte, add by decrementing a complemented accumulator, append the checksum. |
| 2 | frame_bytes | 28 | Generate 55 and a stop, toggle bit zero of each clear byte, append key, check and stop per copy. |
| 3 | pwm_send | 24 | Interpret tagged bytes or stop tokens and control pad 0. |

104 resident instructions. Three FIFO links transfer 35, 40 and 52 words respectively. CRC unit 0 has one owner, SM1. With width 8, polynomial 01 (implicit x⁸ term), each group of eight one-bit shifts XORs a byte into the accumulator. The engine receives low bit first internally. A5 is its own bit reversal, and reversing the resulting eight bits restores the desired checksum. The engine is switched off between passes. No host integrity computation. Accepted STORE_BANK = 0x0. No store data, pages, streams, look-ups or addressed transfers on TX.

Setup costs 449 clocks including 168 register writes and two reads. This includes 104 IMEM_DATA writes, one TXF write (the unencoded ID), the bank readback and the pin configuration read. No service after synchronous enable. The simulation runs 84,934 more clocks. It retains all 85,383 clocks (426.915 ms) including 445 released clocks with pad pulled low, 16 enabled low clocks, then the first rising edge at sample 461 (zero based). All external inputs are zero. OE stays one for pad 0 throughout transmission and final low. All other bidirectional pads remain released.

* Zero has 73 high and 121 low clocks. One has 121 high and 73 low. Thus 365/605 µs or 605/365 µs, including at byte and row boundaries.
* Eight alternating bits 01010101 and five 72-bit rows give 368 bits. Six additional stops have 55 high clocks each and 640 low clocks except for the final 10,000 low clocks. The PIO blocks on a pull while driving low.
* 374 pairs span 84,922 clocks (424.610 ms) from the first mark. The test checks raw clocks, rounded absolute edge differences, enables, inputs and final space in every case. The fastest nominal data rate demonstrated on send is 1,000,000 / 970 ≈ 1,030.93 bits/s.
* Fault at frame_bytes PC 24 changes IN OSR,8 (40E8) to IN NULL,8 (4068). It puts 00 on the wire in place of 80, F8 or 90 in every copy. Each fault still produces a timed 374-pair signal. The same exact profile comparison fails in all three cases. No local crash or assertion is used as a rejection.

## Receive — local results

On fresh synthetic five-copy profiles for IDs 18, 62, 9, in that order, receive returned the three lists declared above. The same tests with the RX fault returned [], [], []. Three local matches and three rejected controls. Independent real-recording verdict pending.

| SM | initial program | instructions | work |
|---|---|---:|---|
| 0 | pwm_read | 32 | Observe pad 0, classify highs, time gaps and reset. |
| 1 | make_octets | 26 | Assemble bytes MSB first and reject two or more leftover bits. |
| 2 | relay | 9 | Forward byte and boundary tokens to SM3 using IRQ0 handshake and IRQ1 data. |
| 3 | acquire | 32 | Collect exactly nine bytes, then request pages for comparison and parsing. |

99 instructions at arm. Links 0→1 and 1→2 buffer pulses and byte tokens while SM3 computes. Only the chip sees input. The tests supply their own callable to Sim, then start the samples immediately after arm. No enable for any bidirectional pad during setup, input or drain.

SM0 uses the 365 and 605 µs marks with ±50 µs tolerance. Its ordinary low loop samples rising edges every two clocks, so detection can be one tick late. Relative to that detection, a short must still be high at 305 µs and fall by 415 µs. A long must still be high at 545 µs and fall by 655 µs. This includes the specified windows, with up to 5 µs extra on a boundary. An unclassified mark such as a 275 µs stop adds no bit. Low duration selects a separator or burst reset, not the value of a bit. The alternating preamble is sent as specified and is too short to qualify as data. Reception requires the stated repeated prefixes, without gating a valid pair on preamble reception.

The 780 µs gap test uses 76 two-tick polling iterations including branch overhead around the loop. The 4,000 µs reset uses the gap plus 641 stalled WAIT ticks and instruction overhead. These are sampled limits. For example, for an on-phase 365 µs mark the last low poll is at about 775 µs after the falling edge. A 275 µs stop is recognised late, with its last poll at about 805 µs and reset around 4,025 µs. This leaves the 3,200 µs stop space well inside the separator region. Very near limits the decision may differ from a continuous-time demodulator. Continued idle can trigger further harmless resets. The ordinary PWM bit rate is the same as TX. The variable-width test also exercises individual shorter intervals, without claiming a sustained faster rate.

### Store and computation

STORE_BANK accepted 0x9 while loading programs (host and pages upper), then 0x8 (pages upper, host, TX and look-up lower). No selector changes while operating. Upper addresses 0–479 hold 15 pages padded to 32 words each, including a reloadable copy of acquire. SM3 requests pages with five SET bits starting at virtual pin 27. Only SM3 swaps, with normal page order. 326 live instructions across these pages. The addresses below are relative to the selected half.

| Page | Program | Words | Function |
|---:|---|---:|---|
| 0 | acquire | 32 | Current row, reject short and overlong rows |
| 1 | compare_rows | 8 | Check IRQ4 and fetch candidate count |
| 2 | new_burst | 7 | Clear count and IRQ4 |
| 3 | older | 30 | Compare all nine bytes against earlier rows, newest first |
| 4 | unmask | 31 | Recover each clear byte using byte 7 |
| 5 | remember | 28 | Append a previously unseen row |
| 6 | check_data | 27 | Add and XOR all seven clear bytes |
| 7 | check_sum | 14 | Include both sum bytes and test against byte 8 |
| 8 | identity | 28 | Assemble 24-bit ID |
| 9 | temperature | 27 | Assemble signed 16-bit temperature and classify high byte |
| 10 | below_freezing | 17 | Check negative range down to FF38 |
| 11 | upper_bound | 10 | Check upper range up to 0258 |
| 12 | percentages | 26 | Reject humidity above 127 and extract percentages |
| 13 | battery_flag | 14 | Decide whether battery_ok is present |
| 14 | metadata | 27 | Extract cycle and pairing, commit reading |

STREAM_TX unused. STREAM_RX runs SM3 word look-up with WRITES, no BYTES and no sequential RX stream. It remains enabled throughout, with no competing host FIFO access or restart. No get calls. PIO uses queued addressed reads and bit-26 writes. Lower word 0 is the initialised history count, 9 down to 1 hold bytes 0 through 8. History record n occupies 16n+9 down to 16n+1 for n = 1..31. Rows need not be adjacent. There is room for 31 distinct candidates per burst, beyond the five-copy profile. Earlier entries are read only once written. A reset invalidates all candidates by clearing the count. IRQ4 suppresses further publications in the same burst.

SM3 owns CRC unit 0 alone. Set B (initial zero) folds the raw byte and key to undo XOR. SEND mode exposes the result on virtual input 25. The code reverses bit order and overwrites the working byte only. Set A (initial A5) uses the same byte-XOR operation as TX on clear bytes, two sum bytes and the received check byte. The ordinary sum uses the same complemented accumulator method. Virtual input 24 must indicate residue zero. The RX mutation on page 6 PC 0 changes MOV Y,~NULL SIDE 1 (B24B) to SIDE 5 (BA4B), selecting set B instead of A for the check. This loses the A5 constant, so otherwise correct messages fail the very same test.

Lower words 768–775 form the decoded mailbox. PIO writes a wide ID, signed tenths, humidity, battery percentage, low flag, cycle and pairing. Only a completed reading raises IRQ5. The host reads already separated values with store_read (STORE_PTR before each group), interprets the signed word and divides by ten, includes conditional fields according to PIO flags, and acknowledges IRQ5. It never inspects machine registers, trace, durations or input. The next burst requires two fresh 72-bit rows, far longer than a polling interval.

Setup takes 1,440 clocks including 663 register writes and two bank reads, then four idle clocks within that total. The writes include 480 page words, 15 page pointers, one count word and its pointer, 99 IMEM words and one TXF timing constant. The host runs exactly cycles + 24,576 clocks (122.88 ms extra). Each full 8,192-clock window contains a 22-clock service slot. One IRQ read costs one clock. If ready, two pointer writes and eight data reads cost two clocks each and the acknowledgement costs one. Otherwise the remaining 21 clocks are idle. A fractional final window runs silently. For an 84,922-clock profile this gives 13 polls, one record read and acknowledgement on success, and 110,938 total clocks including arm. No timing decision uses the signal or case length.

## Local verification and limits

From mimic/ with Python 3.12.14 and the frozen project modules (no installs), my reproducible commands are

```sh
cd verif/heldout/runs5/shenzhen_wale_wl_th6r
export PYTHONPATH="$PWD/../../../../sw" PYTHONDONTWRITEBYTECODE=1
python3 -m mimic.asm shenzhen_wale_wl_th6r.pio
time python3 -m unittest -v test_shenzhen_wale_wl_th6r
```

The test file uses unittest.TestCase for pytest discovery. Both python3 -m pytest --version and /usr/bin/python3 -m pytest --version returned `No module named pytest`. I ran the same cases with the built-in runner. On a pytest-equipped machine the command is `python3 -m pytest -q test_shenzhen_wale_wl_th6r.py`.

Final run of the delivered tests, with all eight methods passing in 137.246 s (wall time 2m17.410s, user 2m15.812s, system 0m1.515s). The two directions and all controls ran to completion.

The fixtures use only my own messages. The RX tests also cover the first and fifth rows agreeing across three different intervening rows, 73-bit rows with different tails, duplicate bursts separated by idle, all-zero fields, both temperature endpoints, negative tenths, humidity 127, battery 19 versus 20, pairing, and cycle saturation. The timing case varies marks by ±50 µs and spaces by −40, +15 or +40 µs. It includes an 880 µs cell (~1,136 bits/s instantaneous) and ends the recording at the last falling edge. Rejection cases include unmatched rows, 71, 74 and 80-bit rows, damaged checksum, −20.1, −40.0 and 60.1 °C, and humidity 128.

### Development failures retained

* The first assembly failed with `program 'add_check' has 33 instructions; the maximum is 32`. Combining bit reversal and the move into OSR made it 32.
* The first ID 18 trace had 71 ticks of low before the preamble stop and 119 before each data stop, each two short. Final idle was 10,012 ticks. Added a two-tick NOP in the stop entry path to match the normal byte entry.
* The first six TX comparisons after this fix all failed the setup OE assertion at 442 clocks. Loading the extra instruction takes three more bus clocks. Corrected the setup expectations from 442/458/85,380 to 445/461/85,383 (OE, first mark, total). All six then passed in 37.530 s including checking each damaged signal against its actual zero-checksum profile.
* The initial RX suite passed four methods in 102.997 s. I then adjusted the sampling window for the possible one-tick rise delay, adjusted the watchdog, simplified drain accounting and the negative-temperature check, and expanded the cases. No hidden results were used.

No 40 MHz run, RTL or silicon test, RF front end, external decoder or hidden recording comparison performed. The work targets direct-bus simulation at the declared clocks. Hardware would need the store-enabled Mimic design, stable clock, suitable one-wire logic levels and pull-down, and a demodulator or transmitter stage for actual radio use. SPI loading, readout rate and electrical margins need separate verification. The fixed direct-bus service slot does not model serial port latency. No hardware impossibility claimed.
