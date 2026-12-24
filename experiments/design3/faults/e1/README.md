# C2 to E1 fault campaign

The question is whether the checks notice a single wrong expression in
the measured-behaviour changes. This study starts at C2. The [D2
results](../README.md) cover a different change from a different baseline.

**117 of 120 edits caused an observable mismatch.** Two reversed reset
conditions failed to build. One initial register value was equivalent
under the documented mode-switch rule. There are no unresolved edits
under that rule. The unmodified four-machine RTL passed all 11,671 clocks.

| Changed logic | Detected | Build failed | Conditional equivalence |
| --- | ---: | ---: | ---: |
| IRQ WAIT | 28 | 0 | 1 |
| FIFO | 12 | 0 | 0 |
| MOV | 12 | 0 | 0 |
| EXEC | 14 | 0 | 0 |
| Watchdog | 7 | 0 | 0 |
| Registers | 6 | 1 | 0 |
| Other issue logic | 38 | 1 | 0 |

See the [120 edits and first differences](results.md), [independent
checks](anchors.tsv) and [portable receipts](evidence.json). These counts
cover injected source changes. The check found no fault in unmodified E1.

## What a judge can check

* [source.py](source.py) compares the two frozen source trees. It counts
  added and replaced lines twice, first from zero-context patch ranges
  and then by walking a contextual patch. It applies the [unchanged
  generator](../../../../verif/mutation/mutate.py) to E1. Every offered
  edit touching any of these lines is counted once, including a change
  that starts on an earlier line and extends into the patch. Each planted
  file must have exactly the expected SHA-256.
* [observations.py](observations.py) runs the staged E1 software model.
  There are 269 reads with explicit expected values. They include
  the PC while a retired IRQ WAIT is pending, the final poll before
  delay countdown resumes, and the first tick at which EXEC_STALLED
  can change. Other cases separate measured operation from the V0
  extension switch, a real transfer from PEEK, and a forced MOV from
  a pending EXEC child.
* The same trace also replays commands from [the Pico
  tests](../../pico/measured/README.md) against preserved readings.
  Checks cover D3X 1–62, D3P 21–50, D3Y 1–44 and D3E 110–141.
  The last group isolates the FIFO loop from the wider encoding probe.
  Every one of the 168 recorded snapshots must agree before any RTL
  build can begin. These are reused observations from 22 December.
  The 40-clock pauses and two idle clocks after writes are simulation
  choices. Only the saved snapshots carry evidence from the board.
* [worker.py](worker.py) first builds the clean chip. It then builds
  a fresh copy of the four-machine core for each edit. A write to
  one RTL expression can affect multiple machines. The [unchanged
  bench](../compare.sv) checks 16 pad levels, eight directions, eight
  FIFO indicators and the host interrupt after every active edge.
  Bus reads are checked immediately before the active edge. All
  11,671 clocks, including reset clocks, have fixed inputs. The bench
  skips outputs during reset. Intermediate edge predictions come from the E1
  model. An edit is caught only by an observed mismatch of known values.
* The same [build checks](../campaign.py) run as for D2. The clean
  design passes bounded Slang elaboration and process checks for the
  top, state machine and store. A core or header edit gets the top
  process check. A state-machine edit gets its process check with
  compatibility enabled. The bench uses the plain memory implementation.
  A failed build needs a specific compiler diagnostic. An unknown output,
  tool failure, timeout or incomplete trace earns no detection.

| E1 file | Lines | Offered edits |
| --- | ---: | ---: |
| mimic_core.v | 5 | 6 |
| mimic_regs.vh | 3 | 1 |
| mimic_sm.v | 58 | 113 |
| Total | 66 | 120 |

This covers the specified source edits. The generator skips some syntax,
including comments. The count gives no bound on untested operators,
simultaneous faults, analog faults, manufacturing defects or post-layout
timing. The [work log](attempts.md) includes the initial ranking and
failed attempts.

## How to read an observation

The first difference was a bus read in 98 cases, a pad level in 15
and a direction in four. All 98 reads had explicit expected values
before the run. All 19 pin differences fell within four small programs.
After the sweep, [verify.py](verify.py) reconstructed their 20 write
and transfer edges from the recorded bus commands. SET writes 3, then
PULL loads 2. The selected bit 2 is zero. With measured behaviour,
MOV PINS therefore leaves 3 on the pads. With that mode off it writes
2. MOV PINDIRS writes 2 unless V0 suppresses it. The final OUT remains
disabled in both modes. This review changes no stimulus or verdict.

In [anchors.tsv](anchors.tsv), clocks start at zero. A `read` row gives
the bus address and pre-edge value. A `post_edge` row gives the instruction
word and the direction byte above the 16 pad levels. A `captured` row
gives the original probe row number and its packed Pico value. Its
clock marks the end of the corresponding simulated snapshot. Multiple
reads may contribute to one packed value.

## Why the remaining edit needs a condition

Edit 80 changes the saved IRQ index at reset from 0 to 1. The first
simulation reached the 1,800-second wall limit. The receipt keeps that
timeout. [Four shorter runs](partitions.py) started at genuine hardware
resets on clocks 0, 1,176, 4,963 and 7,320. Each had its own clean control.
Their input and expected-output bytes concatenate to the entire original
trace. All four edited runs agreed with all four controls.

The [separate 53-clock test](guard.py) checks the reason for requiring
restart when changing modes. Both chips agreed when the host stopped
and restarted the machine before switching. A deliberate switch into
measured mode with a legacy IRQ WAIT still armed exposed a stale
index. On clock 50, E1 read PC 0 and the edit read PC 1. This is outside
the supported sequence and gets no detection credit.

[invariant.py](invariant.py) compares complete process-level circuit
descriptions with plain memory and again with the storage cells.
Changing the single reset bit back in each of four machines makes
each pair identical. For each machine, the solver then compares two
copies of the same transition logic. All 263 shared state bits agree
initially. The three saved index bits can differ unless measured mode
and the pending wait phase are both active. Inputs, child outputs
and choices of undefined literals are arbitrary but shared.

The first proof requires equal outputs, child commands and shared
next state, and preservation of the index condition. The second
requires the wait phase to be clear after restart or to stay clear
while the machine is stopped with no forced issue pending. The reset
state starts clear. These checks cover mode entry with the phase clear.
Two negative controls per machine show that a differing index is
possible under the condition and that dropping the condition permits
different results. The two storage configurations together passed two
structural comparisons, 16 solver proofs and 16 expected counterexamples.

## Reproduce

Run from the root of a full clone. Use Python 3.11, Git, tar, Icarus
Verilog with vvp and Yosys with Slang. Skip the two stage commands if
those exact trees already exist in the local Git object store. The
runner reads the frozen objects independently of the checkout.

```sh
set -e
d="$PWD/experiments/design3/faults/e1"
work=$(mktemp -d)
python3 -B "$d/../../stage.py" --variant c2 "$work/c2"
python3 -B "$d/../../stage.py" --variant e1 "$work/e1"
nice -n 14 python3 -B "$d/verify.py"
nice -n 14 python3 -B "$d/check_receipts.py"
```

The checks above regenerate the vectors and inspect the saved evidence.
To rebuild every circuit and rerun the proofs, continue in the same shell.

```sh
nice -n 14 python3 -B "$d/source.py" > "$work/inventory.txt"
nice -n 14 python3 -B "$d/worker.py" "$work/run"
nice -n 14 python3 -B "$d/partitions.py" "$work/parts"
nice -n 14 python3 -B "$d/guard.py" "$work/guard"
nice -n 14 python3 -B "$d/invariant.py" "$work/plain"
nice -n 14 python3 -B "$d/invariant.py" "$work/cells" --cells
nice -n 14 python3 -B "$d/verify.py" --raw "$work" --output "$work/results"
cmp "$d/results.md" "$work/results/results.md"
cmp "$d/anchors.tsv" "$work/results/anchors.tsv"
```

For a short run use a fresh destination and append specific IDs to the
worker command, for example `"$work/short" 56 45 63 120`. For the clean
trace alone use `"$work/clean" --control-only`. Keep the whole output
directory. With `--resume`, completed edits must pass the log audit again
and the saved sources, stimuli, probe scripts, tools and harness must
match. Full runs interleave IRQ WAIT, FIFO, MOV and EXEC cases before
checking the other edits. The worker uses only one CPU on Linux.

A faster run of edit 80 can finish within the original limit. The
new raw receipt then records its completion, while the checked-in
one preserves the original timeout. Compare the rendered decisions
and observations. The proof audit checks the exact state and
undefined-bit counts from Yosys 0.65+71, revision `e56c6a954`.

| Object | Git tree |
| --- | --- |
| C2 src/ | `5aa1621c16e379abdc66c1c9c7df9bf86a45f6b4` |
| E1 src/ | `7239f6f45000627f9e97f9d0e987a4254d120329` |
| E1 complete tree | `7b1f0c7a9351f63507c05f35999b32d04a915a90` |
