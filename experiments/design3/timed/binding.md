# Offline checks of the timing archive

From `experiments/design3` with Python 3.11 or newer, let `OUT` be
the directory containing `verified.json`, `timing.json` and the
saved simulator output. Set `MANIFEST` to the independently obtained
route's `final-hashes.json`. Use `slow` or `fast` as appropriate.

```sh
python3 -B timed/check_binding.py
python3 -B timed/binding.py "$OUT" slow --manifest "$MANIFEST"
```

Supply `--sdf "$SDF"` for a direct job. Both uncompressed and gzip
inputs work. For a repeated timing job the directory itself must
include `repeat.log`, `repeat-state_in.json`, `repeat-state_out.json`
and `corner.sdf.gz`. Any one of these files requires all four, even
if the delay file matches the old digest. An additional `--sdf` on
such a job checks a second copy. Omitting `--manifest` removes the
independent original digest comparison. Use `--timing-only` to
skip just `result.json` when static timing has completed before
simulation. The JSON output says which checks ran. Each slack pair
lists setup then hold, both in ns.

The [reader](binding.py) has no flow or simulator dependencies.
It compares the original record with the three-corner timing report
and checks the selected raw delay file's design, voltage,
temperature, divider, timescale and decompressed digest. For a
repeated run it requires an empty initial set of metrics, the same
views and parasitics into and out of timing, both output maps, the
exact six raw slacks, global minima, and zero timing and electrical
violations. This includes zero remaining unannotated nets after
filtering. The separate layout checks examine the excluded nets.
Archived paths are compared as labels only. The simulator result
must name the same circuit, corner, netlist and raw delay file.

This checks internal agreement and detects mismatched records.
It cannot authenticate a coordinated substitution of an entire
job, prove paths still exist on another computer, or explain why
an original and regenerated delay file differed. Only the chosen
corner's raw delay bytes are needed. Use [the simulator replay](README.md)
to check functionality and [the inventory](inventory.md) to check
delay coverage.

## Plan and attempts

22 December 2026, 19:03 UTC. Ranked before implementation.

1. Read back the two states of a repeated timing run. Check its
   inputs, paths, output corner names, all six measured slacks and
   the violation counters. Join the chosen SDF and netlist to the
   simulator result and, when supplied, an independent original
   manifest. A missing or stale state must fail. Cost is one pass
   over the saved delay file and a few small JSON files. Exercise
   this first on the actual D2 50% reconstruction.
2. Reconcile the wire names, bus indices and delay indices in the
   raw simulator log against the independent inventory. A count and
   numeric comparison can miss a wrong label on an otherwise
   identical delay. Require each label and index exactly once at
   the expected source line and reject same-size substitutions.
   Cost is one more pass over the simulator output. Keep this check
   separate from the running simulation.

19:06 UTC. Copied the D2 50% timing records and both step states
into the repeated-job directory structure above. Compressed each
selected regenerated file independently. Ran both corners through
the reader with `--timing-only --manifest "$MANIFEST"`. Both passed.
The two directories occupied 8.4 MiB including the saved files.
The scans used 1.23 and 0.96 CPU seconds respectively here.

| Repeated D2 50% | Setup (ns) | Hold (ns) |
| --- | ---: | ---: |
| Slow | 0.9100311872758667 | 1.0312653245476202 |
| Typical | 4.6037366333307395 | 0.48588401344302484 |
| Fast | 5.223948532723658 | 0.177997732702475 |

The SHA-256 of the original `final-hashes.json` was
`962da472e50d999a5b071623df43b094f35e6f90a1b5a0c2b7157746ff4de875`.
Both passes used the same input state (digest starting `b273dc0c91db`)
and output state (`fbb665a53f4b`). The regenerated fast SDF digest
was `cd32f97d2b2491414e303f59bb97367fadf6ba00fdb1197aefb986312080455e`.
The slow file and simulation launch are recorded in [inventory.md](inventory.md).

19:07 UTC. The four groups of [offline controls](check_binding.py)
passed. They include direct and repeated jobs, 19 altered JSON
records, removal of each required repeat file, partial and extended
gzip contents, duplicate keys, swapped corner, missing result and
aborted timing log. None run a simulator or layout flow.
