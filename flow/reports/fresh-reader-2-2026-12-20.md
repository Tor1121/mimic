# A second judge’s reading of Mimic · 20 December 2026

**I would credit the timed replies, the demonstrated combinations and
the routed build.** The strongest evidence is a test where I can see
what crosses the pins and what the host still does. I would qualify the
compatibility and coverage claims. The quick route leaves the example
comparison out on a bare setup, and contradictory accounts of how faults were judged still
appear on the same status page (`docs/check-it-yourself.md:39–42`,
`STATUS.md:26,314–318`).

Reviewed `1178ea673a2e` on a 45-minute judging budget. I started at
`README.md`, took the short route at lines 323–326 through the demos
and tour, then followed links to evidence and the check guide. I kept
this first pass separate from the comparison below.

## What I understood in five minutes

- **The host teaches it by loading code.** Four machines time pin changes.
  “Learns” initially suggested automatic discovery. The four-line serial
  transmitter made the actual idea clear. Even the learning demo has the
  host build a reply table (`README.md:1–10,88–108`, `docs/demo.md:223–242`).
- **The important result is who can act before a deadline.** The computer
  requests data, the controller prepares it, and the chip can check a
  packet and acknowledge it by itself. The pictured gap is 3.2 bit times,
  within 6.5. It is one exchange within a run ranging from 2.9 to 4.2
  (`README.md:7–14`, `docs/demo.md:69–91`). The lighting bridge needs
  zero host accesses after loading. Ping still needs a host to compose
  the reply (`docs/demo.md:163–171,182–199`).
- **I would score the evidence in separate columns.** 64 wire families,
  24 of those read by outside decoders, 39 device protocols on buses,
  and a separate 39 blind trials. Adding the columns would double-count
  work (`README.md:18–30`, `docs/protocols.md:3–16,37–44`). A simulated
  pin, a routed circuit simulation and a board observation answer different
  questions. No manufactured chip has been tested
  (`README.md:187–193,304–310`, `docs/demo.md:248–274`).

## What I could and could not reach

I counted two actual links from the page making the claim. For the front
page I allowed any route from that page, including the evidence table
far below the headline. A test body, a specific build, or a saved test
result counts. A path in backticks, a directory, a job list without a
specific run or a second assertion leaves work to do. These are gaps in
what I could verify in the visit. They do not establish that a test is absent.

**Controls that worked.** From `README.md:64,164–173,187–188,338` I could
reach the build via `docs/memory-waiver.md:6,12–27` or
`docs/verification-log.md:10`. Run 50136308829 had eight successful jobs.
Job 154742780025 reported 58 passed, zero failed or skipped. Job
154742780105 counted 115,239 boxes inside and zero outside. The source
tree matched `docs/check-it-yourself.md:230–233`. I followed a longer
route through `STATUS.md:12–14` to `docs/timing-margins.md:24–35`.
Report job 154787012471 confirmed +0.833579 ns setup and +0.177135 ns
hold after rounding. The report is more informative than the badge.

| Claim and location | Where the trail ended |
| --- | --- |
| Exact USB time and the pictures, `README.md:7–14,129,229–232`, `docs/demo.md:20–25,80–99,125–132,173–174,201,244–246` | The graphic itself says 3.2 (`docs/img/wave_usb.svg:21`). The linked assertions at `sw/tests/test_usb_device.py:132,443,492` check a window. The picture regeneration check, source-to-loaded instruction counts, peer clock offset and individual demo program sizes mostly lead to printed paths. The quick run reproduced the range. I could not click through to the exact measurement or image comparison. |
| Wire and device totals, `README.md:18–20,27–30,70–75,162,183,198–203`, `docs/tour.md:15–17,23–26,159` | The device batches have real test links at `docs/protocols.md:117,220,308,343`. The new wire batches do too at lines 51, 172 and 426–432. I could reconstruct 35 + 7 + 7 + 15 and 15 + 4 + 15 + 5. The original families and the 24 outside reads mostly end at “yes” or a field description (lines 454–495, 505–543, 547–595). The 22/24 audio result and special handling at lines 582, 601–608 have no direct test link. The count tests reached via `docs/check-it-yourself.md:201` count rows and check selected records, e.g. `sw/tests/test_protocol_count.py:72–105`. They are insufficient to verify every decoder verdict. |
| Blind selection, independence and scores, `README.md:21–26,56–58`, `docs/tour.md:18–22` | `docs/held-out.md:86–98,104–116,160–175,198–202`, `docs/held-out-2.md:78–88,102–117,201–215` and `docs/held-out-3.md:425–437,525–551` give rules, results and names of files. The 30 full and 7 partial add up. The original draw and judging tests and the 23-row judge log are plain text references. Lines 193–200 and 555–561 of round three lead to later attempts. Session isolation and who selected what remain process claims. |
| 56 unchanged programs, every encoding, `README.md:59,112–115,158,182,190`, `docs/tour.md:135–141` | `docs/protocols.md:505–543` and `docs/verification.md:36,53–58,76–113,253–278` name example suites. `.github/workflows/verify.yaml:70–77` shows invocation. I could not reach the per-program assertions or a result for every file in the repository. Some rows have only emulator evidence. The extra comparison for 22 is separate (`docs/check-it-yourself.md:218–225`). |
| Random comparison and real reference chip, `README.md:159–160`, `docs/tour.md:137–138,215–217` | There is a dated result for 100,000 programs (`docs/verification-log.md:163`) and for 300 hardware runs (line 90). I could not trace the precise 56% complete and 42% stopped early to raw output (`docs/verification.md:243–251`). The test linked by the tour at `sw/tests/test_silicon.py:45` exercises the stalled input rule. It cannot establish every observation or the external release fix. The usual comparison never creates that stall (`docs/verification.md:319–325`). |
| Debugging, limits and recording, `README.md:38–39,134,184` | `docs/debugger.md:13–26,57–81` worked as an example but has no linked tests for refusal, timeout or recovery. I counted 25 + 47 + 29 rows as advertised at `docs/program-limits.md:8–28`. Lines 64, 189–191 and 247 link changed paths. Historical failing commits at 110–114 and 189–196 are text. The other 76 are engineering judgments. `docs/logic-analyser.md:3–7,97–116` links the store tests. The 1,216-sample queue result, relay limits and 72 tests end in prose. |
| Rates, shared resources and timing, `README.md:60–61,101–105,132–149,272–282` | Four simultaneous protocols and the page delay **are** reachable (`sw/tests/test_together.py:31–36,202–212,278`, `sw/tests/test_store.py:19,64–78`). I could not reach the exact four-line audio comparison, filter-dependent rate proofs or a test of every silence example from the cited rate and watchdog paragraphs (`docs/registers.md:679–683,793–819`, `docs/architecture.md:2251–2258`). The isolated 100 clocks cannot predict arbitrary contention. |
| Circuit checks, `README.md:32–34,164–166,188,352–355`, `docs/tour.md:155–158` | The routed and verification runs are identifiable. The detailed coverage bins and four planted errors (`docs/verification.md:364–390`), historical replay exclusions (408–437), proof assumptions and negative controls (896–920), and two manual equivalence controls (1367–1371) mostly name files or targets. The fault ledger adds up to 1,900 (`verif/mutation/unnoticed/results.md:27–44,57–63,137–142`). Run IDs are text and one linked checker covers 30 edits. I could not inspect the full set of 72 proof results in two clicks. |
| Earlier physical experiments, `README.md:283–302`, `docs/tour.md:176–177` | The final build is specific. The failed early fetch, first routing failures and alternative placement minima lead to tables and run numbers (`docs/architecture.md:779–786,806–818,1239–1252`, `docs/codex-experiment.md:5–14,75–77`). I could not open each trial build from those rows. The live layout image at `README.md:81–84` gives no build ID for the image itself. |
| Board, browser and authorship, `README.md:46–48,161,192–193,263–265,304–310` | The saved cable result has a check at `sw/tests/test_witness.py:442–463` via `docs/check-it-yourself.md:65`. The board page records wiring sensitivity (`flow/fpga/de10_standard/README.md:995–1002,1075–1078`). Neither proves general interoperability or identical execution on manufactured parts. `docs/check-it-yourself.md:14,202,266–274` provides no browser interaction or network privacy test. `docs/ai-usage.md:10–22,60–69` records roles and rules. Tests cannot certify authorship, every approval or independent review of everything written. |

## Following the instructions on a clean setup

I used a fresh x86-64 Linux workspace, empty home for the run, full
second clone at the same revision and new virtual environment. No
existing project tool bundle was sourced. The base machine supplied
the interpreter and system utilities. This was an isolated run on a
provisioned machine, not a new operating-system installation.

| File and lines | What happened |
| --- | --- |
| `docs/check-it-yourself.md:14–21,64–85` | Line 18 says pick one route. I chose quick for the judging budget. The first clone could not connect to the sandbox proxy. Retrying with network access worked. In one shell the full clone, directory change, environment creation, activation, package install and quick command succeeded in order. Interpreter 3.12.14, test runner 9.2.0. No undocumented dependency on this route. |
| `docs/check-it-yourself.md:24–42,87–88,130–139` | Six demos passed in 19 s, 304 checks in 26 s. Exit 0, **2 passed, 0 failed, 1 left out**. The assembler and official example paths were unset, exactly as predicted. The list command identified both. The three-pass block is a sample with more tools. |
| `README.md:171–173,369–372`, `docs/check-it-yourself.md:15,75–84` | “Checks the first claims” made me expect the outside decoders and blind trials. The actual selection at `check.py:75–88` runs demos and document tests plus optional compatibility. The short command at line 15 assumes an existing test runner. The private environment at line 81 can require a system package listed only later at line 96. |
| `README.md:213–215,237–261`, `docs/demo.md:10–16`, `docs/tour.md:51–55` | The already-cloned instruction is a comment. Copying the entire block from the root would create a nested checkout or fail. I followed the comment. The transmitter example produced a waveform file. Its relative input path still needs the software directory after returning to the root for checks. |
| `docs/tutorial.md:81–95,143–151,192–197,212–215,240–244` | The assembly and both lighting demos worked from `sw/`. **Both build targets failed there** with “No rule to make target” for `chip` and `gl`. Line 83 puts all commands in that directory. `README.md:375–386` puts the builds at the root. Line 212 explicitly switches to the root, then 241 silently expects the earlier directory again. These are directory failures before any circuit test. |
| `docs/debugger.md:3–32`, `docs/registers.md:669–674` | The simulation printed the two expected rows. Switching to hardware requires a byte exchange function. The link describes bits and bytes but does not specify the callback arguments or return value. |
| `docs/logic-analyser.md:20–36`, `docs/start-here.md:240–251` | The latter fragment links a complete setup. The recorder requires an existing host, a signal source and enough progress before a single completion check. Pasting the ellipsis does no work and can leave no file or diagnostic. |
| `docs/check-it-yourself.md:16,92–126,151–177`, `README.md:375–386` | The several-hour shortcut and README list omit the replay build at line 117. The detailed route branches before line 118 for the full software suite. Line 154 describes packaged tools first, while line 165 builds pinned tools before either test pass. The difference matters if that download fails. I read these as alternatives. In a separate prerequisite check the line 102 version command was unavailable here. The listed extra package was absent. The virtual network device was absent too. These are unmet prerequisites, not failures of the documented quick route. |
| `docs/check-it-yourself.md:142–149,169–176,188,195` | The diagnostic repeats one suite under one environment. It does not duplicate the two separate decoder environments. The compatibility group omits the separately named two-wire controller test (`check.py:83–86`, `docs/verification.md:85–88,110–113`). The local network group runs five ordinary pings only (`check.py:106–108`). The automatic job adds the other address family, serial port and datagrams (`.github/workflows/verify.yaml:181–187`). The local label alone cannot reproduce the row. |
| `docs/check-it-yourself.md:197–198,230–260,296–298` | The artifact was listed and unexpired, ID 17172621492, about 474 MB. The comparison uses the setup library, a different revision from the job. The two fixed paths for the deliberately broken copy must be unused, so a repeat after success will stop at 252–253. There is no explanation of which local check to use if the goal is all 58 on the downloaded netlist. The comparison and the locally synthesized gates answer different questions. |
| `docs/check-it-yourself.md:202,266–274`, `web/README.md:10–26` | These four commands agree. They run examples outside a browser. Neither a successful command nor the optional job establishes that the published page loads or that clicking Run works. |

## Disagreements and differences in scope

| Locations | What I found |
| --- | --- |
| `STATUS.md:26,314–318`, `README.md:164`, `docs/verification.md:955–960`, `verif/mutation/unnoticed/results.md:3–5,22–23` | Status says some current verdicts still rely on reading code and also says zero. The current ledger says all 72 have proof support. The older watchdog example is dated. The word “current” is the conflict. |
| `docs/verification.md:44,1337–1342,1357–1363`, `docs/check-it-yourself.md:230–231` | The matching table labelled main says 11 inverted, two recoded bits and zero missing. Job 154742780003 says **13 inverted, five recoded bits, three absent**. Its 2,559 flip-flops and 5,572 inputs to 19,265 outputs agree with the summary. Both comparisons succeeded and the changed gate failed. The stale breakdown does not overturn the verdict. |
| `docs/verification.md:83–86,104–106`, `docs/protocols.md:523` | Verification gives the ordinary quadrature encoder all 32 words, then gives the sub-step version 32 too. The catalogue gives the ordinary one 24 and the sub-step one 32. That changes the apparent space left by eight words. |
| `docs/verification.md:65–67,159–171`, `docs/protocols.md:445–447,551–556,584–595` | The verification paragraph says 21 families for two suites but enumerates 20 when roles are folded. The catalogue includes four more names missing from that list, MDIO, AM2302, EM4100 and RC5. Other suites explain a smaller subtotal, but the printed list still does not explain 21. |
| `docs/verification.md:36,53–56`, `docs/tutorial.md:81–83`, `docs/check-it-yourself.md:218–225` | “Every” file in the repository is broader than the described examples comparison. The guide also separates encoding the extra 22 from running them. A successful quick compatibility group alone would leave that comparison open. |
| `docs/verification.md:420–428,434–440`, `docs/held-out.md:198–202`, `docs/verification-log.md:18` | “Every test” on the 16 runs overlooks five skipped long cases. The 538 passes can be correct and still fall short of every case. The software row likewise has exclusions stated below the table. |
| `STATUS.md:5–7`, `docs/verification-log.md:3–6`, `docs/README.md:55` | The status page promises the dated record of every check. The log explicitly selects runs and sends readers elsewhere for the latest batches. |
| `docs/held-out-3.md:3–6,16–18,531–532`, `docs/held-out.md:122–123`, `docs/held-out-2.md:102–117` | The third introduction describes the first two writers as having no part in building the chip. The detailed accounts say the same model in new sessions. A fresh session, no prior history and access to archived runs are distinct conditions. |
| `docs/start-here.md:21–24`, `docs/README.md:52`, `docs/held-out-3.md:62–78,346–348,366`, `README.md:24` | The first two rounds left 24 names. Only 23 remained eligible after a prior implementation. The short accounts omit that subtraction. Round three also says every applicable other side was tried, yet lists a matching decoder as untried. |
| `docs/isa.md:60–69,143,187–196,209–212`, `docs/glossary.md:69`, `docs/registers.md:158–164`, `README.md:101–105` | “Nothing else happens” during delay conflicts with background refill on delay ticks. The one-tick rule omits the special delay treatment for executed words. “Every edge” omits self-driven pins and the simultaneous host restart. The simple timing rule works for the displayed serial loop. |
| `docs/isa.md:194–196`, `docs/architecture.md:2294–2303`, `STATUS.md:24`, `docs/verification-log.md:108–116` | The instruction page dates the old sampling rule through December 7. The question was asked on the 7th and the recorded design change was on the 8th. Measurement and correction are easy to confuse. |
| `docs/logic-analyser.md:109–110`, `docs/architecture.md:514–522`, `docs/registers.md:55,206–211`, `STATUS.md:199–200` | “All pins” late by two clocks assumes ordinary synchronized inputs. Per-pad bypass changes the delay and the host clock has a separate path. |
| `README.md:63,298`, `STATUS.md:21`, `docs/architecture.md:687,779–780`, `docs/codex-experiment.md:545` | 1,724 × 711 µm gives about 1.226 mm², not 1.21. The report job lists die area 1,225,260 and core area 1,208,170 µm². The 602,818 µm² of cells are 49.90% of the **core**, about 49.20% of the die. “Block” obscures which denominator is used. |
| `docs/verification.md:1385–1389,1436–1437`, `docs/check-it-yourself.md:190,197` | The former groups lockstep with tests that run the netlist. The latter descriptions put lockstep at the core register bus. A library latch in a core simulation does not make that a routed simulation. |
| `docs/tour.md:107–113`, `docs/running-together.md:3–5,30`, `README.md:126–128`, `sw/tests/test_store.py:209–231` | “Send” at four machines in the resource table describes the driver. The full-frame test uses one machine. The tour puts maximum store send and receive beside each other, but the ping configuration sends only 100 bytes before the checksum. I found no evidence for simultaneous full-size operation. |
| `docs/demo.md:150–151,232–242`, `docs/protocols.md:636–639,661–666`, `STATUS.md:303–305` | One adapter cannot establish “every network socket”. Unlimited waiting for read data does not remove the host deadline between writes. These are overbroad readings of real but narrower results. |

I did not count explicitly dated history as a conflict. Examples are the
frozen registration text at `docs/held-out.md:15–17` alongside results at
160–162, the open proposal at `docs/store-study.md:3–12,802–817` versus
the implemented jump to zero at `docs/registers.md:415–425`, and 38 older
local gate tests versus 58 routed tests at `docs/verification.md:451–459`.

## Where I would lose a second-year student

My benchmark is the one digital logic course promised at
`README.md:318` and `docs/start-here.md:46–48`. These are judgments
about specific tasks, not observations of students. The loop walkthrough
at `docs/start-here.md:145–168` and setup and hold explanation at
`docs/timing-margins.md:8–17` worked particularly well.

| Page and lines | First step I could not expect that reader to take unaided |
| --- | --- |
| `README.md:18–30,59–65`, `docs/tour.md:15–34,155–158`, `docs/start-here.md:3–5,14–42,212–228` | Decide what was physically measured and distinguish two unrelated counts of 39. The introductory page uses a queue link, decoders and register accesses well before explaining a queue and a register. |
| `docs/demo.md:57–70,93–99,159–161`, `docs/glossary.md:29–30,51–76`, `docs/README.md:22` | Interpret the descriptor bytes and flag numbers. “Holds 16” lacks units. Four 32-bit words give 16 bytes (`docs/architecture.md:1996`). The index promises every term but lacks entries for ARP, JTAG, PLL and DAC. |
| `docs/tutorial.md:83,192–197,209–228`, `docs/info.md:43–51`, `docs/first-day.md:8–12` | Move between shell, controller prompt and bench. The reader needs to know where to run the builds, transfer a directory to a controller and select the correct serial interface. The short datasheet gives a register number without the bytes to send. |
| `docs/debugger.md:16–24,57–81`, `docs/isa.md:36–54,149–165`, `docs/registers.md:27–38,669–674` | Work out why one raw instruction shifts 23 into 3 and 5, or derive a packed configuration from fields. The jump example explains one encoding, but the reader has to infer field positions, direction and byte order across pages. |
| `docs/protocols.md:37–40,108–120,682–701`, `docs/program-limits.md:34–41,414–427`, `docs/running-together.md:15–35,75–82` | Tell whether a row shows a valid transaction, a particular decoded field or full error recovery. Counting machines alone cannot settle a clash over a shared checksum unit or pins. |
| `docs/logic-analyser.md:20–34,89–110`, `flow/reports/ping-second-reply-2026-12-17.md:53–74` | Convert trigger, synchronization and relay delays into the first valid sample, or distinguish when a packet is ready, detected and delivered to the host. |
| `docs/held-out.md:92–98,132–138`, `docs/held-out-2.md:80–88,106–117`, `docs/held-out-3.md:425–437,525–551` | Reconstruct the selection and distinguish a failing protocol test, a correct replay of that failure and a void attempt. “No history” requires reading on to learn which archived runs were visible. |
| `docs/held-out-4.md:22–26,124–134`, `docs/held-out-4b.md:13–24,105–111` | Verify a signed public draw and understand how a captured byte becomes decoder channels. These are registration procedures with no completed example in either round. |
| `docs/check-it-yourself.md:161–176,247–261`, `web/README.md:14–26` | Interpret shell arrays, subshell scope, library search paths and a deliberately failing comparison. The web server also needs the original shell variable to survive. |
| `docs/verification.md:762–775,1314–1347`, `verif/replay/README.md:10–26`, `verif/mutation/unnoticed/results.md:27–44,137–142`, `docs/program-faults.md:7–25` | Decide what is assumed, what is proved and what was only observed. A matching trace, a proof about a circuit with storage removed and an undetected change have different meanings. Rerun rows cannot simply be added. |
| `docs/architecture.md:677–697,779–786`, `docs/memory-waiver.md:15–39`, `docs/codex-experiment.md:73–77,538–548`, `STATUS.md:18–25` | Reconcile requested density, placement density and cell area. The waiver also requires knowing why an outline used to check power may differ from the manufactured geometry. |
| `docs/usb-notes.md:23–29`, `docs/can-notes.md:44–49`, `docs/eth-rx-notes.md:60–66`, `docs/store-study.md:802–817` | Separate experimental model switches from current settings, identify which bits go into a checksum, count both clock edges and distinguish a proposed feature from a shipped one. The historical warning at `docs/README.md:59–63` matters. |
| `docs/bench-session.md:5–24`, `flow/fpga/de10_standard/README.md:125–132`, `flow/fpga/de10_standard/vga/README.md:38–47,142–150`, `docs/external-parts.md:23–25,67–73` | Identify the correct timing paths and clock in a fitter report, decide whether it is safe to load an image, and translate a logical pin number to a connector and voltage. These require lab experience. |
| `docs/ai-usage.md:60–69,84–88`, `docs/ai-usage-log.md:3–13`, `docs/verification-log.md:10–18` | Tell which claims were independently checked and which version a dated correction applies to. A single historical table row can contain the initial failure, retry, replacement and several different revisions. |

## Comparison with 19 December

I opened `flow/reports/fresh-reader-2026-12-19.md` only after writing
the sections above. The left column gives its line numbers. All other
citations are to the reviewed tree. **Fixed** means the specific
ambiguity or missing link was resolved. **Partial** identifies the part
still open. **Unverified** means the earlier execution result needs a
different environment or a longer run. A successful prior observation
is marked **Confirmed** or **Still applies**.

### First impressions and evidence

| Prior line | Verdict and current evidence |
| --- | --- |
| 3 | **Fixed.** Host work is a separate column including reply composition and checksum (`README.md:117–129`). |
| 5, 16 | **Still applies.** The short route remains at `README.md:323–326`. I used the same distinction between a link and a printed filename. |
| 9 | **Confirmed.** The host loads code and builds the replay table (`README.md:3–5,91–108`, `docs/demo.md:223–230`). |
| 10 | **Confirmed.** One gap versus a range and the exact starting edge are now explicit (`docs/demo.md:70–90`). |
| 11 | **Confirmed.** The two groups of 39 remain separate (`README.md:18–30`). |
| 12 | **Confirmed.** The layout, simulated pins and physical board are distinguished (`README.md:81–84,304–310`, `docs/protocols.md:8–18,37–40`). |
| 18 | **Confirmed.** Direct links for the bus, bridge and store tests at `README.md:122–131`, wire checks at `docs/protocols.md:51–55`, board record at `docs/check-it-yourself.md:65` and fault accounting at `verif/mutation/unnoticed/results.md:3–23,91–118` still work. |
| 22 | **Partial.** The comparison table now separates tasks. The exact 3.2 sample and the claim that a host cannot meet the deadline still lack the specific comparative test (`README.md:7–12,117–134`, `docs/demo.md:80–91`, `docs/architecture.md:1300–1307`). |
| 23 | **Partial.** The audio shortfall is explicit at `README.md:162`. Older decoder assertions remain plain paths and the lighting case still needs two decoders (`docs/protocols.md:114–120,551–556,601–608`). |
| 24 | **Partial.** `README.md:21–26` now explains access and the exclusion. The underlying judging records remain text references and session conduct is unverifiable from replay (`docs/held-out-3.md:425–435,502–505`). |
| 25 | **Open.** The debugger lacks linked isolation and recovery assertions. The limits remain a classification with targeted tests (`docs/debugger.md:55–81`, `docs/program-limits.md:8–28,189–199`). |
| 26 | **Open.** The comparison for 22 remains separate. Emulator-only rows and the frame interpretation caveat remain (`docs/check-it-yourself.md:218–225`, `docs/protocols.md:531–543`, `docs/verification.md:98–103`). |
| 27 | **Fixed for the demonstrated cases.** `README.md:60,129,182` reaches the four-way run, shared USB work and live replacement. See `sw/tests/test_together.py:31–36`, `sw/tests/test_usb_device.py:443` and `sw/tests/test_reprogram.py:62–79`. |
| 28 | **Partial.** Direct tests now cover abandoned input and 144 bytes (`README.md:128,132`, `sw/tests/test_own_protocols.py:71–73`, `sw/tests/test_ethernet.py:60–61,114–128`). Other watchdog uses, queue depth and the 20 injected faults still lack individual links (`docs/logic-analyser.md:114–116,130–137`). |
| 29 | **Open.** The rate calculations and audio test path remain, without the test link (`README.md:140–149`, `docs/registers.md:793–819`). |
| 30 | **Open for raw evidence.** Dated results remain available (`docs/verification-log.md:90,163`). The early stops remain material (`docs/verification.md:243–251`). |
| 31 | **Partial.** The finite comparison is clearer. The proof directory and host-code generalization remain (`docs/tour.md:70–72,155–157`, `docs/verification.md:345–361,664–669,1436–1437`). |
| 32 | **Partial.** The current build is explicit and the timing guide links a metrics job. The live image, rejected layouts and external requirement still lack equivalent test trails (`README.md:62,81–84,292–302`, `docs/timing-margins.md:24–44`). |
| 33 | **Partial.** `README.md:65,171–173,365–366` narrows the promise. Approval, provenance and universal independent checking remain beyond the evidence (`README.md:391–400`, `docs/ai-usage.md:18–22,60–69`). |
| 34 | **Open.** No linked negative check for every demo, every receiver, host timeout or browser traffic (`docs/demo.md:3–8,20–25,150–151,232–242`, `docs/check-it-yourself.md:14,266–274`). |

### Technical discrepancies

| Prior line | Verdict and current evidence |
| --- | --- |
| 42 | **Fixed.** 48 MHz and 52 + 21/256 match the example (`docs/registers.md:30`, `README.md:250`, `docs/start-here.md:155`). |
| 43 | **Fixed.** Read 26 for match, write it for checksum control. Input 27 depends on mode. Outputs 27–31 can select pages (`docs/isa.md:140,145`, `docs/architecture.md:461–470`, `docs/logic-analyser.md:45–48`, `docs/registers.md:429–435`). |
| 44 | **Fixed for stalls and delays.** `docs/start-here.md:114–117`, `docs/architecture.md:142–145,194–200` and `docs/isa.md:5–8` explain retries. See the separate execution exceptions above. |
| 45 | **Fixed.** Resident capacity, both clock rates and contention are clear at `README.md:182,272–282`, `docs/start-here.md:108–112` and `docs/registers.md:437–440`. |
| 46 | **Fixed.** Adoption and historical proposal are labelled (`docs/README.md:61–69`, `docs/ai-usage.md:91–93`, `docs/store-study.md:3–20`). |
| 47 | **Fixed.** Host composition, old demonstration, new default and cable tally are separated (`README.md:126,161`, `docs/demo.md:163–171,261`). |
| 48 | **Fixed.** The frame and checksum boundaries are explicit for each mode (`README.md:125–128`, `docs/tour.md:103–112`). |
| 49 | **Fixed.** One delimiter bit precedes ACK and the extra setting handles runs of either value (`README.md:130–131`, `docs/architecture.md:2216–2225`). |
| 50 | **Fixed.** Original and later variants are separated (`docs/demo.md:131–134`, `docs/protocols.md:682–701`). |
| 51 | **Fixed.** 91 source and 96 loaded, sampling loop versus waits and relays, queue versus store (`docs/start-here.md:315–318`, `docs/tour.md:206`, `docs/architecture.md:1278–1280`, `docs/logic-analyser.md:3–7,94–101`). |
| 52 | **Fixed.** Limited debug target and optional writable replay are explicit (`docs/protocols.md:625,640–642,661–666`, `docs/demo.md:239–242`). |
| 53 | **Fixed.** Programs and host drivers share credit (`README.md:39`, `docs/tour.md:34`, `docs/start-here.md:37`, `docs/program-limits.md:20–25`). |
| 54 | **Fixed.** Global check, disabled automatic stop, replacement and separate temporary outline are distinguished (`README.md:187`, `docs/start-here.md:406`, `docs/check-it-yourself.md:196`, `docs/memory-waiver.md:10–39`). |
| 56 | **Fixed.** Dedicated coding and supported encodings are distinguished from software techniques and unsupported settings (`README.md:131,182`, `docs/isa.md:8–11,141–150`). |

### Revisions and coverage

| Prior line | Verdict and current evidence |
| --- | --- |
| 60 | **Fixed.** December 17 is the main build. Earlier placement minima are separate (`README.md:187,283–296`, `docs/architecture.md:677–689`, `docs/verification-log.md:10–11`). |
| 61 | **Fixed.** The filter default and December 13 session are included with their measurement limit (`docs/verification.md:1405–1417`). |
| 62 | **Fixed for the cited passages.** Random comparisons, replay, clone coverage and sampled port proofs now have boundaries (`docs/demo.md:250–263`, `docs/verification.md:202–204,345–348,392–409,664–669,1436–1437`). The netlist wording at 1385–1389 remains misleading. |
| 63 | **Fixed.** Historical counts, excluded models and the candidate are dated or qualified (`STATUS.md:25`, `docs/verification.md:408–437`, `docs/codex-experiment.md:521–522`). No total is promised for this checkout. |
| 64 | **Fixed.** Both storage modes, local defaults and optional long run agree. The pull rule now reports hardware confirmation (`docs/verification.md:39,236–241`, `docs/check-it-yourself.md:190`, `README.md:383`). |
| 65 | **Fixed.** 38 on earlier local gates, 58 on source and routed tests, isolated crash disclosed (`docs/tour.md:156`, `docs/verification.md:40,451–458`, `docs/check-it-yourself.md:56–60,300–306`). |
| 66 | **Partial.** The 2,554-latch result, pre-store totals and 1,338-fault tally are now historical (`docs/verification.md:937–940,1124–1129,1353–1365`). The matching table at 1337–1342 and current inspection claim at `STATUS.md:314–318` remain inconsistent. |
| 67 | **Partial.** `docs/README.md:55`, `docs/demo.md:265–268` and `docs/verification-log.md:3–6` now say selected runs. `STATUS.md:5–7` still says every check and `docs/verification-log.md:39–40` still reverses date order. |

### Checks and other instructions

| Prior line | Verdict and current evidence |
| --- | --- |
| 71, 75 | **Still blocked here.** The page at `docs/check-it-yourself.md:14` returned a tunnel 403 on the network-enabled retry. That says nothing about whether the site works for a judge with access. |
| 76 | **Fixed.** The quick estimate now allows 1–3 minutes and shows the individual budgets (`docs/check-it-yourself.md:15–22,39–42`). I reproduced the expected two passes and one omission. |
| 77 | **Fixed in the instructions.** The version switch, example versions and path check are explicit (`docs/check-it-yourself.md:114–126`). I did not rerun the full setup. |
| 78 | **Fixed in the instructions.** The 11-hour budget, branch before the long command and cost of repeating the suite are explicit (`docs/check-it-yourself.md:16,44–52,109–118,140–143`). Completion remains unverified. |
| 79 | **Partial.** Extra word comparison, default emulator size, omitted-group exit and network prerequisites are clear (`docs/check-it-yourself.md:104–107,130–132,188–195,218–225`). The network shortcut still runs just one path (`check.py:106–108`, `.github/workflows/verify.yaml:181–187`). |
| 80 | **Fixed in the procedure.** Prerequisites, the generator check, stopping on build failure and requiring both successful exits and zero skips are explicit (`docs/check-it-yourself.md:96–102,153–176`, `docs/protocols.md:381–406`). No independent rerun of the missing decoder here. |
| 81 | **Fixed.** Both protocol blocks now use subshells (`docs/protocols.md:84–97,390–404`). External links are explicitly outside the document checks (`docs/check-it-yourself.md:201`). |
| 82 | **Partial.** One source-matched run and archive, both fill settings, clean control paths, exit 1 and mismatch text are now specified (`docs/check-it-yourself.md:230–260`). I confirmed the source, artifact listing, eight build jobs and six verification jobs (`docs/verification-log.md:10`). I did not verify local archive retrieval or repeat equivalence. |
| 83 | **Fixed for job scope.** Main only, allowed failure and the local commands agree (`docs/check-it-yourself.md:202,266–274`, `web/README.md:10–32`, `.github/workflows/gds.yaml:167–189`). Deployed behavior remains unverified. |
| 87 | **Fixed.** Six demonstrations including clone and explicit already-cloned instructions (`README.md:213–227,319,333,369`, `docs/demo.md:10–16,43–47`, `docs/tour.md:51–64`). Copying comments verbatim still has the risk noted above. |
| 88 | **Fixed.** Minimum version, space allowance, separate checks and skips are described (`README.md:209–215,365–380`, `docs/README.md:45`, `docs/check-it-yourself.md:6–16,130–158`). |
| 89 | **Fixed.** `docs/verification.md:16–20` separates the targets. `docs/check-it-yourself.md:281–284` identifies a manual remote action and links all three rounds. I did not launch a remote sweep. |
| 90 | **Fixed.** The module is printed for inspection and the existing file is to stay intact (`docs/tutorial.md:209–215`). The UART, debugger, assembly listing and lighting output worked again (`README.md:237–256`, `docs/debugger.md:7–27`, `docs/tutorial.md:85–96,146–152`). |

### Student reading

| Prior line | Verdict and current evidence |
| --- | --- |
| 94, 98 | **Fixed for host identity.** The two roles and timing edges are explicit (`README.md:3–12`, `docs/demo.md:82–91`). The serial arithmetic remains clear at `docs/start-here.md:152–168`. |
| 99 | **Fixed for the requested terms.** Store, page, length code, virtual network interface, replay and lockstep appear at `docs/glossary.md:51–56,88–89`. |
| 100 | **Partial.** `docs/start-here.md:240–241` links setup. `docs/program-limits.md:40–51` and `docs/logic-analyser.md:20–30` now name prerequisites and the recorder clock. The host, trigger and tutorial variables are still assumed (`docs/tutorial.md:100–111`). |
| 101 | **Open.** The bits are described, but the reader must still derive the shift and unpack the words (`docs/debugger.md:3–25,62–81`, `docs/isa.md:36–54`, `docs/registers.md:25–40`). |
| 102 | **Partial.** There is an explicit clock warning and a resource table (`docs/protocols.md:23–31`, `docs/running-together.md:9–35,73–92`). Mapping shared pins and choosing combinations still spans pages (`docs/architecture.md:457–475`, `STATUS.md:18–28`). |
| 103 | **Partial.** The waiver and timing interpretation are clearer (`docs/memory-waiver.md:10–39`, `docs/timing-margins.md:3–35`). Actual versus requested density and the area denominator still need interpretation (`docs/codex-experiment.md:73–77,545`, `docs/architecture.md:687,779–780`). |
| 104 | **Partial.** Current totals are separated from older campaigns (`docs/verification.md:955–973,1124–1129`). Storage removal, assumptions and overlapping retries still require background (`docs/verification.md:1314–1347`, `verif/mutation/unnoticed/results.md:27–44`, `docs/program-faults.md:338–361`). |
| 105 | **Partial.** The shell, active interpreter and deliberate failure are explained (`docs/check-it-yourself.md:72–85,121–126,235–261`). Search paths and shell variable lifetime remain implicit (`verif/replay/README.md:10–26`, `web/README.md:14–26`). |
| 106 | **Open.** Readers still have to verify the draw and populate the two variables themselves (`docs/held-out-4.md:124–145`, `docs/held-out-4b.md:127–150`). A decoder verdict and a local assertion remain distinct (`docs/held-out-3.md:425–435,498–507`). |
| 107 | **Open.** Prompt access, file transfer, pin translation and programmer selection require practical knowledge (`docs/first-day.md:8–18`, `docs/info.md:43–51`, `docs/external-parts.md:23–25`, `flow/fpga/de10_standard/README.md:119–133`). |
| 108 | **Open.** Clock constraints, the display sampling edge and simulated versus elapsed time still need a worked example (`docs/bench-session.md:11–24`, `flow/fpga/de10_standard/vga/README.md:38–47,142–149`, `flow/reports/ping-second-reply-2026-12-17.md:14–22,135–146`). |

## Additional checks and what I did not check

The earlier scope limits at `flow/reports/fresh-reader-2026-12-19.md:110–112`
**partly remain**. Beyond the quick route, 188 tests passed in 489.52 s
across the linked concurrency, wire, board-record, CAN, ping and stalled
input suites (`README.md:60,130`, `docs/protocols.md:51`,
`docs/check-it-yourself.md:65`, `docs/verification.md:188–189`,
`docs/tour.md:138`). Ten more passed in 5.55 s for reprogramming, an
abandoned frame, burst transmission, page timing and full-frame transmission
(`sw/tests/test_reprogram.py:62–90`, `sw/tests/test_own_protocols.py:71–73`,
`sw/tests/test_ethernet.py:60–61`, `sw/tests/test_store.py:64–78,209–242`).
These were local model and record checks. I also inspected saved build logs.

I did not audit unlinked files, every historical experiment, every protocol
row, external specification or proof. I did not reproduce the draws, observe
the writers or run the future rounds (`docs/held-out-4.md:5–9`,
`docs/held-out-4b.md:3–9`). I did not run the optional compatibility
group, extended setup, full software and decoder suites, circuit replay,
random comparisons, proofs, whole-chip or board simulations, network device,
gate builds, routed comparison, fault campaigns, physical flow or local web
build (`docs/check-it-yourself.md:90–118,151–202,216–285`). I did not
operate the published page, observe a student, handle a board, measure
electrical signals or test manufactured silicon (`docs/tour.md:210–231`).
