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
