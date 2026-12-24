# Check the simulator's instance lookup

This is a separate experiment on the **historical rc1 D2 50%**
archive. It creates no layout and cannot supply or replace either
of the [required timed jobs](../timed). The tests, SDF delays,
design, clock, commands and installed simulator stay unchanged.

The SDF loader repeatedly looks up a named instance among the
children of a single module. This design has 104,273 direct child
modules. The private version takes a copy of each name, sorts that
table once for this annotation and looks up each simple child name by
binary search. It frees the table on completion. Complex or nested
names still use the original lookup. Repeated names, a disagreement
on any sampled original lookup or unexpected fallback in the flat
chip experiment fail the check.

## What was checked

* [Four small runs](fixtures.json) each used three readers. The
  installed reader, a private rebuild of the same revision and the
  indexed rebuild gave byte-identical logs and path reports. Both
  minimum and maximum tests used 4 and 521 independent pairs of
  cells. The 2,100 transitions also matched the arithmetic sum of
  the first arc, wire and second arc. Altering a wire delay in a
  private copy of each generated input broke that reference.
* The [partial comparison](prefix.json) checks the first 8,388,608
  bytes of the two real input-loading logs. They matched exactly.
  The index looked up 44,120 cell instances and 203,661 wire
  endpoints. Counts were independently obtained from the netlist
  and the delay file. At stride 4,096, 11 cell lookups and 50
  wire endpoints were compared to their original handles. No
  search fell back. This portion contains no verdict on the
  complete simulation or on the transmitted frames.
* The [completed alternate run](alternate.json) passed 243 commands,
  8,920 pin samples and 104 SRAM read responses. The pin and
  state detectors caught their injected faults 200 ps apart.
  The first 29,360,128 bytes matched the stock log
  before a machine restart. The diagnostics include 5,766 ignored
  timing-check blocks, 58,205 ignored conditions and one extra
  path. This experiment cannot replace static timing.
* The [full comparison](full.json) checks the entire rerun with the
  installed reader. Both processes exited successfully. All 32,289,452
  log bytes and 3,320,652 path report bytes were identical. Regenerating
  the inputs and checking the results gave the same warning counts,
  sample counts, replies, fault injections and file hashes. The
  replacement machine finished the stock run in 1,810.581 s elapsed
  and 1,361.559 s CPU. The alternate run used a different machine
  under a different load. These times cannot establish a speedup.

The archived numbers come from the single slow-corner image.
The prefix commands can also check partial progress while a
reader is still running.

## Reproduce

Use a new absolute working directory `work` and run here. The build
needs a C and C++ compiler, Make, Autoconf, Bison and Flex. Set the
compiler and simulator paths separately if they use different system
libraries. Use the same pinned revision as the stock runner. The
[build script](build.sh) checks the source archive hash and
[the generator](prepare.py) checks the exact C source before
assembling the private copy.

```bash
set -euo pipefail
mkdir "$work"
bash build.sh "$work/build"
python3 -B compare.py "$work/examples" "$work/build/control.vpi" "$work/build/indexed.vpi"
cmp fixtures.json "$work/examples/result.json"
python3 -B -m pytest -q check_lookup.py
```

Set `stock` to the saved full working directory from the original
timed runner, `chip` to its separately staged D2 source and `lib`
to the absolute path of the private `indexed.vpi`. Run the private
image in a fresh directory. The only permitted change to the
compiled image is the path to this library. Its file hash depends
on the local paths and compiler. The two inputs must agree exactly
within each experiment.

```bash
python3 -B launch.py "$stock" "$lib" "$work/alternate"
args=("$chip" d2 slow "$stock" "$work/alternate" "$lib")
python3 -B audit.py "${args[@]}" --prefix 8388608 --loading
python3 -B audit.py "${args[@]}" --prefix 29360128
python3 -B audit.py "${args[@]}"
```

The second audit command needs a completed alternate run. It
regenerates the untouched timed stimulus, warnings and coverage
checks and compares the stated prefix. The final command also
requires the stock runner to have exited successfully and compares
its entire log and path report. Only the independent original
runner can produce official evidence.
