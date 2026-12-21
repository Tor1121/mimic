# Why the SRAM voltage-drop report stopped

20 December 2026 · Compared with `main` at `adcfebc`

**December already tested the same grid, connections and stripe mode with
the foundry outline.** The voltage-drop tool stopped before calculating a
drop. It saw nine VPWR stripes crossing Metal4 obstructions in the SRAM
abstract (LEF). The layout (GDS) has no Metal4 in those gaps. Turning off
the separate grid and overlap errors still gave the same stop.

I read the SRAM walkthrough linked from the competition's page
(29 September 2026, especially sections 3–5). It reports 0.46 mV worst
drop with every other array pair fed. Its two explicit waivers apply
**after** voltage-drop analysis in our flow. Neither explains that result.
The open question is whether its **512 × 32** macro also passes our
checker with the original LEF. The page gives no checker version or
per-net log that would establish why its run passed.

## Where the stripes cross the obstruction

I compared the two single-port `c2_bm_bist` macros at the walkthrough's
IHP revision `2bbec755dc67ca3db0261c3d6163e15735d66710` and December's
`e73adb4045731ddec21634146d536380057f6a26`. For each size the SHA-256
digest of each file agrees across revisions. I checked the original LEF
obstructions against the Metal4 shapes (GDS 50/0) using the map reader in
[`macro_supply.py`](../../verif/layout/macro_supply.py).

| Per instance | LEF / GDS digest prefixes | VPWR positions | Gaps blocked in LEF | Gaps containing Metal4 in GDS |
| --- | --- | ---: | ---: | ---: |
| 512 × 32 | `6e483caff960` / `c0da50c3e631` | 36 | 32 | 0 |
| 1024 × 16 | `a3eb8384eb52` / `1ed0af3f9cc3` | 20 | 16 | 0 |

Both have four continuous positive columns in the middle. In the arrays,
`VDD!` ends at local y = 38.825 µm and `VDDARRAY!` begins at 45.465 µm.
Inside that 6.64 µm gap the LEF blocks 39.085–45.205 µm, a 6.12 µm band.
A full-height stripe centred on either half crosses the band even at the
narrower grid width. Ground columns are continuous. Our mirror puts the
band at tile y = **295.035–301.155 µm**. Nine of our eleven positive
stripes cross it. The check copy opens all sixteen gaps, leaving the
pins and every other obstruction intact.

## Settings and December coverage

IR here means the voltage drop across the resistive grid. Lengths are in µm. The local settings come from [the configuration](../../src/config.json),
[grid definition](../../src/pdn_cfg.tcl), [stripe step](../../librelane_plugin_sram_pdn.py)
and [stripe geometry](../../odb_stripes.py). The older `FP_PDN_` names
on the page are aliases of the corresponding `PDN_` settings here.

| Setting | Walkthrough | Here and what December tested |
| --- | --- | --- |
| Tile and grid | 8 × 4, 1724.16 × 710.64. Vertical Metal4, `FP_PDN_MULTILAYER` 0, no upper mesh. | Same tile, `PDN_MULTILAYER` 0. `PDN_CFG` selects `src/pdn_cfg.tcl`, omitting the separate macro grid. The stock extra grid failed generation on 9 December (`48406759052`), before any IR report. The page names a grid file but gives no full definition. |
| Width and spacing | `FP_PDN_VWIDTH` 2.10, `FP_PDN_VSPACING` 3.52. Adjacent net centres are 5.62 apart. | Identical in December. These are base-grid values. Our replacement stripes take the full 2.81 column width. The page gives that pin width but no measured replacement width. Neither width avoids the band. |
| Pitch and offset | `FP_PDN_VPITCH` 44.96, `FP_PDN_VOFFSET` 6.15. One tile pair every four column pairs (4 × 11.24). First centres near x = 9.03 and 14.65. | Same settings and x phase. Both need corrections in the irregular middle and on the right array (0.67 shift). The suggested 11.24 pitch without a stripe step was neither the reported build nor a December control. It would still cross gaps. |
| Instances and pin faces | Two 416.64 × 191.34 blocks. Lower (3.36, 3.78) FS, upper (3.36, 340.20) N, Metal2 pins facing inward. | One 236.80 × 336.46 `RM_IHPSG13_1P_1024x16_c2_bm_bist` block, `u_core.u_store.u_sram`, at the same lower position and FS orientation, pins up. No December test of 512 × 32 or the stack. The earlier 512-word store was 16 bits wide and had the IR report off. Mirroring changes the height of a crossing, leaving it present. |
| `PDN_MACRO_CONNECTIONS` | Two matches per hierarchical instance, four total. Both `VDD!` and `VDDARRAY!` go to VPWR, `VSS!` to VGND in both matches. | Same two matches for our one instance throughout. The indexed names require different escaping there. A missed supply could float, but the December errors locate shorts at the band. Changing only the abstract cleared them. |
| Stripe step | `Project.ExtendPowerStripes` realigns the grid and adds full-height pairs. Keeps 0.5 clear of macro Metal4 signal pins. | Same step name and principle after `OpenROAD.GeneratePDN`, with the same 0.5 exclusion. Our general clearance is 0.24 and pin-face via margin 3. No second hard macro above ours. December compared two implementations here. The page does not establish that the implementations or chosen tracks match. |
| Mode | `EXTEND_STRIPES_SRAM_ARRAY_EVERY_OTHER` true, `EXTEND_STRIPES_SRAM_ALL_COLUMNS` false. 17 pairs per block to avoid signal pins on another macro. Grid only gives 10, all columns 36. The earlier 0.38 to 0.27 mV comparison used those two other modes. | Every-other true. Our plugin leaves all-columns at the script’s false default. Six grid pairs become eleven pairs. December tried 12 versus 22 stripes with earlier steps, with IR off. The untouched-LEF IR failure used 22. No all-columns IR control. More feeds can affect drop or crossing count. Any remaining split-column feed still crosses a blockage. |
| Halo and `ROUTING_OBSTRUCTIONS` | `FP_MACRO_HORIZONTAL_HALO` 2. Metal2–4 over both blocks. The lower example spans (3.36, 3.78) to (420.00, 192.50), 2.62 shy of the physical top. Upper coordinates omitted. | No explicit horizontal halo here (flow default 10). All three layers span (3.36, 3.78) to (240.16, 340.24). No December halo or inset sweep. These constrain cells and signal routing. The flow removes routing blockages after routing. The LEF's internal Metal4 obstruction remains. |

## Which checks can stop the build

| Check | Walkthrough | Here and what the trials establish |
| --- | --- | --- |
| Power grid | No value given for `ERROR_ON_PDN_VIOLATIONS` or a post-stripe recount. | On now. We recount after extension because generation sees cut stripes (13,579 violations in the early experiment). Off on 9 December and in `48611416406`. Ignoring that count cannot suppress the IR tool's own connectivity test. |
| Voltage drop | Reports results. No explicit `RUN_IRDROP_REPORT` value, invocation or resolved check inputs shown. | On now. Off on 9 December, so those passes say nothing about IR. On in the failed untouched controls and successful runs below. Skipping it produces no measurement. |
| Illegal overlaps | `ERROR_ON_ILLEGAL_OVERLAPS` 0. Extraction reported 22 entries on positive columns. | On now. Off in `48611416406` and on 9 December. This controls the response to extraction feedback, downstream of IR. |
| Magic design rules | `RUN_MAGIC_DRC` 0. No separate `ERROR_ON_MAGIC_DRC` value stated. | Runs here. `ERROR_ON_MAGIC_DRC` false makes Magic DRC findings nonfatal across the whole tile. The separate supply job requires a complete count, every box wholly inside SRAM and no rule naming Metal4 or M4. December ran it this way. Skipping this later step cannot change IR. |
| Layout checks | `RUN_KLAYOUT_DRC` 1 with the IHP CMOS5L deck, zero reported violations. XOR setting unstated. | `RUN_KLAYOUT_DRC` 0 and `RUN_KLAYOUT_XOR` 0 in the flow, including the December configuration. Precheck runs the foundry deck on the whole final GDS separately. No in-flow DRC/XOR toggle was tested as an IR remedy. |
| LVS, antenna and precheck | LVS clean. Extra input diodes described. Marker layers 25/0 and 16/0 accepted. | LVS stays on with the SRAM treated as a box with pins. Antenna repair and precheck stay on. Marker acceptance does not waive connectivity. No December comparison of extra diodes. |

The [waiver record](../../docs/memory-waiver.md) counts 115,239 Magic
boxes, all inside, in run `50136308829`. The separate temporary LEF
affects just the post-stripe grid check, IR report and Magic extraction
(overlaps and LVS). [The check steps](../../librelane_plugin_mimic.py)
verify the gaps against GDS before opening them. They restore the original
master or discard the copy. Placement, routing, stream-out and design-rule
checks use the original views.

## What the controls settle

- [10 December, outline control](../../docs/store-study.md#a-trimmed-outline-three-of-the-four-checks-back-on-december-10).
  With the earlier stripe step, `48479356595` used the trimmed LEF
  throughout and gave zero grid errors, 0.22 mV worst drop and no illegal
  overlaps. Restoring the original in `48480899198` gave nine grid
  violations. That control stopped at the grid check.
- [10–11 December, stripe step](../../docs/store-study.md#tiny-tapeouts-step-in-place-of-ours-december-10-and-11).
  In `48611416406` the replacement step finished and routing was clean.
  Even with grid and overlap errors disabled, the original LEF produced
  `PSM-0043` at the gaps, then `PSM-0069` in IR. With the same step and
  trimmed LEF, `48660543458` passed with both gates restored and both
  nets connected.
- [14 December, independent checks](../../docs/store-study.md#the-foundrys-outline-throughout-the-build-december-14).
  On the same build with no substitutions, the grid reported nine VPWR
  violations and zero VGND, IR found the same nine shorts and stopped on
  VPWR, and extraction split three crossings into two entries each.
  Giving just those checks the copy produced zero grid errors, 0.210 mV
  VPWR drop, 0.192 mV VGND rise, zero overlaps and matching LVS. The
  routed netlist and GDS geometry matched the earlier trimmed build.
  Run `49392918203` confirmed both nets connected with the temporary view.

**What remains plausible.** The strongest remaining possibility is how the
voltage-drop tool handles the obstructions. A different stripe selection
could avoid a short only if it avoids the offending intersections. The two macro sizes change the possible crossings, but both
have blocked gaps and the walkthrough itself reports overlaps. A change
of checker version, report options, stage or effective abstract could
matter even on identical geometry. December isolated the abstract here.
It did not compare checker versions or reproduce the walkthrough's routed
database. The two kit revisions alone cannot explain it through these
macro files. There is no evidence on the page of an undisclosed waiver.

## One proposed build, not run

**Test the 512 × 32 lower macro against the recorded 1024 × 16 failure
on the December flow.** Keep one block so the upper instance and a new
stripe implementation cannot change the comparison.

1. Start from `dd4905e` with the [December tools](layout-spread-2026-12-14.md),
   LibreLane `3.1.0rc1`, OpenROAD `lln-26.4.post5`, IHP `e73adb40`,
   Classic, 8 × 4, 25 ns and 40% requested density. Use the untouched
   `RM_IHPSG13_1P_512x32_c2_bm_bist` views throughout. Keep the instance
   path and use address bits 9–1 for the row and bit 0 for the masked
   half-word, registered for read selection. This preserves 16 Kibit.
2. Keep (3.36, 3.78) FS, horizontal halo 10 and full-footprint Metal2,
   Metal3 and Metal4 keep-outs to (420.00, 195.12). Keep both power
   mappings above and the local grid file. Set `PDN_MULTILAYER` 0,
   `PDN_VWIDTH` 2.10, `PDN_VSPACING` 3.52, `PDN_VPITCH` 44.96 and
   `PDN_VOFFSET` 6.15. Run the local extension immediately after grid
   generation on Metal4 with every-other true, all-columns off, clearance
   0.24 and pin-face margin 3. Record the actual stripe boxes and crossings.
3. Use plain `Mimic.CheckPowerGrid`, `OpenROAD.IRDropReport` and
   `Magic.SpiceExtraction`. No temporary master. Save the post-stripe and
   routed databases. Set `ERROR_ON_PDN_VIOLATIONS` false for this diagnostic
   so the grid count cannot prevent IR. Keep `RUN_IRDROP_REPORT` true,
   `ERROR_ON_ILLEGAL_OVERLAPS` true, `RUN_MAGIC_DRC` true,
   `ERROR_ON_MAGIC_DRC` false and both in-flow KLayout switches off.
   Run the checks independently from the saved states even if IR stops.
   Use the typical 1.20 V, 25 °C corner, VPWR at 1.20 V and VGND at 0 V.
   If VPWR aborts first, check VGND separately on the same database.
   Retain the grid counts, both net logs, extraction feedback, LVS and
   the real-shape check using a fresh map of this macro.

A repeat of `PSM-0043` at **y = 149.915–156.035 µm** followed by
`PSM-0069` would show that the walkthrough's macro also fails here.
A pass requires actual crossings, both nets fully connected and numerical
drop and rise results. That would isolate a difference associated with
the macro and its resulting geometry on this flow. An earlier routing
failure or missing stripes would leave the question open.

## What I did not check

I did not run a layout build or replay either voltage-drop analysis.
I did not inspect the walkthrough's implementation, resolved settings,
routed database or raw reports. One local build can settle whether its
macro reproduces the stop here. It cannot identify the exact historical
checker behaviour without those run records.
