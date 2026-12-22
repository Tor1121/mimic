# Choosing the final chip on January 4

## Change the record in this order

1. Before editing references, run `python3 verif/final/inventory.py --lines` from the repository root. Save its output. The generated index below includes standalone figures, job links and tests. Inspect historical columns separately. Keep earlier experiments, witness logs and dated reports tied to their original builds.
2. Choose a complete green `gds` run on the final source. Save the run ID from its URL, commit, `git rev-parse COMMIT:src`, submission and archive digests before expiry. The viewer and front-page picture follow deployments. Check them against the chosen GDS.
3. On a checkout with the same design and pin suite, run `gh workflow run final-chip.yaml -f run_id=RUN_ID` after the workflow reaches the default branch. Download the input, result and final-chip artifacts. Rerun all jobs together if needed. Reject missing evidence, mismatched hashes or a failed line. Inspect the omissions for each timed corner.
4. Record the new measurements in a new row in [the log](verification-log.md). Replace the live build date, run, job and artifact links, short commit, full source tree, tool versions, process and netlist checksums. Refresh the separate area report and verification links only from runs on that same source. Keep the older example in the [local guide](check-it-yourself.md) historical.
5. Update the timing table, all six slacks, clock period, uncertainty, path lengths and derived frequencies. Recompute cell, memory, core and die areas, percentages and wire units. Confirm placement, rule counts, macro bounds and supply exceptions against the new reports. Review the comparison cut sizes, inverted and recoded registers, latch and pin counts, replay scope and exclusions. Then carry the measurements through the datasheet, overview pages, walkthroughs, diagrams and status.
6. Change the build constants and numerical expectations in the listed tests together with the claims they protect. Revisit the clock and suite membership guards if the configuration changes. Refresh the scanner's numeric variants, regenerate with `python3 verif/final/inventory.py --write`, and run it again without options. Review every remaining old match with the saved scan. The text search flags candidates. It cannot infer that an unlabeled new number describes this build.
7. In a fresh full clone, run `cd sw && python3 -m pytest -q tests/test_docs.py`. Run the entire software suite in both decoder environments with zero skips, then confirm the proof, lockstep, replay, layout and pin jobs before publishing. Archive the page with its evidence and record any checks still open.

<!-- inventory -->

### Review current claims and their guards

- `.github/workflows/gds.yaml` lines 60, 107, 122, 125, 146, 149 — e73adb4045731ddec21634146d536380057f6a26
- `README.md` lines 68, 69, 88, 173, 174, 196, 197, 300, 301, 302, 314, 315, 371 — 0.833579, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%, 50136308829, 50136308744, 154651534896, e8f5b9d, 115,239, 154742780025, 58, 20.000, 20.833333, 15.727, 63.6 MHz
- `STATUS.md` lines 18, 19, 20, 21, 24, 122, 183, 216, 217 — 50136308829, e8f5b9d, 3.1.0rc1, 0.71, 115,239, 3.1, 20.833333, 0.833579, 177.135, 1.08, 125 °C, 1.32, 40 °C, 0.25, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%, 2.993470, 49.90, 49.20, 673.7, 6.59, 90,588,066, 58, 49012409936
- `docs/README.md` lines 29
- `docs/ai-usage.md` lines 71 — 50136308829
- `docs/architecture.md` lines 498, 672, 677, 678, 697, 703, 705, 706, 707, 708, 709, 710, 713, 714, 715, 722, 731, 732, 734, 739, 743, 755, 760, 765, 787, 797, 798, 800, 982, 1018, 1167, 1203, 1274, 1598, 2208 — 20.833333, 20.000, 50136308829, e8f5b9d, 48813873266, 49151044998, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%, 0.833579, 5.106772, 5.592595, 15.727, 177.135, 2.993470, 58, 115,239, 49392918203, 3.1.0rc1, 0.71, 48195595475, 47966528228, 48022732705, 47836804872, 47703655657, 1,225,260, 1,208,170, 48134690981, 48141617025, 48192289751, 48191899317, 48223100027
- `docs/bench-session.md` lines 114 — 58
- `docs/check-it-yourself.md` lines 61, 209, 210, 211, 268, 270, 273, 276, 280, 288, 310, 312, 313 — 58, 115,239, 2,931, 50136308829, e8f5b9d, 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, 154742780003, 154742780025, e73adb4045731ddec21634146d536380057f6a26, 34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad, 7ab2068a74899718942b8e8e1afea06298339c79c871d1ae9240031b08699bf7
- `docs/codex-experiment.md` lines 5, 8, 18, 21, 70, 75, 81, 115, 158, 162, 194, 210, 211, 274, 289, 338, 339, 527, 544, 545, 551, 582, 732 — 20.833333, 0.8335786, 0.1771352, 602,818, 2,993,470, 115,239, 0.8336, 0.1771, 49.90%, 49.20%, 49486185800, 49671923461, 49768333984, 49873259871, 90,588,066, 5,323 chips, 2,931, 50190708259, 154787012471, 49671923355, 152998047012, 3.1.0rc1
- `docs/demo.md` lines 270 — 50136308829, 154742780025
- `docs/first-day.md` lines 65 — 48000000
- `docs/glossary.md` lines 135
- `docs/info.md` lines 36, 37 — 20.833333, 50136308829, e8f5b9d
- `docs/memory-waiver.md` lines 3, 6, 12, 13, 14, 23, 27 — 115,239, 50136308829, e8f5b9d, 154596672313, 154742780105, 154742780096
- `docs/start-here.md` lines 348, 349, 406, 410, 411, 412, 413 — 58, 50136308744, 154651534896, 50136308829, e8f5b9d, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%, 20.000, 0.833579, 20.833333, 177.135, 115,239
- `docs/store-study.md` lines 10, 182, 194, 196, 224, 259, 261, 266, 268, 282, 284, 341, 374, 411, 437, 448, 463, 473, 479, 482, 498, 504, 513, 517, 535, 544, 582, 599, 625, 643, 649, 661, 686, 688, 690, 718, 744, 766, 776, 781, 846 — 48398449425, 48235423394, 48406759052, 48406712847, 48336460043, 48442253966, 48461741495, 48235398407, 48278529144, 48312442897, 48479356595, 48480899198, 48611416406, 48660543458, 48604908322, 48686703391, 48766766174, 3.1.0rc1, 49392918203, 49277186236
- `docs/timing-margins.md` lines 3, 4, 5, 13, 15, 16, 17, 24, 25, 26, 27, 35 — 0.833579, 0.177135, 1.066487, 1.08, 125 °C, 5.106772, 0.510680, 1.20, 25 °C, 5.592595, 1.32, 40 °C, 50136308829, e8f5b9d, 20.833333, 40%, 50190708259, 154787012471, 17172621492
- `docs/tour.md` lines 171, 172, 187, 188, 189 — 58, 50136308744, 154651534896, 50136308829, e8f5b9d, 115,239, 20.000, 0.833579, 20.833333, 15.727, 63.6 MHz, 50190708259, 154787012471, 602,818, 49.90%, 49.20%, 79,673.7, 6.59%
- `docs/tutorial.md` lines 211 — 50136308829, 154742780025
- `docs/verification.md` lines 39, 40, 41, 42, 44, 410, 463, 465, 466, 467, 939, 1057, 1110, 1148, 1315, 1352, 1353, 1359, 1360, 1361, 1373, 1376, 1377, 1408 — 50136308744, 154651534197, 58, 154651534896, 49671923461, 2,931, 19,265, 5,572, 2,559, 90,588,066, 5,323 chips, 50136308829, e8f5b9d, 48003067978, 48147685481, 48410128481, 154742780003, 13, 5 register bits, 3 absent, 48524836615, 154742780025
- `flow/fpga/de10_standard/sim/test_session.py` lines 1, 12
- `flow/fpga/de10_standard/vga/README.md` lines 66 — 48000000
- `info.yaml` lines 8 — 48000000
- `src/config.json` lines 31, 65, 76, 88 — 47732062755, 20.833333, 47782982684, 48723576233
- `sw/board/experiment_demo.py` lines 4 — 48000000
- `sw/board/keyboard_demo.py` lines 4, 48 — 48000000
- `sw/board/parts_demo.py` lines 4, 98 — 48000000
- `sw/mimic/drivers/usb_keyboard.py` lines 3 — 48000000
- `sw/tests/test_build_of_record.py` lines 9, 10, 11, 12, 20, 28, 30, 31, 35, 40 — 50136308829, e8f5b9d, 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, 49392918203, 602,818, 2.993470, 0.833579, 177.135, 115,239, 58
- `sw/tests/test_check.py` lines 199, 201 — 49179121327
- `sw/tests/test_clock_claims.py` lines 47
- `sw/tests/test_competition_pages.py` lines 38
- `sw/tests/test_docs.py` lines 90, 95, 103
- `sw/tests/test_fresh_reader.py` lines 62, 64, 65
- `sw/tests/test_fresh_reader_2.py` lines 15, 16, 26 — 154787012471, 602_818, 1_208_170, 1_225_260
- `sw/tests/test_front_page_picture.py` lines 29, 31, 44
- `sw/tests/test_lift_limits.py` lines 35
- `sw/tests/test_sram_checks.py` lines 140
- `sw/tests/test_trim_macro_lef.py` lines 72
- `sw/tests/test_usb_full_speed.py` lines 1
- `sw/tests/test_wire_links.py` lines 371
- `sw/tests/test_witness.py` lines 468
- `test/test_experiment.py` lines 237
- `verif/equiv/run.sh` lines 2, 4
- `verif/layout/macro_supply.py` lines 26, 220, 230, 327
- `verif/layout/test_clock_target.py` lines 16, 18, 19 — 48000000
- `verif/layout/test_minimum.py` lines 60, 63
- `verif/layout/test_repair.py` lines 35
- `verif/layout/test_strength.py` lines 29, 33

### Preserve dated evidence

- `docs/ai-usage-log.md` lines 72, 670, 814, 815, 846, 881, 927, 1451, 1460, 1506 — 50136308829, e8f5b9d
- `docs/can-notes.md` lines 381, 394 — 47680974386
- `docs/eth-rx-notes.md` lines 38, 210, 212, 213, 243, 262, 314, 327, 345, 371, 373, 377, 380, 394, 398 — 47745599249, 47724318452, 47730199191, 47753824977, 47836899335, 3.1.0rc1, 0.71
- `docs/held-out-2.md` lines 45 — 48813873266
- `docs/program-limits.md` lines 8, 439 — e8f5b9d
- `docs/verification-log.md` lines 13, 14, 15, 16, 26, 29, 30, 32, 37, 38, 40, 43, 45, 53, 56, 57, 58, 61, 62, 65, 66, 67, 68, 71, 72, 74, 76, 84, 85, 88, 89, 91, 106, 107, 111, 112, 116, 119, 121, 125, 126, 129, 130, 132, 133, 135, 138, 139, 141, 142, 144, 145, 147, 148, 151, 153 — 50136308829, e8f5b9d, 50190708259, 49931561428, 49980461361, 50136308744, 0.833579, 0.177135, 2,993,470, 49873259871, 49873259757, 49392918203, 49441339863, 49277186236, 49356236609, 49151044998, 49182840869, 49051695357, 49128189570, 49082912429, 49013811678, 49012409936, 48813873266, 49037479141, 48939871749, 48766766174, 48804070979, 48766806225, 48723576233, 48686703391, 48686703415, 48686703462, 48639784812, 48639784811, 48639784700, 48602764430, 48611416406, 48660543458, 48479356595, 48604908322, 48685076731, 48628695599, 48628695642, 48628993495, 48506431199, 48524836615, 48458931932, 48485871553, 48488473970, 48499917567, 48499906136, 48518149232, 48419444240, 48442253966, 48410128481, 48196049598, 48206665056, 48192289751, 48195595475, 48223100027, 48134690981, 48141617025, 48147542970, 48147685481, 48191899317, 3.1.0rc1, 0.71, 48187141287, 47966528228, 48187023915, 48187023763, 47996717517, 48003067978, 48022732705, 47991760639, 47977738645, 47836899335, 47940371140, 47912967836, 47901617262, 47902486232, 47836804872, 47745599249, 47753824977, 47724349987, 47724353242, 47730198795, 47732062755, 47734244751, 47724318452, 47730199191, 47663469452, 47645219092, 47661063586, 47680974386, 47703655657, 47667305184, 47669276994, 47692679000, 47690415232, 47675976211, 47619906067, 47622800547, 47621353293, 47596298458, 47524402088, 47544459234
- `flow/reports/can-node-on-gates-2026-12-14.md` lines 6, 24, 81
- `flow/reports/fresh-machine-2026-12-14.md` lines 68 — 49179121327
- `flow/reports/fresh-reader-2-2026-12-20.md` lines 48, 49, 50, 53, 96, 138, 174 — 50136308829, 154742780025, 58, 154742780105, 115,239, 154787012471, 0.833579, 0.177135, 154742780003, 2,559, 5,572, 19,265
- `flow/reports/fresh-reader-2026-12-19.md` lines 82 — 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, 50136308829, 50136308744, 49179121327
- `flow/reports/gates-after-host-fix-2026-12-14.md` lines 158
- `flow/reports/gates-with-delays-2026-12-16.md` lines 203 — e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/gates-with-delays-48-2026-12-16.md` lines 9, 199, 211, 218 — 49768333984, e73adb4045731ddec21634146d536380057f6a26, 7ab2068a74899718942b8e8e1afea06298339c79c871d1ae9240031b08699bf7
- `flow/reports/gates-with-delays-trial-2026-12-15.md` lines 123, 135 — e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/layout-spread-2026-12-14.md` lines 82 — e73adb4045731ddec21634146d536380057f6a26
- `flow/reports/memory-outline-2026-12-20.md` lines 23, 72, 98, 99 — e73adb4045731ddec21634146d536380057f6a26, 50136308829, 49392918203
- `flow/reports/ping-second-reply-2026-12-17.md` lines 29 — 154578453795
- `flow/reports/protocol-candidates-2026-12-17.md` lines 3 — e8f5b9d
- `flow/reports/rules-check-2026-12-20.md` lines 28, 32, 44, 49, 93 — 50136308829, e8f5b9d, 154596672313, 154742780096, 154742780105, 154742780025, 63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb, 58
- `sw/tests/test_heldout.py` lines 21
- `sw/tests/test_heldout_2.py` lines 27
- `sw/tests/test_heldout_3.py` lines 36
- `sw/tests/test_macro_supply.py` lines 3, 49, 100, 139, 168 — 48235423394, 48245371602
- `verif/heldout/runs/tdm_audio/test_tdm_audio.py` lines 407
- `verif/replay/README.md` lines 85 — 90,588,066

<!-- end inventory -->
