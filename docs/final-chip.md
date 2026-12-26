# Choosing the final chip on January 4

The [trial page](../flow/reports/final-chip-50136308829.md) records the time each pad released. All three corners passed the one-period limit and failed the original 1 ns assertion. Keep both results with the build.

## Change the record in this order

1. Before editing references, run `python3 verif/final/inventory.py --lines` from the repository root. Save its output. The generated index below includes standalone figures, job links and tests. Inspect historical columns separately. Keep earlier experiments, witness logs and dated reports tied to their original builds.
2. Choose a complete green `gds` run on the final source. Save the run ID from its URL, commit, `git rev-parse COMMIT:src`, submission and archive digests before expiry. The viewer and front-page picture follow deployments. Check them against the chosen GDS.
3. On a checkout with the same design and pin suite, run `gh workflow run final-chip.yaml -f run_id=RUN_ID` after the workflow reaches the default branch. Download the input, result and final-chip artifacts. Rerun all jobs together if needed. Reject missing evidence, mismatched hashes or a failed line. Inspect the omissions for each timed corner. Repeat the [receive sweep](../verif/phase/README.md) on the chosen route. Replace the phase ranges and pin examples with a new dated report and check whether the USB program advice still holds.
4. Record the new measurements in a new row in [the log](verification-log.md). Replace the live build date, run, job and artifact links, short commit, full source tree, tool versions, process and netlist checksums. Refresh the separate area report and verification links only from runs on that same source. Keep the older example in the [local guide](check-it-yourself.md) historical.
5. Update the timing table, all six slacks, clock period, uncertainty, path lengths and derived frequencies. Recompute cell, memory, core and die areas, percentages and wire units. Confirm placement, rule counts, macro bounds and supply exceptions against the new reports. Review the comparison cut sizes, inverted and recoded registers, latch and pin counts, replay scope and exclusions. Then carry the measurements through the datasheet, overview pages, walkthroughs, diagrams and status.
6. Change the build constants and numerical expectations in the listed tests together with the claims they protect. Revisit the clock and suite membership guards if the configuration changes. Refresh the scanner's numeric variants, regenerate with `python3 verif/final/inventory.py --write`, and run it again without options. Review every remaining old match with the saved scan. The text search flags candidates. It cannot infer that an unlabeled new number describes this build.
7. In a fresh full clone, run `cd sw && python3 -m pytest -q tests/test_docs.py`. Run the entire software suite in both decoder environments with zero skips, then confirm the proof, lockstep, replay, layout and pin jobs before publishing. Archive the page with its evidence and record any checks still open.

## Reading the evidence page

The [workflow](../.github/workflows/final-chip.yaml) takes the numeric ID at the end of a run URL. Start it from a trusted revision with full build history while the artifacts and logs are still available. The green build, both archives, the copied design files, the routed proof's netlist hash and every job must agree. The dispatch commit can include newer software or documentation. Its `src` tree, design metadata, flow plugins and pin tests must match the build. The page identifies both commits. Each worker checks the file digests again and carries the entire manifest through to the summary. A different dispatch attempt, even on identical source, fails the join.

The first rows use the submission's final metrics, precheck XML and that run's own successful jobs. Read slack as the worst slack over all timed paths. The clock allowance is already included. Cell area excludes the macro and fillers. The wire figure is detailed routing. The [memory waiver](memory-waiver.md) still matters even with a green precheck. The supply job rebuilds the process map, checks stripes and overlaps and confines the layout markers to the macro. The [equivalence argument](verification.md) compares the cut circuits twice, with opposite fills for undefined values. A changed gate must also fail. The latch job checks the structure of each enable.

### Three measurements on the submission

1. **Layout connectivity.** [The reader](../verif/final/layout.py) joins touching drawing polygons on Metal1 through Metal4 and connects adjacent layers through Via1 through Via3. It transforms pin labels with each placement and uses the SRAM pin rectangles in place of the macro interior. It compares graphs of cell types, individual pin names, top port bits and connected nets. Instance order and internal names may differ. A floating clock-load output must remain isolated. The cell inventory includes filler and decoupling cells, which have no signal terminals. The check catches missing connections, bridges and pin swaps that change this graph. It trusts the master names and pin labels. It does not extract transistors, check the logic inside a cell or SRAM, establish power continuity, or inspect metal with no signal terminal. The flow's LVS and supply checks remain separate.
2. **Routed pin timing.** [OpenSTA](../verif/final/sta.tcl) reads the submitted netlist, nominal SPEF and each pair of timing libraries. Fast uses the −55 °C SRAM model with −40 °C logic. One simulation per corner runs the [original cases](../verif/final/order.txt) in approximate shortest-first order. It keeps their stimulus clocks, including the default 20 ns stress clock. After 290 minutes including annotation it finishes the current case, reserving time for the audit and upload before the 355-minute job limit. A timeout, an empty selection, a failed test or a missing result fails the job. Read the names on each line as the exact coverage. The remaining cases are unrun.

   The simulator selects min, typical and max respectively at fast, typical and slow. The [adapter](../flow/sdf/prepare.py) renames escaped instances in temporary copies and collapses the sixteen SRAM clock-to-output arcs to a single bus arc, using the minimum at fast and maximum otherwise. It removes the indexed SRAM timing checks. The simulator ignores conditional delays and timing checks. The [audit](../verif/final/audit.py) matches each interconnect creation and delay write, and reads unconditional cell paths back through VPI within 5 ps. A write log cannot prove the waveform on each wire. These simulations supplement static timing.

   To finish a local run that already exercised reset, keep its entire directory. For the same verified input and corner, copy `raw.sdf`, `sta.log` and `reset.log` into a new directory. From there run the same `sim.sh` command with `DEADLINE` unset and `COMPLETED_CASES` set to the line count of the first `started.txt`. This repeats reset and runs the remaining cases. In `verif/final/audit.py`, `timed(new_dir, corner, previous=old_dir)` takes directory paths as `Path` objects. It checks identical netlist and delay inputs, checks both annotation logs and requires complete coverage. A repeated case counts once and a failure in either run stands.

   **Check peer timing separately.** Repeat the [USB and CAN comparison](../flow/reports/slow-inputs-50136308829.md) with the new slow netlist and its own SPEF. Keep the original results in the 58-case count. Check the assumed input delay in the new configuration before using the phased variants. When regenerating the path reports, check that the script found the intended capture instances by their Q nets. Timing from one routed layout cannot establish capture order on another.

   **Reset has two verdicts.** The [original 1 ns assertion](../test/test.py#L251-L278) was written for simulation without wire delays. It samples between clock edges to check that reset disables the pads without having to wait for another rising clock. It remains in the pin results with its original timing. The [monitor](../verif/final/release.py) records the same stimulus at the pins. After the test drives all eight bidirectional pads, it timestamps falling `rst_n` and every change of `uio_oe` and `uo_out` for 100 ns. It lets the observation finish even if the assertion fails, then propagates the failure.

   The separate [release check](../verif/final/reset_check.py) allows one full period at the submitted 48 MHz, or 20.833 ns rounded down to whole picoseconds. This is a proposed digital bus handoff rule. A controller that waits one period after asserting reset should find all eight enables low before driving the shared pins. Timing starts at reset assertion, independent of clock phase. The test itself uses a 20 ns clock. The last enable to fall determines release. No enable may turn back on, and the eight dedicated outputs must settle low by the same deadline and stay low for the rest of the window. See `release.txt` in each corner artifact for pin values and elapsed picoseconds. This measures a simulated change of output enable. Allow separately for pad turn-off, board timing and any external device's requirements.

   The typical SDF header uses the common voltage and temperature when both bounds agree. The SDF writer gives the active-low reset-to-Q arcs an empty rise and zero fall on the trial build. The audit requires zero readback for that missing rise. A separate timing run enables asynchronous clear arcs, sets the reset input delay to zero and traces falling reset to the eight falling output enables. Its minimum and maximum unconstrained path delays give context for the original test's 1 ns assertion. These path estimates are separate from the simulated transition times.
3. **Average core power.** The [stimulus](../verif/final/activity.py) runs functional gates with a 20,834 ps clock, the nearest even picosecond period to 48 MHz. Capture begins after reset for idle, at the first start bit for five UART bytes, or at the host's first D+ fall for an eight-byte full-speed USB control read. Each trace continues to the end of the test, including host service and gaps. The checker verifies the clock, pin transitions and protocol assertions. OpenSTA reads the gate-pin VCD and nominal SPEF at 1.20 V and 25 °C with a 20.833333 ns clock. It adds library internal, capacitive switching and leakage power. The estimate depends on the chosen window and models. The SRAM contributes only leakage in this report. There is no allowance for delay-induced glitches, external loads, pads, regulators or board losses. It is neither peak power nor a silicon measurement.

The software row runs the complete suite against the dispatch checkout with both decoder environments. Its recorder compares eligible models with compiled Verilog at each clock. It reports deliberately altered models separately. Expected failures remain visible. A skip or a replay below the existing forty-million-clock floor fails the check.

### Prove that the checks can fail

Every dispatch reads back a GDS copy with a Metal4 clock-to-reset short, corrupts a nonzero simulated wire delay by 1 ns in the audit data at each corner, and presents the idle trace as UART traffic. For each passing release trace the audit also holds bit 0 high until 20.834 ns on a copy and requires the one-period check to fail. Each control must fail for its intended reason. The job fails if one escapes. Run `python3 -m unittest discover -s verif/final` for the small controls, including changed source, damaged artifacts, mixed results, absent parasitics and a software skip.

## Generated reference index

Use the line numbers with the revision that produced this list. A single page can mix a current row and historical trials. Keep the dated rows, even if a number happens to match. The configuration files and test guards below are cross-checks. Change them only when their assumptions change. The scanner omits this page and its own source.

<!-- inventory -->

### Review current claims and their guards

- `.github/workflows/gds.yaml` lines 247 — e73adb4045731ddec21634146d536380057f6a26
- `README.md` lines 55, 175, 310, 311, 329, 330, 334, 337, 340, 365, 366, 367, 377, 378, 433 — 51821489180, 160295971650, 66, 51772929832, 160054381903, 0.787452, 51856007114, 160319699265, 666,224, 55.14%, 54.37%, 140,183, 11.60%, ab19b3b, 229,420, 20.046, 20.833333, 15.351, 65.1 MHz
- `STATUS.md` lines 18, 19, 20, 21, 24, 122, 154, 178, 184, 217, 218 — 51821489180, ab19b3b, 229,420, 48 MHz build, 20.833333, 0.25, 0.787452, 208.042 ps, 51856007114, 160319699265, 666,224, 55.14%, 54.37%, 140,183, 11.60%, 3.212410, 121,936,245, 66, 49012409936
- `docs/README.md` lines 32
- `docs/ai-usage.md` lines 77 — 51821489180
- `docs/architecture.md` lines 501, 675, 680, 681, 699, 700, 708, 710, 711, 712, 713, 714, 715, 716, 717, 718, 719, 720, 727, 736, 737, 739, 744, 747, 748, 760, 765, 770, 772, 792, 802, 803, 805, 987, 1023, 1141, 1172, 1197, 1208, 1226, 1260, 1261, 1263, 1270, 1272, 1277, 1279, 1597, 1605, 2215 — 20.833333, 20.046, 51821489180, ab19b3b, 48813873266, 49151044998, 51856007114, 160319699265, 666,224, 55.14%, 54.37%, 140,183, 11.60%, 0.787452, 5.482205, 5.823087, 15.351, 208.042 ps, 3.212410, 66, 229,420, 49392918203, 3.1.0rc1, 0.71, 48195595475, 47966528228, 48022732705, 47703655657, 1,724 by 711, 1,225,260, 1.22526, 1,208,170, 0.25, 47393454475, 47473309756, 47522634291, 47680974386, 47745599249, 47996717517
- `docs/bench-session.md` lines 114 — 58
- `docs/check-it-yourself.md` lines 61, 210, 211, 212, 268, 269, 271, 277, 281, 289, 311, 313, 314, 361 — 66, 229,420, 3,161, 51821489180, ab19b3b, b0841dcb7fb8258fb819c07806b8d01dd1a71741, 160295971679, 160295971650, e73adb4045731ddec21634146d536380057f6a26, 34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad, 02f5f9c89f6ba0c453fef33c07c8fdcb6e960e1bb58d4d16a804eb9dc21ff8ef, e73adb40
- `docs/codex-experiment.md` lines 8, 9, 11, 21, 24, 73, 78, 84, 118, 161, 165, 197, 213, 214, 217, 239, 277, 292, 341, 342, 530, 547, 548, 554, 585, 735 — 20.833333, 40%, 0.8335786, 0.1771352, 602,818, 2,993,470, 115,239, 0.8336, 0.1771, 49.90%, 49.20%, 49486185800, 49671923461, 48 MHz build, 49768333984, 49873259871, 90,588,066, 5,323 chips, 2,931, 50190708259, 154787012471, 49671923355, 152998047012, 3.1.0rc1
- `docs/demo.md` lines 272 — 51821489180, 160295971650
- `docs/glossary.md` lines 135
- `docs/info.md` lines 36, 37, 38, 39 — 20.833333, 51821489180, ab19b3b, 0.787452, 0.208042
- `docs/memory-waiver.md` lines 3, 6, 14, 18, 23, 26, 30 — 229,420, 51821489180, ab19b3b, 160295971683, 51820652662, 3.36, 3.78, 160295971618
- `docs/no-host.md` lines 164 — 50136308829
- `docs/start-here.md` lines 349, 350, 406, 407, 411, 412, 413, 414 — 66, 51772929832, 160054381903, 51821489180, ab19b3b, 51856007114, 160319699265, 666,224, 55.14%, 54.37%, 140,183, 11.60%, 20.046, 20.833333, 0.787452, 208.042 ps, 229,420
- `docs/timing-margins.md` lines 3, 4, 5, 13, 15, 16, 17, 24, 25, 26, 34 — 0.787452, 0.208042, 0.787452 ns, 0.208042 ns, 0.250, 0.250 ns, 1.068043, 1.08 V, 125 °C, 5.482205, 0.540577, 1.20 V, 25 °C, 5.823087, 1.32 V, −40 °C, 51821489180, ab19b3b, 20.833333, 20.833333 ns, 51856007114, 160319699265, 0.250000 ns
- `docs/tour.md` lines 175, 176, 191, 192, 193 — 66, 51772929832, 160054381903, 51821489180, ab19b3b, 229,420, 20.046, 20.833333, 15.351, 65.1 MHz, 0.787452, 51856007114, 160319699265, 666,224, 55.14%, 54.37%, 140,183, 11.60%
- `docs/tutorial.md` lines 211 — 51821489180, 160295971650
- `docs/two-step-check.md` lines 72, 77, 78 — 51821489180, 51855436394
- `docs/verification.md` lines 39, 40, 41, 42, 44, 410, 463, 465, 466, 467, 943, 1061, 1114, 1152, 1319, 1356, 1357, 1363, 1364, 1365, 1377, 1380, 1381, 1412 — 51772929832, 160054381834, 66, 160054381903, 3,161, 21,059, 6,079, 2,819, 90,588,066, 5,323 chips, 43 exclusions, 51821489180, ab19b3b, 48003067978, 48147685481, 48410128481, 160295971679, 13, 5 register bits in 2 recoded states, 4 absent, 48524836615, 160295971650
- `info.yaml` lines 8 — 48000000
- `src/config.json` lines 14, 31, 34, 35, 71, 77, 88, 100, 175, 240 — 0302, 47732062755, 51656932101, 58, 20.833333, 47782982684, 48723576233, 3.36, 3.78
- `src/pdn_cfg.tcl` lines 11 — 48406759052
- `sw/tests/test_build_of_record.py` lines 9, 10, 11, 12, 20, 28, 30, 31, 35, 40 — 51821489180, ab19b3b, b0841dcb7fb8258fb819c07806b8d01dd1a71741, 49392918203, 666,224, 3.212410, 229,420, 66, 0.787452, 208.042 ps
- `sw/tests/test_check.py` lines 194, 199, 201 — e73adb40, 49179121327
- `sw/tests/test_clock_claims.py` lines 44
- `sw/tests/test_competition_pages.py` lines 38
- `sw/tests/test_docs.py` lines 90, 95, 103
- `sw/tests/test_fresh_reader.py` lines 62, 65, 72
- `sw/tests/test_fresh_reader_2.py` lines 14, 15, 16, 22 — 160319699265, 666_224, 1_208_170, 1_225_260, 154787012471, 602_818
- `sw/tests/test_front_page_picture.py` lines 29, 31, 44
- `sw/tests/test_parts.py` lines 124, 172, 775 — 48000000
- `sw/tests/test_sram_checks.py` lines 140
- `sw/tests/test_trim_macro_lef.py` lines 72
- `verif/final/input_paths.tcl` lines 1, 10 — 50136308829, 20.833333
- `verif/final/record.py` lines 90, 147 — 20.833333
- `verif/final/sta.tcl` lines 16 — 20.833333
- `verif/layout/test_clock_target.py` lines 15, 16, 18, 19 — 48000000, 58
- `verif/layout/test_minimum.py` lines 83, 86
- `verif/layout/test_repair.py` lines 35
- `verif/layout/test_strength.py` lines 29, 33
- `verif/real/followup/evaluate.tsv` lines 345 — 2819
- `verif/real/plan.tsv` lines 488 — 2931
- `verif/real/results.tsv` lines 653, 685 — 2566, 2819
- `verif/real/second.tsv` lines 276 — 2819

### Preserve dated evidence

- `docs/ai-usage-log.md` lines 1486, 1502, 1622 — 48 MHz build, 51821489180
- `docs/eth-rx-notes.md` lines 371 — 3.1.0rc1
- `docs/store-study.md` lines 744 — e73adb40, 3.1.0rc1
- `docs/verification-log.md` lines 13, 58, 89 — 50136308829, 50190708259, 49931561428, 49980461361, 50136308744, 0.833579, 0.177135, 2,993,470, 48723576233, 0.25, 48134690981, 48141617025, 48147542970, 48191899317, 3.1.0rc1, 0.71
- `flow/fpga/de10_standard/de10_mimic.sdc` lines 2 — 20.000
- `flow/fpga/de10_standard/sim/test_session.py` lines 12 — 48 MHz build
- `flow/reports/dev4-51821489180/5-netgen-lvs--lvs.netgen.rpt` lines 1357 — 3161
- `flow/reports/dev4-51821489180/README.md` lines 1, 4 — 51821489180
- `flow/reports/final-chip-50136308829-pins.csv` filename — 50136308829
- `flow/reports/final-chip-50136308829-reset.csv` filename — 50136308829
- `flow/reports/final-chip-50136308829.md` lines 88, 98, 99, 101, 104, 105, 107, 108, 109, 110, 111, 116, 117, 120, 122, 123, 126, 127, 128 — e73adb4045731ddec21634146d536380057f6a26, 3.1.0rc1, 0.8335786, 1.0664869, 5.1067716, 5.5925945, 0.1771352, 1,208,170, 1,225,260, 49.90%, 49.20%, 6.59%, 602,818, 79,673.7, 2,993,470, 20.833333, 0.71, 115239, 5572, 19265, 2559, 2931, 58
- `flow/reports/fresh-machine-2026-12-14.md` lines 70 — e73adb40
- `flow/reports/fresh-reader-2-2026-12-20.md` lines 49, 50, 53, 96, 107, 116 — 154742780025, 58, 115,239, 154787012471, 0.833579, 0.177135, 154742780003, 2,559, 5,572, 19,265, 1,225,260, 1,208,170, 602,818, 49.90%, 49.20%
- `flow/reports/fresh-reader-2026-12-19.md` lines 54, 63, 65, 66 — 115,239, 90,588,066, 43 exclusions, 58, 2,931, 5,572, 19,265
- `flow/reports/gates-with-delays-2026-12-16.md` lines 201, 203 — 3.1.0rc1, e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/gates-with-delays-48-2026-12-16.md` lines 10, 169, 201, 207, 211 — 20.833333, 2,566, 2,931, 40%, 602,818, 2,993,470, 0.8335786, 0.1771352, e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/gates-with-delays-trial-2026-12-15.md` lines 121, 123 — 3.1.0rc1, e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/layout-spread-2026-12-14.md` lines 81, 82 — 3.1.0rc1, e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/memory-outline-2026-12-20.md` lines 23, 54, 58, 71, 118, 119, 123 — e73adb4045731ddec21634146d536380057f6a26, 3.36, 3.78, 240.16, 340.24, 115,239, e73adb40, 3.1.0rc1, 40%
- `flow/reports/open-drain-2026-12-15.md` lines 432, 443, 463, 514, 613, 668, 701 — 2566, 6079, 2931, 2559, 5572, 3161
- `flow/reports/program-deadlines-2026-12-17.md` lines 159 — 6079
- `flow/reports/receive-edges-50136308829.csv` filename — 50136308829
- `flow/reports/receive-phase-50136308829.csv` filename — 50136308829
- `flow/reports/receive-pins-50136308829.csv` filename — 50136308829
- `flow/reports/rules-check-2026-12-20.md` lines 40, 41, 48, 49 — 49.90%, 6.59%, 1.22526, 115,239, 50136308829, 58
- `flow/reports/slow-inputs-50136308829.csv` filename — 50136308829
- `flow/reports/slow-inputs-50136308829.md` lines 137 — 20.833333
- `sw/tests/test_heldout.py` lines 21
- `sw/tests/test_heldout_2.py` lines 27
- `sw/tests/test_heldout_3.py` lines 36
- `sw/tests/test_macro_supply.py` lines 48, 99 — 3.36, 3.78
- `verif/heldout/judge3/results.tsv` lines 24 — 3161
- `verif/heldout/runs3/usb_power_delivery/REPORT.md` lines 93 — 3161
- `verif/replay/README.md` lines 85 — 90,588,066, 43 exclusions

<!-- end inventory -->
