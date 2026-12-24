# Extraction feedback on the SRAM stripes

## Can dev4 read both supplies?

The [control](c2-supply-control/control.json) uses the existing
C2 physical archive from the 40% request, 48% actual start. The
layout itself is historical 3.1.0rc1. Only verification ran
again. The inputs are its original routed DEF and constraints.
No historical database or parasitics are needed.

[Read the DEF](c2-supply-control/mimic-readarchiveddef.log)
with the unmodified LEFs in the 3.1.0.dev4 kit. Both rails
[passed the grid check](c2-supply-control/mimic-checkpowergrid.log)
with zero inherited counters. Both error files were empty.
[OpenRCX](c2-supply-control/rcx.log) extracted a fresh nominal
SPEF from the DEF. A [separate read](c2-supply-control/pins.json)
matched 144,529 terminals on 43,771 connected nets and checked
continuity through 270,084 resistors. The remaining signal net
is the unused input `ena`.

The [native IR report](c2-supply-control/irdrop.rpt) at nominal
1.2 V and 25 °C showed a worst drop of **0.193 mV** on VPWR
and a worst rise of **0.175 mV** on VGND. No package source
locations were supplied. Keep the [tool warning](c2-supply-control/warning.log)
and [unedited transcript](c2-supply-control/supply.log.gz) with
the numbers. They exercise the reader and cannot establish
the packaged chip's voltage margins. E1 requires its own checks.

To repeat inside dev4, use the same prepared C2 directory and
physical artifact as below. Copy only the SDC from the matching
database artifact. Use a new output path. The SPEF can include
its generation date, so the [archive check](../check_supply_control.py)
matches the SPEF digest to the one from the same run.

```sh
python3 -B "$here/check_rails.py" "$PDK_ROOT" "$physical"/def/*.def "$sdc" "$work/rails"
```

## Fresh extraction of the archived C2 DEF

The [new raw feedback](c2-dev4-feedback.txt) has **12 entries on
nine supply-stripe gaps**. The [dev4 extraction](c2-extraction.json)
used Magic 8.3.677 with the unmodified SRAM LEF and kit
`89d42ee6`. The [independent GDS check](c2-metal.json) measured
**260 nm minimum clearance** from these markers to SRAM Metal4.
All 22 supply stripes matched the DEF over the footprint. The nine
clear stripes, 12 entries and 260 nm are observations for this file.
The gate accepts no preset count.

The DEF and full-chip GDS came from the historical C2 40% request
(48% actual start). Only extraction and verification ran again.
This experiment supplies no placement, timing or E1 signoff.
The original zero-byte feedback is unchanged. It came from the old
flow with a different extraction setup.

The [replay tests](../check_real_feedback.py) use the exact 12
entries on the [compact copy of the geometry](geometry.def). They
run the original checker and independently check the map, digests and
clearance. Inserting one marker of another kind, outside the SRAM,
off a supply stripe or on real metal fails before, within and after
the real markers. The check also rejects a second command on one
line. Run from this directory with Python 3.11 or later.

```sh
python3 -B -m pytest -q ../check_real_feedback.py
```

For the full [extraction](extract.py), use the [normal prerequisites](../README.md#build-and-keep-the-failures)
and a Python environment with LibreLane 3.1.0.dev4. Put the matching
Magic executable on PATH. Use the dev4 process root and a clean
work directory. The physical artifact must contain the original DEF
and GDS. The script checks both against the C2 receipt before reading
either, then checks the full DEF and the actual raw output. KLayout
is only needed for the last command. The independent read used
KLayout 0.29.12.

```sh
set -eu
here="$PWD"
work=$(mktemp -d)
physical="$INCOMING/d3-c2-40-physical"
PREPARE_ONLY=1 bash "$here/../build.sh" "$work/input" "$tools" 40 c2
cd "$work/input/chip"
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
python3 -B "$here/extract.py" "$PDK_ROOT" "$physical" "$work/fresh"
cmp "$work/fresh/extract/feedback.txt" "$here/c2-dev4-feedback.txt"
python3 -B "$here/stream.py" "$PDK_ROOT" "$physical" \
  "$work/fresh/extract" "$here/../evidence/c2-40.json" "$work/metal.json"
```

## Comparing the new SPICE to the original powered netlist

The dev4 Netgen step and its LVS checker reported **zero errors**.
Both sides of [the comparison](c2-lvs.json) have 43,856 devices of
54 types, including one SRAM, 43,788 nets and the same 45 top-level
pins. The [full text report](c2-lvs-report.rpt.gz) ends with
`Final result: Circuits match uniquely.` The [machine-readable
report](c2-lvs-report.json.gz) has empty lists for mismatched nets
and elements. The extracted and powered netlists use equivalent
spellings of three escaped SRAM supply names. The replay checks
those three names and every other pin.

This comparison used Netgen 1.5.323 and the [SPICE above](c2-extraction.json).
For the same run, use the original C2 reports and database artifacts.
Set `PNL` to the powered netlist in that database artifact. The
script checks all three views against the original manifest. Continue
in the same chip directory.

```sh
manifest="$INCOMING/c2-40/evidence/final-hashes.json"
python3 -B "$here/schematic.py" "$PDK_ROOT" "$work/fresh" "$manifest" "$PNL" "$work/lvs"
```

## Other feedback cases

[The receipt](receipt.json) records two original routed DEFs checked
against their own extraction feedback, plus 22 controlled cases. Each
case starts the unchanged [checker](../../../../verif/layout/macro_supply.py)
as a separate process. A failure must have the expected exit code,
number of diagnostics and reason for **each** bad entry.

| Input | Observed outcome |
| --- | --- |
| Historical rc1 C2 (40% requested, 48% start) and D2 (50%) | Each feedback file exists and contains zero bytes. Both raw counts and both checker counts are zero. |
| Historical extraction coordinates from [the original test](../../../../sw/tests/test_macro_supply.py) | 14 entries on 9 distinct stripe gaps accepted. |
| New valid boxes, including duplicate | Two boxes on separate stripes count twice. Duplicating one box still counts one stretch. |
| Another kind, outside the SRAM, off the stripe, over Metal4 | Each rejected alone and between two good entries. All four together after 14 good entries produce four separate failures. |
| Crossing the outline, crossing a stripe edge, entering metal by 5 nm, touching the upper edge, missing a box, changing SRAM orientation | Each rejected. |

The last two rows of the receipt's case list document limitations of
the original CLI. A bare box with no command counts as empty. At the
lower edge, 58955 × 0.005 rounds just above the placed metal at
294.775 µm. The CLI accepts that exact contact. The separate
[extraction checks](../macro_feedback.py) reject both witnesses.
No such witness is evidence of an acceptable run.

## What the dev4 overlap step does

The [native control](native.py) uses the installed 3.1.0.dev4 Python
module and the pilot's merged configuration. It reads feedback using
the same importer as Magic extraction, runs `Checker.IllegalOverlap`,
and reads the count back from the saved state. It then checks the
same input with the layout's original tool and the complete-line and
metal-contact checks. [All nine results](native.json) are retained.

| Feedback | Boxes | Native count | Geometry |
| --- | ---: | ---: | --- |
| Empty | 0 | 0 | Pass |
| Historic crossings | 14 | 14 | Pass |
| Duplicate on one clear stripe | 2 | 2 | Pass |
| Historic plus wrong kind, outside, off stripe, on metal or touching metal, each run separately | 15 | 15 | Fail each |
| Historic plus unrelated extraction error | 15 | 14 | Fail |

The last case is why even a native count that looks familiar must
be checked against the entire file. These are input controls on a
reduced DEF. Only an actual build can establish the result of the
grid, IR drop, extraction, LVS and other physical checks.

To repeat the control, use a dev4 environment with the build copy
at `chip`, the experiment folder at `lab`, and its selected kit at
`PDK_ROOT`. Use absolute paths and a new output file.

```sh
cd "$chip"
PYTHONPATH="$PWD:${PYTHONPATH:-}" python3 -B "$lab/layout/feedback_cases/native.py" "$PDK_ROOT" /tmp/native.json
cmp /tmp/native.json "$lab/layout/feedback_cases/native.json"
```

## Geometry and scope

[The reduced DEF](geometry.def) preserves the SRAM placement and
22 Metal4 stripes from **each** full routed DEF. The two projections
match byte for byte. The instance is at (3.36, 3.78) µm, orientation
FS. Its first power stripe spans x 7.620–10.430 µm. The Metal4 gap
spans y 294.775–301.415 µm. The obstruction spans y 295.035–301.155 µm.
The 14 historical boxes have 260 nm clearance to real metal. All 14
and both new good boxes lie inside the unmodified dev4 LEF obstructions.
Recomputing the map from the dev4 LEF and GDS reproduced the entire
frozen map, including 56 Metal4 rectangles and the supply islands.

The historical coordinates come from an earlier trial. Neither
archived route supplied nonempty feedback. Each original archive
contains its own state and feedback. Neither includes a scale file.
The synthetic cases use the checker's 5 nm units. This exercise
does no placement or extraction. Each new run still needs its own
DEF, scale, metric, checks and complete feedback file.

## Reproduce

From this directory, Python 3 alone exercises the corpus.

```sh
python3 -B cases.py
```

To reproduce the receipt, point `CHIP` at the checkout with the
frozen checker and map, `SRAM` at the dev4 SRAM directory containing
`lef/` and `gds/`, and `INCOMING` at the extracted historical
artifacts. For each of `c2-40` and `d2-50` the directory names are
`d3-<label>-physical/def/` and
`<label>/evidence/68-mimic-magic-spiceextraction/`. DEF digests
are checked against the existing [receipts](../evidence/).

```sh
python3 -B cases.py --chip "$CHIP" --sram "$SRAM" --incoming "$INCOMING" | diff -u receipt.json -
```

The case values are exit code, parsed entries, distinct accepted
stretches and failure lines. The checker, map, DEF, feedback, LEF
and GDS hashes are SHA-256. For full map recomputation use a Python
environment with KLayout and add `--verify-map` to the invocation.
This adds a `recomputed_map` field. See [the run log](attempts.md)
for the independent recomputation.

## At the final GDS

[This check](stream.py) follows the cell hierarchy in the finished
chip and compares the actual Metal4 against the original SRAM GDS.
On the [archived C2 route](stream-c2.json), the two SRAM copies have
identical metal. All 22 top-level stripes match the DEF over the
footprint. The SRAM extends 225 nm beyond its placement boundary,
so the comparison uses the actual boundary layer.

The archive's original feedback was empty. As a separate test, put
one marker across each stripe from 295.035 to 301.155 µm. The GDS
and the unchanged checker agree on **nine clear and 13 on metal**,
including the location of every failure. All 14 historical boxes
fall on those nine clear stripes with 260 nm clearance. Displacing
metal by 1 nm, changing the mirror or boundary and cutting a 1 nm
hole in a stripe each failed the geometry comparison. A marker at
exact contact failed. One nanometre of separation passed the contact
test. This last test says nothing about routing spacing.

Run from this folder with KLayout's Python module. Supply the full
DEF, the full GDS and the same extraction directory as the route.
The output contains the view and feedback hashes for comparison with
the original extraction. Only the archived empty case lacks a scale.

```sh
python3 -B stream.py "$PDK_ROOT" "$INCOMING/d3-c2-40-physical" \
  "$INCOMING/c2-40/evidence/68-mimic-magic-spiceextraction" \
  ../evidence/c2-40.json /tmp/stream-c2.json
cmp /tmp/stream-c2.json stream-c2.json
```
