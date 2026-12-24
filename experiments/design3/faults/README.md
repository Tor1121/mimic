# Can the new checks notice a broken circuit?

The tests caught **212 of 226 single edits** to the changed D2 lines.
Seven more failed to build. Seven had no observable effect under the
reset and digital assumptions below. No edit remains unclassified.
Only a differing output counts as a detection.

See [all 226 changes and their witnesses](results.md) and the
[machine-readable evidence](evidence.json). The initial 2,191 clocks
caught 210 edits. A separate 67-clock test caught the other two at
the predicted bus reads. Both traces include their own clean controls.

| Outcome | Evidence |
| --- | --- |
| 212 detected | The first wrong value appeared at 148 bus reads, 55 pad level checks and 9 direction checks |
| 7 rejected at build | Four invalid reset expressions, one bank with undriven bits and two loop elaboration limits |
| 7 equivalent | Identical elaborations for two unused masks and guarded reset proofs for five storage changes |

Both the plain-memory configuration and the hardware-storage configuration
passed all seven structural checks. Each also passed nine state proofs and
produced the 18 expected counterexamples when the conditions were changed.

The [notebook](attempts.md) records the plan, failed controls and reruns.
This campaign follows the [two-feature study](../../design2/faults/README.md)
with a new baseline and new, focused tests. Its numbers are independent of
the earlier 161 edits and 72 historical cases. It is a historical study of
**D2**. D2's immediate-issue option disagreed with the measured bus edge.
The results do not establish fault coverage for C2, E1 or a routed chip.

## What is counted

Use the [original generator](../../../verif/mutation/mutate.py) on the exact
D2 files. Keep every offered replacement touching an inserted or replaced
line relative to candidate-A. Count each edit once. The test includes
expressions spanning lines, spacing changes and the generated header.
The [inventory script](inventory.py) compares the hunk ranges against a
second pass through the plus lines in a contextual patch. It reconstructs
each edited file and checks its SHA-256 against the generator's planted copy.

| File | Added or replaced lines | Edits |
| --- | ---: | ---: |
| mimic_core.v | 50 | 46 |
| mimic_regs.vh | 10 | 4 |
| mimic_sm.v | 79 | 147 |
| mimic_store.v | 18 | 29 |
| Total | 157 | 226 |

This exhausts the specified operators on these lines. Comments, events,
ranges, some constants and several other constructs have no operator in
the original generator. There are no simultaneous faults, code changes to
match the fault, analog or timing faults, or changes in the pin or host
wiring. A single changed RTL expression may alter more than one physical
gate.

The exact source trees are

* Candidate-A `9ee3be291a15e3c1265f8ba729b41dde86263eca`
* D2 `3e76f18373550e7f4598937064d26abf276e0f7a`

## Reproduce

Use a full clone with the same tools as the digital checks. Python 3.11,
Git, tar, Icarus Verilog including vvp, and Yosys including Slang suffice.
Run from the repository root. The first command after setup creates the
synthetic trees. Omit that line if D2 was already staged in this clone.
The harness reads Git objects, so the current contents of a working
copy cannot accidentally supply a different chip.

```sh
set -e
d="$PWD/experiments/design3/faults"
work=$(mktemp -d)
python3 -B "$d/../stage.py" --variant d2 "$work/d2"
python3 -B "$d/inventory.py" > "$work/inventory.txt"
python3 -B "$d/test_campaign.py"
nice -n 17 python3 -B "$d/campaign.py" "$work/run"
```

For a short run, choose a fresh output directory and append specific
edit numbers. For example `python3 -B "$d/campaign.py" "$work/short" 120 51 198`
uses a selector, an injection control and a page-order fault. Every run
starts with edit 0, the unmodified chip. The operator always has a fresh
copy. A single worker builds and simulates each chip before moving on.
With `--resume` the primary runner reuses finished rows only when source,
harness and vector digests match. Keep all logs and JSON plus
`stimulus.hex` and `recipe.json`. The runner records open cases and
continues. A successful runner exit alone says nothing about coverage.

## What earns a witness

1. The [runner](campaign.py) first checks clean D2. Slang elaborates the
   entire design with bounded loop expansion. For a core or register edit,
   Yosys converts processes and checks drivers on the complete top. For
   an isolated machine or store edit the process check uses that module.
   The standalone machine process check enables compatibility and uses
   machine 0 with its receiver. Each loop edit goes through the bounded
   compiler before any unbounded tool.
2. Every simulation compiles the four-machine D2 core with its store,
   all four actual machine configurations and no edited test. The
   configuration registers use the flip-flop implementation and SRAM
   uses the RTL array. The [testbench](compare.sv) drives the register
   bus directly, including consecutive accesses with no SPI gap. These
   are core-bus witnesses. Some schedules are faster than the package
   can generate.
3. The [stimulus](vectors.py) uses the same unmodified D2 model for all
   copies. Explicit numerical expectations check representative model
   results. The 2,191 clocks include resets between cases. Before each
   read edge the 32-bit register value must agree. After every active
   edge all 16 core output levels, eight output enables, eight FIFO
   readiness bits and the interrupt output must agree. The comparisons
   do not look inside the RTL.
4. A catch requires a specific assertion from that bench, one known
   expected word matching the vector, a different known observed word,
   the correct cycle, and a clean passing control. A timeout, unknown
   value, tool failure, compile failure, missing completion marker or an
   incomplete proof earns no detection. An explicit build rejection
   gets its own verdict. The negative [parser controls](test_campaign.py)
   intentionally supply damaged and incomplete evidence.

### What is driven

* A fresh reset before each first read exposes reset-only differences.
  A changing pad word, partial synchronizer bypass and switching input
  delay test both sides of the input path. Separate register writes
  cover all four EXECCTRL banks, old unused fields, option clearing,
  the two new addresses and unrelated sequencer traffic.
* The instruction cases pause a delayed fetch, save an EXEC child across
  a direct NOP, inspect a blocked WAIT and replace it with a fresh word,
  and issue an IRQ of a different index while a program's IRQ waits.
  Four exact watchdog budgets and three replacements test old counts
  leaking into new instructions.
* A high-priority layer holds a SET while the lower machine keeps
  writing. A transparent OUT releases the layer, including a direction
  change. Selector and count cross, direction and level writes replace
  one another, a left shift changes data alignment, and an empty OUT
  retries under autopull. Coded one-bit transfers exercise the special
  selector and second-half paths.
* All four programs request an initialized page again as soon as it
  loads. The old order releases machines 0, 1, 0, 1, 0. Round robin
  releases 0, 1, 2, 3, 0. PAGE_LOAD reads expose a one-clock drop every
  99 clocks and leave the engine free to issue its word. A sparse case
  starts with machine 2 and queues 1 and 3. The reads must move through
  hexadecimal masks e, a, 2 and 0. A host injection during a page hold
  separately checks the old queued instruction path.

## Inspect the primary campaign

`python3 -B "$d/audit.py" "$work/run"` reconstructs the original rows
and expected words and checks them against the logs and certificates.
Append `--partial` to inspect only completed rows, including the mandatory
clean control. The row numbers in the log are **zero-based**. For example,
edit 1 changes a synchronizer mask. After reset and without an input pulse,
the host sees `0000ffff` at PINS on clock 9. The clean value is zero.

For an individual input row, read the 128-bit hexadecimal word in
`stimulus.hex`. Bits 122–120 are reset release, write and read. Then
come address 119–113, write word 112–81 and input levels 80–65.
The remaining bits hold the expected read 64–33, levels 32–17,
directions 16–9, FIFO flags 8–1 and interrupt 0. Bits 127–123 are zero.
The bus address and data keep their previous values while idle. The
bench checks read data only during a read.

## A selector error changes the visible layer

Edit 120 replaces subtraction with addition. With left shift, a five-bit
OUT and selector 3, the enable comes from OSR bit 30. The wrong selector
looks at bit 8. The word `50300008` has bit 30 set and bit 8 clear.
The high-priority writer should present `14` after mapping. The edited
chip keeps its earlier `24`. The output assertion sees this at clock 518.

## An instruction arrives one clock late

Edit 51 reverses the compatibility condition. With immediate execution
enabled the first `SET X,1 [7]` should set X while the machine is disabled.
Clock 141 reads address `29` on the next bus cycle, before a queued word
could take effect. Clean D2 reads one. The edit reads zero.

## A machine loses its turn

Edit 198 zeroes the mask selecting requests above the current page
owner. The fair policy remains enabled. On the third release the
PAGE_LOAD hold mask should be `0b`, freeing machine 2. Instead machine
0 is free again. The difference appears at clock 1598 as `0e`.

## When can an undetected edit be equivalent?

These checks apply only to the seven specified D2 edits. Their IDs,
line numbers, source hashes and changed bits are fixed. A clean finite
simulation is insufficient. [The proof driver](silent.py) elaborates
the complete top twice, once with plain RAM and once with the IHP latch,
clock gate and SRAM interfaces as black boxes. Use fresh paths.

```sh
nice -n 17 python3 -B "$d/silent.py" "$work/silent"
nice -n 17 python3 -B "$d/silent.py" "$work/silent-cells" --cells
```

Compare each edited elaboration with its own clean reference.
The two header masks must have identical netlists, down to source
attributes. For each reset edit, check that the constant changed from
zero to one on the intended register in the core or in all four machine
configurations. Replacing precisely those constants must give identical
netlists. No cell, unused output, anonymous wire or logic parameter can
be dropped from this equality check.

The remaining question is whether the **different reset state** can
change a bus read, a pad or any other external output, now or later.
There are three relations. Shared registers are equal in every case.

* Edit 27 changes the delayed input sample. PIO_COMPAT bit 4 resets
  clear. With that guard true, the current input sample may differ
  but no output or command can differ. The next samples must agree
  unconditionally, including an edge that enables the feature.
* Edit 136 changes whether there is a sticky claim. Every machine's
  sticky mode resets clear. While clear, the active claim bit may
  differ. All effects and the next claim bit must agree, including
  an edge that enables sticky mode.
* Edits 137–139 change the payload or mapping of the saved claim. The
  valid bit resets clear. While invalid, the two payloads may differ.
  Every command and the next valid bit must agree. If the next valid
  bit is set, all 34 payload bits must agree on that same edge.

The solver takes two copies of one module with shared arbitrary inputs.
Child outputs are shared arbitrary inputs too. Every child input,
including clock and reset, must agree. Every common flop input and
the next-state condition above must agree. Literal unknown inputs
become arbitrary shared binary choices at each use. The core and all
four machine configurations are checked individually. Every guarded
proof has two sensitivity controls. With the guard true a difference
in the private state must be possible. With it false, an observable
difference must be possible. The log must show both counterexamples
before the final equality proof.

The reset constants establish the relation. The guarded step preserves
it or brings the copies to full equality. Structural identity then
keeps equal copies equal. This is an induction from reset with identical
external stimuli, equal initial memory contents and identical choices at
corresponding unspecified sites. It covers binary digital behaviour with
the stated interface assumptions. It gives no guarantee for mismatched
initial memory, missing or partial reset, analogue effects, internal
probe points, timing or physical faults.

## What the output tests initially missed

The primary run caught 210 edits in simulation. Seven more produced
explicit build errors. Of the nine that still ran unchanged, two altered
the watchdog budget of a **later** instruction. A new [67-clock input](targeted.py)
uses each altered count after the instruction that created it. The clean
chip and both input sequences use the same command stream. No internal
counter is read. The observations below are of FDEBUG at address 02.

* Edit 175 changes the expression that charges a stalled direct WAIT.
  Set the exact limit to zero so the first WAIT expires immediately.
  Clear the flag and resume at vector 6 with a fresh two-attempt wait.
  On the edited chip, the already expired wait costs the new one a tick.
  Read 40 sees `10000000` a clock before it should. Clean D2 still reads
  `00000000` there and sets bit 28 on read 41.
* Edit 178 changes when a direct branch discards a partial count.
  First wait for IRQ 0 for two ticks. Jump to a different WAIT on IRQ 2,
  with the threshold still at four attempts. Read 64 sees `10000000`
  on the edited chip. The unmodified program gets the full four
  attempts. Clean D2 reads `00000000` at 64 and sets bit 28 at 66.

The numbers above are zero-based clock numbers in the second input.
Both changed words were predicted before simulating the edited copies.
The receipt retains each original unchanged run and each later assertion.
An edit is counted once, even when several tests exercise it.

## Rebuild the evidence

Start with the staged trees and the primary run above. Complete the two
proof runs in their own directories. For the follow-up and independent
audit, use the same tool versions, working directory and shell variables.

```sh
nice -n 17 python3 -B "$d/targeted.py" "$work/targeted"
nice -n 17 python3 -B "$d/report.py" --raw "$work" --output "$work/rebuilt"
nice -n 17 python3 -B "$d/report.py" --raw "$work"
```

The first report command reconstructs the two control traces and expected
values. It checks every primary log, the three follow-up runs, the solver
outcomes in order, the proof script hash and the structural comparisons.
It writes a fresh summary and portable receipts. The second compares the
raw results to the repository copy. It does not compare machine speeds.
The original compiler diagnostics are part of the evidence. A different
tool release can change their wording and fail that comparison.

For a review without a simulator or solver, stage D2 in the clone first.
Use Python 3.11 or later. These commands regenerate the expected traces
from the model and check the saved receipts and report. The tests also
damage copies of the simulation and proof records to check rejection.
Only the full runs above exercise the edited hardware and the solver.

```sh
python3 -B "$d/report.py"
python3 -B "$d/test_report.py"
```
