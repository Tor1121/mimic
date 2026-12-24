# Can C2 keep a complete two-way exchange?

## December 22, 2026 · UTC

**Only LibreLane 3.1.0.dev4 can qualify.** The first dev4 compatibility
run is in progress. The earlier rc1 run may finish for comparison.
Keep timing for each flow in its own section. Never combine the two
versions in one measurement or use an rc1 checkpoint for a dev4 layout.
See [the dev4 run](#2142--dev4-compatibility-run) and
[the current overlap rule](#22352240--dev4-extraction-feedback).

**The extra capacity earns a layout trial. Submission remains open.**
A service technician reading a device after an exchange needs both frames
even if the sender has disconnected. The host can set up the job and
leave. The later reader has no copy of the request or reply, no saved
wire trace and no way to ask either peer to repeat a frame.

### 16:07–16:09 · Before layout

* The first fetch was blocked. The retry filled only FETCH_HEAD. I used
  its two objects for the local tracking ref at `08a804d` and the local
  candidate tag at `03cca9e`. The [handover](../experiments/design2/HANDOVER.md),
  [earlier trial](codex-experiment-2.md#two-frame-buffers),
  [C2 notebook](codex-experiment-3.md) and [store study](store-study.md)
  are in the base. I used `21c88f7:docs/memory-waiver.md` from origin/main
  because the file is absent on this branch.
* The original store patch did not apply directly. A three-way application
  left three conflicts. I combined the two register tables and retained
  C2's page policy and bus slot while decoding STORE_BANK at 0x66. Bits
  0 through 3 select host, send, receive/lookup and pages. Reset selects
  the low half for all four. The port remains shared. The initial
  [patch](../experiments/double_store/banks.patch) includes the earlier
  bank tests. No existing test changed. The wide stage before the dev4 flow patch reproduced the
  complete tree `e8fb40589b9d9ffc04552739a46baf6fb07f75fb` and the RTL
  tree is `3a6105aa4ca2ef223de93bb525fdba78f3944a97`.
* The first recorder launch preceded the end of compilation and found no
  executable. After both builds the [capture](../experiments/double_store/check_capture.py)
  ran on the model and each recording matched RTL. Same 48 MHz paired
  program, 1,514 bytes each way before FCS, independent payloads, one
  release, then 62,000 clocks without host access. Both sent the exact
  outgoing bytes and delivered the incoming bytes with a good CRC.

| Circuit | Replay clocks | Changed words in the outgoing record after reception |
| --- | ---: | ---: |
| [C2](../experiments/double_store/results/c2.tsv) | 67,035 | 500 of 763 |
| [C2 with RX in bank 1](../experiments/double_store/results/wide.tsv) | 67,044 | 0 of 763 |

The [overlap program](../experiments/design2/paired) already solves
simultaneous transmission and reception. **Retention** changes the
answer. The two independent 1,500-byte payloads alone require 24,000 bits
in the worst case. Even granting software every one of the 5,724 external
state bits counted on the C2 request-40 netlist and all 16,384 SRAM bits
gives only 22,108 bits. Allow even an extra 16 bits for the SRAM output
and the deficit is still 1,876 bits. At a fixed readout time two different
exchanges must yield the same state. Compression cannot guarantee recovery.
The seeds reproduce this example only. The job accepts arbitrary payloads.

### 16:09 onward · First physical trial (rc1, historical)

The first configuration attempt could not write its default cache.
Using the installed cache succeeded. At 16:10 I started a full offline
build from the staged archive in `/workspace/ds-first`, run `wokwi`,
container `double-store-first`. Support revision `a329b99`, kit
`e73adb4`, image `262e41929dc9`, 20.833333 ns, 40% requested.
The previous 16 diodes belong to a different circuit. This trial must
finish its own antenna repair and extraction.

Require final setup and hold, clean routing and antenna reports, both
rails connected and measured, final grid and real stripe geometry,
zero unaccounted overlaps and matching LVS. Require completed whole-chip DRC,
every reported box inside this instance using the wide map and final
DEF, no Metal4 rule, and full precheck including the foundry deck
without suppression polygons. Only after clean results try three
distinct actual densities with the extra hold pass. Each needs at
least +0.50 ns setup and +0.15 ns hold, targeting +0.30 ns hold.
Changed-line faults and all-software comparison against C2 follow that gate.

### Repeat the simulation

Run from this checkout with the simulation tools on PATH.

```sh
set -e
d=experiments/double_store
work=$(mktemp -d)
python3 -B experiments/design3/stage.py --variant c2 "$work/c2"
bash "$d/stage.sh" "$work/wide"
make -C "$work/c2/verif/replay"
make -C "$work/wide/verif/replay"
REPLAY_LOG="$work/c2.tsv" bash "$d/capture.sh" "$work/c2" 0
REPLAY_LOG="$work/wide.tsv" bash "$d/capture.sh" "$work/wide" 1
```

### 16:13–16:16 · Placement and first grid check (rc1, historical)

* Pushed the comparison and opened draft #166. The [first grid record](../experiments/double_store/results/early-grid.txt)
  identifies the input DEF and log. Synthesis saw one wide macro and 2,963
  latches. Both supply nets failed the initial grid check at step 21,
  before stripes reached the memory. Step 22 added 19 stripes per rail.
  Checking that DEF against the wide map found 38 stripes on the correct
  columns, with 17 stretches crossing empty space. The map traces the
  connections inside the macro through the four metal layers and vias.
* Step 23 removed 32 empty pieces from the Metal4 obstruction for the
  grid check, connected all shapes on both rails, reported zero errors
  and restored the foundry master. The additional gap controls are
  running on temporary copies. This is an early grid result only.
* Step 30 started at 51% for a 40% request. The later 69.16% at minimum
  estimated congestion is part of that same placement.
* The installed reader was version 0.29.12. The precheck calls for
  0.30.8 or newer within 0.30. A first download was blocked. A retry
  installed 0.30.14 separately under `/workspace/ds-py`, matching the
  offline image. The checker imports and prints help. Running the
  physical reader before the final DEF exists refuses the missing input.

### 16:23 · All 32 gap checks passed (rc1, historical)

The [gap audit](../experiments/double_store/gaps.py) regenerated the wide
supply map from the build kit and matched the stored map exactly. It
intersected the recursive Metal4 drawing layer (50/0) with both the
entire gap between each pair of pins and the corresponding cut including
the extra side clearance. [All 32 intersections were empty](../experiments/double_store/results/gaps.txt).
For each gap I added a 100 by 100 database-unit square to a temporary
GDS, read it back, regenerated its map and required the trim to reject
that metal. All 32 separate controls failed for that reason. The last
line records the original LEF and GDS digests. This tests the SRAM's
own Metal4 before the chip's supply stripes cross it.

The ordinary post-clock-tree repair inserted 4,664 hold buffers.
Global routing reached extra iterations and relaxed the nondefault
routing rule on eight clock nets to reduce congestion. The later
extra hold pass remains gated on the full first layout.

### 16:32–16:34 · First antenna repair on global routes (rc1, historical)

Clock settings were `CTS_APPLY_NDR=half` and `GRT_OVERFLOW_ITERS=50`.

The original offline build was still running. No restart. Step 41
relaxed the nondefault rule on a ninth clock net and finished with
17,316 units of congestion, 16,056 on Metal3. These are estimates of
local demand above routing capacity. The detailed router has yet to
measure shorts or spacing violations.

The [global routing and antenna record](../experiments/double_store/results/global-antenna.txt)
shows 29 violating nets and 29 pins in step 42. After three jumpers
the repair still saw 27 violations. It inserted 32 diodes, which I
also counted in the resulting DEF. A separate check in step 44 found
zero violating nets and zero pins. That DEF still passed the wide
supply map check with 38 stripes and 17 empty crossings. Step 45
started timing repair. Repeat the antenna and supply checks after
detailed routing.

The repair step discards its temporary route when it exits. I started
[a report keeper](../experiments/double_store/retain_probe.py) inside
the same container to retain its temporary text reports and logs in
`provisional-reports/`. A scratch check preserved a later log append
and skipped the database. Treat these files as diagnostics only.

### 18:34 · First provisional detailed route (rc1, historical)

Step 45 inserted 599 hold buffers. The [route inputs](../experiments/double_store/results/probe-input.txt)
record the five saved views and the database after the guide change.
The state leaving step 46 matched both step 47's input and its guide
input. The guide output matched the temporary router's input. The
planner diverted 57 nets around memory and moved one short link.
Step 46 measured only the typical corner. Its slow and fast fields
still held the numbers from step 12, before placement.

The original container continues. The first three completed rounds
reported 73,355, 38,093 and 34,207 violations. At round 2 Metal2 had
17,819 shorts, 10,332 spacing errors and one minimum-area error.
Round 3 was still running. These provisional counts cannot determine
the final antenna or design-rule result.

The step 45 DEF passed the supply check again. I ran the new
[waiver controls](../experiments/double_store/waiver_controls.py) on
that DEF using synthetic marker reports. The checker accepted a box
ending at the wide macro's top right corner (420.00, 340.24) µm.
It rejected a 1 nm crossing at each edge, a wholly external box,
both Metal4 and M4 rules inside, a wrong count and an empty report.
The final reader repeats these controls on the final DEF before
checking the actual whole-chip report. That report is still pending.

### 20:34 · Signal pins during the provisional route (rc1, historical)

The original run is active. All ten recorded input digests still
match. Violations fell to 771 at round 16, rose to 2,451 at round
17 and fell to 630 at round 22. That last completed round had
524 shorts and 106 spacing errors. Round 23 is in progress.

The router warned that 88 SRAM signal pins have no pin on the
routing grid. The [pin check](../experiments/double_store/pin_grid.py)
used the kit LEF and GDS with the step 45 placement. All 190 signal
rectangles are covered by the macro's own Metal2. Each signal pin
appears once in the DEF connections. With vertical tracks every
0.48 µm, 102 rectangles contain a track centreline, counting their
edges. The [other 88](../experiments/double_store/results/pin-grid.txt)
match the warning list pin for pin. This explains the warnings.
Actual contact still depends on the routed geometry and LVS.

From the build root, with the kit root and layout bindings set, run
`python3 -B "$lab/double_store/pin_grid.py" runs/wokwi/45*/*.def runs/wokwi/warning.log`
with the build root on PYTHONPATH. The check rejected a copy missing
the DIN bit 16 warning and a separate copy of the DEF naming DIN bit
15 in place of bit 16.

### 21:35 · Change of flow

The guidance for the new run is to use the original LEF everywhere.
On the newer tool the memory obstruction could be mistaken for metal
(PSM-0043 and PSM-0069). No layout was queued locally. The existing
rc1 container was running and was left alone. At round 40 it still
had 231 provisional violations. Its earlier grid check used the
temporary outline and is historical only. The scheduled follow-up
now keeps the two flows separate.

### 21:42 · dev4 compatibility run

**Run only this layout until the custom steps, power grid, IR drop and
LVS have passed.** Keep the original log and report the exact error
of a failing step before launching another layout. The staged
[flow change](../experiments/double_store/dev4.patch) follows
the bank patch and changes no RTL or tests. The new tree is
`ab638ffdec9e2982a97d9d61d14f62f0d03702e5`. A second staging matched.

* The pinned image is `3.1.0.dev4`, digest
  `sha256:af2405f5d48d8fe14d406ecce913811177a95e365e3b625859677307cace2469`.
  The first version probe stopped before running the tools when the
  container driver copied the filesystem and reported
  `no space left on device`. I removed the unused download. After the
  sandbox blocked the first network request I fetched the two layers
  by digest, verified the manifest, config and both compressed layers,
  and mounted the unpacked tool store read-only with the small upper
  layer and the same image environment. The upper layer's duplicate
  package files were already in the store. The version probe then
  reported dev4, tool revision `dcf36133`, and all three plugins loaded.
* The image's own `pdk_hashes.yaml` selects
  `89d42ee6d2fd9b50b86a1aada6fee6673c3e6008`. Retried the blocked kit
  download and saved [all four archive digests](../experiments/double_store/dev4-pdk.sha256).
  The SRAM LEF and GDS digests match the supply map. The new
  [read-only audit](../experiments/double_store/gaps.py) found
  [32 empty gaps and 32 rejected GDS controls](../experiments/double_store/results/dev4-gaps.txt).
  It does not generate a second LEF.
* Started `/workspace/ds-dev4-first` at 21:42 UTC with a fresh index,
  the same 40% request and 20.833333 ns clock. The container is
  `ds-dev4-first`. The resolved configuration inserts
  `Project.ExtendPowerStripes`, `Mimic.CheckPowerGrid` and
  `Project.RepairRouting`. It enables the standard IR report, Magic
  extraction, DRC and LVS. The grid script now propagates a failed
  command. The [reader](../experiments/double_store/dev4.py) rejected
  the earlier run with `ValueError: Expected a dev4 layout`.

### Reproduce and audit dev4

Use a full checkout, the support checkout at `a329b99` and the
pinned image above. The default launcher expects the image by digest.
For a new installation use `bash "$d/install_dev4_pdk.sh" "$parent"`
and set PDK_ROOT to the resulting revision directory. On this machine
the kit and tool store already exist. The current environment is

```sh
lab=/workspace/mimic/experiments
d="$lab/double_store"
export DEV4_STORE_ROOT=/workspace/ds-dev4-tools
export PDK_ROOT="$DEV4_STORE_ROOT/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008"
L=/workspace/mimic-tools/layout
export HOME="$L/home" PATH="$L/tt-env/bin:$PATH" PYTHONPATH=/workspace/ds-py
```

The launch command was `bash "$d/build.sh" /workspace/ds-dev4-first "$L/tt" 40`.
Use fresh paths for subsequent attempts. Read `flow.log`, `exit.code`
and the step logs in `runs/wokwi`. Reports in `provisional-reports`
are diagnostic. From the build directory run these commands when the
corresponding views exist.

```sh
set -e
PYTHONPATH=".:$PYTHONPATH" python3 -B "$d/gaps.py"
python3 -B "$d/dev4.py" early
python3 -B "$d/dev4.py" overlaps
python3 -B "$d/dev4.py" final
python3 -B "$lab/design2/corners.py" runs/wokwi
PYTHONPATH=".:$PYTHONPATH" python3 -B "$d/physical.py"
bash "$d/grid.sh"
bash "$d/precheck.sh" checks
```

Review the actual reports including both rails, setup and hold at
every corner, the final recheck with empty counters, extraction
feedback, the original LEF paths, every rule box and the full deck.
Do not infer completion from configuration alone.

### 21:46 · dev4 early power grid passed

The [step record](../experiments/double_store/results/dev4-early-grid.txt)
contains the LEF path, original log hashes and counts. Before the
stripes were extended, step 21 logged both of these errors.

```text
[ERROR PSM-0069] Check connectivity failed on VPWR.
[ERROR PSM-0069] Check connectivity failed on VGND.
```

Step 22 replaced ten tile stripes per rail with 19 stripes on the
memory tracks. Step 23, `Mimic.CheckPowerGrid`, read exactly the state
that step 22 produced and the unmodified kit LEF. Both reports were
empty of findings. The log explicitly says all shapes are connected
on VPWR and VGND. Counts are zero on each net and in total.
The independent DEF check found 38 stripes and 17 stretches over
empty space. Placement started at 51% for the 40% request.

The first dev4 layout is still in progress. Routing repair, IR drop,
extraction, LVS, the final grid recheck, timing and DRC are open.
No other dev4 layout has been launched.

### 22:33 · dev4 after clock-tree synthesis

The [placement and grid record](../experiments/double_store/results/dev4-post-cts.txt)
shows a 51% start and 71.99% at the lowest estimated congestion in
that same placement. The ordinary clock-tree repair inserted 4,908
hold buffers. All seven early grid digests still match. Step 40's
output and step 41's input are byte-identical.

The DEF entering global routing still has 38 stripes on the memory
columns and 17 stretches over empty space. All nine synthetic marker
controls were rejected and the interior box was accepted. The dev4
reader verified the original LEF and version through the current
step. Global routing is still working on congestion. No new run.

### 22:35–22:40 · dev4 extraction feedback

The updated rule permits a Magic blockage overlap only on one supply
stripe inside the SRAM where the GDS has no Metal4. Every dev4 layout
must pass `verif/layout/macro_supply.py overlaps` with its own final
DEF, extraction feedback and wide supply map. The unmodified LEF,
stripe extension, grid check, IR report, stock extraction, LVS,
antenna, whole-chip DRC and full precheck stay in place.

* The first staged change gave tree `200eabf7`. The only change to
  the merged layout configuration is `ERROR_ON_ILLEGAL_OVERLAPS: false`.
  The raw metric is retained. The [reader](../experiments/double_store/dev4.py)
  requires the extraction DEF to match the final DEF byte for byte,
  runs the checker on that extraction's feedback and compares the
  number of entries read with both the extraction and final metrics.
  The build records the flow and overlap exit codes separately.
  Either failure fails the build. Final grid and precheck also require
  a successful feedback check.
* Synthetic feedback on the pilot's step 39 DEF rejected all four
  specified faults. An extra control ending at the metal boundary
  exposed a rounding error. The mirrored edge landed at
  294.77499999999996 µm and the box began at 294.775 µm. The checker
  accepted exact contact. The [staged fix](../experiments/double_store/dev4.patch)
  uses the same 0.000001 µm tolerance as containment to reject contact.
  The corrected tree is `b88db344cb8ee1c186a50ec47a09b3526548425d`.
  [All controls](../experiments/double_store/results/dev4-overlap-controls.txt)
  now give the expected result. All 18 existing supply tests passed
  unchanged.
* Two isolated dev4 checker trials used **synthetic feedback only**.
  In `ds-dev-edges`, two pieces of a crossing passed. The
  [negative trials](../experiments/double_store/results/dev4-overlap-gate.txt)
  rejected another kind, a box crossing the SRAM edge, one extending
  off the stripe, penetration and exact contact with metal, a malformed
  entry and a missing entry. In `ds-dev-overlaps`, the replay from
  the old setting changed just the flag and preserved the input state.
  Neither trial ran a layout.

The pilot had already loaded the old default. Dev4 defers the raw
overlap error until after saving the final views. Keep its original
exit code and all errors. After exit, inspect them and run the following
once from `/workspace/ds-dev4-first` if extraction and final views exist.

```sh
bash "$d/pilot-overlap.sh" /workspace/ds-dev-audit
```

This uses only the checker from the clean staged tree and the pilot's
own extraction state. It runs `Checker.IllegalOverlap` alone in
`runs/overlap` with the new flag, then applies the geometry check.
Continue with the full audit above. No other error is covered.
At 22:40 the pilot is still in global routing. The post-extension grid
still passes. There is no pilot feedback or density run yet.

## December 23, 2026 · UTC

### 00:00 · dev4 pilot continuity

The container started December 22 at 21:42:11. At 23:22 its shell
(PID 15087) still owned the dev4 flow (15101) and that process still
owned OpenROAD (16255). The container process listing failed to find
its cgroup. I checked the parent IDs directly. The same router's CPU
time went from 1:41:52 at 23:22 to 2:26:26 at midnight. Its log grew
from 576 to 854 extra iteration messages. The wait was interrupted
once, but the flow kept running. No restart, resume or duplicate job.

Step 41 began at 21:56:40. At midnight it was still in global routing
with 50 GRT-0273 warnings relaxing clock routing rules to relieve
congestion. The iteration counter restarts with each round. There
is no numeric global overflow result yet and no detailed route count.

### 00:50–00:52 · dev4 global route and antenna repair

Clock settings were `CTS_APPLY_NDR=half` and `GRT_OVERFLOW_ITERS=50`.

The router capped its iteration messages at 1,000. The CPU time and
clock rule warnings continued to advance. Step 41 finished in 2:53:30
with 57 clock rule relaxations and 25,040 overflow units on 43,655
nets. Metal3 accounted for 24,642 units. The routing allowance lets
the flow continue with this congestion. Detailed DRC is still open.

[Global route and antenna evidence](../experiments/double_store/results/dev4-global-antenna.txt)
records 87 violating nets and 88 pins. Step 44 added jumpers in batches
of 16, 26 and 3 and diodes in batches of 83, 5 and 2. The new DEF
contains all 90 diodes. The recheck found zero violating nets and
zero violating pins. The DEF passed the stripe check on 38 columns
with 17 empty crossings. Step 45 started timing repair. Repeat the
antenna and geometry checks on the final layout.

### 05:01–05:03 · dev4 clock spacing

Step 41 had already finished. Step 45 is still rerouting inside
post-global timing repair. The pilot continues unchanged. The resolved
configuration and step 37's Tcl environment both confirm the half
clock rule. The step 45 iteration limit is 50.

For new layouts the staged tree is
`9151636485e003ccdafc009d97637df4a34b08fd`. The only change from the
previous wide tree is `CTS_APPLY_NDR` set to `"none"`. The merged
configurations also differ by that one line. In the offline dev4
configuration check, passing an override with literal quotes failed
with `Value for 'CTS_APPLY_NDR' is invalid for 'none'｜'root_only'｜'half'｜'full': '"half"'`.
Repeating with the bare override value `half` confirmed the two fully
resolved configurations differ only by the clock rule. The iteration
limit remains 50. No layout was launched by these checks.

The reader records the clock rule and iteration limit and checks the
signed setup and hold skew reports at each post-route timing corner.
A format check using step 40's typical reports passed. It rejected
both an inconsistent final metric and a pair of metrics inconsistent
with the report. Step 40 is preliminary and cannot decide timing.
Compare overflow only under identical routing settings, including
the control. Evaluate setup, hold and clock skew after detailed
routing on otherwise matched layouts. If timing worsens, report it
and try the default half rule with five overflow iterations. Keep
every other setting and check unchanged.

### 09:43–09:44 · dev4 pilot failed at step 47

Clock settings remained `half` and 50. The two global routes inside
[step 45](../experiments/double_store/results/dev4-step45.txt)
took 4:43:34 and 4:03:40. The hold repair estimate ended at
+0.247 ns against a +0.250 ns margin and reported
`[WARNING RSZ-0064] Unable to repair all hold checks within margin.`
The last global route had 27,505 overflow units. The supply and
marker controls passed again. There is no final timing result.

At 09:44:15 the original process exited 1 in `Project.RepairRouting`.
The `Mimic.AvoidSRAM` substep stopped at
`verif/layout/obstacle.py:118` on `block.getDb().getTech()`.

```text
AttributeError: 'dbBlock' object has no attribute 'getDb'. Did you mean: 'getDft'?
```

[Trace and digests](../experiments/double_store/results/dev4-step47-failure.txt)
include the original log, the last completed state and the inputs to
both failed steps. The three state digests match. The failure was
reported before any new run. The process outlived the session change.
It stopped before detailed routing or extraction, so the final
violation count, overlap audit, timing, IR, final grid, LVS, DRC and
precheck are unavailable on this attempt. Original files retained.

### 09:46–09:48 · dev4 pilot resumed at the failed step

The dev4 reader already has the technology of the loaded database
in `reader.tech`. I passed that object to the guide function. The
guide algorithm, design and configuration are unchanged. The staged
tree for future builds is `b97f9fa4ff1828e9a7ce0a96e9e1ad4ebfa16dd5`
with the new `none` rule. All 20 existing guide and supply tests passed.

First I replayed the guide command alone with the original database
mounted read-only. It diverted 35 nets, replaced 354 boxes with 265
and moved one short link. The original container had exited 1 without
an out-of-memory kill. The [resume script](../experiments/double_store/resume-pilot.sh)
verified the saved configuration, state and all ten view digests.
It mounted the original directory read-only and overlaid just the
corrected guide code. Dev4 supports `--from Project.RepairRouting`
and `--with-initial-state`. Steps 1 through 46 remain in the original
run. The continuation links to them and writes its own new files.

At 09:47 UTC the pilot resumed in **`/workspace/ds-dev4-resume`**,
container `ds-dev4-resume`. Use this root for all remaining checks,
including `bash "$d/pilot-overlap.sh" /workspace/ds-dev-audit` after
exit with final views. Do not repeat the original layout. The
[resume record](../experiments/double_store/results/dev4-resume.txt)
shows byte-identical resolved settings (`half`, 50), step 46 output
and step 47 input. The resumed guide database matched the isolated
replay exactly. Its state is the provisional router's input.

At pin access, the 88 off-grid warnings matched the Metal2 tracks and
the DEF. All 190 signal pins have Metal2 coverage and a single DEF
connection. Check the actual contacts by LVS after routing.

### 16:25–16:27 · dev4 provisional timing setup

The pilot in `ds-dev4-resume` is still in the provisional detailed
route with `half` and 50. Completed rounds 0 to 3 reported 71,191,
54,219, 51,948 and 23,123 violations. Round 4 reported 19,416 at 80%.
This is a partial count. The layout has **no 92d4f51b fix**. Let this
route finish unchanged and keep its evidence. The planner is expected
to stop at `Expected units, a corner and three libraries`. This has
not yet happened.

Fetched `build/librelane-dev4` and cherry-picked `92d4f51b` cleanly
as `5b5e61d`. The layout uses a separately assembled C2 index.
[The staging patch](../experiments/double_store/corner.patch) applies
the same three changes with one line of context to keep C2's additional
guide code. Both diffs have stable patch ID
`206ea7ba05e138cfd929853fb9ca59f55b16e958` with that context.
The staged tree is now `e6d9ac685ffef8eea574354f6ed3a8fd220752e3`.
Only the repair plugin, corner Tcl and its new test differ. The merged
configuration is byte-identical to the previous `none`, 50 staging.
The checkpoint launcher also stages and mounts the recorder for any
future use. The active container and both original trees were untouched.

All tests in `verif/layout` passed, 25 in this branch and 44 in each
of the fresh build and checkpoint archives. No existing test changed.
In the pinned image I constructed all nine provisional steps and
intercepted execution to inspect their settings. Only
`OpenROAD.STAPostPNR` requested the recorder. The outer configuration
remained unchanged. A temporary-file check confirmed the report keeper
retains `resolved.sdc` for future runs. The planner still requires the
units, corner, three libraries and resolved constraints.

**First layout using 92d4f51b is pending.** Neither archive check ran
a layout. Record the first actual run here and inspect its retained
timing reports. The new-build check requires the patched plugin and
Tcl digests. The result reader records `corner_fix_92d4f51b`.

### 16:42–16:45 · dev4 clock nets in the proposed repairs

Checked the branch before the cherry-pick at `54e2af8`. There was no
local recorder for the missing provisional timing setup. Draft #166
therefore keeps the single cherry-pick of `92d4f51b` and the same
change in its staged trees.

**Yes, clock nets can enter the repair list.** The saved dev4 pilot
used `CTS_APPLY_NDR=half` and `GRT_OVERFLOW_ITERS=50`. I checked its
three typical-corner reports after clock tree synthesis at steps 38,
40 and 46. Each report had 108 fanout violations and no slew or
capacitance violations. I checked those counts against each step's
own metrics. All three produced the same ordered list of 108 distinct
nets. All 108 are marked `USE CLOCK` in each corresponding DEF.
Step 46 also has one signal net selected for delay at the 185 ps
threshold. No clock came from that selection.

The [saved-data check](../experiments/double_store/clock_audit.py)
uses the planner's failure parser, pin mapping and hold selection.
The electrical planner maps every failing output pin to its net and
sorts fanout first. It has no net type test there. The
[first result](../experiments/double_store/results/dev4-clock-list.txt)
is `clkbuf_leaf_0_clk_regs/X` on `clknet_leaf_0_clk_regs`. The
report limit is 8, matching the standard-cell library's
`default_max_fanout`. The design SDC specifies 10. The reported
clock loads range from 9 to 18.

I read the step 45 database with dev4 and ran the [original guard](../experiments/double_store/clock_guard.tcl)
against every listed net, without changing the database. Each was
a clock with one driver and over eight receivers. The first has 17
receivers. [All 108 were rejected](../experiments/double_store/results/dev4-clock-guard.txt).
The first exact message was

```text
expected a routed internal signal on clknet_leaf_0_clk_regs
```

This condition already exists immediately after clock tree synthesis.
These are diagnostics on saved mid-route data. The provisional route
has not yet produced the three extracted reports. The actual planner
list and the effect of the new `none` setting remain unmeasured.
The guard and electrical limits remain intact. No clock was dropped
from a repair list. Round 4 finished with 18,532 provisional routing
violations. Round 5 is in progress. No new layout started.

To repeat, use the dev4 environment above in `ds-dev4-first` with a
fresh output directory and the same read-only mounts as the pilot.

```sh
out=/workspace/ds-clock-list
PYTHONPATH=".:$PYTHONPATH" python3 -B "$d/clock_audit.py" "$out"
source "$d/dev4.sh"
docker run --rm --network none "${image_args[@]}" -v "$pdk:$pdk:ro" \
    -v "$PWD:$PWD:ro" -v "$d:$d:ro" -v "$out:$out:ro" -w "$PWD" \
    -e "CLOCK_ODB=$(realpath runs/wokwi/45-*/*.odb)" -e "CLOCK_LIST=$out/46.txt" \
    "$image" openroad -no_init -no_splash -exit "$d/clock_guard.tcl"
```

### 20:35–20:39 · dev4 size-seven clock tree replay

**Fanout violations fell from 108 to zero.** I mounted the saved pilot
read-only. The first invocation stopped before loading the placement
with `Invalid value for '--force-run-dir': Directory '/workspace/ds-cts7/run' does not exist.`
I created the directory and retried. Only `OpenROAD.CTS` and its
read-only `OpenROAD.STAMidPNR-1` estimate ran. Both CTS inputs match
the same step 36 output byte for byte. The resolved configurations
differ only in `CTS_SINK_CLUSTERING_SIZE`. Both use `CTS_APPLY_NDR=half`
and `GRT_OVERFLOW_ITERS=50`. The running pilot remains untouched.

[Comparison and digests](../experiments/double_store/results/dev4-cts7.txt)
at the typical 1.20 V, 25 °C corner before hold repair or routing.
Counts and instance areas include one SRAM. The die size is unchanged.

| dev4 clustering | Max clock fanout | Fanout violations | Standard cells | All instances | Area (µm²) | Estimated setup slack (ns) | Estimated hold slack (ns) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Automatic | 18 | 108 | 38,783 | 38,784 | 701,677.80 | +5.303726 | −0.512962 |
| 7 | 8 | 0 | 39,040 | 39,041 | 708,231.42 | +5.283426 | −0.535141 |

The [reader](../experiments/double_store/cts_replay.py) checked the
report counts against metrics and counted clock loads independently
in both DEFs. The 257 additional cells are 206 clock buffers and 51
clock inverters. Area rose by 6,553.62 µm². Setup slack fell by
20.3 ps and hold slack by 22.2 ps. Both estimates show 94 hold
violations, zero setup violations and no slew or capacitance violations.
The replay cannot establish routed timing, skew or sign-off.

To repeat from the saved pilot, use the dev4 environment above and a
fresh output location.

```sh
cd /workspace/ds-dev4-first
source "$d/dev4.sh"
out=/workspace/ds-cts7
state=$(realpath runs/wokwi/36-*/state_out.json)
mkdir -p "$out"
mkdir "$out/run"
docker run --rm --network none "${image_args[@]}" -v "$pdk:$pdk:ro" \
    -v "$PWD:$PWD:ro" -v "$out:$out" -w "$PWD" "$image" \
    python3 -B -m librelane --manual-pdk --pdk-root "$pdk" --pdk ihp-sg13cmos5l \
    --run-tag cts7 --force-run-dir "$out/run" --hide-progress-bar -j 4 \
    src/config_merged.json --from OpenROAD.CTS --to OpenROAD.STAMidPNR-1 \
    --override-config CTS_SINK_CLUSTERING_SIZE=7 --with-initial-state "$state"
PYTHONPATH=".:$PYTHONPATH" python3 -B "$d/cts_replay.py" runs/wokwi "$out/run"
```

### 20:39 · Next layout and draft checks

I reverted `5b5e61d` in `666ebe0`. The branch `src/` tree again equals
`63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb`. Staging after the revert
still produced `e6d9ac685ffef8eea574354f6ed3a8fd220752e3`. The separate
`corner.patch` supplies the same timing recorder in the layout build.
The document index now lists this notebook.

The next staged tree is `4cd939ad898078e0e3520bc2383128ce42401186`.
It adds only the integer cluster size 7 to the prior staged tree.
New layouts use size 7 with `none` and 50. The launch check rejected
6, 8, zero, −1, 7.0, a Boolean, a string, null and a missing key.
The reader records the size and can still read the original pilot's
automatic setting. The guard and electrical limits are unchanged.
All 44 staged layout tests passed. No full layout has run with this
setting or with the staged timing recorder.

Before the push, the documentation and build-of-record suites passed
all 239 tests together. No existing test was edited.

## December 24, 2026 · UTC

### 00:04 · dev4 provisional route

The resumed pilot remains in step 47 with automatic clustering,
`CTS_APPLY_NDR=half` and 50 overflow iterations. Its
[first eleven completed rounds](../experiments/double_store/results/dev4-provisional-round10.txt)
went from 71,191 violations to 13,717. Round 10 ended with 10,610
shorts, 3,106 metal spacing errors and one cut spacing error.
Round 11 is running. The timing planner has not run yet.

The existing report keeper retains the temporary reports but omits
the routed database and the netlists. At 22:33 on December 23 I
started a separate offline reader, `ds-dev4-views`, with a read-only
mount of `/workspace/ds-dev4-resume`. It waits for each completed
provisional step before copying its selected files. The destination
is `/workspace/ds-dev4-views`. Check `sha256.txt` there against
the copies and the paths in the retained state files when available.
A scratch test checked all eleven files including the route views,
the wire length CSV, the post-fill netlist and the parasitics.
The reader reserves 850 MiB of free space. No layout was started.
At midnight there was 2.6 GiB free.

### 00:04 · Historical rc1 provisional result only

The historical run also used automatic clustering, the half rule
and 50 iterations. On December 23 it finished the provisional route
in step 47. The router reported 189 violations before adding 18 more
antenna diodes, then 293 routing violations with zero antenna nets
and pins failing. [The retained timing reports](../experiments/double_store/results/rc1-historical-probe.txt)
match the provisional metrics at all three corners. Before the planned
repairs, slow setup was −3.081 ns and fast hold was +0.041 ns.
The planner selected 46 nets, 64 hold pins and 42 size changes.
Step 47's output state matches the input to step 48, which is still
routing. None of these historical measurements qualify for submission.

### 05:33 · Final stop

**No layout passed.** The double store will not go into the submission.
At 48 MHz the simulation and RTL replay retained both 1,514-byte frames
without host access. C2 lost 500 outgoing words. The early dev4 grid
check and all 32 gap checks passed. A separate clock tree replay with
cluster size 7 cleared all 108 clock fanout violations.

I deliberately stopped the dev4 pilot in step 47 and stopped its offline
reader. With automatic clustering, the half clock rule and 50 overflow
iterations, round 14 finished with 12,577 provisional routing violations.
Round 15 last reported 12,555 at 70%.

Final routing, antenna, setup, hold, skew, voltage drop, grid, LVS,
design rules, overlap and remaining memory checks, and precheck were
unverified. There was no density sweep, fault planting or full software
replay with the option off.
