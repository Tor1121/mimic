# Faults planted in eleven protocol programs

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** With measured mode on, a watchdog redirect can leave up to 31 delay ticks before recovery executes.

[Layer 8 of verification](verification.md#8-faults-planted-in-the-verilog-verifmutation)
asks whether a test would notice if the chip were wrong. Here the change
is to one instruction of one program in a scratch copy. [Generator
checks](../sw/tests/test_program_faults.py) verify that the assembled
words change. “Left” means the tests did not distinguish that edit.
It does not prove that the edit is harmless. For the first row, 81
planted minus 57 caught after additions leaves 24. The first 55 catches
are already included in the 57.

| Program file | Planted | Caught at first | Tests added | Caught afterwards | Left | Why they can pass |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `dht11` | 81 | 55 | 1 | 57 | 24 | Start and sample times within limits, unused high bit, waits and host latency |
| `hx711` | 51 | 32 | 0 | 32 | 19 | Same gain and pulse count, valid clock and data timing |
| `st7920` | 51 | 36 | 0 | 36 | 15 | Same counts and writes, setup and execution margins |
| `mdio` | 121 | 107 | 0 | 107 | 14 | Idle time or duty cycle within PHY limits |
| `am2302` | 111 | 102 | 1 | 103 | 8 | Arming and release, valid response and zero widths |
| `em4100` | 58 | 53 | 0 | 53 | 5 | Only the time to the first frame changes |
| `ethernet_store_rx` | 74 | 49 | 1 | 50 | 24 | Zero padding, preamble, time between bits and after reception |
| `onewire_search` | 183 | 116 | 6 | 134 | 49 | Valid pulse and sample windows, equivalent command paths |
| `can_extended` | 147 | 112 | 2 | 137 | 10 | Idle and status handling, equal low bits and loop totals |
| `can_errors` | 373 | 267 | 13 | 320 | 53 | Idle and sampling margins, equivalent arbitration decisions and return paths |
| `jtag_target` | 306 | 194 | 1 | 195 | 111 | TCK timing margin, padding, equivalent routes and unused paths |
| **Total** | **1,556** | **1,123** | **25** | **1,224** | **332** | |

The two reruns planted **556** faults in the corrected programs.
With the tests already on the branch, 1-Wire caught 132 of 183 and
CAN caught 317 of 373. The three new test functions caught five
more between them. The table counts all test additions since the
four branches were combined.

## Two timing failures and their fixes

The original run at `bcbe466` planted 1,559 faults and caught 1,236
after 22 test additions, leaving 323 survivors. It exposed two
problems in the unmutated programs. Running the new timing sweeps
on that revision with Verilog replay gave 35 failures in 54 cases.
Both programs fit in the original number of machines. The SDK assembler
and the model assembler agree on every instruction in both files.

### 1-Wire recovery

[The regression](../sw/tests/test_onewire_search.py) sends SEARCH ROM,
reads a bit and its complement with 1 µs lows in 61 µs slots, then
selects the matching branch. The ROM starts one, zero, zero. With
1 or 2 µs recovery after the 60 µs write-zero, the third read gave
one at 15 µs. Recovery of 3–5 µs worked.

The old machine waited for release before shifting the next bit into
the program counter. Reaching the zero path took another jump. It
can now choose the path while the master still holds the line low.
Each path waits for release and looks for the next falling edge on the
very next tick. The search machine uses **29 of 32 instructions**,
up from 28. The command machine still uses 24.

The test checks all 64 bit pairs, including the word boundary, at
every integer recovery from 1 through 5 µs. All five pass. A separate
replay at 4 MHz passed in all four phases with 1 µs recovery. This
addresses search triplets. The separate command-byte recovery limit
in [the protocol notes](protocols.md) remains.

### CAN competing start

[The regression](../sw/tests/test_can_errors.py) queues ID 0x700 and
starts a valid ID 0x400 frame with payload 0x61 at each offset from
514 through 562 clocks after the send call. This spans a 48-clock
bit and includes simultaneous start at 562. At 518 the old node drove
TXD dominant 44 clocks into the peer's start bit, corrupted the first
identifier bit, lost arbitration and reported a stuff error. Offsets
517–549 failed the timing or reception checks.

The transmitter now loads the count before waiting, checks RXD twice
per bit during idle and checks once more **one tick before driving**.
A busy bus restarts the idle count with the whole frame still queued.
JMP PIN reads RXD and IN reads back TXD. The two arbitration paths
each take eight ticks per bit. The passive ACK check sets bit zero
of its FIFO word only if all six samples were recessive. The driver
reads this single verdict. The transmitter still uses **32 of 32
instructions**. The run counter, frame end and bus-off programs use
31, 32 and 9 respectively.

All 49 cases check what the winning sender sees at 75% of every
bit, the ACK, the received frame and the error counters. At 518 the
test also checks that the deferred frame is sent and acknowledged.
With the test bus and input synchronizer, the node defers through
offset 552 and arbitrates from 553 through 562.

## Counting and reproducing the run

The table uses the corrected programs for `onewire_search` and
`can_errors`. The other nine rows retain their results from `bcbe466`.
With pytest and the sigrok decoders available, run these commands
from the repository root.

```sh
for p in dht11 hx711 st7920 mdio am2302 em4100 ethernet_store_rx \
         onewire_search can_extended can_errors jtag_target
do
    python3 verif/mutation/programs.py run "$p" --jobs 2 --out "/tmp/$p.json"
    python3 verif/mutation/programs.py report "/tmp/$p.json"
done
```

Each file includes all its machines. The tool runs `test_<file>.py`.
It excludes assembly failures and identical binaries. Counts are per
mutation, including distinct edits with the same effect. The test count
includes each function once, even when parameterized. The
original tests from merge `f22839c` run first, followed by the tests
added in `bcbe466`, then the new timing tests. The runner stops at the
first failure. For the two fresh runs the first failing test thus
gives the count for each stage on the same corrected program. The
earlier run tested additions separately on first-round survivors.
After refining the CAN sweep to sample relative to the peer's
start and adding a delayed-echo case, we reran both final tests
through the same mutation runner on all 56 faults that passed the
`bcbe466` tests. No test compares a program with its source or its
assembled words.

The runs used pytest 8.4.2 on CPython and PyPy. The tool counts timeouts
as catches. Nine changes to lines 11, 51 and 63 of `onewire_search` kept
the wire low, leaving the tree walk exploring spurious branches until
the 25 s limit. All nine also failed the new bounded recovery test
when it ran alone. Ten MDIO cases and one HX711 case exceeded 12 s
in the earlier run. All eleven failed in the test itself on a longer
rerun. No collection or startup errors counted as catches.

## What changed and why the rest survived

Numbers below are one-based source lines in [the PIO files](../sw/examples).
A plus or minus means one tick added or removed. A range covers the
instruction lines in it. A different edge time can be legal. The question
is whether a peer can observe a different transaction or a violated limit
in the supported configuration.

### DHT11

A pull-up that takes 2 µs to cross the threshold exposed two changes to
the release wait on 17. Both let the host mistake its own low for the
reply. The sensor's published frame even passed the checksum with the
wrong measurement.

* +7, 8, 11, 12, 33, 34 change host or timeout latency. Taking 31 bits
  on 12 still loads 312.
* +13 and −15 keep the request low for about 20.0 and 19.4 ms
  respectively, inside the 18–30 ms window.
* +16–21, 23 and +26–31 still reach the next wait before the relevant
  edge. Even the shortest bit low lasts 52 µs. ±25 samples about
  42–46 µs after the rise, between the 27 µs longest zero and 68 µs
  shortest one (DHT11 V1.3 table 4).

### HX711

* +6, 7, 10–13 and 21 leave the clock low during setup, timeout or
  completion. Three bits on 11 select the same gain because the driver
  writes only 0, 1 or 2.
* ±15, +16, ±17, ±19, ±20 and the side flips on 13 and 16 keep
  25–27 clocks. The flips start the first high early or end each data
  high at sampling. At 250 ns per tick even a three-tick phase clears
  0.2 µs, the longest high is far below 50 µs and the data is sampled
  after the 0.1 µs output delay (figure 2).

### ST7920

* +7, 8, 13–19 and −11 retain the 42 ms reset, the data hold and the
  busy waits. The side flips on 17 and 19 lengthen the second enable
  pulse at either end. RS is already stable and write data is valid
  before the **falling** edge (parallel write timing, pp. 41–42).
* On 8 the reset count fits in 31 bits. On 19 both 21 and 23 bits
  recover the same delay, at most 639. The next pull replaces the word.

### MDIO

* +10–13, ±14 and +40 change time outside the frame. ±39 and the
  side flip on 40 change the last idle high. MDIO is released.
* Side flips on 18, 29, 35 and 36 move a falling edge. The rising
  edges keep their spacing, no half-cycle falls below three 125 ns
  ticks nominally, and the shortest phase at the tested divider still
  exceeds 160 ns. Setup, hold and turnaround still meet LAN8720A
  table 5.12.

### AM2302 and EM4100

An AM2302 armed on a wire already low must first see idle and a falling
edge. Removing the wait on 12 consumed a queued reading without that
start. +8–10 and +12 finish before a normal request, +47 is after
release, ±21 stays inside the 20–40 µs turnaround and −42 sends a
27 µs zero (26–28 µs allowed).

EM4100 +8–12 postpone the first modulation only. Neither Manchester
half nor the interval between repeated frames changes at either rate.

### Ethernet store receiver

A 1,600-byte transmission exposed the missing drop loop on 28. A full
store is no indication that the sender has released the pair. The new
test polls before the end, then checks the truncated data and bad verdict.

* +7–16 and +18 cost a setup clock before the delimiter. On 10,
  shifting three, five or no zeros before the two five-bit fields works
  because restart and the previous push clear ISR. The two fields stay
  at the top and none of these counts reaches the 16-bit push threshold.
* +20, 21, 23 still take the first bit. +25, 26 make the loop three
  clocks in a four-clock bit cell. The Manchester unit supplies the
  bits. +28 still discards excess bits until end of reception.
* +30–33 delay the tail, status or return to waiting. The host waits
  for the pushes and another frame requires explicit rearming.

### 1-Wire search

Reset during READ ROM or a partial command caught four stale-state
faults. Short pulses, both clock phases, a late-releasing neighbour
and dropping out at a discrepancy caught twelve more. The new sweep
caught +44 and +59. A delay after either release wait misses a 1 µs
read pulse following 1 µs recovery. See DS2401 standard-speed timing
and application note 187.

* +6, 7, ±8–10 and +11, 12 leave presence within 15–60 µs after
  release and 60–240 µs low, well before command slots.
* ±17, +18–25, 27–29 and 31 sample between a write-one release
  (by 15 µs) and a write-zero release (at least 60 µs), or finish
  dispatch before the next slot. Without the jump on 25 the extra
  READ ROM comparison fails for SEARCH ROM and still reaches report.
* +34, 35 and removing the jump on 34 still wait through a reset low
  long enough to trip the 256 µs watchdog. Ordinary slots cannot.
* ±50, ±62 and +51, 63 keep a zero driven through the 15 µs sample
  and release before the next slot. ±55 and ±70 leave direction
  sampling between 15 and 60 µs.
* +43, 56, 57, 71, 73–75, 77–79 and 81 finish matching, reloading,
  dispatching or going idle within the current slot. After choosing
  zero, even the longer path at the word boundary reaches the wait
  well before the master releases the line at 60 µs.

### Extended CAN

At 1 Mbit/s, varying arrival phase and holding unrelated pads low
exposed 24 changes. The receiver must drive one ACK bit, starting no
earlier than the slot and reaching a peer sampling at 75% even with
ten clocks of round-trip delay. Accepting a recessive reserved bit
(CAN 2.0B §3.1.1) caught a fifth bit being included in the DLC.

* +10, 11 leave the machine hunting until the idle watchdog fires.
  +57, 60 return after withholding or releasing ACK, well before the
  next frame.
* +45, ±46 and +47 are after the IRQ. The separate ACK machine already
  has its trigger. The CRC verdict and ownership bits are stable when
  saved and the FIFO is ready for the next frame.
* On 34, Y is seven and X has underflowed. Either contributes three
  ones. On 37, both paths go to the next instruction. Decrementing Y
  instead of X transfers one identical IN/JMP pair from the last loop
  to the payload loop. The delimiter is sampled at the same time.

### CAN errors

The tests use CAN 2.0B §§3.1.3, 6 and 7. The earlier additions caught
50 faults. The last stuff bit between good frames accounted for 13,
the passive ACK exception eight, a corrupt CRC seven and next-bit
signalling six. A dominant bit after a form flag and queuing during
reception caught four each. A late EOF error, flag echo and competing
starts caught two each. A paused host and interrupted groups of eleven
recessive bits caught one each.

The new sweep caught bypassing the final RXD check on 119 and adding a
tick between the check and SOF. It checks the first identifier bit with
half a bit of propagation budget as well as the entire frame at 75%.
A 500 ns transceiver echo exposed a third fault on 127. Retaining the
neighbouring RXD bit along with TXD can make an unopposed transmitter
report arbitration loss.

At 500 kbit/s a bit is 48 chip clocks. A tick is six clocks in
`can_runs`, `can_checked_tx` and `can_recover`, three in `can_finish`.

* **Run counting.** +9, 10 delay hunting before idle. +22, 33, 48,
  49 and 51 delay exit after the end of stuffing or the fault report.
  Removing the jump on 49 clears the end-of-stuffing flag on the way
  back to hunt. That flag is already clear on this error path.
  +44 samples six clocks later, still in the first bit following
  the flag. +45, 46 delay bookkeeping after the sample.
* **Frame end.** +65 only delays return on a vetoed ACK. ±78 moves
  the tail samples once by three clocks after releasing ACK. The form
  flag still begins in the next bit (1–13 clocks in across the phases
  examined). +88 moves the post-flag sample three clocks later within
  the same bit. +89, 90, 92, 96 and 97 delay saving or returning the
  result. −99 moves the CRC flag three clocks earlier, still after the
  ACK delimiter. ±102 and +103 start the missing-ACK flag 9 or 15
  clocks into the bit instead of 12. The flag still lasts six bits.
  On 42 and 85 a wider OUT changes only one mapped pad, and the next
  MOV replaces the rest of the word.
* **Waiting to send.** +110, 111, ±113, +116 and +120 move the
  start of an idle count or the restart after a dominant sample.
  Counting 23 looks instead of 22 on 113 adds half a bit of idle.
  The final RXD check still immediately precedes SOF.
* **Arbitration.** On 126, three input bits still leave just TXD
  after the shift by 31. One input bit invokes the coder. It sees
  the transmitted levels and drops the scheduled stuff bit. On a
  valid shared arbitration prefix, both senders stuff the same bit,
  so that bit cannot decide arbitration. +132–135 delay cleanup on
  a loss after TXD is already recessive.
* **Frame tail.** On 141, discarding 31 bits still triggers autopull
  because at least one bit of the last word went out. ±140, ±141
  and +142–144 leave the bus recessive after the CRC and shift all
  six passive samples together by one tick within their bits.
  +147 and +150 delay reporting an already determined result and
  +152 delays return after the push.
* **Bus-off.** +158 shifts the first sample within its bit. −163
  retries one tick earlier only after a dominant bit. Sampling that
  bit twice just resets the run again. Consecutive recessive samples
  remain eight ticks apart at nominal rate. +167 is after notification.

The echo check uses 12 clocks of transceiver delay. As a separate
limit, at 15 clocks (625 ns) the original model counted its own flag
as another dominant bit and raised REC by nine instead of one for
stuff, form and CRC errors.

### JTAG target

Changing TMS during TCK low, with TMS high again at the rising edge,
caught removal of the wait on 10. The TAP must stay in reset in this
case (IEEE 1149.1).

* All 95 single-tick increases and −61 fit the driver's minimum
  24 clocks per half-period. State changes finish before the falling
  edge, and routing and data settle before the following rising edge.
  The unused slots on 57, 120 and 132 have no timing effect.
* On 59, 65, 72 and 86 a wider input adds a leading zero to a bank
  number or to 25. The same low five bits reach the register machine
  when the push threshold is crossed. On 83 the extra bit is IRQ 7,
  already consumed by the TAP. Bank selection uses two bits.
* On 109, consuming 31 bits leaves a zero. Fetching it dispatches to
  address zero (fetch again) unless the operation replaces OSR first.
  On 119 and 123 the extra bit is zero after shifting out 30 bits.
  TDO has just one pad.
* Removing the jump on 67 sends a redundant Capture-IR after update.
  TDO is disabled and the next capture selects the correct bank.
  On 112 the extra BYPASS shift is likewise invisible before capture.
  On 116 a cleared BYPASS register dispatches to address zero through
  Update-IR, setting neither flag. On 126 the user word has been
  saved before the extra sample. The next capture replaces scratch
  data. On 134 the next instruction is the same jump. On 135 an
  extra capture is overwritten before shifting. On 143 the address
  wraps from 31 to zero, the fetch address.

## Full software replay

Built the simulator with `make -C verif/replay` and ran the full
`sw/tests` suite with `-p recorder`. All **1,775** tests passed across
the run and a targeted rerun, with no skips. Verilog agreed on
**3,628 chip simulations and 68,555,712 clocks**. The recorder
excluded five models that tests deliberately configured differently
from the chip.

The suite ran in two groups. CPython ran the equivalence tool tests,
the check script tests and the MicroPython wire test. PyPy ran the
rest. The first pass found the missing index entry for this report.
After adding it we reran the documentation tests. We also reran the
CAN error suite with the final timing tests. The totals count each
test once.

## Limits

The mutation runs use the model. Replay covers the corrected programs
and the added tests, without replaying each mutant. These are single
instruction changes. The timing arguments use the drivers and clocks
described above. They do not cover all phase, drift, wiring and load
combinations, electrical or RF behaviour, physical devices or gate-level
timing.
