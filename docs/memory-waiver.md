# What the memory waiver covers

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** The dev4 flow uses the original outline. It checks extraction overlaps individually as well as rule boxes. Counts and temporary views below describe the earlier build. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

**Magic checked the whole layout. All 115,239 boxes it marked were inside
the foundry SRAM. None crossed the edge.** Tiny Tapeout's precheck passed
on the final chip, including the foundry's own design-rule check (DRC).
These are the results of [build 50136308829, commit `e8f5b9d`](https://github.com/Tor1121/mimic/actions/runs/50136308829).

## What can stop the build?

1. **Magic still runs.** [The setting](../src/config.json)
   `ERROR_ON_MAGIC_DRC: false` turns off the automatic stop on *any*
   Magic error, globally. The [build log](https://github.com/Tor1121/mimic/actions/runs/50136308829/job/154596672313)
   records 115,239 as a warning. The router reported zero final violations.
2. **The [supply job](https://github.com/Tor1121/mimic/actions/runs/50136308829/job/154742780105)
   checks every box.** [The workflow](../.github/workflows/gds.yaml) requires
   `drc.magic.rpt`. [The checker](../verif/layout/macro_supply.py) matches
   the count, reads the final placement (DEF) and uses the
   [foundry block dimensions](../verif/layout/RM_IHPSG13_1P_1024x16_c2_bm_bist.supply.json).
   The only allowed rectangle is `u_core.u_store.u_sram`, from
   (3.36, 3.78) to (240.16, 340.24) µm. A box even partly outside fails,
   whatever the rule. Even inside, a rule naming Metal4 or M4 fails.
   Our power stripes cross the block on that layer. The log counts seven
   rules, 115,239 inside, zero outside. None names Metal4. The test uses
   rule text and geometry. It cannot tell who drew a shape from a generic
   error message. [Tests](../sw/tests/test_macro_supply.py) reject a stray
   box, a stripe-layer error and an incomplete count.
3. **The [precheck log](https://github.com/Tor1121/mimic/actions/runs/50136308829/job/154742780096)
   shows IHP's SG13CMOS5L KLayout deck running on the submitted GDS.**
   It reports minimum DRC off, zero `nodrc_drw` polygons and a pass.
   No layout outside the block gets a waiver. The check used the whole
   chip, including SRAM. The deck itself skips rules that do not apply
   to this process.

[The temporary outline](store-study.md#the-foundrys-outline-throughout-the-build-december-14)
affects power connectivity, voltage drop and circuit extraction only.
It removes sixteen verified empty gaps for those checks. It leaves both
the routed layout and the GDS used for DRC intact. The build log reports
a match between layout and circuit (LVS) and connected shapes on both
VPWR and VGND.

## What the published guidance says

The competition FAQ says precheck and shuttle sign-off use KLayout DRC.
Tiny Tapeout's example turns off Magic DRC for the SRAM markers. Here
Magic runs over the whole layout and the supply job checks every box.

The [competition FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/),
under “Magic DRC reports errors inside the SRAM macro. Is that a problem?”,
gives the condition this build meets.

> It’s fine to make Magic DRC non-fatal as long as the markers are all inside the macro.
