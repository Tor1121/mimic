# Independent inventory of routed timing coverage

A simulator can read back every delay in a file that is itself
incomplete. [This separate check](inventory.py) builds its expected
connections from the routed Verilog and the corner library first.
It does not import the simulator, preparer or timing audit.

Run from `experiments/design3` with Python 3.11 or newer and the
matching process installed under `PDK_ROOT`. Use the original flat
netlist. The corner must be `slow` or `fast`. Each additional file is
optional. Verilog, SDF and path lists can be gzipped.

```sh
python3 -B timed/check_inventory.py
python3 -B timed/check_wirelog.py
python3 -B timed/inventory.py "$NL" slow
python3 -B timed/inventory.py "$NL" slow --sdf "$SDF" \
    --paths "$RESULTS/paths.txt" --log "$RESULTS/run.log" \
    --receipt "$RESULTS/result.json"
```

* The first two commands exercise synthetic fixtures.
* The third command predicts counts without any timing results.
* The last command checks wire endpoints and propagation paths in
  the **raw** SDF before SRAM adaptation. Check the design, voltage,
  temperature, time unit and divider against the requested case.
  The reader also checks the distinct
  pin pairs observed in the simulator and the saved coverage totals.
  With `--log`, supply `--sdf` as well. The [wire reader](wirelog.py)
  compares every printed driver and sink name, bit position, creation
  event, numeric delay and delay index in order. It translates escaped
  instance aliases using the raw routed netlist. Interconnect precedes
  the SRAM replacement and retains its raw source line numbers.
  This checks the verbose assignment record. It cannot observe an
  unreported internal change in how the simulator applies that assignment.
  Supplied evidence must match its uncompressed digest in the receipt.
  With a receipt alone, the check compares totals and netlist identity.
  An archived list is accepted only if the netlist and corner select
  exactly one record.

### What is counted

* Every standard-cell input is a receiver. The single SRAM adds
  94 inputs including the test pins. The package adds 24 output
  bits. The checker follows each connected net to its unique driver.
* Each unconditional input to output pin pair contributes one
  propagation path. Each Liberty `sdf_cond` timing entry contributes
  one conditional alternative. A cell with timing checks on input
  pins contributes one block. Internal clock-gate nodes have no
  package connection.
* The raw SRAM contributes 16 clock-to-output paths and its own
  check block. In the simulation one vector envelope replaces those
  paths and the SRAM check block is removed. The simulator model
  adds one test-clock path to the same output. Its test controls
  are separately checked by the [timed audit](README.md).

This reader is specialized to the pinned flat netlist, library
format, SRAM interface and SDF dialect. It checks arc endpoints and
conditional multiplicity. It does not prove that two conditional
expressions differ, check individual timing constraints inside a
block, or verify numerical delays. The original timing audit and
static timing reports remain necessary. An inventory pass alone
makes no claim about simulator behaviour.

## Plan and attempts

22 December 2026, 18:19–18:24 UTC. Before reading the new delay
files, count the checks and conditional arcs from the placed
standard cells and their Liberty definitions. The 40% reference
matched the published warning totals at both corners. A first draft
of the input and path count read unquoted directions. It reported
zero inputs and incorrectly included input checks among propagation
paths. Reading the actual quoted directions fixed both counts.
The second draft reproduced the reference's 97,358 routed wires
and 94,516 paths.

18:24 UTC. Ranked before implementation.

1. Predict the complete inventory independently from the routed
   netlist and library. Compare it with the saved timing receipt.
   This requires one netlist and one library scan. It catches a
   missing wire or cell path even when both the delay file and
   simulator agree on the reduced count.
2. Check individual endpoints as well as the totals. Recover the
   driver and receiver of each connection, then compare with the
   extracted annotations. Include same-count damage and repeats.
   Budget one additional streaming read of the delay file and
   memory proportional to the number of connected pins. Keep this
   separate from the original runner and its independent readback.

18:27 UTC. The first end-to-end reference scan stopped at
`clkload0`. The clock tree uses buffers and inverters for load
balancing, leaving their outputs unconnected. Keep every input and
its propagation path. Only a buffer or inverter named `clkloadN`
may omit this output. The reference and C2 40% each have 15 of
these loads. D2 50% has 13.

18:29 UTC. The corrected reader matched the archived slow reference.
The real top-level SDF instance has no space before the closing
parenthesis. Accepted this spelling and used it in the fixture.
Four tests passed with 12 altered SDFs, three altered path lists
and six altered or ambiguous receipt checks. The changes include
lost wires, an incorrect source on the right sink, a repeated arc,
a missing SRAM output, a lost condition and a wrong test-clock path.

18:31 UTC. The fast reference matched as well. These comparisons
used the 40% reference netlist and the two matching entries in the
archived `startup/timed-receipts.json` table. They verify the
predicted **totals**. No original raw timing file was used for the
reference. Runtime here was 12.975 CPU seconds for slow, 12.043 for
fast.

18:34 UTC. Compared the first complete slow SDF from the D2 50%
reconstruction with the placed netlist and the slow library.
All 101,852 point-to-point connections matched. Each driver, sink
and pin pair matched, including the 16 individual SRAM output bits.
This scan took 23.480 CPU seconds, 138.043 elapsed during concurrent
layout work. The raw delay file had 98,856 unconditional propagation
paths and 5,767 check blocks. The counts below model the reduction
used by the simulator.

| Input | Wires | Paths | Conditions | Check blocks | Expected warnings |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference 40% | 97,358 | 94,516 | 54,793 | 5,574 | 60,367 |
| C2 40% prediction | 100,758 | 97,741 | 56,300 | 5,764 | 62,064 |
| D2 50% prediction | 101,852 | 98,841 | 58,205 | 5,766 | 63,971 |

The C2 prediction in this table used the initial per-cell count.
The D2 row uses a new extraction from the saved parasitics. The
netlist digest was
`6818eae2568d6090db9fd70bdb7905b88b6bcadb8bc5ca0a345f28d9ed57cfcd`.
The reconstructed slow SDF digest was
`7d6b1c137907a4794940d2862bdfa2cbe3cd26c1db2615cc2c72f4d82a894ce9`.
Raw SDF headers include the generation date.

18:39 UTC. Prepared the same slow file with the original runner
and the D2 source. It renamed 3,428 instances. The slow envelope
over the 16 SRAM outputs selected 7.221 ns rising and 7.095 ns
falling. The prepared file had 157,046 `IOPATH` entries including
58,205 conditional entries, 101,852 interconnect entries and 5,766
check blocks. The monitor accounted for 5,726 stored bits and 40
clock gates. The original 243-command digest matched. This step
used 73 MiB of scratch, 35.52 CPU seconds and 314.09 elapsed.
The largest subprocess used 151,268 KiB of resident memory. This
was preparation only.

18:40 UTC. Added header checks after observing that the fast and
slow files can have identical coverage. The fixture now rejects
15 altered SDFs, three altered pin-pair lists and nine altered or
ambiguous receipts. The new controls include the wrong temperature,
a missing voltage, a changed time unit, conflicting corner labels
and changed SDF or path digests. All four groups passed.

Started one full slow simulation on this input using
`timed/run.py` with `--keep`. The copied raw SDF and netlist
both matched the digests above before launch. Keep the source,
annotated file, simulator path table and both output streams for
inspection on a failure as well.

18:43 UTC. The compiler warned about unsupported timing checks
on 134 model source lines. Compared the complete sorted list of
file names and line numbers against the timing tasks in the two
model files. Every site matched exactly once.

| Model | `$recrem` | `$setuphold` | `$width` |
| --- | ---: | ---: | ---: |
| Standard cells | 14 | 55 | 39 |
| SRAM | 0 | 24 | 2 |

Those diagnostics count statements in the model code. The 63,971
expected simulator warnings count conditional paths and timing
blocks in the prepared SDF for all instances. The runtime reader
checks only the latter warning stream.

18:50–18:56 UTC. Compilation succeeded and produced a
140,835,118-byte image. The simulator started loading delays.
The reconstruction finished exporting all three corner files.
Both copies used in preparation and simulation compared byte for
byte equal to the final **regenerated** slow SDF. The simulation
netlist also compared equal to the original final netlist. The
reconstructed SDF digests match the new timing report. They differ
from the original archived SDF digests at all three corners.
No conclusion about the origin of every byte difference follows
from the presence of a generation date.

19:08–19:11 UTC. Added [wire assignment controls](check_wirelog.py)
as ranked in [the offline checks](binding.md). All four original
inventory groups and the three new groups passed. The latter reject
15 altered wire records, the wrong min/max selection and a changed
simulator log digest. A separate streaming check of the first
3,000 completed wires and 6,000 delay assignments of the active D2
slow run matched the raw file and independently mapped aliases.
The first 3,000 wires occupy source lines 18–3,017. This is partial
evidence only. Both complete raw D2 corner files list 101,788
two-delay and 64 single-delay wires, so the predicted total is
203,640 individual assignments per file.
