# What a forced instruction interrupts

A single distinction fits every captured interruption. **A host
instruction and an EXEC child use a shared, replaceable slot. Once
an instruction retires it can still postpone the next ordinary
instruction.** A forced NOP replaces the pending word. It can run
during a post-issue wait without spending the remaining delay or
reissuing the previous IRQ. A blocked ordinary WAIT instruction
stays at the current PC until it can complete.

This is a model of the observable behaviour. A physical implementation
could represent the state in several ways.

| Event | Rule used in the model | Decisive captured example |
|---|---|---|
| Write INSTR | Replace the pending forced or EXEC word. The PC stays put unless the word branches. | D3X 001–014. NOP replaces a blocked WAIT. SET replaces a PULL and leaves the next TX value unconsumed. |
| Read INSTR | Read the program at ADDR, including while a slot is blocked. | D3X 002, 005, 008, 030 and 044 read SET. |
| MOV EXEC or OUT EXEC | Retire the parent. Put its child in the slot. A forced parent passes forced execution to its child, even with the machine off. | D3X 033 and 047 already contain 9 before enable. |
| A slot instruction blocks | Report EXEC_STALLED until release or replacement. A forced slot can progress without waiting for a divider tick. | D3X 019–020, 029 and 043. |
| Replace a blocked child | No child resumes after the new word. A non-taken branch or a branch to the same PC also replaces it. | D3X 036–039 and 050–053 leave IRQ4 high. D3P 021–050 distinguish these cases from leaving the child alone. |
| IRQ WAIT | Raise the flag and retire. Block further ordinary issues until the flag clears. A subsequent forced IRQ can start independently. | D3X 021 has flag 4 set and EXEC_STALLED clear. D3X 023, 025 and 027 already show PC 1 with flag 4 set. |
| Instruction delay | After retirement, delay ordinary issues. Forced execution bypasses it and ignores its own delay field. | D3X 057–062 and the older delay test. Both short and long injected NOPs leave the delayed machine writing last. |
| SM_RESTART | Clear a pending slot and the remaining hold state. On the running divider-one loop, assume one missed issue for a concrete prediction. | The older two-word loop proves only an **odd** phase lag under equal initial phase and equal step size. |

In particular, EXEC_STALLED distinguishes a blocked child from a
post-issue wait. It cannot be derived from a nonempty slot alone.
Nothing here identifies a unique internal circuit or the exact system
edge on which a write to INSTR takes effect.

## Reproduce the comparison

Run with standard Python 3.10 or newer from this directory.

```sh
python3 -BS predict.py
python3 -BS check.py > /tmp/interruption-check.json
cmp results.json /tmp/interruption-check.json
```

[The interpreter](rule.py) has two machines and implements the
registers and instructions exercised here. [The driver](predict.py)
uses the existing `cases` and `branches` stimulus functions, then
recreates the two earlier timing probes as register transactions.
It does not use the saved results, emulator, hardware design or the
old prediction functions. [The check](check.py) generates the forecast
first, pins both raw files by SHA-256, checks each name and position
and compares the complete values.

All 62 D3X rows match, including the 31 C2 and 18 D2 mismatches. The
same rule matches the separate 30 MOV/OUT branch observations in D3P
and seven timing observations. These 99 comparisons include controls.
D3P 001–020 concern side-set and are outside this model. See
[the original captures](../pico/measured/2026-12-22/) and
[the reproducible summary](results.json).

Each of eight single changes in the summary causes at least one
mismatch. The synthetic bus uses integer dividers, old IRQ flags at
issue, three idle clocks after writes, and 64 clocks per pause. Three
other spacings give identical values. The captures establish stable
states and relative order. They give no calibration of the number of
system clocks taken by a Python write.

### What the evidence leaves open

* If the reference made `t` issues and the restarted machine made
  `t - k`, their final PC difference in an aligned length-`L`
  loop is `k mod L`. For `L = 2`, all odd counts give the same
  observation. Both directions and all losses from 0 through 31
  are checked with three spacings. This argument assumes a lag
  caused by missed issues. A direct PC change could mimic one.
* The saved paused-IRQ sequence clears flag 4 **before** the next
  enabled tick. Once the PC is already 1, retaining the wait and
  dropping it at the NOP can give the same final snapshot. The
  captured rows also tolerate either spending a tick polling the
  cleared flag or issuing immediately.
* Enough of the delay remains for the delayed write to come last.
  Charging exactly one tick for the injection remains consistent
  with both existing tests.

Vary these three binary choices together with 0, 1, 2 or 3 missed
restart issues. Sixteen of the 32 policies fit. The chosen rule keeps
the wait, spends a release poll tick, freezes the delay and uses one
lost issue. Those are predictions where the evidence permits a choice.

## A distinguishing measurement

[followup.py](followup.py) is a standalone MicroPython test. Its
output is **unmeasured**. Use a spare RP2040 after a fresh boot with
PIO0 unused, including interrupts and DMA. No wires are required. It
overwrites all 32 words of PIO0 and scratch state on SM0 and SM1.
It checks the chip identifier, PIO geometry and GPIO assignments,
rejects active outputs, enabled machines, sticky drive, stalled
commands and interrupt ownership, and uses no pin or direction
instructions. Side-set stays disabled during all test instructions.
Use an idle second core and no background code that can change PIO0
or the GPIO mux.

On normal return or a caught interruption the script stops the
machines, clears IRQ flags, empties the FIFOs, clears scratch
registers, zeroes the instruction slots and restores the readable
SM0 and SM1 configuration and PCs. It checks idle state before
printing the footer. The old program, scratch state and divider phase
are lost. A hardware reset or interrupted cleanup can bypass these
steps. Reboot afterwards. Keep the original capture even if the
comparison disagrees.

```sh
python3 -BS rehearse.py
python3 -BS review.py --predict
mpremote connect /dev/ttyACM0 run followup.py > /tmp/d3j.txt
python3 -BS review.py --read /tmp/d3j.txt
```

* The `pc` rows stop both machines together in two-, 29-, 31-
  and 32-word PULL NOBLOCK loops. `a` restarts SM0 and `b`
  restarts SM1. Three letters mean three spaced writes. The
  reported difference is the lag of the restarted machine modulo
  the length. `none` and `both` expect zero. `offset` deliberately
  moves SM0 one PC behind. Consistent lag across lengths gives a
  residue modulo 28,768. Check that parity also agrees.
* The `x` rows use a one-word JMP X-- loop with wrap to the same
  address. The stopped X values are read through ISR and RX FIFO.
  A larger X on the restarted machine means fewer decrements,
  modulo 2³². This checks an actual instruction side effect. It
  assumes restart preserves X while running. The stopped controls
  test two different known X values across restart. Each pause must
  span at least 64 system clocks after timestamp uncertainty. Each
  counter must complete at least 64 decrements per restart write in
  total. The full observation window must be shorter than 2³² clocks.
* For IRQ tests, bits 31, 28–24, 23–16 and 15–0 record
  EXEC_STALLED, ADDR, IRQ flags and INSTR. SM0 executes IRQ SET 4
  or IRQ WAIT 4. Capture after issue, after any force, after one
  enabled tick with flag 4 still high, at clear and after each of
  the next two ticks. With a forced NOP the rule predicts PC 1 and
  word `e029` through the first post-clear tick, then PC 2 and
  word `0002`. An early release changes a specific snapshot.
* A five-tick delay should need six further ticks to reach PC 2
  before or after NOP or NOP[31]. Losing one tick gives five.
  Clearing the delay by restart gives one. Each pulse starts
  both dividers together. The enable interval must be shorter than
  62,500 system clocks and the independent SM1 marker must advance
  exactly once. Excess time, a missing marker or an extra tick
  aborts the run and prevents a complete capture.

The host reader expects 68 numbered D3J rows. A nonzero exit flags
either an incomplete run or a disagreement. Interpret the lag fields
only if the controls pass. An inconsistent ring result appears as
`null`. An X lag different from the PC result warrants a new model
or a repeated run.

## Joint choices and side-set

[An exhaustive check](family.py) varies all ten binary policy
choices and restart losses from 0 through 3. It reruns a group on
each first access to an undecided switch. If a row disagrees,
every extension of that partial assignment disagrees at the same
point because the other values have never been read. Each group
starts from a fresh pair of machines. The checker enumerates all
extensions of each leaf, rejects duplicate assignments, verifies
full coverage and concretely reruns every match and both endpoints
of each rejection class.

[Exactly 16 of the 4,096 policies fit](family.json). Within this
finite model the seven other binary switches are necessary even when
varied together. The three ambiguous binary choices above remain
independent, with restart loss 1 or 3. Larger odd losses remain
consistent with the measured two-word loop.

[A separate D3Y test](../pico/measured/FOLLOWUP.md) asks whether
side-set reasserts during an IRQ WAIT while another machine writes
low. [The timing check](phase.py) replays that stimulus on both
levels and enables. It checks the first eight autonomous ticks
and compares all 24 snapshots at three spacings. The PC alone
cannot distinguish a retired instruction with no reassertion from
one whose side-set reappears repeatedly or on release. All four
proposed behaviours have [different predicted signatures](phase.json).
The [Pico capture](../pico/measured/2026-12-22/pico-2026-12-22-d3y.txt)
now selects `retire` among these four. [Rows 001–024 beside the
predictions](../merge/irqwait/comparison.tsv) give 8 mismatches for
`hold`, 0 for `retire`, 6 for `retire-repeat` and 4 for
`retire-release`. In particular, the unattended rows 012 and 024
both end at `35000000`. Another machine's low write survives in each
case. [The matching six-word program](../merge/irqwait/README.md)
shows why this changes a legal program with a shared output even
when the host stays idle. These stationary readings do not measure
the first instruction clock after release.

```sh
python3 -BS family.py > /tmp/d3-family.json
cmp family.json /tmp/d3-family.json
python3 -BS phase.py > /tmp/d3-phase.json
cmp phase.json /tmp/d3-phase.json
python3 -BS ../merge/irqwait/compare.py > /tmp/d3y-phase.tsv
cmp ../merge/irqwait/comparison.tsv /tmp/d3y-phase.tsv
```
