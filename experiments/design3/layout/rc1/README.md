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
from these files. Both are read-only. No new rc1 placement is
authorised.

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

**Unchecked.** No completed extraction, voltage-drop report,
LVS, antenna signoff, final DRC or post-route timing. No final
snapshot exists for precheck, equivalence, gate simulation
or the independent dev4 checks.
