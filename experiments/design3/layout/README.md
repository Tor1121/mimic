# Which physical builds count?

The [experiment notebook](../../../docs/codex-experiment-3.md) keeps
the trial history. Each route starts with a fresh detached worktree,
the exact indexed source and the 48 MHz clock. Different requested
densities can map to the same starting placement. Only distinct actual
initial densities count. The [control record](evidence/main-40.json)
identifies the standard submission archive and its timing, netlist,
layout, abstract and parasitics.

## Build and keep the failures

Use a new directory and the pinned tool checkout, versions and
dependencies in the [workflow](../../../.github/workflows/design3.yaml).
Run from the experiment checkout. For example,

```sh
lab="$PWD/experiments/design3"
work=$(mktemp -d)
tools=/absolute/path/to/tt-support-tools
export PDK_ROOT="$work/process"
bash "$lab/layout/install_pdk.sh" "$PDK_ROOT"
bash "$lab/layout/build.sh" "$work/route" "$tools" 49 d2
bash "$lab/layout/grid.sh" "$work/route"
python3 -B "$lab/layout/collect.py" "$work/route"
```

The workflow runs collection after failure too. A pre-routing estimate
or a stopped job is never a signoff result. A second experiment uses
`49 d1 preserve` to leave all sensitive guides intact. That experiment
also saves the incoming database and runs an [independent inspection](guides).
Its input scripts, SRAM obstructions, placement target and clock are
unchanged. Use only the archived input when reproducing an inspection.

### Read an exploration record

The [single-ZIP reader](explore.py) checks the archive digest, source,
clock and stage, then compares the saved measurements with the separate
timing and power steps. Its JSON files record attempts, including
incomplete ones. They cannot establish that a layout qualifies. To
repeat one, download the reports ZIP from the run and artifact in its
`archive` field. Use the original ZIP, including its timestamps.

```sh
python3 -B "$lab/layout/explore.py" d3-c2-50-reports.zip "$lab/layout/evidence/c2-50.json"
```

For the first record, pass just the archive object in a JSON file,
with the digest and IDs from the artifact listing. Retain the output
alongside the [other attempts](evidence). The reader leaves intermediate
estimates in `intermediate_only`. Minima appear only after post-route STA.
If a shell stopped before recording the end time or exit code, both
the exit status and the elapsed time are unknown. The reader marks
the run interrupted. It preserves available extracted timing and
counts in that case without attributing any final layout to the run.

## Reopen and check

The route jobs save the reports, max/min paths, final physical views,
database, constraints and parasitics separately. The earliest runs
have fewer files. Each verification job starts with a new checkout
and uses [unpack.sh](unpack.sh) to stage the original source and join
the downloaded files by content. The [reader](restore.py) independently
checks the digests, clock, configuration, measurement and corner data.
For an incomplete route use `restore.py WORK REPORTS --diagnostic`
after a fresh preparation. This path issues no certificate.

The [list of suites](post-suites.json) is shipped with each verification
archive. Both command lines below and the final decision require all
twelve suites, even if every archive has the same shortened plan. The
library can also grade a partial experiment against its own plan.
For the first full set, use the three original C2 layouts from
[one run](https://github.com/Tor1121/mimic/actions/runs/51035967233).
Their archive suffixes 40, 49 and 50 denote requests. Their measured
initial densities are 48, 49 and 50 percent.
A missing archive, unfinished test, mismatched plan, duplicate record
or results for two different layouts fail certification. Extract
each result archive to its own subdirectory under one route directory.
Preserve both `results` and the input evidence. For instance,

```sh
python3 -B "$lab/layout/certify.py" "$work/checks49" > "$work/49.json"
python3 -B "$lab/layout/assess.py" "$work/49.json" "$work/50.json" "$work/51.json"
```

* **Physical** checks both supply rails, memory geometry, latch count,
  overlaps and the DRC location and completion records. Any marker outside
  memory fails. A killed run with a zero count also fails.
* **Logic** compares both fills of unspecified bits to the final netlist
  and demands rejection of a deliberately changed copy.
* **Precheck** checks the exact files handed to the ten submission tests.
* **Gate** runs the 58 original package tests and the six starting
  candidate tests. **Overlay**, **links** and **pair** exercise the
  additional programs on that netlist. **Additional** runs seven
  package tests. **Return** checks damaged reports and replies in
  both directions. **Inherited** compares both SPI transcripts to
  [the frozen workload results](../checks/tagged.json) and checks
  all 5,724 (C2) or 5,726 (D2) state elements for unknowns in the
  receiver trial. The saved values exclude the SRAM cells. The test
  separately checks early SRAM access. The control reads use the
  same command bytes, timestamps, expected data and two inserted
  unknowns as the tagged tests. See [post.sh](post.sh).
* **Timed slow and fast** [replay the saved CRC experiment](../timed)
  separately with annotated delays. Each run reads 104 memory replies
  and checks all 8,920 SPI samples. The detectors must also report the
  two injected faults at the specified times. The independent audit
  checks the raw simulator log, path readback and exit status. Both
  runs must use the same netlist, parasitics, libraries and stimulus.
  The digital simulator has [limits](../timed/README.md). All three
  static timing corners remain mandatory.

### Which delays were simulated?

[The timing step](timing.sh) takes a restored work directory, the
absolute prefix of the downloaded artifacts, a corner (`slow` or
`fast`) and a fresh output directory. The [reader](reproduce_sta.py)
checks all three delay files against the archived digests when a
`-delays` artifact exists. A bad archive stops the run. For earlier
jobs without that artifact, repeat only post-route static timing
from the original extracted parasitics, physical database and
constraints. Start with no timing results. Check all six extrema
for exact equality, along with the zero violation counts. Record
the archived and reproduced file digests separately. An identical
slack alone does not establish byte for byte equality. A regenerated
file can pass only with a record of that new timing run. Each rerun
saves the actual annotated file as `corner.sdf.gz` and the two timing
states. The reader decompresses that file and checks its digest
against the simulator's report. On failure the script saves any
available diagnostic files without issuing a completion marker.
The separate `compile.log` records preparation and compiler diagnostics.
Warnings about unsupported timing checks during compilation are
distinct from simulator messages about delay annotation.

### Placement and acceptance

A hold pass takes its path reports, layout database and constraints
from the corresponding ordinary job. It records all original cell
positions and checks every modified pin. Early archives without the
three netlist headers require byte-identical reconstruction. Any
difference rejects reuse. Treat the result as a new layout and repeat
all final checks, even if the initial placement matches.

Use the minimum of all three setup slacks and independently the minimum
of all three hold slacks, with no rounding. The floor is +0.50 ns and
+0.15 ns, respectively. +0.30 ns hold is preferred. A successful set
needs three different placements from the same source. A positive
exploratory result below the floor still belongs in the notebook.
The physical checks cannot by themselves establish program correctness.

Reader tests create only temporary synthetic fixtures. They do not count
as results for silicon. Run them with Python 3.11 or later.

```sh
python3 -B -m pytest -q "$lab/layout"/check_*.py
```
