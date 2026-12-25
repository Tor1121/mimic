# A judge’s reading of Mimic — 25 December 2026

## Ten most important findings

1. **wrong** — docs/program-limits.md:300 labels “Two full 1,518-byte captures resident together” as “Needs hardware” because “Two frames exceed the 2,048-byte store.” Line 391 repeats “1,024 × 16 volatile store”. src/mimic_store.v:205–216 implements two banks and sw/tests/test_store_banks.py:101–124 checks both frames in the model, with a host bank switch and rearm between them. I would reject a demonstrated use case and distrust the 29 hardware judgments at line 13. Split finite retention from indefinite reception, state the rearm requirement and revisit the tally.

2. **wrong** — docs/registers.md:447–451 says “1,024 words of 16 bits” and “Nothing divides it up”. The table jumps from “0x64” to “0x67” (90–91), omitting STORE_BANK at 0x66 (src/mimic_regs.vh:50). src/mimic_store.v:89,341–351,381–389 selects 16-bit halves of one 1,024 × 32 macro. Following the manual I could only reach half its 4 KiB. Document bits 0–3 for host, TX, RX/lookup and pages, reset to zero, busy restrictions and host prefetch refill (283–285).

3. **contradictory** — STATUS.md:255 says “One hardware CRC at a time.” docs/start-here.md:304 says “one CRC circuit”, docs/architecture.md:1376,1465 says “One unit, shared” and docs/isa.md:162 says “one shared bit-serial unit” despite line 157. Even docs/registers.md:298 says “one CRC is in progress at a time” just above “two of these units” (303). src/mimic_core.v:454–486 instantiates both and routes machines between them. I would rule out concurrent checksums. Explain one active calculation per unit, default routing to the first, and CRC_ROUTE and CRC_AUX (docs/registers.md:89–90), including in the summaries at STATUS.md:17 and docs/info.md:23.

4. **contradictory** — docs/tour.md:46–47 says “have no results yet” for the two new rounds. README.md:15–16 reports “1 of 4” and “3 of 4”. I could easily miss the weakest test of generality and wonder which score was final. Give both scores and link the failures separately from the first 39.

5. **wrong** — STATUS.md:271 says “Ethernet reception needs a 40 MHz board clock.” README.md:261 says “That is a separate clock setting from Ethernet reception.” src/mimic_core.v:438–446 enables both 48 MHz modes, as docs/registers.md:92 and docs/protocols.md:23–28 explain. I would infer a mandatory clock change for full-speed USB. Distinguish the 40 MHz default and 299/300 bench run from the separate 48 MHz trial (300/300, no keyboard on that trial, flow/fpga/de10_standard/README.md:1135,1154–1162) and avoid implying this revision was on the bench.

6. **wrong** — docs/architecture.md:467 maps inputs “28 to 31” to “0”. STATUS.md:154–157 describes “one comparison and one flip-flop”. src/mimic_core.v:140–149 and docs/isa.md:157 show auxiliary CRC OK and bit on 28–29, second match on 30 and zero on 31. A program relying on a constant low could branch unexpectedly. Give the default input map, PIN_MATCH_B at 0x67 and the PAD_INPUTS override separately from page outputs.

7. **wrong** — STATUS.md:253–254 says “OUT_STICKY” and “INLINE_OUT_EN” are “not implemented.” docs/registers.md:328 and src/mimic_core.v:601–604,614–626 show the opt-in settings. I would discard existing programs that need them. Specify PIO_COMPAT bit 0 before writing EXECCTRL and distinguish this from measured timing on bit 6 (docs/isa.md:22–28).

8. **unclear** — README.md:49 says “It runs existing Raspberry Pi Pico programs unchanged.” README.md:323 concedes “Some of the 22 have only an instruction comparison” and docs/tour.md:152 specifies protocol tests for selected programs. I cannot award 56 working peripherals or infer support for complete Pico applications. Say PIO instruction streams and separate execution comparisons from protocols exercised at the pins.

9. **unclear** — docs/verification.md:918 lists “delays” and “waiting for a flag” under machine control and README.md:307 says “for every sequence of inputs their rules allow”. verif/formal/sm.sby:19–26 sets MRX alone and verif/formal/sm_props.v:31 uses the default SUPPORT_COMPAT=0 (src/mimic_sm.v:16), unlike src/mimic_core.v:265,274. I cannot transfer that proof to measured IRQ timing. State the elaborated options beside this proof and cite separate evidence for opt-in modes.

10. **unclear** — README.md:354 says “up to 32 further pages.” src/mimic_store.v:79–81,201,347–351,383–384 supplies five page bits and one common bank selector. I cannot tell whether 32 describes storage or reach without host intervention. State 64 page slots if devoted entirely to code, with 32 selectable by programs at a time.

## Further reading issues

11. **unclear** — README.md:111, docs/demo.md:14 and docs/tour.md:63 say “git clone” without a revision. The command selects main, whereas info.yaml:26 on the reviewed branch selects “RM_IHPSG13_1P_1024x32_c2_bm_bist.v”. I could run the wrong version before publication. Pin the submission revision in the reproduction steps while the default branch differs.

12. **unclear** — README.md:50 says “It answers faster than its controller could” and “begins after 3.2”. docs/demo.md:77,95–102 shows 2.9–4.2, one pictured ACK and a chosen forty-bit polling interval. That proves autonomy with this loop, without establishing a best possible controller latency. Quote the range and describe the pictured ACK under the tested polling schedule.

13. **unclear** — docs/tour.md:110–111 says “still works at the” linked “signal limits” while STATUS.md:288–295 says “can miss a USB request completely” with one clock of skew. I cannot tell which edge variations were combined with the low-speed test. Name the swept variables and point to the separate skew failure.

14. **unclear** — docs/demo.md:30 says “The other end is not ours to bend.” Lines 31–32 describe local peer models, while lines 274–281 distinguish outside decoders, some used on separate signals. I might count six independent end-to-end checks. Call these separately implemented specification models and reserve independent credit for the named checks.

15. **unclear** — docs/demo.md:279 identifies “December 13, earlier linked queues” while README.md:52 links the same 299/300 to December 21. docs/tour.md:236–239 and STATUS.md:277–279 resolve this as two runs, with overlap tested separately in simulation. I had to reconstruct which receiver was on the cable. Put both dates and paths beside the demo result and label overlap as simulation.

16. **contradictory** — STATUS.md:3 says “Last updated: 2026-12-20.” Line 27 reports “On December 21”. I would hesitate to use the page to resolve newer claims. Date the page through its last incorporated observation.

17. **unclear** — STATUS.md:314 says “Everything on real hardware” under “What has not been checked” (312), despite the FPGA and RP2040 evidence at line 27. A skim makes the board results disappear. Specify untested manufactured Mimic silicon and the remaining bench measurements.

18. **opinion** — README.md:285 prints literal “\n\n- [Debugger]” where docs/tour.md:41–44 presents distinct links. The first item looks like damaged generated text. Use actual Markdown line breaks.

## First impression before reading source or earlier reviews

Four SPI-loaded machines turn timed instructions into signals and can change jobs without changing the circuit. Pico PIO compatibility gives them a starting library, while linked queues, local checksum logic and a shared store let them meet deadlines without constant help. The most persuasive test is asking fresh writers to implement unfamiliar protocols on frozen revisions and letting outside software read the simulated wires.

**Three strengths**

- README.md:7–35 keeps unsuccessful blind attempts visible and excludes informed retries.
- docs/demo.md:93–103,197–214 makes autonomy measurable with a deadline and a count of zero host accesses.
- docs/tour.md:229–248 separates the reference Pico, FPGA, model and unmanufactured chip and names electrical gaps.

**Three weaknesses**

- Trial totals compete with obsolete status text. I also cannot add the 39 trials to 64 families or 39 devices (README.md:13,169,224–238). A crosswalk would show overlap.
- Compatibility and response headlines ask me to infer more than the linked comparisons and one trace establish.
- The architecture summary leaves the resource budget hard to reconstruct. README.md:91,354 gives words and pages without width, STATUS.md:255,271 gives hard CRC and clock limits, and docs/tour.md:198–204 omits a store row. I want the simultaneous limits before scoring reuse.

These were my open questions on the four pages alone. I found no claim of operation on manufactured Mimic silicon.

## Scope of the comparison

Reviewed at `59d8a166e5ec79f341438c0c465c83a661ae5045`. The first impression predates source inspection. The citations above use that checkout. I checked local inline link targets and sampled their evidence, without validating every remote job or rerunning the cited hardware tests.

- docs/protocols.md — No additional discrepancy found. Lines 23–28 usefully distinguish the two clock settings. “That pair” would be clearer as separate uses of the same clock, given the four-machine USB allocation (STATUS.md:268).
- docs/ai-usage.md — No discrepancy found in the comparison. Lines 66–68 correctly separate authorship from test evidence.
- info.yaml — No discrepancy found in the clock or selected memory source (8,26). The old macro file also exists in src/ but is not the instantiated macro.

## Reader checks in a clean local clone

I checked out the reviewed commit directly and used its existing-checkout instructions. No unexpected demo or test failures. The times at docs/check-it-yourself.md:31–39 are illustrative. The six demos took 22 seconds here against “about fifteen seconds” at README.md:117.

19. **unclear** — README.md:465 and docs/check-it-yourself.md:124 give `source ~/mimic-tools/env.sh`. This printed “No such file or directory” here. tools/setup_env.sh:8,15 allows a different installation directory, which this environment uses. A reader inheriting a prepared checkout may lose the optional tests. Say to source env.sh from the actual installation directory, with the home path as default.

- Sourcing `/workspace/mimic-tools/env.sh` gave pytest 9.0.0. `python3 check.py --list` described the available groups. `python3 check.py quick` ran all six demos, 388 document checks and 117 Pico checks, with three groups passed and none left out. The README.md:130–148 snippet produced uart.vcd with the low-first bits of A. `python3 check.py lint` passed using lint-only mode.
- docs/check-it-yourself.md:243–244 passed 9 I2C tests and 72 assembler tests. Lines 248–249 ran with the existing rp2040js 1.4.4 via NODE_PATH and Node 24.22.3, rather than the suggested Node 22. The 34 official programs yielded 609,513 compared instructions in 3,400 cases and the extra 22 yielded 500,226 in 3,000 cases. Both reported zero mismatching cases. Only 2,840 and 2,443 cases respectively reached the instruction limit. Others stopped at known differences, starvation or deadlock. This is the distinction behind finding 8.
- I skipped installation, builds, long suites, checks requiring build products, and privileged network checks (no /dev/net/tun, as required at docs/check-it-yourself.md:114–115). I did not exercise live pages, physical devices, or workflows. The two-frame and board observations above come from reading tests and records.
