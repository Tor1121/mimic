# Choosing the final chip on January 4

> **E1 rehearsal · Do not merge.** The [E1 physical record](adopting-e1.md#physical-record) requires a complete passing build and owner approval before adoption. Do not dispatch a workflow for this rehearsal. The following procedure is for the later build review.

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

   **Check peer timing separately.** Repeat the [USB and CAN comparison](../flow/reports/slow-inputs-50136308829.md) with the new slow netlist and its own SPEF. Retain the original 58 cases and include both page policies, the second match, the simultaneous replies and both 48 MHz receive tests. Require 64 distinct pin results on E1. Check the assumed input delay in the new configuration before using the phased variants. When regenerating the path reports, check that the script found the intended capture instances by their Q nets. Timing from one routed layout cannot establish capture order on another.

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

- `.github/workflows/gds.yaml` lines 149 — e73adb4045731ddec21634146d536380057f6a26
- `README.md` lines 44, 163, 288, 289, 311, 312, 316, 319, 321, 324, 348, 349, 350, 358, 362, 363, 418 — 50136308829, 154742780025, 58, 50136308744, 154651534896, 0.833579, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%, e8f5b9d, 115,239, 3.1.0rc1, 20.000, 20.833333, 15.727, 63.6 MHz
- `STATUS.md` lines 3, 20, 21, 22, 23, 26, 124, 156, 179, 185, 218, 219 — 50136308829, e8f5b9d, 3.1.0rc1, 0.71, 115,239, 48 MHz build, 20.833333, 0.833579, 177.135, 0.25, 177.135 ps, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%, 2.993470, 90,588,066, 43 exclusions, 58, 49012409936
- `docs/README.md` lines 33
- `docs/adopting-e1.md` lines 143, 207 — e73adb4045731ddec21634146d536380057f6a26
- `docs/ai-usage.md` lines 73 — 50136308829
- `docs/architecture.md` lines 500, 676, 681, 701, 707, 709, 710, 711, 712, 713, 714, 715, 716, 717, 718, 719, 726, 735, 736, 738, 743, 746, 747, 759, 764, 769, 771, 791, 801, 802, 804, 986, 1022, 1140, 1171, 1196, 1207, 1225, 1259, 1260, 1262, 1269, 1271, 1276, 1278, 1594, 1602, 2217 — 20.833333, 20.000, 50136308829, e8f5b9d, 48813873266, 49151044998, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%, 0.833579, 5.106772, 5.592595, 15.727, 177.135, 177.135 ps, 2.993470, 58, 115,239, 49392918203, 3.1.0rc1, 0.71, 48195595475, 47966528228, 48022732705, 47703655657, 1,724 by 711, 1,225,260, 1.22526, 1,208,170, 0.25, 47393454475, 47473309756, 47522634291, 47680974386, 47745599249, 47996717517
- `docs/bench-session.md` lines 116 — 58
- `docs/check-it-yourself.md` lines 63, 211, 212, 213, 270, 272, 278, 282, 290, 312, 314, 315, 362 — 58, 115,239, 2,931, 50136308829, e8f5b9d, 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, 154742780003, 154742780025, e73adb4045731ddec21634146d536380057f6a26, 34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad, 7ab2068a74899718942b8e8e1afea06298339c79c871d1ae9240031b08699bf7, e73adb40
- `docs/codex-experiment.md` lines 5, 6, 8, 18, 21, 70, 75, 81, 115, 158, 162, 194, 210, 211, 214, 236, 274, 289, 338, 339, 527, 544, 545, 551, 582, 732 — 20.833333, 40%, 0.8335786, 0.1771352, 602,818, 2,993,470, 115,239, 0.8336, 0.1771, 49.90%, 49.20%, 49486185800, 49671923461, 48 MHz build, 49768333984, 49873259871, 90,588,066, 5,323 chips, 2,931, 50190708259, 154787012471, 49671923355, 152998047012, 3.1.0rc1
- `docs/demo.md` lines 272 — 50136308829, 154742780025
- `docs/glossary.md` lines 137
- `docs/info.md` lines 38, 39 — 20.833333, 50136308829, e8f5b9d
- `docs/memory-waiver.md` lines 5, 8, 14, 15, 16, 22, 25, 29 — 115,239, 50136308829, e8f5b9d, 154596672313, 154742780105, 3.36, 3.78, 240.16, 340.24, 154742780096
- `docs/no-host.md` lines 166, 174 — 50136308829, 7ab2068a74899718942b8e8e1afea06298339c79c871d1ae9240031b08699bf7
- `docs/start-here.md` lines 350, 351, 408, 412, 413, 414, 415 — 58, 50136308744, 154651534896, 50136308829, e8f5b9d, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%, 20.000, 0.833579, 20.833333, 177.135, 177.135 ps, 115,239
- `docs/timing-margins.md` lines 6, 7, 15, 17, 18, 19, 26, 27, 28, 29, 37 — 0.833579, 0.177135, 0.833579 ns, 0.177135 ns, 0.250, 0.250 ns, 1.066487, 1.08 V, 125 °C, 5.106772, 0.510680, 1.20 V, 25 °C, 5.592595, 1.32 V, −40 °C, 50136308829, e8f5b9d, 40%, 20.833333, 20.833333 ns, 50190708259, 154787012471, 17172621492, 0.250000 ns
- `docs/tour.md` lines 173, 174, 189, 190, 191 — 58, 50136308744, 154651534896, 50136308829, e8f5b9d, 115,239, 20.000, 0.833579, 20.833333, 15.727, 63.6 MHz, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%
- `docs/tutorial.md` lines 213 — 50136308829, 154742780025
- `docs/verification.md` lines 41, 42, 43, 44, 46, 412, 465, 467, 468, 469, 941, 1059, 1112, 1150, 1317, 1354, 1355, 1361, 1362, 1363, 1375, 1378, 1379, 1410 — 50136308744, 154651534197, 58, 154651534896, 49671923461, 2,931, 19,265, 5,572, 2,559, 90,588,066, 5,323 chips, 43 exclusions, 50136308829, e8f5b9d, 48003067978, 48147685481, 48410128481, 154742780003, 13, 5 register bits in 2 recoded states, 3 absent, 48524836615, 154742780025
- `info.yaml` lines 8 — 48000000
- `src/config.json` lines 14, 31, 32, 59, 65, 76, 88, 166, 227 — 0302, 47732062755, 40, 20.833333, 47782982684, 48723576233, 3.36, 3.78
- `src/pdn_cfg.tcl` lines 11 — 48406759052
- `sw/tests/test_build_of_record.py` lines 9, 10, 11, 12, 20, 28, 30, 31, 36, 42 — 50136308829, e8f5b9d, 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, 49392918203, 602,818, 2.993470, 0.833579, 177.135, 115,239, 58, 177.135 ps
- `sw/tests/test_check.py` lines 194, 199, 201 — e73adb40, 49179121327
- `sw/tests/test_clock_claims.py` lines 44
- `sw/tests/test_competition_pages.py` lines 38
- `sw/tests/test_docs.py` lines 90, 95, 103
- `sw/tests/test_e1_layout.py` lines 38, 45 — 20.833333
- `sw/tests/test_fresh_reader.py` lines 62, 64, 65
- `sw/tests/test_fresh_reader_2.py` lines 14, 15, 16, 26 — 154787012471, 602_818, 1_208_170, 1_225_260
- `sw/tests/test_front_page_picture.py` lines 29, 31, 44
- `sw/tests/test_sram_checks.py` lines 143
- `sw/tests/test_trim_macro_lef.py` lines 72
- `tools/e1_layout.py` lines 73 — 20.833333
- `verif/final/input_paths.tcl` lines 1, 10 — 50136308829, 20.833333
- `verif/final/record.py` lines 90, 147 — 20.833333
- `verif/final/sta.tcl` lines 16 — 20.833333
- `verif/formal/e1/legacy.py` lines 23 — 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb
- `verif/layout/corner.tcl` lines 3 — 3.1.0rc1
- `verif/layout/test_clock_target.py` lines 15, 16, 18, 19 — 48000000, 40
- `verif/layout/test_minimum.py` lines 60, 63
- `verif/layout/test_repair.py` lines 35
- `verif/layout/test_strength.py` lines 29, 33
- `verif/phase/README.md` lines 12, 65 — 50136308829
- `verif/real/plan.tsv` lines 488 — 2931
- `verif/real/results.tsv` lines 653 — 2566

### Preserve dated evidence

- `docs/ai-usage-log.md` lines 1486, 1502, 1506, 1537 — 48 MHz build, 50136308829, e8f5b9d, 3.1.0rc1
- `docs/eth-rx-notes.md` lines 373 — 3.1.0rc1
- `docs/program-limits.md` lines 10 — e8f5b9d
- `docs/store-study.md` lines 746 — e73adb40, 3.1.0rc1
- `docs/verification-log.md` lines 15, 60, 91 — 50136308829, e8f5b9d, 50190708259, 49931561428, 49980461361, 50136308744, 0.833579, 0.177135, 2,993,470, 48723576233, 0.25, 48134690981, 48141617025, 48147542970, 48191899317, 3.1.0rc1, 0.71
- `flow/fpga/de10_standard/de10_mimic.sdc` lines 2 — 20.000
- `flow/fpga/de10_standard/sim/test_session.py` lines 12 — 48 MHz build
- `flow/reports/final-chip-50136308829-pins.csv` filename — 50136308829
- `flow/reports/final-chip-50136308829-reset.csv` filename — 50136308829
- `flow/reports/final-chip-50136308829.md` lines 1, 39, 78, 80, 88, 98, 99, 101, 104, 105, 107, 108, 109, 110, 111, 116, 117, 120, 122, 123, 126, 127, 128, 136, 154, 167 — 50136308829, e8f5b9d, 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, e73adb4045731ddec21634146d536380057f6a26, 3.1.0rc1, 0.8335786, 1.0664869, 5.1067716, 5.5925945, 0.1771352, 1,208,170, 1,225,260, 49.90%, 49.20%, 6.59%, 602,818, 79,673.7, 2,993,470, 20.833333, 0.71, 115239, 5572, 19265, 2559, 2931, 58, 7ab2068a74899718942b8e8e1afea06298339c79c871d1ae9240031b08699bf7
- `flow/reports/fresh-machine-2026-12-14.md` lines 70 — e73adb40
- `flow/reports/fresh-reader-2-2026-12-20.md` lines 48, 49, 50, 53, 96, 107, 116 — 50136308829, 154742780025, 58, 115,239, 154787012471, 0.833579, 0.177135, 154742780003, 2,559, 5,572, 19,265, 1,225,260, 1,208,170, 602,818, 49.90%, 49.20%
- `flow/reports/fresh-reader-2026-12-19.md` lines 54, 63, 65, 66, 82 — 115,239, 90,588,066, 43 exclusions, 58, 2,931, 5,572, 19,265, 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, 50136308829, 50136308744, 49179121327
- `flow/reports/gates-with-delays-2026-12-16.md` lines 201, 203 — 3.1.0rc1, e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/gates-with-delays-48-2026-12-16.md` lines 10, 169, 201, 207, 211, 218 — 20.833333, 2,566, 2,931, 40%, 602,818, 2,993,470, 0.8335786, 0.1771352, e73adb4045731ddec21634146d536380057f6a26, 7ab2068a74899718942b8e8e1afea06298339c79c871d1ae9240031b08699bf7
- `flow/reports/gates-with-delays-trial-2026-12-15.md` lines 121, 123 — 3.1.0rc1, e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/layout-spread-2026-12-14.md` lines 81, 82 — 3.1.0rc1, e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/memory-outline-2026-12-20.md` lines 23, 54, 58, 71, 72, 118, 119, 123 — e73adb4045731ddec21634146d536380057f6a26, 3.36, 3.78, 240.16, 340.24, 115,239, 50136308829, e73adb40, 3.1.0rc1, 40%
- `flow/reports/open-drain-2026-12-15.md` lines 432, 463, 514, 613, 668 — 2566, 2931, 2559, 5572
- `flow/reports/protocol-candidates-2026-12-17.md` lines 3 — e8f5b9d
- `flow/reports/receive-edges-50136308829.csv` filename — 50136308829
- `flow/reports/receive-phase-50136308829.csv` filename — 50136308829
- `flow/reports/receive-phase-50136308829.md` lines 1, 17, 18, 19, 113, 134, 168, 189, 190, 191 — 50136308829, e8f5b9d
- `flow/reports/receive-pins-50136308829.csv` filename — 50136308829
- `flow/reports/rules-check-2026-12-20.md` lines 32, 40, 41, 44, 48, 49, 93 — 50136308829, e8f5b9d, 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, 154596672313, 154742780096, 154742780105, 154742780025, 49.90%, 6.59%, 1.22526, 115,239, 58
- `flow/reports/slow-inputs-50136308829.csv` lines 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79 — 50136308829
- `flow/reports/slow-inputs-50136308829.md` lines 15, 18, 20, 24, 39, 137 — 50136308829, e8f5b9d, 20.833333
- `sw/tests/test_heldout.py` lines 21
- `sw/tests/test_heldout_2.py` lines 27
- `sw/tests/test_heldout_3.py` lines 36
- `sw/tests/test_macro_supply.py` lines 48, 99 — 3.36, 3.78
- `verif/replay/README.md` lines 87 — 90,588,066, 43 exclusions

<!-- end inventory -->
