# SRAM extraction feedback

## 22:34 UTC. Ranked checks before running

1. Verify the frozen supply map against the original dev4 SRAM
   LEF and GDS. Confirm that it describes the actual process files
   and identify its physical units.
2. Check each available historical routed DEF against the feedback
   from that same extraction. Keep empty and missing files distinct.
   Establish source and acquisition limits. No new placement or
   extraction in this test.
3. Keep a small, independently derived piece of the real geometry
   and the exact frozen map. Generate the valid, empty and invalid
   feedback cases. Run the original checker as a process and require
   the intended failure reason. Demonstrate what it can miss and
   what the calling flow must guard independently.

An early inventory treated a directory as a file and attempted
to inspect an absent helper name. The corrected inventory found
the process paths and original checker. The first thirteen
historical feedback files under the incoming and layout directories
all had zero bytes.

## 22:35–22:40 UTC. Inputs and boundary experiment

The two LEF/GDS hashes in the old map match the installed dev4
files. The first import attempts with the host Python interpreters
(3.11 and 3.13) could not load the 3.12 KLayout extension. Retried
with Python 3.12 and its matching package, checking the complete
map and then each original DEF with its own feedback.

A 5 nm box edge converted to float can land 0.00000000000006 µm
above the transformed metal edge. Tested the original C2-40 DEF
through the frozen checker. With x 1600..1800, y 58955..59600
(an exact lower-edge touch) it returned 0, 58954..59600 (5 nm
penetration) returned 1, and 59500..60283 (exact upper-edge
touch) returned 1. Treat this as a separate witness and check
distances in integer nm. The original map, checker and tests are
unchanged.

## 22:40–22:43 UTC. Reduced geometry and corpus

Extracted the projection from each DEF independently. They matched
byte for byte. All 22 stripe centre coordinates also agree with the
old test fixture. The first 22-case run with the repository tool
matched every expected status, count and diagnostic. The LEF check
confirmed the 14 archived boxes and two new positives inside Metal4
obstructions. No other nonempty feedback file was found in the
local archive inventory. A directory listing tried to inspect an
already-removed temporary directory after that run.

Changed the subprocess invocation to honour the caller's Python
no-site flag for the offline rerun with the E1 checkout. All paths
for the PDK, full DEF and original feedback are supplied externally.

## 22:43–22:44 UTC. E1 replay

The run with Python 3.12, E1, the dev4 SRAM directory and the
two archive pairs matched all 22 cases. The receipt records 15
required rejections, 5 accepted controls and 2 frozen-tool blind
spots. Both complete DEF hashes match the retained evidence.
Both original empty feedback files gave zero entries and the
same count as their own extraction state. None was reconstructed
from a missing file. The existing raw archives have no saved
scale file.

Independently called the new `macro_feedback.inspect` on the
projection and temporary feedback for five controls. Empty and
historical inputs returned 0/0 and 14/9 entries/stretches. Exact
lower contact, the orphan box and a reversed x interval all
raised the intended errors.

## 22:45 UTC. Confirm scale and count semantics

The installed technology LEF is named `sg13cmos5l_tech.lef`.
An initial search for `*.tlef` missed it. The actual values are
1000 database units per µm and a 0.005 µm manufacturing grid.
The installed Magic setup starts from a 10 nm CIF scale and uses
`scalegrid 1 2` as needed to get 5 nm. In dev4,
`scripts/magic/extract_spice.tcl` records the rounded scale before
reading the design and saves feedback at the end. The Python
extraction step counts lines containing `Illegal overlap` in that
file. The geometry checker separately counts `feedback add`
commands. Neither count replaces checking the whole feedback
against its own DEF.

## 22:46 UTC. Full map result and format checks

With KLayout 0.30.5, the independent command below returned zero
and reported that the retained map equals the one rebuilt from
the installed dev4 LEF and GDS, including the internal connectivity.
It took 615.298 s elapsed, 92.033 s user CPU and 5.400 s system
CPU under contention. The map SHA-256 starts `8d644d1cfb7d741e`.
The two direct original DEF/feedback CLI invocations that followed
also returned zero with no markers.

```sh
name=RM_IHPSG13_1P_1024x16_c2_bm_bist
nice -n10 python3.12 -B "$CHIP/verif/layout/macro_supply.py" map --verify \
  "$SRAM/lef/$name.lef" "$SRAM/gds/$name.gds" "$CHIP/verif/layout/$name.supply.json"
```

One additional deliberately malformed input exposed a format risk.
Appending ` box 1600 69000 1800 69200 feedback  add "Other warning" medium`
on the **same** line after the normal feedback style, with two spaces
before `add`, still passed as one valid record in the frozen tool and
the first wrapper. This is outside the normal saved format. The
token reader in dev4 can see both commands. The revised reader
requires one complete command per line. The first placement
was already queued with the initial reader. Reopen its original
feedback with the revised reader before starting more layouts.
