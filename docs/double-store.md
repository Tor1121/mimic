# Can C2 keep a complete two-way exchange?

## December 22, 2026 · UTC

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
  the low half for all four. The port remains shared. The new
  [patch](../experiments/double_store/banks.patch) includes the earlier
  bank tests. No existing test changed. A fresh staging reproduced the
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

### 16:09 onward · First physical trial

The first configuration attempt could not write its default cache.
Using the installed cache succeeded. At 16:10 I started a full offline
build from the staged archive in `/workspace/ds-first`, run `wokwi`,
container `double-store-first`. Support revision `a329b99`, kit
`e73adb4`, image `262e41929dc9`, 20.833333 ns, 40% requested.
The previous 16 diodes belong to a different circuit. This trial must
finish its own antenna repair and extraction.

Require final setup and hold, clean routing and antenna reports, both
rails connected and measured, final grid and real stripe geometry,
zero overlaps and matching LVS. Require completed whole-chip DRC,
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

### 16:13–16:16 · Placement and first grid check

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

### Repeat the layout and audit

[build.sh](../experiments/double_store/build.sh) reproduces the launch
in a fresh directory with the pinned support checkout. Set PDK_ROOT
to the directory containing `ihp-sg13cmos5l`. The first build was
launched manually with the same image and arguments. Save the log,
exit code and run tree. From the chip directory use the following
commands for the ordinary build, with `lab` the absolute path to
`experiments`. The gap check can run before completion. The remaining
commands need the final views. For the precheck put the support Python
environment on PATH and the matching layout bindings on PYTHONPATH.
The executable for the deck runs in the pinned image.

```sh
set -e
d="$lab/double_store"
PYTHONPATH=. python3 -B "$d/gaps.py"
python3 -B "$lab/design2/measure.py" runs/wokwi
python3 -B "$lab/design2/corners.py" runs/wokwi
PYTHONPATH=. python3 -B "$d/physical.py"
bash "$d/grid.sh"
bash "$d/precheck.sh" checks
```

Review each measurement and the original logs. In particular confirm
the IR and extraction steps each used the 32 verified cuts, the IR step
restored the master, both rails are connected, LVS completed, and the
precheck ran the full deck. A missing result remains open.

### 16:23 · All 32 gap checks passed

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

### 16:32–16:34 · First antenna repair on global routes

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

### 18:34 · First provisional detailed route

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

### 20:34 · Signal pins during the provisional route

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
