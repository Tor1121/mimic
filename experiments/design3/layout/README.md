# Which physical builds count?

**E1 is frozen as the lead. C2 is the fallback.** Every current
layout uses LibreLane **3.1.0.dev4** and its selected process revision
`89d42ee6d2fd9b50b86a1aada6fee6673c3e6008`. The first run is one
E1 placement at 49%. It must pass the custom steps, grid checks,
native IR report, antenna, extraction, LVS, the physical review
and all ten prechecks before more placements start.
The earlier [layout records](evidence) without a toolchain field are
**3.1.0rc1 results for historical comparison only**. Read those
archives with the tools at `819d9f57`. Do not use a database from
that release to start a dev4 repair.

The [adapter](dev4.py) works on the build copy. Before synthesis it
checks the old configuration, verifies the original stripe code and
replaces the check-only plugin with [one grid check](foundry.py).
The standard guide planner uses `block.getTech()` on dev4. The
previous accessor failed on the [first local run](routing/e1-49-avoid-error.log).
The [byte comparison](routing/e1-49-avoid.json) covers the entire
database after planning. The clock and RTL are unchanged. The
flow runs the following steps.

1. ExtendPowerStripes returns the straps to the SRAM. Mimic.CheckPowerGrid
   reads that database, checks both supplies and leaves the original
   SRAM master in place. Any Tcl command failure stops the step.
2. The original routing repair measures this chip and selects its
   changes. Keep the trial records separate from the final extraction.
3. OpenROAD.IRDropReport uses the timing step's output. The voltage
   report must cover both nets. Magic.SpiceExtraction uses the process
   LEF. Netgen compares the SPICE output to the circuit. Check both
   the raw report and the error counts.
4. Start with empty metrics and independently [repeat the grid
   check](grid.py) on the exact final database and constraints.
   [Read back the evidence](power.py) including hashes of the
   reports, supply inputs, step outputs, image and SRAM LEF.
5. On the [ordinary-spacing 49% pilot](https://github.com/Tor1121/mimic/actions/runs/51269938222),
   restore those exact files in two independent jobs. The physical
   check rereads the feedback, geometry and rule reports. Precheck
   uses the final GDS, LEF and netlist. This early review cannot
   qualify a layout for submission. That requires all twelve suites.

### Which timing setup reaches the sizing search?

The provisional route runs its own extraction and STA. On dev4
the standard log no longer includes the units, three library
commands or a resolved SDC. [The corner script](../../../verif/layout/corner.tcl)
in `92d4f51b` supplies them through `STA_EXTRA_CORNER_TCL_FILE`
on that timing step alone. The original sizing search still
rejects a missing command or a reference off by over 0.0002 ns.

The immutable index for E1 predates the fix. [build.sh](build.sh)
installs both plugin changes and both new files on every build
copy, including copies prepared for restoration or a hold pass.
Copying the entire plugin from the branch would remove the
candidate's SRAM guide step and hold reserve. Instead the staged
plugin must match the hash of the two hunks applied to that
candidate. Check `evidence/corner.json`, the two flow input
manifests and the staged files with `dev4.check_corner`.
The earlier independent reader remains available for evidence
from runs already in flight. New runs never combine the readers.

On the [saved C2 control](feedback_cases/c2-supply-control/corner.json)
the dev4 probe constructor recorded all five commands at each
corner. The three resolved SDCs were identical after the timestamp
header. The constraint writer prints the 20.833333 ns clock as
20.8333 ns. The original search replayed +1.356066 ns against
+1.356101 ns measured. The difference of 0.000035 ns passed the
existing tolerance. Both readers chose the same four edits. The
search predicted +1.571849 ns with those edits. No cells were
changed or routed in this control. Its purpose is to exercise
the reader. It gives no new timing result for E1.

Run these from the repository root after a fresh preparation.

```sh
python3 -B -m pytest -q verif/layout
(cd "$new/chip" && python3 -B -m pytest -q verif/layout)
(cd experiments/design3/layout && python3 -B -m pytest -q check_staged_corner.py check_corner_control.py)
```

To repeat the two checks on the pilot's downloaded results, use
the locally restored pilot record and the **two separate** result
directories. Each directory contains its own `results/` tree.
The [reader](pilot.py) reopens the compressed DEF, original feedback,
rule counts and precheck XML. It checks the SRAM map, matches the
two grid inputs, and identifies each precheck file by name and
hash, including the routed netlist renamed for precheck.

The chip has one unused input, `ena`. The original scorecard
requires exactly one disconnected pin and zero critical opens.
[The physical check](ports.py) reads all 45 terminals from the
matching final DEF, verifies their directions and checks that
the other 42 signals reach cells. The two supply nets have
separate grid checks. The pilot reader reopens the compressed
DEF to check the reported unused input by name.

```sh
python3 -B pilot.py "$work/evidence/verified.json" \
    "$review/result-d3-e1-49-physical" "$review/result-d3-e1-49-precheck"
python3 -B -m pytest -q check_pilot.py
```

The [test archives](check_pilot.py) use a small synthetic physical
review with [real extraction entries](feedback_cases). They exercise
the reader only and contribute no placement or timing numbers.

### Global routing at 49%

The [local measurements](routing) include the before and after
grid reports, actual placement inputs and router settings.
Keep the other densities on hold. The [local trials](grt.sh)
use the frozen E1 source, a single placement and the PDK selected
by dev4. Each changes exactly one resolved property. The individual
settings affect different parts of the run.

| Setting | GRT_OVERFLOW_ITERS | CTS_APPLY_NDR | First affected step |
| --- | ---: | --- | --- |
| Original pilot | 50 | half | Reference |
| iters5 | 5 | half | Global routing |
| iters10 | 10 | half | Global routing |
| ndr-none | 50 | none | Clock tree synthesis |

The half-tree setting gives part of the clock tree twice the
ordinary spacing. The global router can reduce its cost on some
nets and start another sequence of congestion iterations. The
[output DEFs](routing#what-did-the-router-relax) retain all 91
rule assignments in both short trials. The iteration limit applies
to each sequence. With `none`, the clock tree has to
be built again. Run that trial from the placed database before CTS.
Both of the shorter limits use exactly the same database and
constraints after CTS and timing repair.

There is a fourth, optional `original` measurement. If a hosted
timeout prevents the original measurement, start it from the
5-iteration trial's input to global routing, once that input
exists. At this boundary all the half-tree runs still have
identical clocks, netlists and constraints. The cap is first
read in the global routing script. Compare the complete handover
state, including the metrics, with the initial record, and
verify the actual `-apply_ndr` argument in the CTS command.
The two shorter caps cannot supply a default timing measurement.

The separate [signal layer diagnostic](routing#what-if-signals-can-use-metal1)
keeps ordinary clock spacing. It sets `RT_MIN_LAYER=Metal1` and
`RT_CLOCK_MIN_LAYER=Metal2`. The clock setting applies to
[non-leaf branches](routing#which-clocks-can-use-metal1).
Nets feeding register clocks can have Metal1 guides.
The build setting is `signal-m1`.
It is excluded from the four clock comparisons above. The grid
steps, kit, real SRAM LEF, 60 detailed routing iterations, 6
antenna repairs and final checks are unchanged.
The matching `signal-m1-logs` profile adds just
`DRT_SAVE_DRC_REPORT_ITERS=5`. It preserves the routing
budget while collecting evidence in case of a stop.

The [grouped start](routing#can-a-better-starting-point-help)
also keeps ordinary clock spacing but changes the placement.
Use a new directory for this 49% diagnostic. To inspect the
merged configuration and every added input before a layout, run

```sh
PREPARE_ONLY=1 bash build.sh "$new" "$tools" 49 e1 original groups8
python3 -B grt_profile.py read "$new/evidence/config_merged.json"
python3 -B -m pytest -q check_bands.py check_seeded_flow.py
```

For the full flow, omit `PREPARE_ONLY=1` and start fresh.
`Mimic.SeedGroups` follows `Odb.ApplyDEFTemplate`. It writes
initial coordinates for all 31,552 movable cells and checks
that removing just those coordinates recovers the incoming
DEF exactly. The native global placement step uses
`PL_SKIP_INITIAL_PLACEMENT=true` to start there. Global
placement with timing and congestion feedback, legalization,
clock insertion and routing follow. Keep signals on Metal2–4.
`DRT_SAVE_DRC_REPORT_ITERS=5` asks for interim diagnostics.
The budget stays at 60 iterations. The [power and step
reader](power.py) verifies both handovers, the seed receipt
and the arguments the native placer actually used.

Use `groups8-m1` for the same eight groups with Metal1 available
from placement. The separate `groups8-m1-s7` and `groups8-m1-s8`
profiles set only the clock sink group size on top of this.
Both keep the library fanout limit. See the [measurements of
the clock loads](routing#how-many-loads-can-a-clock-drive).

The following commands use a new work directory. They stop after
the indicated steps so the three measurements can share inputs.
All the checks stay in the configuration. The run through detailed
placement includes ExtendPowerStripes and Mimic.CheckPowerGrid.
The script leaves every diagnostic run in its own directory.

```sh
export PDK_ROOT="$kit"   # Installed with install_pdk.sh
PREPARE_ONLY=1 bash build.sh "$work" "$tools" 49 e1
for setting in base ndr-none iters5 iters10
do
    bash grt.sh "$work" "$setting" || break
done
python3 -B grt_read.py "$work"
python3 -B -m pytest -q check_grt_profiles.py
```

To include a separate local reference, run
`bash grt.sh "$work" original` and select it explicitly with
`python3 -B grt_read.py "$work" ndr-none original`. The default
list is the three trials requested above.

The [reader](grt_read.py) records the router's elapsed time, the
full step wall time and CPU time. It reads the final layer table
once, distinguishing the worst horizontal and vertical overflow
from the total across the layer. Spare capacity elsewhere cannot
clear a local bottleneck. The reader also checks the input
databases, exact command and number of iterations per sequence.
An overflow here is a global routing estimate. Signoff requires
the final detailed route, extraction and checks.

In this design, the timing repair step after global routing is
enabled. In dev4 that step calls `global_route` once to estimate
the delays for timing repair, then once more after legalizing
the changed cells. The archive reader reports each of those
calls separately. Add the three router times to estimate the
time inside the router. The total flow already includes all three.
Use the full job clock to judge the six-hour limit.

With a complete set of reports from a full build, read the time
and overflow again on the hosted runner. Compare only extracted
static timing from the two 49% E1 builds.

```sh
python3 -B grt_read.py --archive "$ordinary_spacing_reports"
python3 -B clock_compare.py "$ordinary_spacing_reports" --default "$default_reports"
python3 -B -m pytest -q check_clock_compare.py
```

The [comparison](clock_compare.py) reads the clocked paths at
each process corner after detailed routing and RC extraction.
The signed setup and hold skews include clock uncertainty and
the adjustment for a shared clock path. The individual terms
are in the skew reports. Subtract half-tree results from ordinary
spacing results. A more negative hold skew is worse. Slacks are
compared independently, with larger values better for both.
Read `limiting` for the smallest setup slack, smallest hold
slack, largest setup skew and smallest hold skew over the three
corners. It lists every corner tied at each extreme.
`worst_none_minus_half_ns` subtracts the separately chosen
extremes. Use `none_minus_half_ns` for changes within a corner.
The pair of clock pins producing the worst skew can also change.
`same_reported_clock_pins` compares printed names and transitions.
It cannot establish that a renamed pin is electrically equivalent.

In a [control before placement](routing/e1-49-skew-control.json)
the aggregate skew values matched the fast corner while the slow
corner was worse for both setup and hold. All six named corner
metrics matched their corresponding reports within half a unit
of the last printed digit. Use the named corners even when an
overall entry is present. This control supplies no routed data.
The [original pilot](routing#hosted-default-at-the-same-49-request)
stopped in timing repair. There is no extracted reference from it.
The [ordinary pilot](routing#hosted-ordinary-spacing-at-49)
finished all three global routes in 26 min 30 s and timed out
during the repair probe's detailed route. No clock comparison
can use the pre-route slack in those reports.

The [placement archive](placement.py) stores the ten input files
from the transition between detailed placement and CTS. These are
the database, DEF, both netlists, SDC, two headers and three
pre-route SDFs. The reader checks equality of the two states and
hashes every file before and after archiving. The report ZIP
independently records the database, netlist and SDC hashes. Use
the placement and reports from the **same job**. Reading back
the archive does not require access to the runner's filesystem.

```sh
python3 -B placement.py "$work" "$saved"       # On the runner after collect.py
python3 -B placement.py "$reports" "$saved" --verify
python3 -B -m pytest -q check_placement.py
```

To continue an individual local measurement, run
`bash grt_finish.sh "$work" ndr-none` after the first route.
It resumes at the first antenna check and runs the remaining
Classic steps, repeats the grid check on the final database and
checks the supply stripes and extraction feedback. Use
`python3 -B clock_local.py "$work" ndr-none --finished` to read
the result. To obtain a local comparison, continue `original`
the same way, then add `--default` to the reader. Without
`--finished` it can recover an extracted measurement when a
later step stops. It requires a continuous sequence of states
starting at global routing. A local measurement cannot certify a
hosted layout or substitute for its precheck.

There are **two detailed routes**. The first, inside
`Project.RepairRouting`, supplies extracted delays for choosing
repairs. To diagnose it locally, use
`python3 -B clock_local.py "$work" ndr-none --probe`. The step saves
`trial-metrics.json` and discards its temporary reports. The reader
requires the routed wire length, DRC count and all 12 signed
measurements in the three named corners. Metrics alone leave the
clock pins unknown. With `--default` the reference must be at the same stage.
These results can show what triggered a repair. Only the second
route has the final timing, skew reports and physical checks.

To keep the first route's pin pairs as well, start this one-time
read while its detailed router is running. Run it on Linux inside
the same container, with the same access as the build. Use
`original` in place of `ndr-none` for the default route.

```sh
python3 -B probe_reports.py "$work"/chip/runs/ndr-none-post/*-project-repairrouting
python3 -B clock_local.py "$work" ndr-none --probe --reports
```

The first command blocks until the step saves its temporary
snapshot. It copies 18 state files and 12 reports to a sibling
directory named `ndr-none-post.probe`. It makes no changes in
the flow. The second command checks the nine handovers from
the SRAM guides through extraction and timing. It requires
the same metrics as the retained file and checks each setup
and hold report and both signed skew calculations per corner.
It cannot supply final timing. Repeat the read for both trials
before adding `--default` to this command.

For the same local probe, start [probe_wires.py](probe_wires.py)
beside the first command, while detailed routing is active.
It keeps the DEF, nominal SPEF and the minimum and maximum
path reports at all three corners in a separate directory
ending in `.wires`. Both readers wait for the snapshot and
leave the flow's inputs, outputs and cleanup unchanged.

```sh
python3 -B probe_wires.py "$work"/chip/runs/ndr-none-post/*-project-repairrouting
python3 -B probe_wires.py "$work"/chip/runs/ndr-none-post/*-project-repairrouting --read
```

Use the second command once both captures have finished.
It verifies all eight files, compares the timing input to
the separate `.probe` record and checks extracted connectivity
on each net. Use [connections.py](connections.py) again for
the final route. An intermediate result cannot establish LVS
or qualify the layout.

For a stopped pilot, the reports and diagnostics are separate
ZIPs. Supply [the diagnostic reader](partial_grt.py) a two-row
[archive manifest](../checks/archives.py) with the exact job's
`d3-e1-49-reports` and `d3-e1-49-diagnostics` names as both
`name` and `folder`. Use `--cache` for the ZIP directory or
`--fetch` to download them by ID. It checks the run, revision,
hashes and both copies of the flow log. The iteration list counts
starts, so a final marker `37/50` means iteration 37 began.
An interrupted call has no final router time or overflow.

```sh
python3 -B partial_grt.py "$manifest" --cache "$cache"
python3 -B -m pytest -q check_partial_grt.py
```

On a host with limited disk, `GRT_CONTAINER` can name a running
diagnostic container with the same dev4 tools and mounts. The
normal full build always uses the pinned official image. Supply
the setting as the sixth argument of [build.sh](build.sh), e.g.
`bash build.sh "$fresh" "$tools" 49 e1 original ndr-none`.
The [restore](unpack.sh) and [hold](delay.sh) scripts read the
choice from the original merged input. The default stays unchanged
for archived layouts. The full run has to meet the time limit and
the setup and hold thresholds with all checks before a setting
can be recommended.

### Read back separate job archives

Use [read_jobs.py](read_jobs.py) with one manifest in
[archive format](../checks/archives.py). Each folder name must
equal its result artifact name. Use the original ZIPs, or
`--fetch` while they remain available. The two pilot jobs can
belong to an earlier workflow run than the other ten. Each result
must contain the same verified layout, the whole intended plan
and a completion marker for that job alone.

```sh
python3 -B read_jobs.py "$pilot" --cache "$zips" --pilot-only --verified "$work/evidence/verified.json"
python3 -B read_jobs.py "$complete" --cache "$zips" > "$out/certificate.json"
python3 -B -m pytest -q check_read_jobs.py
```

The first command checks only the two pilot archives and cannot
issue a certificate. The second requires all twelve checks. For
a held route, both the new placement record and its original
must match. The three-density decision is separate.

### What did one hardware change cost?

To compare placements with limited disk space, [reopen](reopen.py)
one ordinary dev4 start at a time. Pass the directory of the
pinned support checkout, the parent of `ihp-sg13cmos5l` in the dev4 kit
and one or two manifests. Each manifest is a list in the
[archive reader's format](../checks/archives.py). Use the workflow
artifact name as the folder for the reports, paths, physical
and database ZIPs. Supply those four original ZIPs per placement
in the cache, named after the artifact with `.zip` appended, or
use `--fetch` while the archives are available. The checkout
needs full Git history, the support tools' Python dependencies
and KLayout's Python module.

```sh
# In experiments/design3/layout, with inputs from the same density.
python3 -B reopen.py "$tools" "$PDK_ROOT" "$earlier" "$later" --cache "$zips" > pair.json
python3 -B -m pytest -q check_reopen.py check_change.py ../checks/check_archives.py
```

Each temporary clone uses only the local object store. Its build
stops after preparation. The reader regenerates the route notebook
entry, restores the canonical views, checks both supplies and
every extraction marker, and compares the SRAM metal and stripes
to the chip's own GDS. The result includes the six min/max path
audits and the inputs to the paired comparison. It never issues a
qualification. In particular, it cannot stand in for the two
timed simulations or the independent precheck.

[The paired reader](change.py) accepts B2 followed by C2 for the
fair page arbiter, or C2 followed by E1 for the measured PIO changes.
Use the paths to two independently restored `trial` directories.

```sh
python3 -B change.py "$b2/trial" "$c2/trial"
python3 -B change.py "$c2/trial" "$e1/trial"
python3 -B -m pytest -q check_change.py check_ports.py
```

Each pair needs the same requested and actual starting density.
The reader checks the ordinary dev4 builds with their original
route repairs, before any extra hold pass. It reopens the six final
views, feedback, power reports and corner measurements, compares
the entire resolved configuration and checks every Verilog input
against its staged index. Only the expected source files may differ.
It reports the second result minus the first for all three corners,
rail drops, cell counts, area and wire. Replacing a small block
can also move unrelated cells. These are whole-chip comparisons.
The [isolated store map](../fair#area-and-timing-before-layout)
specifically times paths into the grant registers.

### Which paths would get more hold margin?

[The path reader](hold_paths.py) compares each corner's two
reports with the post-route summary and checks both sets of
1,000 endpoints. It records the full range of printed slacks
for each path group. Slacks can decrease even within one group.
A pin missing from a report has no individual measurement there.

It reproduces the original selection using fast hold and slow
setup, then repeats with each pin's worst printed value across
all corners. It never writes a file to the design or starts a
layout. For a completed hold attempt, point `repair` to the
second route's evidence. Omit `--selection` to inspect an ordinary
route before launching a repair.

```sh
python3 -B hold_paths.py "$record" "$paths" --selection "$repair"
```

The [historical control](hold-history.json) uses `--historical`,
`evidence/c2-40.json`, `d3-c2-40-paths` from run 51035967233 and
the selection from `held-d3-c2-40-reports` in run 51099195898.
It reproduced 98 choices on the original 3.1.0rc1 placement.
Neither the planned cells nor the incomplete second route count
as a completed layout.

### Did the extra hold margin cost setup time?

A separate 355 ps trial on the same C2 placement started before
the tool change. The [extracted results](hold-355-rc1.json) are
**historical, 3.1.0rc1 only, through post-route timing**.

| C2, 48% start, rc1 | Original | 355 ps trial | Change |
| --- | ---: | ---: | ---: |
| Worst setup, ns | +1.355931 | +1.354101 | −0.001830 |
| Worst hold, ns | +0.184763 | +0.352344 | +0.167581 |
| Standard cells | 43,851 | 43,977 | +126 |
| Standard-cell area, µm² | 642,590 | 644,435 | +1,845 |
| Wire, µm | 3,206,223 | 3,208,640 | +2,417 |

The original slow setup limit stayed at `_52100_/D`. That pin
received no delay cell. Elsewhere setup slack dropped by
134–277 ps at all 34 selected pins that appeared in both
slow setup lists. This makes it important to check the individual
setup path before adding delay.

| Cell | Added | Pins served | Fast hold paths in both lists | Hold gain, ps |
| --- | ---: | ---: | ---: | ---: |
| Short | 101 | 127 | 127 | 72–141 |
| Medium | 16 | 22 | 22 | 108–157 |
| Long | 9 | 9 | 7 | 236–247 |

All 156 measurable gains were positive. Two remaining pins had no
second individual fast hold measurement. The new worst hold path
ends at `_51560_/D`, outside the selection. Among 1,836 matched
unselected pins, **991 lost hold slack**, up to 21.577 ps. The
`unchanged` group in the data means no inserted cell at that pin.
A neighboring routing change can still affect its timing.

[reserve_result.py](reserve_result.py) reads the two sets of six
path lists, each with 1,000 clock and 1,000 asynchronous endpoints,
and checks the original seven input files and all selected sinks.
The original DEF and netlist check matched 43,753 cell placements
and connections after collapsing only the delay cells. That count
excludes antenna diodes, fillers and decoupling cells. All 21
routing, antenna and corner error counts in this report were zero.
No IR drop, extraction, LVS or precheck result follows from this
comparison. To inspect a retained local repair, pass its original
record, original path archive directory, restored original's
verified report and the second working directory.

```sh
python3 -B reserve_result.py "$record" "$paths" "$base/evidence/verified.json" "$second"
python3 -B check_reserve_result.py
```

### What counts as a safe overlap?

The dev4 build sets `ERROR_ON_ILLEGAL_OVERLAPS` to **false**. Magic
sees the outline of the memory. A stripe can cross an obstruction
in that outline even where the GDS has no metal. Keep every marker.
The mandatory replacement is the original
[`macro_supply.py overlaps`](../../../verif/layout/macro_supply.py)
on the final DEF and the extraction step's own `feedback.txt`.
That command must succeed. The raw count must agree in the
extraction, checker and final metrics and with the number read.
There is no exemption for a particular count or coordinate.

Only the Metal4 obstruction message can pass. Each rectangle must
be completely inside the SRAM and a supply stripe, and clear of all
real Metal4. The [feedback reader](macro_feedback.py) repeats the
contact test in integer nanometres, so touching a column at its
edge also fails. It checks the original tool, map, LEF and GDS
identities. A missing, malformed, truncated or unrelated report
fails. Reopening the archive repeats the check, as does the
physical suite. Its compressed DEF and feedback are checked again
when certifying all the suites together. The original marker count
stays visible in the final report.

The step list, antenna checks and repair, grid checks, IR report,
LVS and ten-part precheck are unchanged. To run the local controls
without starting a layout, use
`python3 -B -m pytest -q layout/check_feedback_gate.py` from
`experiments/design3`. The old strict-zero reader remains for
records created with the automatic stop enabled.

In [a new extraction of the archived C2 DEF](feedback_cases#fresh-extraction-of-the-archived-c2-def),
Magic wrote 12 entries. The required command counted nine clear
stretches. The closest box was 260 nm from the SRAM's actual
Metal4. This was an independent rehearsal on an old layout.
Each new route must establish its own result.

The [22 geometry cases](feedback_cases) include a mix of legitimate
stripe crossings and single bad entries. The [certificate
tests](check_geometry_reports.py) reread the physical evidence
including the actual DEF and guard against an extra command
hidden on the same line.

The SHA-256 of the original SRAM LEF is
`a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a`.
It is the same file in the two process revisions. The image and
four process archive digests identify the kit. A LEF digest alone
cannot tell the releases apart. Keep all four downloads with the kit.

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
bash "$lab/layout/build.sh" "$work/route" "$tools" 49 e1
bash "$lab/layout/grid.sh" "$work/route"
python3 -B "$lab/layout/collect.py" "$work/route"
python3 -B "$lab/layout/dev4.py" verify "$work/route"
```

The current layout target is E1 with C2 as the fallback. All 16
timing comparisons on the board favour C2's one-clock offset. No
further same-clock D2 layouts are planned. The [49% D2](evidence/d2-49.json)
and [D1 guide trials](evidence/d1-49-preserve.json) were interrupted.

The workflow runs collection after failure too. A pre-routing estimate
or a stopped job is never a signoff result. An earlier rc1 experiment
used `49 d1 preserve` to leave sensitive guides intact. That experiment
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
The historical rc1 set used the three original C2 layouts from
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

Both commands require dev4 by default. To audit already completed
rc1 archives use `--historical` on **both** commands. Such an audit
cannot qualify a layout or seed a dev4 hold pass. Mixed versions fail
in either mode. The [earlier C2 check](https://github.com/Tor1121/mimic/actions/runs/51145561890)
would have repeated the old grid check, so the entire queued batch was
cancelled. The twelve checks per layout apply to the fresh dev4 runs.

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
  all 5,724 (C2), 5,726 (D2) or 5,742 (E1 target) state elements for unknowns in the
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

### Did every signal reach the right pins in the GDS?

The [pin comparison](pin_graph.py) runs the unmodified signal
extractor from `fd01b0dc` against the GDS and routed netlist.
It then locates each GDS instance in the DEF by master, origin
and orientation using both original LEFs. For every connected
net it compares the complete set of named terminals. This catches
two pins exchanged between equal loads, even when all the totals
still match. The extraction follows four layers of metal and three
layers of vias. It abstracts the SRAM to its pins. Keep the
independent supply checks, native LVS, precheck and overlap review.

[The historical C2 control](rc1-c2-40-pin-graph.json) uses
3.1.0rc1, requested 40% and started at 48%. All 104,229
instances matched in placement, including fillers. There were
43,771 connected nets with 144,529 pins, 15 isolated outputs on
clock loads and the unused `ena` input. A second extraction gave
the same digest. Connecting clock to reset on Metal4 on a copy
merged two nets into one. Both comparisons rejected the copy.

The reader checks the extractor and LEF digests before use. Point
`physical` at one job's unmodified `final` directory or its
physical archive, with `def`, `gds` and `nl` subdirectories.
Use the matching PDK root. These commands use the indicated Git
object, Python 3.11, KLayout 0.30.14 and igraph 0.11.9.

```sh
git show fd01b0dcca461faef4a9bb6bd17040d8c9d89762:verif/final/layout.py > "$work/layout.py"
python3 -B pin_graph.py "$physical" "$work/layout.py" "$PDK_ROOT"
python3 -B -m pytest -q check_pin_graph.py
```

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
