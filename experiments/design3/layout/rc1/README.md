# One 49% comparison on 3.1.0rc1

This is a trial of the frozen E1 circuit. Its timing is always
reported separately from 3.1.0.dev4. A second check of a finished
layout does not turn its timing into a dev4 measurement.

## Which inputs changed?

[Preparation](pilot.sh) builds E1 from its pinned parent and checks
the source tree ID. Main at `b28388b3` supplies the project file,
the layout scripts, the whole repair planner and the checks. Copy
the Verilog and header from E1. Require the same list of files,
compare their hashes and compare the project file byte for byte.
[Only change](inputs.py) the requested placement from 40% to 49%.
The requested clock period is 20.833333 ns. The tool can choose a
higher starting density. Keep the reported start separate.

The rc1 image selects [the kit](pdk.sha256) at `e73adb40`. There
are 60 detailed routing iterations available. Signal routing starts
on Metal2. Leave clock spacing and cluster size unspecified. Check
the resolved values against half spacing and automatic clustering.
The stripe step runs before the SRAM grid check. The grid, IR and
extraction steps each create their own temporary SRAM outline from
the kit. The repair planner reads rc1's native timing log. There
is no dev4 reader or clock exception in the build.

## Verify inputs without running a layout

From the repository root with full history, use a clean support
checkout at `a329b99e`, Python 3.11, Docker, zstd, the support
requirements, pytest and the layout Python bindings. Use a new
working directory. The preparation command ends before placement.

```sh
lab=experiments/design3/layout
python3 -B -m pytest -q verif/layout
bash "$lab/rc1/pilot.sh" prepare trial tools3
(cd trial/index && python3 -B -m pytest -q verif/layout)
(cd "$lab" && python3 -B -m pytest -q check_rc1_*.py)
```

## What is retained?

[The recorder](record.py) reads the repair probe's own metrics
before any edit and the outer post-route timing step after repair.
Each row has three process corners, both signed skews and its own
routing count. A missing extraction leaves that row absent. The
elapsed interval starts immediately before the container command
and ends when it returns. The global routing figures are demand,
capacity and overflow from the router's full layer tables.

The layout archive preserves all of `final/` and `resolved.json`.
The separate reports include timing reports, feedback, checks,
the original logs and a digest of every final file. A failed
build without a final snapshot may supply a separate partial
archive. Its index names the producing step of each file. Those
files are diagnostic only.

[Readback](verify_bundle.py) checks the complete set of bytes and
both timing records before the follow-up jobs. [Recheck](recheck.sh)
uses the six steps at `d0daca0f`, dev4 and its own kit at
`89d42ee6`. It loads the DEF with the original LEF, then repeats
the power grid, IR, extraction and LVS checks. It uses the new
extraction's own feedback. The finished layout is mounted read-only
and checked again afterwards. Equivalence with a deliberately
damaged control, pin simulation and precheck use the rc1 views.

## 49% outcome on 3.1.0rc1

[Run 51494483092](https://github.com/Tor1121/mimic/actions/runs/51494483092/job/159137994664)
started the native build at 02:56:47 UTC on 24 December.
It stopped at 03:14:36 UTC after **17 min 49 s** with exit code 2.
Including preparation and uploads the job log spans 20 min 43 s.
The placer started at the requested 49.00%. Its last reported
target was 65.52%. Global routing took **6 min 53.383 s**.

```text
[DRT-0218] Guide is not connected to design for net _16068_
```

The error came from the first detailed route in the repair
probe. There is no completed detailed DRC count. The repair
step never reached extraction or emitted a repair list.
The [record](stopped.json) confirms 60 detailed iterations
available, half spacing, automatic sink grouping and Metal2
through Metal4. Metal1 has zero signal routing capacity and
zero demand.

| Global routing on rc1 | Capacity | Demand | Use | Overflow |
| --- | ---: | ---: | ---: | ---: |
| Metal2 | 195,286 | 165,332 | 84.66% | 39 |
| Metal3 | 243,591 | 219,746 | 90.21% | 7,964 |
| Metal4 | 191,062 | 80,148 | 41.95% | 158 |
| All | 629,939 | 465,226 | 73.85% | 8,161 |

| rc1 extraction | Corners | Setup | Hold | Setup skew | Hold skew | Routing errors |
| --- | --- | --- | --- | --- | --- | --- |
| Before repair | Slow, typical, fast | Unavailable | Unavailable | Unavailable | Unavailable | DRT-0218 before the count |
| After repair | Slow, typical, fast | Unavailable | Unavailable | Unavailable | Unavailable | No second route |

The [raw reports](https://github.com/Tor1121/mimic/actions/runs/51494483092/artifacts/17731333561)
and [partial views](https://github.com/Tor1121/mimic/actions/runs/51494483092/artifacts/17731712845)
have a [checksum manifest](stopped-archives.json).
[Read the reports](inspect_stop.py) and [inspect the net](net.py)
from these files. Both are read-only. The additional pilot has moved to
3.1.0 and is subject to the checks below.

[Readback](https://github.com/Tor1121/mimic/actions/runs/51500020305/job/159156083900)
[verified](stopped-readback.json) the step order, power-grid state
and file digests. The stripe step took 1.307 s. The SRAM grid
check took 7.624 s and reported zero errors on VPWR and VGND.
Both rails were connected. The two netlists, SDC, ODB and DEF
are exactly the inputs to repair. No GDS or SPEF was produced.

### Where the guides separate

The [read-only database inspection](https://github.com/Tor1121/mimic/actions/runs/51499368374/artifacts/17731134795)
found 95 [guides](stopped-net.json) on this ordinary signal.
All three pins have contact. No guide on this net reaches
the memory. Two receivers occupy adjacent columns 82 and 83
of a 7.2 µm grid. The link across row 89 spans x = 590.4 to
604.8 µm on Metal2, whose preferred direction is vertical.

[Model each guide](topology.py) as grid cells with edges only
in the preferred direction and edges between layers at vias.
The driver `_33456_/X` reaches `_33462_/A1`. The other receiver,
`_42294_/A2`, is isolated. Allowing either direction connects
all pins. Moving just this horizontal link to Metal3 with a via
at each end also joins the graph while preserving all pin guides.
The existing `sideways` planner proposes this change. The main
layout flow used here does not include that planner. This is a
specific hypothesis for DRT-0218. It does not establish how the
detailed router would treat those guides.

To read all three archived ZIPs from a checkout with history
and access to the run artifacts, choose a new output directory.

```sh
git show 33cdce2e3d9819edf98f3d61df03607b8c1d1d65:verif/layout/obstacle.py > obstacle.py
python3 -B experiments/design3/layout/rc1/inspect_stop.py saved --fetch --planner obstacle.py
```

## The second 49% request on 3.1.0rc1

**Stopped on the saved database.** No second placement, global
route or detailed route was launched. The preflight column below
contains no new layout measurements. The single extra pilot
now targets 3.1.0 pending the full connectivity test. The preflight ran from the same
[archived ODB](stopped-readback.json) in the original image
with the [original rc1 planner](https://github.com/Tor1121/mimic/blob/33cdce2e3d9819edf98f3d61df03607b8c1d1d65/verif/layout/obstacle.py#L140-L141).

| 3.1.0rc1 at 49% | [First layout](https://github.com/Tor1121/mimic/actions/runs/51494483092) | [Second preflight](https://github.com/Tor1121/mimic/actions/runs/51507497893/job/159180639879) |
| --- | --- | --- |
| Last operation | Probe, reading guides | Original planner on first layout's ODB |
| Stop | DRT-0218 on `_16068_` | `obstacle.py` line 141 |
| Elapsed build time | 17 min 49 s | No build |
| Job including setup and uploads | 20 min 43 s | 2 min 12 s, preflight only |
| Global route | 6 min 53.383 s | No route |
| Metal3 demand / capacity | 219,746 / 243,591 (90.21%) | No new measurement |
| Metal3 / total overflow | 7,964 / 8,161 | No new measurement |
| Probe / final routing errors | No completed count / no route | Neither route started |
| Probe setup, hold and both skews at slow, typical and fast | No extraction | No extraction |
| Final setup, hold and both skews at slow, typical and fast | No extraction | No extraction |

The first layout used the rc1 kit `e73adb40`, half spacing,
automatic grouping, 60 detailed iterations and Metal2 to
Metal4. The second request changes only the guide planning
before the probe and final routes. There was no opportunity
to test those calls in a layout.

### What stopped the original planner

```text
ValueError: a special net or a pin would be disturbed
```

[The scan](all_guides.py) opens the ODB read-only, snapshots
every net, then calls the unmodified planner in memory.
It saw 43,886 nets and 514,833 guides. With only explicit
layer transitions and preferred-direction steps inside each
box, 43,824 nets had one component, 59 had multiple components
and three had no guides. This describes the **input**. The
planner refused the database before its first edit. No
post-planner count exists for this invocation.

The local `sideways` test for `_16068_` remains valid. The
full planner checks the entire memory area first. If a guide
extends inside the one-pitch inset, it checks *every* guide
on that net in the memory rectangle, including the rim. A
terminal or jumper in that set, or a special net, stops the
whole pass. The short-link changes happen afterwards.

### The negative control reproduced the router error

The [native test](https://github.com/Tor1121/mimic/actions/runs/51508285282/job/159183249255)
read the ODB in two independent processes. On the untouched
database it counted 43,883 guided nets with 145,363 terminals.
The three others were two separately wired supply nets and one
net with fewer than two terminals. No multi-terminal signal
was missing guides. The rc1 reader loaded all 514,833 guides
with signal and clock routing restricted to Metal2 through
Metal4. After pin access, `initGuide()` reproduced the original
`DRT-0218` on `_16068_`. In the second process the original
planner stopped again on line 141. Neither process assigned
tracks or routed. The [control log](https://github.com/Tor1121/mimic/actions/runs/51508285282/artifacts/17738120378)
retains 49 DRT-0418 off-grid SRAM terminal warnings and seven
DRT-0349 warnings about unsupported LEF enclosure entries.

### What preserving the pin changes

[Inventory of every offending net](connectivity.json) found
one, `net16502`. Three guides on that signal reach the inset.
One terminal guide for SRAM input `A_DIN[4]` is on the rim.
There are no special or jumper offenders. The existing
[preserve entry point](../guides/README.md) excludes that
entire net from both passes. It left all 110 protected nets
unchanged. The source of both planner functions and rc1
database lookup remains byte-identical to `33cdce2e`.

[The comparison](https://github.com/Tor1121/mimic/actions/runs/51508613501/job/159184328422)
moved two short links, on `_16068_` and `net16912`. Both
became connected in the box graph. No other net changed.
The [reader](native.py) accepted all 514,836 guides on
43,217 signals and 666 clocks. All 145,363 terminals
overlapped their guides. Both runs recorded identical SRAM
inventories before the edits.

The strict box graph still marked 57 **unchanged** nets as
split. The job failed that assertion. It allows steps only
within each original box and between the two layers of an
explicit via. The actual reader merges intervals, connects
touching guides and selects paths to pins. Check its
[exported paths](projection.py) in a disposable memory copy
before releasing any pilot. Keep Metal1 for pin access only.
[Replay the full scan](review_guides.py) against the archived
files with Python 3.11 and access to the run artifacts.

```sh
python3 -B experiments/design3/layout/rc1/review_guides.py --fetch
```

**Unchecked.** No completed extraction, voltage-drop report,
LVS, antenna signoff, final DRC or post-route timing. No final
snapshot exists for precheck, equivalence, gate simulation
or the independent dev4 checks.
