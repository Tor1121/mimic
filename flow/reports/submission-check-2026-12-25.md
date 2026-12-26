# Submission checklist · 25 December 2026

*The report below is as it was written, about commit `49fe66d`. Done since:
finding 3 (the notices and the README's list), finding 5 (the old report is
marked and the README points here) and finding 6 (the 20 MHz source).
Finding 4 needs nothing: `test/tb.gtkw` is Tiny Tapeout's file, unchanged from
their template, and the paths in it are the template's.*

1. **Owner · Needs owner.** Locate the emailed final form now, follow the [competition update](https://blog.janestreet.com/protocol-emulator-asic-competition/) if missing and confirm one entry for the team. The interest form only requests updates. The earlier expectation in `flow/reports/rules-check-2026-12-20.md:3,17–19` is stale.
2. **Repository · Not met in full.** Complete the third-party notices and README inventory below and review the possible personal path before promoting this revision (`README.md:480–491`, `test/tb.gtkw:5,8`).
3. **Repository · Met for the recorded chip.** Preserve the passing build, original layout, pins comparison and dev4 reports together (`STATUS.md:17–21`, `docs/two-step-check.md:65–81`). Reconcile any later change to the design or flow with that evidence.
4. **Owner · Needs owner.** Confirm the reported private conditions and the hosted ttihp27a precheck on the exact GDS at submission (`docs/two-step-check.md:21–23,69`). The recorded Actions precheck passed. No separate hosted check was performed here.
5. **Owner · Needs owner.** Verify anonymous access to the intended revision, then submit its public repository link by **18 January 2027, 23:59 AoE** (19 January, 11:59 UTC). Record receipt. The clone command at `docs/demo.md:10–15` currently gets a different chip by default.

## Findings in priority order

| Rank | Evidence and consequence | Correction |
| --- | --- | --- |
| 1 | `docs/demo.md:14`, `README.md:41–43,165` · The default branch at audit time (`979dd1c`) differed in ten src files and the badges and old checklist do not identify the reviewed build. | Make the chosen public revision explicit in the submission, clone instructions and evidence links. |
| 2 | `docs/two-step-check.md:21–23,69–73`, `README.md:174` · The public FAQ does not establish individual permission or completion of the separate hosted condition. | Confirm the original reply and retain the hosted result tied to the submitted layout digest. |
| 3 | `README.md:482–491`, `sw/mimic/drivers/i2c.py:4–5,90`, `sw/examples/i2c_48.pio:1–26` · The port has attribution alone and one example explicitly identifies an adaptation. | Include the applicable upstream copyright, conditions and disclaimer with the port and list the adaptation and other omissions below. |
| 4 | `test/tb.gtkw:5,8` · Possible personal absolute paths. | Replace with relative paths after review. |
| 5 | `flow/reports/rules-check-2026-12-20.md:3,22,25,32,44`, `README.md:165` · Readers following the old report get superseded submission, clock, reset and memory evidence. | Point the entry checklist at the current audit and label the earlier report historical. |
| 6 | `docs/first-day.md:276–283,294`, `docs/external-parts.md:84–89` · The dedicated source procedure covers receive and ping while the send-only example still requests controller PWM. | Document how to provide or measure a compliant 20 MHz source before claiming accurate send-only timing. |
| 7 | `README.md:37,338,340` · Four deployed URLs could not be verified from this network. | Confirm the playground, viewer and both images anonymously against the intended deployment. |

## Rules and changes since 20 December

All line references use `49fe66de15e1633b7c4ee00e29d21606865d1d35` unless marked upstream. I read the full live [announcement, update, rules and FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/) and compared the earlier [rules inventory](rules-check-2026-12-20.md), lines 3–96. The final form has gone out by email. I found no other substantive change to the requirements represented there. This is a comparison with the write-up, not a byte comparison with archived HTML.

The deadline stands. Solo participation and teams of any size are allowed. Team formation, sign-up, a demo video and asking specific questions are optional. Eligibility, single-entry compliance, receipt, any later fixes and shipping arrangements remain with the owner (`docs/ai-usage.md:3–22`). Judging, selection and the tentative fabrication schedule are outside repository control.

| Requirement or recommendation | Verdict | Current evidence |
| --- | --- | --- |
| Public open-source repository | Met for access and base license | Anonymous repository request succeeded. `LICENSE:1–9,66–89`, `docs/demo.md:14`. Keep public through submission and address notice issue separately. |
| Flexible, field-programmable protocol engine with documented loading | Met | `docs/architecture.md:3–8`, `docs/info.md:8–34`, `sw/tests/test_reprogram.py:22–82`. Four machines, timed reads and writes, SPI program replacement. Architecture and host are open choices. |
| RTL, tests, ISA, software, examples and verification write-up | Met | `info.yaml:13–26`, `README.md:169–178,465–475`, `docs/isa.md:5–15`, `sw/mimic/asm.py:448,599`, `docs/verification.md:5–12`. Independent tools, differential tests, formal and injected faults are described. |
| AI use described | Met | `README.md:179`, `docs/ai-usage.md:3–22`, `docs/ai-usage-log.md:1628–1669` distinguish machine-written design, code, checks and prose from owner decisions and hardware work, including review errors. This audit was also AI-assisted. |
| Suggested protocols and flexibility | Met | `docs/protocols.md:476–482,507–511,538`, `README.md:169–180`, `docs/demo.md:1–8`. UART, four SPI modes, I2C, concurrent roles and optional low-speed USB and 10 Mbit Ethernet demonstrations. Host constructs ping replies. No minimum rate, prescribed CPU, FPGA test or video. FPGA evidence is separate from silicon (`docs/info.md:24–29,40–42`). |
| IHP 130 nm CMOS5L, template, at most 8×4 | Met | Template ancestor `2654f68`, `info.yaml:8–13`, `.github/workflows/gds.yaml:16–26`, `STATUS.md:19–21`. Full 32 tiles, cells 55.14% and memory 11.60% of core. Area guidance sets no utilization score. |
| Digital pads, supply and documented external components | Met | `info.yaml:29–58`, `src/config.json:172–184`, `docs/info.md:58–64`, `docs/external-parts.md:3–23,84–106,131–136`. Nominal 1.2 V core, 3.3 V board signals, pull-ups and interfaces specified. No analog pad required. |
| Reset and reload after loss of power | Met | Top RTL in `info.yaml:16`, lines 44–54,69–83, asserts reset asynchronously and releases through two flops. `src/mimic_core.v:489–498` disables machines and output enables. `docs/first-day.md:6–9` now explicitly requires reselection, reset, settings and program/data reload before enabling. Reset alone does not erase SRAM (`docs/registers.md:480–482`). |
| Timing after routing and choice of constraints | Met | `src/config.json:77`, `docs/timing-margins.md:3–6,13–20`, `STATUS.md:19–21`. At 48 MHz worst setup/hold margins are +0.787452/+0.208042 ns. No custom ASIC SDC keys. No contest clock target. Board 60 MHz capability and estimated pad delay, jitter and output limits do not certify the chip. |
| Accurate Ethernet reference | Met for 40 MHz guidance, needs owner for measurements | `docs/first-day.md:63–82,276–283,294,341–342`, `sw/board/tt_demo.py:38–43`, `docs/external-parts.md:82–106`. Exact 80 MHz ÷ 2 gives zero divider error only. The FAQ's +92 ppm was one board at 60 MHz. Use a dedicated 40 MHz source within ±4 kHz total for ±100 ppm, verify PWM release first and measure at the pin. At 20 MHz the equivalent tolerance is ±2 kHz. |
| Clean Tiny Tapeout build and precheck, recommended gate simulation | Met for recorded build | `README.md:174–175,311`, `STATUS.md:18–24`. See run comparison below. Standard action path, no six-hour custom GDS fallback. The public rules ask for no further sign-off. |
| SRAM fit, stripe repair, LEF integrity, LVS, power and conditional Magic exception | Met on recorded evidence | `src/config.json:170–178,205–224,235–240`, `docs/memory-waiver.md:3–44`. Details below. Individual submission conditions remain separate. |

## Template and physical evidence

Compared [IHP template main at 3b87b05](https://github.com/TinyTapeout/ttihp-verilog-template/tree/3b87b05b738e62103995470f655c4d218d6407fb) with the checkout. The template uses ttihp27a. Its workflow uses Ubuntu 26.04 while this build specifies 24.04. The GDS, precheck, GL and viewer action references match (`.github/workflows/gds.yaml:9–38,280`).

* **Met.** YAML version 6, project keys and all 24 pin keys match. Optional chat field blank. All eleven source paths exist. The project-specific `tt_um_` name at `info.yaml:13` matches the filename and module at line 20 of the RTL file listed on line 16. Global uniqueness was not tested. `test/Makefile:7–16,33–34` separates simulation models from the SRAM synthesis stub.
* **Met.** Top RTL lines 20–29 match upstream `src/project.v:8–17` in all eight names, widths and directions. Lines 69–94 map ui 0–2 to select, clock and data, ui 3–5 to extra data lanes, ui 3–7 to GPIO11–15, uo 0–2 to GPIO8–10 with IRQ/data overrides, uo 3 to MISO, uo 4–7 to GPIO12–15 and uio 0–7 to GPIO0–7 with active-high enables. Scalar ena, clk and rst_n are present.
* **Met.** `docs/info.md:6–13,31–39,44–64` fills all three template sections, matches the SPI pins and 48,000,000 Hz metadata (20.833333 ns), and includes a loopback test and external requirements. No embedded image budget issue.

[Build 51821489180](https://github.com/Tor1121/mimic/actions/runs/51821489180) at `ab19b3bbedb8d9e83f8789c80de1169f0cbf5e90` has seven successful jobs (GDS, precheck, GL, latches, supply, equivalence, Magic) and two skipped deployments. Git confirms identical src tree `b0841dcb7fb8258fb819c07806b8d01dd1a71741`, metadata and build plugins at the audit pin. The workflow changed. [Follow-up 51855436394](https://github.com/Tor1121/mimic/actions/runs/51855436394) at `db4a52b` has successful pins and dev4 jobs. These are read-only job conclusions, not a fresh pass at the audit SHA.

The December 20 report's 1024×16, 115,239 markers and 58 tests belong to an older build (lines 44–49). The present 1024×32 macro supplies 2,048 logical 16-bit words. The 66 routed tests and 229,420 Magic boxes agree across `STATUS.md:17–24`, `README.md:175` and `docs/memory-waiver.md:3–34`. Main-flow Magic is disabled and a separate digest-checked job rejects even partially external boxes and named M4 rules. The record says zero outside, none naming M4. KLayout covers the chip including SRAM.

The two accounts agree on the scope of the temporary LEF (`docs/two-step-check.md:25–54`, `docs/memory-waiver.md:36–44`, `librelane_plugin_mimic.py:50–69`). Placement, routing and GDS use the original. Only grid, IR and extraction see verified empty gaps removed in 3.1.0. The subsequent dev4 pass uses the foundry LEF and includes LVS. `flow/recheck.py:69–99` checks counts, connectivity, LEF hash, overlap geometry and version. The pins comparison and negative controls are described at `docs/two-step-check.md:56–63`. This addresses the FAQ's LEF-only workaround risk without implying public endorsement.

In [dev4-51821489180](dev4-51821489180/README.md), relative references below use that directory.

| Cross-check | Result |
| --- | --- |
| `README.md:3–12`, `summary.txt:1–12,25–32` | Build and reported GDS digest identified, dev4 PASS, both grid files whitespace-only. Digest attribution comes from README, not an independently hashed GDS. |
| `3-openroad-irdropreport--irdrop.rpt:11,24`, `3-openroad-irdropreport--openroad-irdropreport.log:17,30`, `summary.txt:15–19,26–27` | Both supplies connected. Worst VGND 0.299866 mV, VPWR 0.156011 mV, consistent with 0.30 mV overall. |
| `4-magic-spiceextraction--feedback.txt:1–48`, `summary.txt:1,25` | Counted 24 extraction overlaps, reported on 17 empty stretches. These are distinct from Magic DRC boxes. Geometry guard at `verif/layout/macro_supply.py:228–261`. |
| `5-netgen-lvs--lvs.netgen.rpt:1465`, `summary.txt:3–9` | Unique circuit match and zero reported differences. |

## External material, links and disclosure checks

**License inventory · Not met in full.** I reviewed attribution markers, the 121 tracked PIO paths, fetch scripts and upstream notices. This checks recorded provenance and does not establish independent authorship.

* `LICENSE:1–9` supplies Apache-2.0. Both stripe scripts at `README.md:487–491` match the [upstream example](https://github.com/TinyTapeout/ttihp-cmos5l-sram-example/tree/15ac9bc8560384d1ca7b24e5df0b7b82357d98db) byte for byte. Their headers identify the earlier source (`librelane_plugin_sram_pdn.py:1–8`, `odb_stripes.py:1–4`).
* Add the modified Apache-2.0 grid script (`src/pdn_cfg.tcl:1–35`) and historical modified PDK outline (`src/RM_IHPSG13_1P_1024x16_c2_bm_bist.trimmed.lef:1–19`). Both disclose changes. The latter is outside the live macro selection. Both SRAM Verilog files describe empty Apache-2.0 stubs at lines 1–7. Live physical views come from the PDK (`src/config.json:172–184`).
* `tools/setup_env.sh:58–69` gets pico-examples at sdk-2.3.1. All 24 PIO files under upstream pio and the source of the I2C port declare BSD-3-Clause. The local adaptation has terms. The driver only names the license. `sw/pc/parts_setup.py:28–56` carries notices into generated board code. `sw/board/programs.py:1` lists its local inputs.
* Add the separately downloaded test corpora (`tools/fetch_third_party.sh:13–26`). At those pins debugprobe and Pico-PIO-USB have MIT root licenses, pico-extras BSD-3-Clause. Of 12 PIO files before the one exclusion, one declares MIT, seven BSD-3-Clause and four lack SPDX identifiers. Preserve upstream notices if redistributing. File counts differ from program counts in `STATUS.md:22`.

**Link check.** Across 36 Markdown pages including README, STATUS and direct README targets, 79 of 87 distinct HTTP(S) targets returned 200 after redirects. All nine job links require sign-in for logs, including `README.md:175,310,330` and `docs/memory-waiver.md:14,30`. Their public pages resolved. Named fragments appeared in the responses and all 13 line ranges fit the pinned raw files. Other directly linked source and image files added no web targets beyond XML namespaces. A second web reader reached GTKWave, sigrok, MicroPython and Zadig. Four project Pages requests remained blocked at the proxy (CONNECT 403) even on retry. No confirmed broken target. Reachability does not verify rendered behavior.

**Defensive scan.** Pattern checks over all 1,362 tracked files at the pin, including readable gzip, tar and ZIP members, found no confirmed literal password, access token or private email. Possible personal paths at `test/tb.gtkw:5,8`. Reviewed categories included credential assignments, token formats, private key headers, email and absolute home paths. Pattern matching can miss unusual formats. No history or untracked credential inspection.

No forms, communication with organizers, submission, hosted check, workflow dispatch, hardening, simulation, physical remeasurement or hardware testing. Raw layout, private correspondence, signed-in logs and silicon behavior remain unverified.
