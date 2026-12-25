# What the memory waiver covers

**Magic checked the whole layout. All 115,239 boxes it marked were inside
the foundry SRAM. None crossed the edge.** Tiny Tapeout's precheck passed
on the same layout, including the foundry's own design-rule check (DRC).
These are the results of [build 51821489180, commit `ab19b3b`](https://github.com/Tor1121/mimic/actions/runs/51821489180).

## What can stop the build?

1. **Magic runs in a job of its own.** It takes over an hour, because it
   finds errors by the hundred thousand inside the SRAM, and a job on
   GitHub ends after six hours. So [the build](../src/config.json) leaves it
   out (`RUN_MAGIC_DRC: false`) and the
   [`magic` job](https://github.com/Tor1121/mimic/actions/runs/51821489180/job/160295971683)
   runs it afterwards on the finished layout, with
   [the same step, version and settings](../verif/layout/magic.sh). It first
   compares the layout's SHA-256 with that of the build. On an earlier
   build we ran both ways: [the two reports were identical](https://github.com/Tor1121/mimic/actions/runs/51820652662).
2. **That job checks every box.** [The checker](../verif/layout/macro_supply.py)
   matches the count, reads the final placement (DEF) and uses the
   [foundry block dimensions](../verif/layout/RM_IHPSG13_1P_1024x32_c2_bm_bist.supply.json).
   The only allowed rectangle is `u_core.u_store.u_sram`, from
   (3.36, 3.78) to @@CORNER@@ µm. A box even partly outside fails,
   whatever the rule. Even inside, a rule naming Metal4 or M4 fails.
   Our power stripes cross the block on that layer. The log counts @@RULES@@
   rules, 115,239 inside, zero outside. None names Metal4. The test uses
   rule text and geometry. It cannot tell who drew a shape from a generic
   error message. [Tests](../sw/tests/test_macro_supply.py) reject a stray
   box, a stripe-layer error and an incomplete count.
3. **The [precheck log](https://github.com/Tor1121/mimic/actions/runs/51821489180/job/160295971618)
   shows IHP's SG13CMOS5L KLayout deck running on the submitted GDS.**
   No layout outside the block gets a waiver. The check used the whole
   chip, including SRAM. The deck itself skips rules that do not apply
   to this process.

[The temporary outline](store-study.md#the-foundrys-outline-throughout-the-build-december-14)
affects power connectivity, voltage drop and circuit extraction only.
It removes verified empty gaps for those checks. It leaves both
the routed layout and the GDS used for DRC intact. The build log reports
a match between layout and circuit (LVS) and connected shapes on both
VPWR and VGND.

The same checks are repeated with LibreLane 3.1.0.dev4 and the foundry's
unmodified outline: [the two-step check](two-step-check.md).

## What the published guidance says

The competition FAQ says precheck and shuttle sign-off use KLayout DRC.
Tiny Tapeout's example turns off Magic DRC for the SRAM markers. Here
Magic runs over the whole layout and the `magic` job checks every box.

The [competition FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/),
under “Magic DRC reports errors inside the SRAM macro. Is that a problem?”,
gives the condition this build meets.

> It’s fine to make Magic DRC non-fatal as long as the markers are all inside the macro.
