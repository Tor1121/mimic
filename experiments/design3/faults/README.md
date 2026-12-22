# Can the new checks notice a broken circuit?

The [notebook](attempts.md) records the plan, failed controls and reruns.
This campaign follows the [two-feature study](../../design2/faults/README.md)
with a new baseline and new, focused tests. Its numbers are independent of
the earlier 161 edits and 72 historical cases.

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
