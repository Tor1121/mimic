# C2 to E1 fault campaign

The question is whether the checks notice a single wrong expression in
the measured-behaviour changes. This study starts at C2. The [D2
results](../README.md) cover a different change from a different baseline.

The unmodified four-machine RTL passed all 11,671 clocks, including
the commands used for 168 previously measured snapshots. The
[attempt log](attempts.md) records progress on the edited copies.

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
  11,671 clocks, including reset clocks, have a fixed input and an
  expected result. Intermediate edge predictions come from the E1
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
nice -n 14 python3 -B "$d/source.py" > "$work/inventory.txt"
nice -n 14 python3 -B "$d/worker.py" "$work/run"
```

For a short run use a fresh destination and append specific IDs to the
worker command, for example `"$work/short" 56 45 63 120`. For the clean
trace alone use `"$work/clean" --control-only`. Keep the whole output
directory. With `--resume`, completed edits must pass the log audit again
and the saved sources, stimuli, probe scripts, tools and harness must
match. Full runs interleave IRQ WAIT, FIFO, MOV and EXEC cases before
checking the other edits. The worker uses only one CPU on Linux.

| Object | Git tree |
| --- | --- |
| C2 src/ | `5aa1621c16e379abdc66c1c9c7df9bf86a45f6b4` |
| E1 src/ | `7239f6f45000627f9e97f9d0e987a4254d120329` |
| E1 complete tree | `7b1f0c7a9351f63507c05f35999b32d04a915a90` |
