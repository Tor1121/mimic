# Experiment branch `exp/sram-spike`: what is not this project's work

This branch is a trial build and is not meant to be merged. It asks one
question: does the chip of `main` still build with one of IHP's SRAM
macros in its block? Every check of the build runs as it does on `main`;
none is switched off or changed.

The first trials on these branches carried, copied unchanged, the script
`odb_stripes.py` and its flow step from
[kdp1965/ihp-um-janestreet-prism](https://github.com/kdp1965/ihp-um-janestreet-prism)
(commit 05a68dc, Apache License 2.0), another entry to the same
competition. **This branch no longer does.** What it has in their place:

| File here | What it is | Whose |
| --- | --- | --- |
| `flow/macro_stripes.py` | Moves each tile power stripe that the flow cuts at the macro onto the nearest supply column of the macro | This project's, written from the database's interface and tested in `sw/tests/test_macro_stripes.py`. The idea of moving a cut stripe onto the macro's nearest column is that entry's |
| `librelane_plugin_mimic.py` | The flow step that runs it | This project's |
| `src/pdn_cfg.tcl` | The flow's power-grid configuration | LibreLane's own file (Apache License 2.0), with the ten lines at its end left out; the file says why |

The macro settings in `src/config.json` (stripe pitch and offset, the
macro's position on the stripe grid, the power connections) follow that
repository's and Tiny Tapeout's own SRAM example
([urish/ttihp-sram-test](https://github.com/urish/ttihp-sram-test), Apache
License 2.0). The macro itself is IHP's, from the open PDK.

`src/mimic_scratch.v` and the empty module that names the macro's ports
are this project's.

## Two settings changed on December 9, at the project owner's decision

The first trial (explore run 48235423394) placed and routed without an
error and kept its timing, and then stopped in the flow's power-grid
analysis: OpenROAD's PSM reported "shorted shape" nine times, once for each
supply stripe that crosses the 6.6 um gap between a `VDD!` column and a
`VDDARRAY!` column of the macro, and nothing else. The macro's abstract
(LEF) marks that gap as occupied on Metal4. The macro's layout (GDS, from
the process's public library) has no Metal4 there, in any of its sixteen
gaps.

The owner was shown this and decided (December 9): go on past these nine
reports, with an exact check of our own in their place. So, in this
branch's `src/config.json`:

- `ERROR_ON_PDN_VIOLATIONS: false`. The flow's own description of this
  check: "power grid violations (as reported by OpenROAD PSM - you may
  ignore these if LVS passes)".
- `RUN_IRDROP_REPORT: false`. The voltage-drop report is the step that
  stopped: PSM refuses to analyse a grid in which it sees a short. It is a
  report, not a pass/fail check, and this build has none.

Nothing else is switched off. In particular the design-rule checks, the
overlap check and the comparison of layout with circuit run as in `main`;
if one of them fails because of the macro, that is reported to the owner
and not switched off.

In their place: `verif/layout/check_macro_supply.py` (to come with the
branch that carries the macro into the chip) checks, on the finished
layout and the macro's own layout file, that every supply shape over the
macro lies on a column of its own net or over empty space and keeps the
layer's spacing from everything else.

## Branch exp/store-build

The same flow settings with the real thing in place of the trial's test
pattern generator: the store of branch `hw/store-rtl` (`src/mimic_store.v`),
whose memory is this macro when `MIMIC_SRAM_MACRO` is defined. An
experiment to learn what the store costs in area and timing; never to be
merged as it is.

## Branch exp/store-build-512, from December 9, 10:10 UTC: two more checks may be passed, with two questions in their place

The second trial (gds run 48245371602) ran every check. Routing rules,
antennas and the comparison of layout with circuit pass. Two fail, and
both report the macro, not the chip:

- Magic's design-rule check: 115,228 boxes, every one inside the macro's
  outline (workflow run 48271348501 sorted them).
- The overlap check: 14 entries, the nine places where a supply stripe
  passes over the band that the macro's abstract calls occupied and its
  layout leaves empty.

This was put to the owner with the choices, and he decided as for the
power grid. On this branch:

- `ERROR_ON_MAGIC_DRC: false` and `ERROR_ON_ILLEGAL_OVERLAPS: false`. Both
  checks still run and still write their reports; the build goes on past
  their errors.
- In their place, in the build's `supply` job, `verif/layout/macro_supply.py
  drc` and `overlaps` read those reports: every box of Magic's must lie
  inside a macro's outline and none may be of a Metal4 rule; every overlap
  entry must be a supply stripe over the blockage where the macro's layout
  is empty. Either fails the run otherwise.

The purpose is to reach Tiny Tapeout's precheck, which has the process's
own design-rule check and runs only on a build that passed.

The `viewer` job is off on this branch for another reason: it publishes
the project's website, and a trial must not replace the chip's layout
there.

## Branch exp/store-build-1024a (December 9)

The 1,024-word store through the same build as `exp/store-build-512`:
the same four settings, the same questions in the `supply` job, the
viewer job off. The Verilog is the store's first wiring (commit
d0fd8b4b), because that is the one of which a trial with 1,024 words
kept its timing (explore run 48301245171, `k1024-first-hold2`: 1.76 ns
to spare, 168 ps of hold margin). Two settings differ from every other
branch and change no check: the hold margin the tools are asked for is
0.25 and 0.2 ns where it is 0.15 and 0.1. Before this build the first
wiring's own checks were run again on this commit: lint, the comparison
with the model on every clock (8 seeds of 4,000), the proofs, and the
test through the pins with the process's model of the macro.
