# First issue on watchdog recovery

[The E1 example](WATCHDOG.md) reaches its handler address and can
then wait another 31 enabled ticks. [The E2 change](../variants/watchdog.patch)
clears the pending delay on a measured-mode watchdog trip.
[This independent check](recovery.py) forecasts the issue clock and
the actual destination of each recovery. A read of PC alone misses
the distinction.

## Test matrix

Each tape has 1,408 launches from a single reset. We disable and
restart both machines between launches, clear the IRQ and timeout
flags, force the entry PC and verify clean state. A normal completion
executes SET PINDIRS 1 at PC 1. Timeout executes SET PINDIRS 2 at
PC 3. The driver checks actual enables and levels on every clock,
the PC before and after the marker, FDEBUG, IRQ and delay state.

- Thirty-two delays from 0 through 31.
- Two sources. An autonomous IRQ WAIT 4 [D] is released by a peer.
  For the other source, pause a NOP [D] after one tick, force WAIT
  1 IRQ 4 with SM0 disabled and signal it using IRQ_FORCE. Check its
  state while stopped. Resume at divider one.
- Exact and power-of-two watchdog settings. The shortest settings
  force timeout with no signal. The exact case fires on failed
  attempt 1. The logarithmic case fires on failed attempt 2.
- At five and nine failed attempts, signal one tick early, exactly
  on the due tick, one tick late, never, or on the due tick with
  the watchdog disabled. The signal time is its first visibility to
  the waiter. The last eligible tick succeeds. These settings use
  exact limits 4 and 8 or logarithmic exponents 2 and 3. Per
  [the ISA](../../../docs/isa.md), logarithmic mode vectors on
  another failed tick after the indicated power of two. For all nine-attempt
  settings the driver holds unrelated IRQ6 high, including through
  the release of IRQ4.

Each tape contains 640 timeouts and 768 completions. Of the timeouts,
620 have nonzero pending delay. With measured mode enabled, the first
autonomous poll is on tick 1, after issue on tick 0. With it disabled
the raising tick already counts. A forced WAIT begins on the first
clock following injection.

## Predictions and checks

| Event | E1 measured | E2 measured |
| --- | ---: | ---: |
| Autonomous timeout on tick T | T + 1 + D | T + 1 |
| Successful clear first seen on S | S + 1 + D | S + 1 + D |
| Handler after paused timeout, first resume tick 0 | D | 0 |
| Normal issue after successful paused wait, first resume tick 0 | D | D |

The script uses the native register bus of uncut core RTL, including
two idle clocks after each sequenced register write. Forced tests use
the timing of that bus. Physical SPI transfers would take more time.
Counter thresholds, divider settings and programs here are finite
samples. This test exercises recovery without a simultaneous restart
or a second forced instruction on the redirection edge.

## Result

[The five accepted RTL runs](recovery.json) total **479,572 clocks**.
C2, E1 and E2 each passed the same 91,268-clock option-off tape.
Measured E1 used 107,844 clocks and measured E2 used 97,924.

For all 620 timeouts with a pending delay E2 issued the handler on
the first eligible tick. The 20 zero-delay timeouts kept their issue
times. The 9,920-clock difference is 20 repeats of delays 1 through 31.
The 768 successful cases on each measured tape kept their delays,
including 256 on the last eligible tick. All 640 nine-attempt cases
per tape kept the unrelated flag high. A separate 160-case E2
software check matched 11,004 clocks across the endpoint delays and
both option settings.

With a one-tick delay and the shortest exact threshold, interchange
the E1 and E2 issue forecasts. The two autonomous runs first disagree
on the physical enable at clock 43 and the two paused runs at clock
53. For the paused negative control alone, the earlier delay debug
read is omitted to expose that wire difference.

## Repeat

```sh
set -e
lab=experiments/design3/merge
for v in c2 e1 e2; do make -C "$work/$v/verif/replay"; done
python3 -BS "$lab/recovery.py" "$work" > "$work/recovery.json"
cmp "$work/recovery.json" "$lab/recovery.json"
```

Use [the staged trees](../README.md). Pass `--save "$work/recovery-tapes"`
to retain each accepted tape in a fresh directory.

## Read the saved tapes independently

Generate the tapes in a new directory by adding `--save` to the command
above. Then run the [standalone reader](recovery_review.py). It uses
only the standard library and the two measured recordings. It checks
their hashes against the recorded receipt. The reader finds each restart
and reconstructs the programs, watchdog thresholds, IRQ visibility
ticks and first issue from native bus data and enables. It imports no
generator, model or chip code.

```sh
python3 -BS "$lab/recovery_review.py" "$work/recovery-tapes" > "$work/review.json"
cmp "$work/review.json" "$lab/recovery-review.json"
```

[The comparison](recovery-review.json) finds the same ordered bus
writes in every pair. All 788 unaffected launches are byte-identical
including their readbacks. Each remaining launch shortened by its own
pending delay. The reader also rejects a changed write, a wrong marker,
an early handler and the loss of IRQ6. These four faults are inserted
after the tape hashes have been checked.
