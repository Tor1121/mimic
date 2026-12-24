# A watchdog redirect can leave 31 old delay ticks on E1

On E1 with MEASURED set, a watchdog timeout can leave an old delay
in front of the recovery code. **The program counter reaches the right
address. The first instruction there can still wait up to 31 more
enabled ticks.** This is a reproducible interaction with the chip's
watchdog extension. The RP2040 has no such watchdog.
See also [the E2 recovery sweep](RECOVERY.md) and [an autonomous
release test](PEER.md).

## Minimal case

Start SM0 at address 0 with divider one, SET mapped to one bit
starting at bit 0, and the exact watchdog set to one tick, vector 2.
The other machines remain disabled. No host action follows launch.

```text
0  df24   irq wait 4 [31]
1  0001   jmp 1
2  e081   set pindirs, 1
3  0003   jmp 3
```

The marker is the first high output-enable bit. Tick 0 is the first
enabled machine tick. A separate diagnostic run observes the same
program. Reads sample before their numbered rising edges. Enables
sample after them.

| Event | C2 or E1 with option off | E1 with MEASURED |
|---|---:|---:|
| Raise IRQ4 | 0 | 0 |
| Watchdog takes vector | 0 | 1 |
| First driven tick with no delay | 1 | 2 |
| First driven tick with [31] | 1 | **33** |

E1 retires the raising instruction and starts counting watchdog
stalls at the next tick. The first difference of one tick comes
from that policy. The additional 31 ticks come from retaining the
delay. With the exact threshold raised to five stalled ticks, the
marker arrives on tick 37. An ordinary `wait 1 irq 4 [31]` on E1
with threshold one instead reaches the marker on tick 1.

In the diagnostic case the read before tick 2 returns PC 2, the
read before tick 3 shows the watchdog flag, and the read before tick
4 shows phase clear with delay 29. The delay is still 1 before tick
32 and PC remains 2 before tick 33. A forecast of the marker on
tick 2 fails at that exact tick.

There is a second route. Execute NOP[31] once on a slow divider,
disable SM0 before its second tick, and force WAIT 1 IRQ 4. The
watchdog vectors the disabled machine. Resume at divider one.
C2 enables output on resume tick 0. E1 starts the vector with 31
delay ticks left. This case uses a host intervention.

## What the original watchdog promised

The [register description](../../../docs/registers.md) defines
WDT_VEC as the PC loaded on timeout. WDT_EXACT uses SM_WDT_LIMIT
plus one consecutive stalled ticks. Success on the last tick wins.
The [watchdog proof](../../../docs/verification.md) checks the
counter, firing and PC at the vector. None of those claims bounds
the first subsequent issue in the presence of a retained delay.
All timeouts above use the exact setting. The separate power-of-two
mode has its own counting convention in [the ISA](../../../docs/isa.md).

The existing [formal task](../../../verif/formal/wdt.sby) sets MRX
and leaves SUPPORT_COMPAT at its default of zero. Its
[counting model](../../../verif/formal/wdt_props.v) uses an evaluated,
stalled WAIT. An E1 IRQ poll has evaluate low. The
[measured-mode assertions](../measured/observations.vh) exclude
watchdog trips from the polling hold assertion. The tests here
expose a gap in recovery latency without falsifying that older proof.

A design that discards pending delay on timeout must handle both
IRQ polls and a forced wait. It can clear the five existing delay
bits per machine on that branch. Successful release still needs its
delay. A force that does not time out must also preserve the pending
delay. This test makes no change to E1.

## Successful release with no timeout

A second machine starts with NOP[3] and clears IRQ4 on tick 4.
Both cores see the cleared flag on tick 5, then execute the marker
on tick 6 with zero delay and tick 37 with [31]. An early forecast
of tick 5 or 36 fails on E1. Two boundary checks make the timeout
due on tick 5 using six exact ticks on C2 and five on E1. The
normal marker still arrives on tick 37 and FDEBUG stays clear.

RP2040 datasheet sections 3.2.4 and 3.4.9 put delay after the wait
period. Retrying the instruction on the first clear tick fits that
description. The existing Pico snapshots are taken too late to decide
between a final polling tick and immediate issue. The optional
[no-wire probe](../interruption/README.md) records both ADDR and
INSTR after host clear with two controlled enabled ticks. With the
extra poll, `wait-first` is predicted to read `0100e029`, followed by
`02000002` in `wait-second`. Immediate issue predicts `02000002` on
the first tick. A flag cleared by a running peer can have different
sampling timing from a host clear while stopped.

## Repeat

Use the [staged C2 and E1 trees](../README.md) and their ordinary
compiled replay binaries. Run from the repository root.

```sh
set -e
lab=experiments/design3/merge
make -C "$work/c2/verif/replay"
make -C "$work/e1/verif/replay"
python3 -BS "$lab/watchdog.py" "$work/c2" "$work/e1" > "$work/watchdog.json"
cmp "$work/watchdog.json" "$lab/watchdog.json"
```

The [driver](watchdog.py) builds register records from reset and
predicts the marker tick before each run. It checks every output
sample on uncut core RTL and cross-checks the E1 records with the
software model. Add `--save "$work/watch-tapes"` to keep the clean
tapes in a fresh directory. See [the recorded outcomes](watchdog.json).
