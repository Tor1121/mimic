# Experiment 3 · One chip, two live links at 48 MHz

**Current selection.** E1 is frozen. C2 is the fallback. The
[49% routing comparison](../experiments/design3/layout/routing)
uses LibreLane 3.1.0.dev4. The [first extracted repair](../experiments/design3/layout/routing#what-did-the-seven-sink-pilot-measure)
reached +0.027377 ns setup and +0.243365 ns hold. It failed
physical verification. The [next pilot](https://github.com/Tor1121/mimic/actions/runs/51454922147)
keeps seven sinks and restores Metal2–4 signal routing.
The other densities are on hold.
Physical measurements on 3.1.0rc1 are historical.
Only [dev4 runs with the original SRAM LEF](../experiments/design3/layout)
can qualify. Standalone synthesis comparisons have no routed slack.

## Ranked before building · December 22, 2026, 09:16 UTC

The two-feature chip can switch between USB and Ethernet by changing
programs. A judge should be able to change the incoming data and see
the consequences on the wires. The following costs are budgets, pending
measurement. The first two questions set the order of the hardware work.
Program experiments can run beside it.

| Rank | What a judge could see beyond the starting chip | Price and test that would reject it |
| ---: | --- | --- |
| 1 | Load unmodified PIO words for two writers. A high-priority layer persists through waits, then one transparent word reveals the moving layer underneath on that very clock. | Enable the three EXECCTRL fields together. Budget 7 configuration bits and one saved write per machine, a 32-way bit select and the existing priority merge. Probe side-set, restart, stalls and every selector. Reject a lost or late lower write, or changed behaviour with the option off. |
| 2 | A real USB transfer changes a network packet. A second experiment answers a USB request while an Ethernet frame is still arriving, on one continuous 48 MHz clock. | Programs first. Four machines, one shared coder and CRC, 1,024 halfwords. Separate preparation from actual overlap. Check bytes, checksums, enables and every reply edge against single-peer runs. A one-clock slip fails. |
| 3 | An incoming packet determines an outgoing frame while the SPI host stays silent. Vary an input after loading the program and decode the result on the other wire. | Reuse queues, lookup and a bounded template. Count all precomputed bytes, accepted requests and interframe gaps. Reject any live host write, stale answer or valid reply to damaged input. Prefer this to several small driver changes. |
| 4 | Run a program that uses the measured reserved MOV combination and compare it against the existing silicon capture. Load a shared instruction image once for several machines. | Try independent reverse and invert selects behind an opt-in bit, and multicast in the host. Check the source timing path and the legacy reserved encodings. Classify every remaining PIO difference before adding more hardware. |
| 5 | Combine a live pin source with a higher-priority alarm or overlay without a host round trip. | Use the new priority rules in a realistic program. Budget two to four machines and a bounded data rate. Prefer a reliable live bridge if the two cannot coexist. |

No retry of an unsuccessful design without a change in approach.
Use the same source at three distinct placement densities. The submission
floor is +0.500 ns slow setup and +0.150 ns fast hold on **each** at 48 MHz,
preferably +0.300 ns hold, plus all checks. Report smaller positive
results separately. Always distinguish a software result on an existing
layout from a new routed chip. Keep existing tests byte for byte.

## Run log

### Starting point

* 09:15 UTC. The first fetch filled only FETCH_HEAD because the checkout
  tracks one remote branch. Fetching the named experiment into its local
  remote-tracking ref fixed the start. Branch point `f4c5118`. No
  `candidate-A` tag was advertised. No design built yet.
* The branch's checked-out source is the control. I used
  [the staging script](../experiments/design2/candidate_a/stage.py) on
  `e25d5a3`, including its current ISA, tour and program survey. Verified
  the control tree `0cceb65120a87060bc7b3ad78cd0cb2033ee99f0` and candidate
  tree `755596fd9da7623f3a3e5fd3a619686ec52c9dfc`. The candidate source
  tree is `9ee3be291a15e3c1265f8ba729b41dde86263eca`. Keep the original
  build record separate from any new physical evidence.
* An existing test deliberately writes all seven unsupported bits and
  requires zero on readback. Preserve that contract by explicitly enabling
  compatibility before writing the ordinary EXECCTRL word. Programs and
  instruction encodings need no changes. Treat unmeasured silicon corners
  as questions, even if the model and Verilog agree.

### From a single report to a stream · plan before the next build

* 09:17–09:28 UTC. Opened one draft and built the archived control and
  two-feature replay simulators. Both builds succeeded. An invalid
  multi-file `tail` option made the wrapper exit 1. An early assisted
  transfer needed four SPI reads and 148 writes. A new one-shot program
  used zero SPI transactions after arming. Two independent eight-byte
  reports reached UDP, with 70 clocks of overlapping USB ACK and Ethernet
  drive. Separately, a USB device answered IN and NAK while Ethernet sent
  and received. All 476 USB drive clocks fell within both frame bodies.
  Further damage, phase and pin checks pending.
* **Rank 3 extension, before implementation.** Prefer indefinitely
  repeating fresh reports with a silent host to a larger one-shot
  payload. Read the fixed Ethernet prefix from SRAM, then hand the line
  to a queue-fed transmitter on a precise bit edge. Reassign the other
  machines after USB receive. Budget eight code pages and 192 prefix
  words. Reject a gap, duplicated report or hidden host reload.
* The high-priority transparency test failed against the starting chip at
  sample 2 as intended. A first physical-mask model passed 15 tests.
  The other test sampled EXEC_STALLED before the initial forced JMP
  finished. Corrected only the new test. The pin mapper follows the state
  register in the datasheet, so retain logical data and use the current
  map. An incomplete state conversion caused three failures. After fixing
  both write sites all 16 tests and 38 scanline cases passed. No physical
  result for this design yet.
* Locally preparing the pinned decoders exposed a signature-tool option
  error and unavailable development packages. Corrected the verification
  command, extracted verified development files into scratch, then hit
  missing autoconf platform scripts. The bundled decoder alone lacks
  the required infrared decoder.

### First hardware and a counterexample

* 09:29–09:31. New source `60a1916260bef2d1566e6594d48e457d39dfca66`
  passed chip lint and the replay simulator built. Prepared the 40%
  placement input with the original 20.833333 ns period. A host-only
  revision then followed the SDK by temporarily disabling sticky writes
  around a pin-setting helper. Multicast loading already exists in
  `Host.load_program`. It needs one mask and one transfer per word,
  with no hardware change. A fresh stage reproduced the entire trial
  tree `584fb55745320d8423815641cad414d0c7293809`.
* This version passed 19 directed tests, 19 chips and 65,850 Verilog
  clocks. A separate 44 tests passed with 42 chips and 45,940 clocks.
  These include 38 scanlines, both real program layers and the timing
  machine. The emulator stored the new bits but disagreed on 23 of 41
  isolated cases. It has no working equivalent of all three features.
  A model-based host rehearsal is distinct from a new measurement on a Pico.
* 09:38. The first unrestricted one-edge comparison found a failing
  **invariant**, with the old outputs and state still equal. The store
  repeats a pending sequencer write using the address and data still on
  the host lines. If these change with no new write strobe, a replay can
  look like a write to 0x6a. Ordinary SPI holds the lines. To remove that
  assumption the next design enables these fields on a **direct host
  write** only. The [reverse change](../experiments/design3/pio/failed-retry.patch)
  recreates the failure on the initial version of the new design. No
  route is claimed for the rejected version.
* 09:39. Prepared source `bb532ef0c14df4c74bd9536776b20f5ee37d6a81`
  under the same constraints. The proof compares 5,418 state bits by
  name, width, clock edge and reset, the full old memory interface,
  all pad outputs, read replies and interrupts. The 32 new control bits
  start at zero. Leave 140 new data and claim bits arbitrary. Try every
  host address including 0x6a, excluding only explicit writes enabling
  a new mode. Inject an enabling write from reset as a negative control.
* Separate replay milestones on the original two-feature source.
  The one-shot bridge passed 85 tests on 85 chips and 497,518 clocks.
  Both assemblers agreed on 90 resident instructions and 28 in a
  replacement page. Overlap passed 24 phases × six peer combinations.
  The 27-test sweep used 147 chips and 827,675 clocks. A redesigned
  one-machine sender used 55 words in place of 225 on the 98-byte case.
  It passed nine tests and 179,471 clocks. The repeated relay's first ACK
  lasted one clock too long. Moving the jump inside the final bit fixed
  it. The initial model then carried two unknown reports in succession.

### Reproduction notes

* The missing package providing config.guess and config.sub was
  autotools-dev. A later CLI configure needed libsepol development
  metadata. Built the pinned decoder at `71f4514` and CLI at `f44dd91`
  from source. The infrared probe passed. A first PyPy trial needed the
  library search path of its extracted package. A warm 20,000-clock
  four-machine loop took 0.49 CPU seconds there, 8.83 under the installed
  system Python. This is simulator throughput only.
* Recovered the 40% board submission from run `50691903293`, artifact
  `17411426066`. Each RTL file matched. Its netlist hash equals the
  archived ordinary 40% result, `edc025a03d15d5f30ed0b7efbf98d014a7fca37da48d7d641584524918135d93`.
  The GDS file hash differs. Claim only netlist identity. These gates
  cannot test the new EXECCTRL bits.
* The default container copies a large filesystem on startup. The first
  scratch ACL attempt failed with an invalid argument. Prepared a second
  method using the two exact layers of the preinstalled layout image.
  The default sandbox blocked mapping a test user namespace. A private
  network namespace outside it had TAP and ip but lacked ping. Extracted
  the signed distribution package for the network tests.
* 09:43. Added a branch-specific, read-only job to the existing push
  workflow for the nominated build. Its three requests are 40, 49 and
  50%. The extra 172 flops and pin logic may raise the automatic floor.
  Count only distinct **actual** placements. Confirmed the parsed job
  definitions for all existing checks remained identical. Dry-running
  the new preparation on a fresh checkout reproduced both hashes.
  Diffing the merged settings against the local 40% input showed
  exactly one change, the density. Stopped a redundant archive listing
  after identifying both image layers. The complete extraction continues.
* The SDK runtime scanline variant and exact SPI comparisons expand
  the initial probe run to 49 tests on 46 chips and 47,579 clocks.
  The 42 scanline cases account for 12,555 clocks. Incorrect slots
  fell from nine to zero for the unmodified words and from seven to
  zero for the SDK's programmed delays. These figures supersede the
  smaller run. The rehearsed probe still captures 106 observations.

### From successive reports to self-polling · before implementation

* 09:44. Rank the next step above longer payloads. Let the existing wait
  watchdog on machine 2 schedule the next poll. A fixed idle interval
  would need one configuration field, no program words and no external
  trigger. Count the variable transaction time separately. Require an
  independent peer, recovery after damage and zero SPI traffic. A
  scheduled endpoint poll provides neither enumeration nor SOF.
* Pushed `8ec8012`. Run `51025505065` queued a separate job for each
  requested placement. The existing root build is a control and does
  not qualify the proposed chip.
* 09:45. Rank the reverse path after self-polling. Use the frame check
  to control whether USB sends a queued report and the USB event to
  release a queued Ethernet acknowledgement. Budget two flags and
  only the four resident machines. A damaged FCS must suppress both.
  Directly delivering new payload data is preferable if a queue link
  can reach the USB transmitter. Keep validity and payload claims apart.
* 09:49–09:55. A fourth request at 48% uses the local isolated image.
  The three remote jobs all reached the staged build step. Local lint
  completed and synthesis began. The direct container became usable after
  about 24 minutes of filesystem copying. The alternative extraction
  was unnecessary for launch. Repaired the Git bookkeeping for the
  renamed local worktree. The first trial's paired replay was stopped
  after 98 passes, 11 chips and 573,085 clocks when its replacement was
  ready. The revised common suite uses the revised model and the sealed
  two-simulator launcher on the original two-feature and revised chips.
* The revised circuit repeated the 19 cases on 65,850 clocks. The
  expanded Pico set now includes nine STATUS cases, partial and full
  PULL barriers, FIFO joins and a relative one-clock timing experiment.
  On this circuit 54 tests passed, 48 chips and 58,904 replay clocks.
  The SDK assembler accepts IN STATUS, but its C helper marks the
  source invalid. Keep the code and probe this ambiguity. The
  [survey check](../experiments/design3/check_audit.py) confirms the
  original 25, 47 and 29 rows once each in the
  [portability review](design3-compatibility.md).
* The two initial inline and history proofs passed induction. Wrong
  left-shift indexing and retaining a transparent claim each gave the
  intended counterexample. An early bridge pin run stopped when its
  idle MISO assertion proved unsuitable and the decoder changed to
  check the last J. A repeated program handled 128 alternating reports
  and 16 interleaved rejections in 665,190 clocks on the parent RTL
  with an external trigger. Deliberately demanding an ACK on damaged
  data failed at clock 2,247. The reverse relay passed 6,562 clocks
  on the parent RTL including 5,900 with SPI idle. The last eight
  incoming Ethernet body bytes became a valid USB DATA0 packet.
* **Next, before building.** Rank repeated reverse delivery above
  broader descriptor support. Use 5–9 pages, two links and the same
  four machines. Advance the USB toggle only on the proper ACK. Reject
  damaged Ethernet. If a retry would require discarding the old payload,
  stop and say so. Verify clean rearming as well as the stop.
* 09:55. For USB polling, rank exact 1 kHz start intervals after
  demonstrating unattended operation. Keep the last nine instruction
  slots on SM3 for a timer that grants a timed Ethernet start, then
  compensates for the known send interval. Spend a wait on SM0 and
  use an IRQ instead of a trigger pin. Reject on **any** cadence
  error across good and rejected polls. This is still an endpoint poller.

### Beyond a capture · ranked at 10:00 UTC before building

1. **An unassisted digital link.** Change eight bytes on a simulated USB
   peripheral after arming. See the same eight bytes on a second USB bus
   after crossing an Ethernet pair, with no computer moving the payload.
   Spend two instances of one chip, each with a different program, four
   machines at each end and a short propagation delay. The forward packet
   interleaves each word with its complement. Adapt the receiver or
   transmitter in PIO. Fail a missing byte, an ACK before validation, a
   hidden host access or a valid answer to a damaged frame. Sweep the
   relative timing. Do not describe this as a single chip or a cable test.
2. **An independent network peer.** Feed the packet from the output pins
   to an ordinary UDP socket in an isolated Linux network namespace.
   Return a changed report through the reverse endpoint using the actual
   reply from the kernel. Budget a TAP interface, static neighbour entry
   and a response of 18 bytes so the eight result bytes end the 60-byte
   Ethernet body. The application changes the bytes in this version.
   Check UDP checksum rejection independently of the Ethernet FCS. A
   kernel that accepts only a packet built by the test fails the trial.
3. **Close another PIO timing gap.** Explore a same-edge host force
   path only after checking the first design's physical cost and the
   Pico timing probe. Budget a bypass at each of four 16-bit decoders,
   changed stall and restart priority, and a mode bit. Do not promote
   an unmeasured timing interpretation over the live link.

The package experiment now includes a latch build with the actual memory
models. It matched 13 bytes, marker 21,951 and 22,048 total cycles. The
expanded reverse test on the parent used 34 tests, 37 chips and 242,773
clocks. Its longer, separate simultaneous-frame trial hit a watchdog
before launch. The revised output-off proof passed with undefined
values filled with zero. The alternate layout extraction verified the
first 6.2 GB layer and image ID, then failed on read-only duplicate
files in layer two. The already running isolated image remains in use.
Deleting the failed copy required first making its directories writable.

* 10:02–10:04. The [receiver page](../experiments/design3/link/take_udp.pio)
  fits exactly 32 words. It takes the inverted first word and the
  original second, then drains the remaining mirror and FCS in bit
  pairs. The first model trial carried 000004007fffffc0 intact between
  USB endpoints across a single sampled Ethernet line. Two NAKs preceded
  DATA0, a third followed it. Turnarounds 4.5, 4.5, 5 and 4.5 bit times.
  The first sender enabled Ethernet for clocks [581,3367) and released
  USB at 652. The overlap was 71, so a planned test requiring 70 clocks
  for **all** payloads would have been wrong. Bound it and keep exact
  edge comparisons within each independent replay. The receiver made
  the report available after 3,738 clocks. It tests frame length and
  FCS only. No IP or destination filtering. Two simulated chips, no
  physical cable. The joint board-probe rehearsal passed 56 tests,
  51 chip instances and 77,009 clocks on the revised hardware.
* **Next before implementation.** The first repeated reverse program
  rearmed after valid USB ACK but stopped on a missing one. Rank losing
  no report above concurrent receipt of the next one. Use scratch
  storage to retain both words and their DATA PID until the ACK is
  valid. Send identical data and toggle on retries. The second network
  sender must still wait its turn. Count every page and queue slot.
* 10:06. The compact simultaneous test and its endpoint and transmitter
  tests passed on the parent circuit. 56 tests, 174 chip instances and
  1,175,268 clocks. Of these 30 tests, 150 chips and 886,696 clocks
  cover overlap directly, including a 1,514-byte transmit body and
  a 1,518-byte received frame. Correcting the prelaunch watchdog left
  20,508 clocks between reading and overwriting the tightest of 500
  shared words. A deliberately early receive wrote 3,026 clocks too
  soon and the transmitter check failed as required.
* **Next if exact polling succeeds.** Rank generating a real USB SOF
  packet each millisecond above expanding the payload. Budget four more
  32-word pages, giving 512 words including tables. The two CRC profiles
  are busy. Compute CRC5 as a PIO recurrence for each 11-bit frame
  number. Demand exact cadence, changing numbers, CRC and correct
  stuffing including across wrap. No new gates or claim of enumeration.
* 10:07–10:11. [Linux peer](../experiments/design3/link/linux_reply.py)
  passed three trials on six instances and 33,921 recorded clocks,
  each replayed against both designs. In the first, a peripheral sent
  4112548c7291c150. Linux received those bytes, reversed them and
  XORed each with A5. USB delivered f56434d729f1b7e4. Every trial
  incremented InCsumErrors on a deliberately damaged datagram and
  counted exactly one valid input and one reply. Flipping the return
  frame's FCS suppressed delivery. Isolated TAP, static neighbour.
  Neither chip performed address resolution.
* The direct digital line passed 29 tests and 62 instances on 350,632
  clocks using the same two-simulator comparison. The hardware saw
  the transmitted TD+ level at both receive edges, with relative
  phase in 24 steps and 0, +100 or −100 ppm receiver rate error.
  Damaging the USB CRC, reversing a whole Manchester symbol or
  disconnecting the line suppressed delivery. The four fixed patterns
  all had the same setup digest. The two simulators ran one after
  the other from immutable traces. Next use an electrically simple
  wire in a two-package Verilog bench and keep all SPI readbacks.
* Both [option-off proofs](../experiments/design3/prove_off.py)
  passed, including non-vacuity and the enabled negative controls.
  The newly randomized flip-flop lockstep run passed 5,956 clocks,
  with 3,523 observed claims, 1,817 SET-map and 1,159 direction claims,
  and 125 releases. Latch run pending.
* The retry program on the parent passed a 33,517-clock test,
  including 32,400 host-silent clocks and 45 page changes. DATA0,
  DATA1, DATA0 arrived despite two retries of each of the first
  two reports. A new frame could not replace a pending report.
  A superseded 30-word ACK monitor stopped in package setup at
  roughly 31,369 clocks before a verdict. No credit for that run.
* **Next, before building.** Rank rejecting valid-FCS packets for
  other recipients above larger payloads. Compare every supplied MAC,
  IPv4 and UDP field to the sender's known header, and validate both
  mirrors. Try a header word at a time on SM1, using up to 26 pages
  total and two further swaps. Require a valid Ethernet FCS on
  **each** damaged-header control. This is specific to the format
  and link, not a general packet filter.
* 10:13. All three new machine properties passed induction, including
  arbitrary bit selection, remembered writes and pin mapping. Each of
  three deliberately broken circuits produced a counterexample. The
  SDK image on process latches and SRAM used 61 SPI transfers and
  21,792 clocks with seven wrong colours. Adding only the five-byte
  option write gave 62 transfers, 22,048 clocks and all 13 bytes right.
* Exhaustive handshake damage after the 24-report chain exposed a lost
  empty poll when a corrupt first ACK symbol caused resynchronisation
  on the wrong packet. No stale report or wrong toggle. Try a guard
  in the transmitting machine to keep the listener aligned.
* **Next system trial after timing.** Rank a real programmable USB
  sender at the input above more fixed stimuli. Use a third instance
  with 118 resident instructions, 71 store words and a host-loaded
  report and CRC16. Two other chips forward and publish it. Verify
  one-shot first. This costs three programmed chips and the source
  has no ACK tracking. It does not change the two-chip silent-host claim.

### Ranked refinements before a second layout choice

1. Section 3.5.6.1 p342 explicitly gives two clocks of feedback latency
   with input synchronizers bypassed and four with them enabled. Measure
   both here. If confirmed one early, give programs an optional input
   register stage. Budget 16 flops, one control bit and a mux per pin
   by reusing the first synchronizer for bypassed synchronous inputs.
   Reject any changed legacy clock or reduced electrical timing margin
   below the submission floor.
2. If the first design struggles with setup, keep the pin mapper off
   the general instruction stall path. An OUT which stalls cannot
   assert a write. MOV and SET to pins never stall. Use this fact to
   select data early. Prove it over all inputs before spending a route.
3. Host force has the highest timing risk. First try a mux at the
   instruction register boundary, suppress superseded work and preserve
   stalls. Compare the immediate result against the relative IRQ probe.
   Do not silently change the sequencer's own injected page jump.

* 10:14–10:20 UTC. Feedback sampling on B1 confirmed one and three
  clocks at divider 1. Of 72 observations, 12 missed the predicted
  two and four. Dividers 2 and 4 agreed. B2 adds the optional stage
  (17 state bits). Lint passed. The B1 local 48% run reached
  synthesis with 31,344 cells and 478,370.718 µm². This is an early
  mapping, before placement or timing repair. The revised IRQ5 guard
  and post-IN SE0 delay passed a three-poll run across SOF wrap
  (8, 30, 14 clocks before replies) in 193,588 independent RTL
  clocks, no watchdog flag. The 20 live words had at least 308 clocks
  of lead. The encoder waited 1,666 clocks, the transmitter never did.

### Page priority, ranked before building

1. **Bound every wait.** The 198-clock repeating state on
   [the proof branch](https://github.com/Tor1121/mimic/blob/01ea03688d35dbf126e0fecf8c6b68de5ba0c408/docs/proved-for-every-program.md#why-a-page-request-can-wait-forever)
   lets a judge see two machines starve. Change one control bit and
   make the same four programs all keep running. Reuse the two bits
   already identifying the machine whose jump is finishing. Take the
   next pending number after it, wrapping around. Budget one reset
   flop plus a mask, select and host decode. No extra service clock.
   Measure separately on the staged candidate, before combining it
   with B2. Prove an upper bound of 400 clocks through release after
   host setup and exact agreement on every uncontested decision.
2. Extend the guarantee to the last host write still in flight or a
   queued repeat of the machine already loading. Aim for a proof
   using the same circuit, with a separate bound if needed. A host
   that keeps taking the bus can still prevent all progress.
3. Keep small per-machine queues in reserve only if the single
   pending bit loses a program request. Four extra page numbers
   and valid bits would cost at least 24 bits and change host
   overwrite semantics. The machines cannot re-request while held.

### The page change in isolation · 10:22–10:33 UTC

* Stage `fair` puts [the entire change](../experiments/design3/fair/order.patch)
  on the reviewed two-feature tree. Source `8f4045305475e86e3326e3e3705bb514ae6936b6`.
  Store lint passed. `PAGE_ORDER` at 0x6b takes one bit. The current
  grant, if any, still sees the previous setting. A write must come
  from the host. No new pointer. The queue starts at the low end
  when idle. The masked grant reuses the current owner when it finishes.
* Reproducing the original proof's bench directly found the correct
  198-clock cycle but failed its last check. Five function locals in
  the new receiver's tracking mode still read X. The first inspection
  counted 3,458 unknowns by scanning the VCD header as if it held values.
  Reading the first settled state correctly identified just
  `acquire, advance, early, late, outside`. The separate
  [bench](../experiments/design3/fair/cycle.sv) drives the receiver
  through the bus and a pin, then resets before the trial. No X
  substitution or exception. With no memory writes, 3,459 recorded
  fields including the clock repeated from edge 2 after exactly
  198 clocks off and 396 on. Twelve releases with the old policy
  alternated 0,1 and never freed 2 or 3. With the new one they cycled
  0,1,2,3 three times, every 99 clocks. A release is the last held
  clock. The first instruction executes a clock later.
* The first [induction](../experiments/design3/fair/progress.sv)
  passed. Start at reset. Prove the shape of every state under an
  arbitrary host, then prove the bound once new accesses stop. Memory
  contents, page writes, FIFO traffic, a pending sequencer retry and
  the host's unstrobbed wires may all vary. Count three clocks per
  word, then the jump and its execution. Sequencer and fetch delays
  overlap. A retry can only be pending after at least one word.
  The remaining budget is at most 100 for the service in progress.
  For a target still waiting, add 100 per step around the four-machine
  ring. This decreases strictly until release. All four have a
  400-clock bound, including their own service. If the host requested
  the active machine a second time, allow a full further lap and
  500 clocks total. The eight starting budget witnesses are abstract
  states. They do not show the maxima are reachable. Enforcing the
  ranking on fixed priority instead produced a 201 to 300 increase.
* The separate [uncontested proof](../experiments/design3/fair/equivalence.py)
  compares 236 old bits of state, 94 SRAM command bits and every output
  in a single step over arbitrary shared state. Both fills passed
  with witnesses of actual grants and a changed contested decision.
  Off covers all contention. On covers every decision with at most one
  distinct requester, counting fresh host and machine requests as
  well as those already pending. The new register itself reads back
  the mode. Excluding that read, the result is identical. As before,
  an active host can indefinitely deny the engine the bus.
* The first isolated map omitted cell directions after ABC and its
  connectivity check rejected 120 apparent undriven wires. Read the
  Liberty declarations before checking. Second attempt passed.
  Standard-cell area grew 25,610.5962 → 25,746.4494 µm²
  (+135.8532, +0.5305%). The same mapper used 1,565 → 1,521 cells
  including 237 → 238 flops, with one unchanged memory outside each
  count. The larger cells outweigh the drop in count. The direct
  signed comparison below has ideal clocks, a period of 20.833333 ns,
  0.15 ns transitions, no wires, no repair. The grant endpoints are
  the two owner and five page bits. The hold failures end at the SRAM.
  No physical pass inferred.

| Pre-route measurement, ns | Starting store | Fair-capable store | Change |
| --- | ---: | ---: | ---: |
| Worst internal slow setup | +13.057344 | +13.034371 | −0.022973 |
| Slow setup to grants | +17.977688 | +17.251760 | −0.725928 |
| Page input to grant, slow setup | +17.756647 | +17.455616 | −0.301031 |
| Worst internal fast hold | −0.195110 | −0.208400 | −0.013290 |
| Fast hold to grants | +0.200261 | +0.200445 | +0.000184 |
| Page input to grant, fast hold | +0.222452 | +0.257289 | +0.034837 |

* **Ranked next.** First try to prove that consecutive swaps cannot
  both incur read-ahead after the host stops. A stream writing the
  host pointer must consume its entry or advance. If so, count 99 per
  additional service, aim for 397, and construct an actual worst case
  on four machines using a single RX push. Second, make the result
  visible behind SPI with four output pulses, changing the page from
  one to three words. Both are verification and demonstration only.
* **Layout choice.** Measure the isolated order change at request
  40 beside the routed starting chip. Then C2 combines order, PIO and
  the input stage, source `5aa1621c16e379abdc66c1c9c7df9bf86a45f6b4`.
  Target 40, 49, 50 and 51 to allow for density clamping. Require
  three distinct actual densities. A fresh prepare-only run at 51
  reproduced the staged tree on the original setup and PDK.
* In parallel, B1's 5,956 live changes passed also with process
  latches. 59 PIO cases passed on 53 chips in 115,210 replay clocks,
  including 289 independent edge cases in 24,584 clocks. Eight probe
  files compiled for ARMv6-M. B2's model now gives two and four
  clocks with bit 4 set, one and three clear, over 144 trials.
  Six EDGESYNC checks initially counted 1–3 trailing clocks after
  the edge. Corrected the observation window. Other model tests
  cover all input bits and 340 reads through changing control.
* The revised USB guard passed 33 tests on 73 models and the starting
  RTL in 1,034,585 clocks. The assembler agreed on 22 fixed and 55
  generated images, with PULL PEEK as a literal word. The original
  27-page filter admitted three reports with seven DATA attempts and
  rejected two distractors and five checksummed foreign frames,
  56,000 quiet clocks, 58,318 with setup. Reusing the receive page
  and the mirror page tail reduced it to 24 pages, one swap fewer
  per accepted packet. An initial 19,900-clock model run included
  a lost ACK, DATA0 replay, a wrong UDP port and a fresh DATA1.
  A package check counted one interval too many for 4,032 samples.
  Count from the first actual sample. Fixed-gap SOF-to-IN scheduling
  and all 2,048 frame encodings take priority over more templates.

### Tight page bounds · 10:34–10:36 UTC

* Two patch files carried trailing blank context. Shortened only
  those final hunks, refreshed their digests and checked application to
  the parent and intermediate trees. The first bound and all proof
  sources remain in `f37bf44`.
* The [stronger proof and commands](../experiments/design3/fair/README.md)
  passed on C2. A pointer hit consumes or advances the RX write.
  Therefore budget 99 per further service, plus a possible transitional
  clock at handoff as the host stops. The four new bounds are all
  **298 to grant, 397 to release**, or 6.2083 and 8.2708 µs at
  48 MHz. All eight abstract witnesses succeeded. The old policy
  violated the stronger ranking, 101 to 199.
* The new reset-to-limit bench reached all four releases at 100, 199,
  298 and 397 clocks using the real store, machines and sequencer.
  All the programs ask simultaneously while the RX stream invalidates
  the prefetched host word. A duplicate already queued for the active
  machine can take **397 to regrant, 496 to final release**. This
  separate witness uses consecutive writes on the core bus. SPI
  cannot make them that close.
* Rank the next link experiment above more fixed templates. Validate
  the Linux reply's changing IPv4 identification and checksum, then
  the UDP checksum on eight new bytes, on the receiving chip. Budget
  32 pages and 16,000 clocks. Check a correct Ethernet FCS on the
  invalid IP and UDP controls too.

* 10:37–10:43. Pushed `3909e84`, [staged runs](https://github.com/Tor1121/mimic/actions/runs/51035967233).
  FF lockstep passed on the new order test, 77,281 ns including
  reset. This covers policy changes on the decision edge and
  duplicates. The local C2 simulator built. The B1 48 request
  stayed at 48 in initial placement. The two pre-extension supply
  connection diagnostics will be checked again after the macro stripes.
* In the SOF trial, no extra page. Verified 241,587 RTL clocks across
  frames 2046, 2047, 0 and 1 with bad CRC, good DATA0, damaged data
  and good DATA1. SOF and IN both repeated every 48,000 clocks.
  Each IN began 323 clocks after SOF. A further 289,587 clocks
  accepted replies at 8 and 66 clocks after J, rejected 67 and 72
  and recovered at 8. These margins belong to this timer program only.
* The first three-chip model sent 7fc3ff018000a601 with nine writes
  to the source after setup, a 6.75-bit response (captive-cable
  timing only), an ACK at 585 and Ethernet at 590–3375. The third
  program delivered the report on a separate USB bus. Pending RTL.
* The first byte rotate in the unmirrored UDP receiver lost the high
  byte. Saving another shifted copy, resetting the count and reordering
  the checks fixed it. The exact first kernel reply was published at
  clock 7,593. Direct starting-chip RTL then passed 21 trials on one
  reset in 272,704 clocks, eight DATA and 13 NAK including nontrivial
  checksums and computed zero. All 32 pages in use. Further live
  kernel tests are in progress.
* The board probe dispatch and four transcript readers passed two
  synthetic tests with corrupt-data, timeout and overwrite controls.
  A simulated serial transport checked dispatch, four resets and a
  disconnect through the installed tool. It collected no physical data.

### Next PIO trial, ranked before building

1. Try the missing immediate execution and instruction readback in
   §3.5.7 and Table 385. One global mode bit, four address comparisons,
   four 16-bit selections before the decoder, plus control gating.
   Aim for no new instruction storage. A direct host word displaces
   a fetch, ignores its own delay and divider and holds PC unless
   explicitly changed. The store's page hold keeps its own jump safe.
   A successful direct NOP should leave a pending program EXEC word
   intact. Test this interpretation, interrupted waits and countdowns
   against a dedicated Pico script. Reject a data-dependent legacy
   mismatch or a timing regression beyond the submission margin.
2. If the decoder is the limit, move selection onto the side containing
   the existing EXEC word, parallel with the 32-way memory read. Compare
   with a small same-cycle grant predecoder. Only build a second
   topology if the first reveals a real deficiency.
3. Keep the live USB, Ethernet and checksum programs independent of
   these switches and run them on the exact best routed design.
   A prepared board image is more valuable than another fixed packet.

### 10:48 UTC. Repeated traffic and the immediate decoder

1. Highest remaining software priority is to survive a lost host
   ACK on the USB source link without delivering a second copy to
   Ethernet. Validate DATA PID, data and CRC before treating a duplicate
   as complete. Keep the previous toggle. Estimate two pages or 64
   store words beyond the framed profile, flags and no circuit change.
   Leave the smaller profiles intact. The more stringent alternative
   is an application sequence number and a reply from the receiver.
   That needs state on both peers and changes payloads.
2. Keep the already working short trials for one visible report, its
   return path, and concurrent activity in both Ethernet directions.
   Test those against the routed design before expanding the packet
   set. The one-shot package simulation now sees 71 clocks of shared
   drive, ACK gap 15 and Ethernet release at 3,363. Compiled RTL
   also passed seven DATA offers with three distinct reports over
   32,400 clocks. The checksum arithmetic test exhausted 65,536 IDs
   and 65,536 checksum inputs separately.
3. The first live kernel check with the 32-page receiver stopped in
   PyPy before it could bind the private socket. Its socket module
   lacks SO_BINDTODEVICE. Retain the named constant where available,
   with Linux's asm-generic/socket.h value 25 on this runner.
4. The first direct decoder failed width lint adding a 4-bit register
   offset to a 7-bit address. Explicit zero extension passed strict
   lint. There is no change to the data path from this fix.

### 10:56 UTC. Results on the combined circuit

* The checked [kernel exchange](../experiments/design3/link/README.md)
  passed 7 cases, 14 simulated chips and 177,009 clocks, replaying each
  trace on both the starting chip and C2. Both good replies reached USB.
  Bad IP and UDP checksums, changed data, disabled UDP checksum and bad
  FCS all resulted in four NAKs. The first four of these bad replies
  had **valid Ethernet FCS**. Real socket and kernel in an isolated TAP,
  simulated endpoints. This is a two-chip trial.
* C2 [frame-paced receive](../experiments/design3/overlap/paced.py)
  saw SOF numbers 2046, 2047, 0, 1, 2 and one interrupt poll per
  millisecond. The replies were NAK, DATA0, identical DATA0, DATA1,
  NAK. First K came 17 or 19 clocks after the request EOP J. Of
  247,000 clocks 240,726 had no host access. The first SOF retry
  profile then passed 289,719 clocks, including ACK four and a half
  bits after EOP and no second Ethernet delivery. Deliberately incorrect
  ACK and count predictions failed at clocks 98,674 and 98,883.
  The independent assembler rejected a jump in a short patch. Changed
  the condition at the same delay for a fresh test.
* The first 41 direct-instruction model tests gave 37 passes. I
  passed a list to a helper expecting a program in all four page
  tests. A raw 32-word store write fixed the fixture. All four then
  passed with and without fair pages and a host instruction while
  the store was busy. D1 staged again from the serialized patch,
  exact index `b3ccc27d345d580f913f60534a829b5027826488`
  and src `5bde6ecf301c2a38282c1f025f0d0d7b1f09ca7b`.
* C2 run 51035967233, flip-flop job 157571723653, passed 57 tests
  including all 55 standing checks. Archive SHA-256
  `b3ddf2ca461c918202786a96f0028b3cc908503a7d85d917e240d2ab4c1af998`.
  The local whole-chip induction passed with both zero and one fills.
  5,418 shared state bits, 190 added, 34 constrained to reset, all
  other new bits free. The same public-bus starvation benchmark on C2
  repeated 3,481 known register signals after 198 clocks under priority
  or 396 under fair order. Both worst-case traces reached the proven
  limits, including the host-queued duplicate at 496. The 12 original
  page programs gave 13 reference traces and 2,294,158 clocks.
* C2 focused PIO replay passed 74 checks, 68 instances, 144,576 clocks.
  The optional interruption probe adds 62 observations. C2 and D1
  predict different answers for 21 of them. No silicon attached.
* Checked the branch tips again at 10:55. Same two-feature branch and
  main, still no published candidate-A tag.

### Next comparisons, in order

1. Compare the isolated MRX-capable machine on the starting layout,
   C2 and D1 with the same mapping and timing script. Include
   clock-gate enables, pin paths and paths from instruction bits. This
   costs three small synthesis runs and does not estimate wire delay.
   Use the slow paths to choose between retaining the direct decoder
   and a different selection point. Prefer a complete, small circuit
   with all three margins.
2. Give each serious circuit the unmodified larger digital checks,
   alongside the tests of new capabilities. Reject timeouts, gaps in
   coverage or disagreement at any observed clock. Keep physical jobs
   separate so a timing miss cannot hide successful proof or test data.
3. If the directly connected packages pass, use the pin samples to
   show the exact overlap, how a fault on one wire changes a later
   reply, and how arbitration changes. Cost is a local viewer and
   small recorded samples. It adds no logic or test stimulus.

### 11:01 UTC. Fairness and original workloads

* The same [trace set](../experiments/design3/fair/evidence/c2-programs.json)
  passed on C2 directly after reset, with an explicit zero and with an
  explicit one. **2,294,158 original clocks in each setting**, plus a
  write and read per instance for each explicit setting. A wrong expected
  read at clock 1 failed. Twelve unchanged tests, 13 instances, including
  both long store demos. Frozen input set SHA-256
  `87f6f41e081b6f486db653ecbc44df841780e83e94b4dc8af7eed74c020c8e46`.
* C2 with fair pages enabled also passed the private Linux UDP return.
  Eight USB bytes `7fc3ff018000a601` went to the UDP socket. The
  response `a403a525a45a66da` reached the second USB endpoint.
  Four polls gave NAK, NAK, DATA, NAK. Publication at receiver clock
  6,671, 31 swaps in the trial. Both instances matched RTL over a
  total of 25,289 clocks including setup.
* D1's model passed all 62 interruption checks, 6,023 clocks with
  only bit 5 enabled, and the six-word §3.5.7 program assembled by
  the SDK tool, returning decimal 12345678. The emulator disagreed
  with 7 of 18 stopped-machine observations. C2 disagreed on 12.
  PC advance, restart and immediate EXEC children are among the
  outstanding physical questions. C2's extended Pico comparison now
  has 80 checks, 69 chip instances and 150,757 replay clocks.
* The four original full-speed and Ethernet overlap programs passed
  package simulation with SPI on the two-feature chip, 10,153,929.92 ns
  in total. The 24-page filter included 56,000 clocks without SPI.
  C2 direct RTL also matched the UDP result hash in 272,704 clocks.
* The first isolated reference machine map used 227 flip-flops,
  two clock gates and 4,450 standard cells occupying 55,613.1744 µm².
  Ideal slow setup +9.913232 ns to pins, +10.283519 to registers.
  This comparison excludes the host decode and interconnect.

### 11:08 UTC. Selecting the decoder

* C2 and D1 both passed the project's complete top-level lint,
  regenerated register header comparison and 43 layout unit tests.
  D1 [edge tests](../experiments/design3/immediate/replay.tsv) passed
  41 cases on 43 chips, 11,890 matching clocks. Two new files used the
  name check_edges.py. Rename the immediate test to avoid a Python
  import collision when combining the suites. The first collection
  check of the original device tests found all 123.
* The [three isolated maps](../experiments/design3/immediate/README.md)
  all use the same pinned library and one MRX machine.
  C2 has 4,567 cells, 262 FF, 58,209.1650 µm². Slow setup is
  +9.714163 ns to registers, +9.738339 ns to pins. D1 has 4,607
  cells, the same 262 FF, 58,871.9880 µm². Setup is +8.888658 ns
  to registers, +9.178787 ns to pins. The limiting path in D1 starts
  at EXEC_VALID and ends at watchdog counter bit 0. The direct inputs
  alone have +9.827040 ns setup. A real route must include the normal
  memory path and loads. An ideal-clock machine does not set a chip
  frequency.
* The board loader passed ten cases, 20 model instances and 426,480
  clocks replayed on each of A and C2. The three SPI images were
  1,710, 3,075 and 3,815 bytes. Unix MicroPython agreed on every byte
  and wait. The earlier grant of Ethernet on a fresh report gave
  62–65 clocks of simultaneous enables at full millisecond spacing.
  A deliberate extra frame failed as required. Its error check assumed
  0x30 instead of 0x3c while USB was still active.
* A status wrapper using pipefail returned 1 on an optional text search
  with no matches, after Python and JSON parsing succeeded. No simulator
  or synthesis result was inferred from that wrapper. Removed four
  trailing blank lines in new files before committing their snapshots.
  Detailed per-trial notes for the [hardware probes](../experiments/design3/pico/attempts.md),
  [receive side](../experiments/design3/overlap/attempts.md) and
  [transmit side](../experiments/design3/report/attempts.md) form part
  of this notebook.

### D2 order of work before the build

1. D1 lost 0.825505 ns to registers relative to C2 in the isolated
   comparison, a meaningful fraction of the available routed margin.
   Try mutually exclusive selects for the three words rather than
   adding another selection after memory. Handle the direct watchdog
   next value in one branch. Require every old and new state bit to
   agree with D1 on arbitrary inputs, with both installed and absent
   options. Pay for no additional registers. Estimate sixty to a few
   hundred gates per chip either way. Select using actual timing.
2. Run one 49% D1 layout to see the interaction with memory, fanout
   and wires, in parallel with the complete C2 digital qualification.
   If timing needs a change, diagnose the reported path before choosing
   a second circuit. Do not advance a fast trial without verifying
   the complete original program set.

### 11:11 UTC. Verification checkpoint

* The rebuilt D2 index is `2e0d8c937ed1583a191317cf74f95d00ef755b2b`
  and its src is `3e76f18373550e7f4598937064d26abf276e0f7a`.
  It changes only mimic_sm.v from D1. Direct exposure of the D inputs,
  scratch bus and clock enables lets the selection proof compare every
  state in one step. The proof includes a deliberate overlap of two
  selects. Proof and timing pending.
* Replayed the renamed D1 suite, identical recording after changing the
  module name. D1 also passed 12 separate probe checks on 11 instances
  and 90,759 clocks, 84,578 of them on 10 direct-issue cases.
* The exact three fresh simultaneous intervals after arming the new
  SOF sender are [48561,48624), [144653,144718), [240565,240630).
  The precise lengths are 63, 65 and 65. These replace the earlier
  provisional range. The 289,720-clock trace has SHA-256
  `ee26ea4ad95028346c13800e8c2f6c48ba7d299276ea184f55147a608a245584`.
  Fair order gave the **identical bytes** with two extra setup clocks,
  or 289,722 clocks including setup. A missing ACK and an extra frame
  are detected at 98,674 and 98,687 (two later with fair setup).
* The new standalone overlap command initially used the wrong Python
  library and needed pytest. With the staged module and independent
  ping construction it now works without installed packages. Cross-check
  against existing peers passed 1,455 lengths in each direction.
* Restored the original GDS workflow byte for byte and moved the
  new jobs into a branch-only, read-only workflow. The explicit
  qualification push requests one D1 layout and five separate C2
  checks including the three held-out rounds, 123 device tests,
  2,852 common tests and the official and external emulator examples.
  Python, JSON, workflow branch scope and shell syntax checked. The
  original workflows and tests are unchanged. The local C2 device
  comparison also runs the starting Verilog on the same recording.
  The local decoder setup already exported the pinned path. Resolved
  relative decoder prefixes before changing directories in the shared
  script so the standalone instructions work in a fresh shell.

### 11:15 UTC. D2 has enough margin to test on real wires

* The isolated D2 map uses 4,604 cells, two clock gates and 262 FF.
  It costs 59,215.7790 µm², up 343.7910 from D1. Worst register setup
  rises by 0.485711 ns to +9.374369 ns and worst pin setup by
  0.845732 ns to +10.024519 ns. The former path goes from EXEC_VALID
  to watchdog bit 23. Memory has +10.137143 ns and the new input has
  +10.413977 ns. These are unmixed slow-library results without routing.
* The first D1 versus D2 proof puts the equivalent but differently
  encoded instruction muxes in front of two full decoders. Its first
  instance has 77,289 SAT variables. In parallel test a different
  decomposition. First compare the selected words, then compare the
  decoders and every next state for **any** common word, independent
  of the muxes. There is no combinational path back to the selects.
  Repeat with a fault in the selects. Also replay the D1 instruction
  and probe tests on D2.
* Both A and C2 matched the shorter trace for a viewer, including all
  150,340 configuration, active and readback cycles. It covers three
  successive frame numbers across wrap. The longer test above spans six.

### 11:23 UTC. Two independent observations

* The [offline viewer](../experiments/design3/viewer) uses 148,268 pin
  samples after arming. A second decoder using only the Python standard
  library recovered the SYNC and PID bytes, 11-bit frame numbers,
  endpoint, three replies, three ACKs and two 72-byte MAC frames.
  It verifies CRC5, CRC16, both halves of each Manchester bit on the
  12/5 clock grid, IPv4, UDP, FCS and both report words and inverses.
  Fresh reports shared 63 and 62 clocks of output enable. The first
  network half-symbol starts one clock after enable. The retry has zero.
  The checked-in test regenerates the file and rejects eight altered
  recordings with updated digests and six false labels. The default
  interpreter lacked pytest. All 15 passed in the tool environment.
  The browser's file URL policy blocked the first headless UI test.
  Feed the generated HTML as an in-memory test fixture instead.
* D1 reached 90 probe checks, 79 simulated chips and 235,335 clocks.
  Its 80 checks shared with C2 have identical results and counts.
  The [four isolated maps](../experiments/design3/immediate/maps.json)
  include all path groups and three corners, verified against the
  corresponding source, period and endpoint counts.
* Separate word selection works for the first three D1/D2 machine
  instances. Try it next on the full D2 versus A induction with the
  options off. Redirect only the drivers of each instruction bus to a
  new observed output. The consumers then see independent 16-bit words
  shared by both builds. Require agreement on the drivers in addition
  to all existing checks. This also removes a structural difference in
  the select path that is slowing the flat SAT check on D1.

### 11:31 UTC. Parallel selector proof complete

* [All five instances](../experiments/design3/immediate/equivalence.txt)
  agreed on each of 262 state bits, scratch data, gate enables and
  outputs for both undefined-value fills. Selecting the EXEC word
  during direct injection as well as the new word failed for zero
  and one fills. Stopped the original unsplit SM0 SAT problem after
  19 minutes without a verdict once the stronger split proof passed.
  D1 versus A also passed the first unsplit fill. Both complete
  disabled-mode comparisons are still in progress.
* The [interaction probe](../experiments/design3/pico/check_interactions.py)
  exercised 50 more rows, four cases on two chips, 9,324 clocks.
  D1 now has 94 cases on 81 chips, 244,659 replay clocks. Side-set
  retained priority and an OUT to X left the sticky claim in place.
  An untaken jump preserved a pending child only on immediate issue.
  Writing the current PC back with MOV cancelled it. The emulator
  disagreed on ten of twenty stopped observations. Keep these as
  silicon questions.
* Both viewer tabs, all three polls, jumping to byte 0x34, cursor
  keys, zoom, switching machines, stepping to the first release,
  changing to a queued duplicate and exporting JSON passed in a
  headless browser at 1,280 and 375 pixels. The narrow overview
  highlighted the payload over the last letters of the label. Use a
  shorter label on narrow displays.
* A separate trace covers the independent three-way transfer.
  It has 4,344 clocks, 476 with both transmitters and an incoming
  frame body. The network reply is to an earlier request. Recovering
  a packed USB drive digest directly from the bidirectional line
  failed because it includes the peer during receive. Check the
  recorded drive latch against its idle J value then, and decode the
  actual peer on the resolved line.
* A fresh D2 index generated the 51% input using the pinned tools.
  Test discovery counted 58 per storage type including an additional
  stress test of immediate writes, 73 package cases including both
  policies, nine simultaneous-link and return tests and one literal
  board image case. The suite interpreter lacks PyYAML. A separate
  host interpreter verified all three branch-only job definitions
  and their expanded shell syntax. No test suite result follows
  from discovery. The new grid check starts at the end of layout
  with no measurements carried over from placement.

### Next physical comparison, ordered before routing

1. Check D2 at 40, 49, 50 and 51 percent. The fourth request protects
   against a density floor or variation between placements. Compare
   each against the same request on C2, including runs that miss the
   margin. The judge would gain same-edge INSTR and PC readback
   without sacrificing sticky output, input latency or page progress.
   Budget the extra 1,006.6140 µm² per isolated MRX-capable machine
   over C2 plus the shared controls and wiring. Only the routed
   figure gives a chip cost.
2. For a design with positive reported slack but insufficient hold,
   select and route delays from its own extracted paths if the setup
   cost permits. Check the actual added cells, rail geometry, functional
   netlist and every sign-off result afresh. A repeated placement or
   old counts from a different route cannot qualify.
3. Add the independent preloaded three-way trace to the judge viewer
   so its genuine concurrency and its limit are visible next to
   the live data transfer. No circuit cost.

### 11:36 UTC. Old device programs and three simultaneous links

* The sealed [device recording](../experiments/design3/checks/evidence/c2-device-paired.tsv)
  passed on both A and C2. The [receipt](../experiments/design3/checks/evidence/c2-device-paired.json)
  covers 123 cases, 123 chips and 3,860,031 clocks per implementation.
  The command used the original two-executable replay launcher,
  the C2 test tree, the pinned decoder build and 40 MHz IR checks.
  No skips, expected failures or deliberately different models here.
* On the independent three-way trace, comparing the chip drive with
  idle J during receive restored the digest. The first body-range
  assertion compared the exclusive end of the sample interval to the
  continuous end of a frame. Compare the last included sample instead.
  Both Manchester streams, the five USB packets and their exact enables
  then passed a fresh decode. The nominal network bit periods came from
  frame length and duration. The viewer rebuild and rejection tests
  passed 22/22 including damaged GO, USB, RX and TX traces. The new tab,
  individual packets, scale, full view, mobile navigation, export and
  the older tabs passed headless checks without a server.
* In the separate three-chip test, a source chosen after setup
  determines the report seen at the far end. Five tests, 21 instances
  and 211,303 clocks on each of A and C2. This includes a disconnected
  input, wrong data toggle, empty IN and 2047 wrap. First-pass coupling
  checks had compared pre-edge and post-edge observations. The
  [detailed log](../experiments/design3/report/attempts.md) records
  the corrections. No downstream host access during transfer.
* Submit D2 for exploration on four fresh ordinary routes and compare
  the storage choices, package pins and two directions of packet
  transfer separately. There is no new routed timing claim yet.

### 11:45 UTC. Replaying old inputs and one missing response

* D2 repeated the [41 direct-issue cases](../experiments/design3/immediate/replay.tsv)
  on 43 chip instances. Its per-case results and 11,890 clocks were
  byte-identical to D1. A separate [state comparison](../experiments/design3/checks/evidence/d2-issue.json)
  lasted 5,939 clocks. It covered all 64 switch settings and, across
  the trials, all eight instruction classes on each machine. It included
  131 interruptions of a forced instruction, 96 of a pending child
  and 69 during delay.
* A [three-chip replay launcher](../experiments/design3/checks/compare_three.sh)
  runs each original recording through A, C2 and D2, checking the
  individual replies. The first complete idle record was accepted.
  A truncated record and replacing each of the three simulators
  with an executable that simply returns success all failed. Begin
  with the held-out programs.
* The overlapping USB retry program lost part of its next token after
  silence. Clock 913,760 of the damaged run exposed a wrong SYNC bit.
  At 54,327 of the smaller case the transmitter had one word left
  instead of three. Include flag 6 in the park test. A change from
  OUT X,6 to OUT X,7 in the two retry images restored the word count
  and the next SOF. No new slot, clock or circuit. The short silent
  trial, 102,327 clocks through a fresh response, and the clean
  289,720-clock trial passed. The [fault log](../experiments/design3/report/attempts.md)
  includes old and corrected setup hashes. The old long damage result
  is a failure. Repeat that run and the affected pin tests with the
  corrected image before giving credit.
* The repaired image produced exactly the viewer recording again on
  two RTL builds, 150,340 clocks each. The 148,268-clock capture file
  has SHA256 `d382dc8a8176ae99f813cdb1ab52b86d366ba6bb8700c87a60b5d94469b8603b`.
  Independent source-clock tests found one failing phase per direction
  for a heavily stuffed response at ±2,500 ppm. The ±2,000 ppm
  endpoint trials passed. The log ranks an optional phase correction
  ahead of alternating receive images.
* For layout archive reconstruction, start from a clean generated
  configuration, match source, view hashes and the configuration,
  compare all saved post-STA state paths, and recalculate the numbers.
  Grid verification and delay selection expect the raw checksums at
  different directory levels. Provide the same list at both.

### Next demonstration, ranked before building

1. **Show an incoming USB report on a scanned LED panel.** A live USB
   report goes into a network frame. A second chip receives it while
   scanning a 64 × 32 two-bank display. Make the report visible with
   overlapping PIO layers, then corrupt one frame and show the previous
   image staying up. Use the pixels decoded from real simulated pins,
   including blanking and row addresses. No processor traffic after
   setup. This would connect the new output settings and the 48 MHz
   bridge in one observable result. Cost on the receiving chip is all
   four machines, about 13 output pads and one input, the receive
   clock and CRC, plus a small set of linked FIFO words. Budget one
   frame of display latency. No extra silicon or claim of an electrical
   interface. Start with an eight-byte tile and a repeated backdrop.
   Require the selector, sticky hold, and a changing lower writer to
   make a measurable difference.
2. **Expose the same trace at the receiving port only.** If the bridge
   cannot feed the display directly, demonstrate arbitrary received
   tiles and bad FCS with an independent packet source. Same receiver
   cost, fewer physical assumptions. This tests the display but leaves
   the USB source as a separate experiment.
3. **Keep the existing scanline and packet views separate.** No extra
   engineering or silicon. The viewer already shows the real link
   overlap, but a judge must connect the examples by inspection.

The display work can proceed while physical checks run. Passing all
checks at three distinct initial densities remains the selection test.

### 11:59 UTC. Clean page history, missing replies and a first panel

* Repeated the page proof on D2. Reset and arbitrary host induction
  passed, then the idle-host induction, all eight extreme ranks and
  the expected counterexample for fixed priority. The [two-fill store
  comparison](../experiments/design3/fair/evidence/store-equivalent.txt)
  was byte-identical. The [actual loops](../experiments/design3/fair/evidence/d2-cycles.txt)
  cover 3,481 register vectors in each snapshot. All 12 releases
  alternated 0 and 1 with priority, but cycled 0, 1, 2, 3 with fair
  order. A separate example from reset reached both maxima, including
  the 496-clock duplicate. The [12 original programs](../experiments/design3/fair/evidence/d2-programs.json)
  matched D2 for 2,294,158 clocks per policy. Add a stronger assertion
  to detect a disappearing duplicate of the same page before the first
  service ends, even if the grant points at that page.
* C2 [package checks](../experiments/design3/checks/evidence/c2-package.json)
  passed 73/73 on [run 51035967233](https://github.com/Tor1121/mimic/actions/runs/51035967233).
  Rechecked the archive digest, stage identity, XML case sets, durations
  and log hashes. Using SPI and actual pads, the first release was
  29,193 with either policy. At 29,391 and 29,490 machines 2 and 3 were
  visible only with fairness. No fifth request overtook them.
* The repaired [30-poll trace](../experiments/design3/report/attempts.md)
  passed all 1,489,719 clocks on both C2 and D2. SHA256
  `12b9953d18eacd70e3058fe2efe7fb32511804bc54e1b720ce3564a0f8630d4a`.
  D2 on the broken setup failed at exactly 913,760, driving 0x08 in
  place of 0x04, with enables 0x0c. For the repaired setup, 25 negative
  events gave no frame, duplicates produced ACK only, and the final
  fresh report reached the network. C2 serial and fair-on profiles
  also passed their shorter replays, 289,719 and 289,722 clocks.
* In the two-package RTL simulation with flip-flop storage the first
  live transfer returned 7fc3ff018000a601 through the second USB port.
  It took 45,352 clocks including the SPI setup, with 71 clocks of
  simultaneous transmissions. Separately the [C2 endpoint](../experiments/design3/overlap/attempts.md)
  passed both further package cases, including 55,900 host-silent
  clocks for unmirrored UDP and 26,064 for six transfer modes.
* D1 passed [whole-chip induction](../experiments/design3/immediate/d1-off.txt)
  with all switches at reset, both fills. D2 completed the [94 probe
  checks](../experiments/design3/pico/replay.tsv) on 81 instances in
  244,659 clocks. Per-case results match D1. No physical Pico result.
  The coverage script still finds 101 program rows, 25 earlier
  capabilities, 47 program choices and 29 hardware constraints.
* A coverage review found an absent example collection silently
  turns a differential run into random tests and an unavailable
  decoder can remove four optional checks. Require the exact collections
  and a second run with both decoders. Local rehearsal found 34
  programs in 24 files and 22 in 11. All 70 external-plus-bundled
  assembly checks passed. All four [conditional tests](../experiments/design3/checks/evidence/conditional-decoders.tsv)
  passed on [A, C2 and D2](../experiments/design3/checks/evidence/three.json)
  with 108,557 clocks per chip. Count those as repeats. Ensure a Tcl
  interpreter is available to formal jobs and include the four pin
  plan proofs there.
* Archive recovery passed 17 synthetic tests, then 19 after adding
  live input hashes and a tiny delay selection. The same parser
  selected a medium delay for +0.250 hold and +1.125 setup on a
  data input. All 25 tests passed after requiring the exact ten
  technology prechecks, including five rejected results. This does
  not qualify a layout. Keep the original timing report inputs,
  corner logs and rule checker completion log in all subsequent
  archives. Earlier ordinary runs included the combined flow log
  and the rule report. Check for actual completion there too.
* First [display](../experiments/design3/panel/panel.pio) assembly
  failed on three reserved label names. Renaming next, left and right
  produced matching 32/21/13/20-word images. Add three blank clocks
  after latch fall, now 21 words on the fourth machine. The first
  scratch launcher imported an unrelated local benchmark called
  bench.py. Use the experiment modules in a clean directory. The
  next run showed 64 rising edges per line and a tile after the
  initial blank scan. The final 87 words matched the SDK assembler.
  Two tests on two D2 RTL instances passed 22,620 clocks. The pin
  reconstruction read 7fc3ff018000a601, with no differing pixels
  and three clocks of data setup and hold at the pixel clock. This
  is a digital interface measurement, independent of the physical
  path slacks.

### Next display checks, in order

1. Change the report only after both chips are armed. Use identical
   instructions with each output option withheld and point the
   selector at the wrong bit. Cut the link, corrupt one Ethernet
   symbol without recomputing FCS and send a USB CRC error.
2. Use the SOF sender for successive images, altering one header
   count to accept its additional eight bytes. Exercise a repeated
   toggle, network damage and silence in one continuous scan.
   A judge should see the image persist through a lost report and
   change at the following fresh one. No extra receiving slots.
3. Expose the exact captured clocks and rendered rows in the offline
   viewer. Retain an independent decoder and bad-capture tests.

### 12:03 UTC. Whole panel pixels and duplicate pages

* The first [panel controls](../experiments/design3/panel/replay.tsv)
  passed, 8 checks, 22 chip instances and 248,819 clocks on top of
  the first two checks. Valid traffic with the previous output
  semantics lost 320 pixels, as did inline alone and the wrong
  selector. Sticky alone hid 16 blue pixels while the green channel
  still carried all eight bytes. All three broken transfers left the
  screen black. Four post-setup choices at phases 0, 7, 13 and 23
  with offsets of 0, +100, −100 and 0 ppm produced different pad
  digests with a single setup. On to the repeated, timed run.
* The stronger idle-host induction passed, including the same-page
  duplicate. The original priority policy failed it as intended.
  Local package simulation also saw identical release pulses to
  the runner. D2 versus A passed its first fill with each instruction
  selector observed separately.
* B1 official examples passed 3,400 cases over 609,513 compared
  instructions. As in the original harness, known divergences and
  model corrections are separate. C2's remote device replay had
  byte-identical per-case results to our paired run.
* On the shared USB pair the early page-status read failed after
  493,248 combined clocks even though transfer and the wire-only
  NAK were correct. The next receive image was still loading. Allow
  a bounded, silent gap, and check the exact next token queue too.
* The branch-only interface run covers three original host mutation
  benches, the two store edge benches, the wrapper at 24 and 48 MHz,
  four kernel network cases, the process RAM and two corrected retry
  uploads. The simulator XML tool accepts a single path, so call it
  separately per file. Check counts as well. The branch workflow
  and all its shell blocks passed syntax checks. No existing test or
  standing workflow changed.

### 12:04 UTC. End-to-end repeated delivery

* The [repeated display capture](../experiments/design3/panel/pins.json)
  passed on D2, 526,749 RTL clocks including both setups. Each chip
  ran 262,140 clocks on the quiet host bus. One sender continuously
  produced SOF and IN at 48,000-clock intervals. The receiver scanned
  30 times, 30,720 sampled columns. Preserve the actual pad records,
  not a rendering of expected bytes. Only scans 6 and 28 changed the
  initial blank state. The repeated toggle, a flipped wire symbol and
  silence all preserved the first image. The first display boundary
  followed Ethernet release by 783 clocks and the second by 995.
  Every fresh transfer overlapped the ACK by 65 clocks. The
  [11 display checks](../experiments/design3/panel/replay.tsv) together
  cover 26 chip instances and 798,188 clocks.

### 12:05–12:13 UTC. Isolate failures in both test environments

* The [C2 common run](https://github.com/Tor1121/mimic/actions/runs/51042662174)
  failed. The recorder compared 105,554,445 clocks on 7,116 chips,
  43 deliberately changed models excluded. Pytest reported 2,815
  passed, 32 expected failures and **five failures** out of 2,852.
  All five were in the equivalence-tool tests. Their output files
  were still empty when reopened. The original writer relies on
  immediate finalization of a temporary file object.
* B1 hit the same five locally. Candidate-A reproduced exactly five
  failures out of the eight file-tool tests on PyPy. All eight
  passed unchanged under CPython 3.11 for A, B1, C2 and D2. This
  control ran zero chip clocks. No credit towards a clean suite.
  Use the original workflow's interpreter for an entire fresh C2
  and D2 common run. The earlier D2 job already queued uses PyPy.
  Keep its result separate. No change to any original test or tool.
* The [branch control run](https://github.com/Tor1121/mimic/actions/runs/51025504960)
  also failed, once in the software suite and once in replay.
  I omitted the new pages from the repository documentation index.
  After listing both, 230 of 231 original documentation checks passed.
  The remaining check found the newer program survey named as if it
  lived at the older branch root. Link both inputs by full revision.
* The [optional loader](../experiments/design3/pico/SDK.md) first
  returned before its opening jump. After waiting for PC confirmation,
  all six cases passed, including 30,220 C comparisons, two generated
  programs under 66 placement masks each and the two live waveforms.
  The separate 26-observation FIFO probe agreed with RTL for 2,078
  clocks. Five distinguish nonblocking TXSTALL. Leave that behaviour
  alone pending the Pico measurement. D2 now has 102 focused checks
  over 85 instances and 247,062 clocks. The full compatibility survey
  still covers the original 25 + 47 + 29 rows.
* The first display reader caught 17 of 18 positive and negative
  checks. A damaged input interval shorter by one clock could still
  give the same two Manchester samples. Checking both endpoints
  against the rational bit period caught it. All 18 passed.
* All 231 original documentation checks passed after pinning the two
  links. All four experiment jobs parsed and all shell blocks passed
  their syntax checks.
* The [SDK placement survey](../experiments/design3/pico/survey_sdk.py)
  placed 56 programs at all 1,304 legal starts. The two assemblers
  agreed on 491 source words, 70 public labels and 29 constants.
  This checks placement and fields, independent of execution.

### 12:14–12:19 UTC. Closing the loop and checking coverage

* Both five-poll USB coupling runs passed, 994,694 clocks each
  on A, C2 and D2 over four recorded inputs per design. The original
  244,268-clock observation windows remain byte identical after
  adding 2,048 idle clocks to check the queues. Hiding the first
  ACK causes retransmission. Without loss, poll three gets NAK.
* [The display viewer](../experiments/design3/viewer/mimic.html)
  reads the two-chip samples directly. All 40 decoder checks passed.
  The headless browser exercised four tabs, all five panel events,
  slider ends, keyboard and pointer selection, the channel switch,
  widths from 320 to 1,280 pixels and both exports. The raw panel
  JSON matched the input. The [clock and latch reader](../experiments/design3/viewer/decode_panel.py)
  checks the shift clocks of every column in every row, in order.
* B1's 3,000 externally assembled runs compared 500,226 instructions.
  That completes 2,303,768 over the three emulator runs. No unexplained
  mismatches. The existing harness still classifies early stops,
  corrections and known model differences. For example, only 2,443
  of the 3,000 reached the step limit.
* C2 passed the output-select, history and mapping proofs, including
  all three negative controls. D2 passed the first two pairs so far.
  The [fault inventory](../experiments/design3/faults/attempts.md) ranks
  a separate check of the 226 single edits to the changed RTL lines.
* B1's local 48% initial placement was exactly 48%. The minimum
  congestion point came at 60.08%. These are placement decisions.
  The timing test awaits routing. Remote D2 and the paired CPython
  jobs are still queued.

### 12:19 UTC. Rank the checks for the first route returns

1. Reproduce each timing record and area directly from its archived
   physical files. Use the archived rule report, the true completion
   log and the final state. If an early job lacks a completion log,
   repeat just that check on the verified final GDS in the identical
   flow image. Require the same markers under each rule and preserve
   both reports. Cost up to another rule check per selected layout.
2. Preserve timing margin with a second routing pass when justified.
   Choose the delay cells on that layout's own timing paths. Recheck
   grid connectivity with no inherited counts, remeasure all corners,
   recheck geometry, gate equivalence, precheck and all 64 routed
   tests per qualifying density. Keep the cost in cells, area, wire
   and timing. Never pool results from different layouts.
3. If the new logic prevents full qualification, use measured endpoint
   paths to revise the responsible hardware. A single positive route
   can be reported for exploration but cannot qualify a submission.

### 12:20 UTC. D2 off, and the process map

* D2's [off-mode induction](../experiments/design3/immediate/d2-off.txt)
  passed both fills against the starting chip. All 5,418 shared bits
  agreed. Of 191 extra bits only the 35 option and mode bits needed
  to be fixed at reset. Each run includes non-vacuity and activation.
* Independently reconstructed the SRAM map from the physical kit at
  `e73adb4` with KLayout 0.30.5. The original map check in the D2 tree
  agreed on the supply geometry and the hashes of the LEF and GDS.

### 12:21–12:28 UTC. Checkpoints and a faster USB turnaround

* The [C2 job](https://github.com/Tor1121/mimic/actions/runs/51042662174)
  completed the original formal, lint, 43 layout-tool tests, receiver
  and program checks. The boundary and mutation jobs produced the
  expected counterexamples. The run as a whole remains red because
  its separate replay job used PyPy.
* [USB at short gaps](../experiments/design3/overlap/attempts.md)
  missed a legal fast request after NAK. An opt-in image preloads the
  next constants. The first longer wait for ACK lost the following
  poll if the ACK was very late. A changed layout recovered at 69
  clocks, then failed at 69.001. Sampling the header one clock earlier
  and restoring the body phase fixed that case. The two final replays
  agreed on 861,684 clocks each for C2 and D2 and rejected the wrong
  forecast at 6,644. All five arithmetic and assembly checks passed.
  Seven variants of the matcher and one ACK gate matched the SDK.
  Minimum margins at the stated digital assumptions were 0.33196598
  clock for the token and 0.76798399 for ACK. See the
  [assumptions and limits](../experiments/design3/overlap/README.md).
* On B1 after clock tree insertion, independent regeneration from the
  database gave both netlists byte for byte. The first attempt at a
  header fixture tried to copy inaccessible generated caches. Export
  the staged index instead. The next attempt omitted the support
  directory containing the floorplan template. Add the pinned support
  archive. Rebuilding the hierarchy and Verilog headers then matched
  both files. The JSON includes absolute source names. Substituting
  only the original root restored all 16,567,194 bytes. Require every
  original hash in any restored run. All 52 layout-tool tests passed.
* One of the extended package checks stopped in the Python-to-simulator
  bridge. A bound callable lacked the thread name required by that
  bridge. No SOF verdict. A named wrapper can supply the name without
  changing the program or the package test.

### 12:28 UTC. Rank tighter page bounds before the new checks

1. The 397/496 proofs cap the wait, and the original reset traces show
   both extremes. The earlier maximum-rank SAT queries allowed a rank
   of 397 to refer to a duplicate, and allowed a rank of 496 with
   empty rival slots. Those queries alone do not witness a maximum
   wait. Distinguish a new machine request from a backlog at the
   proof boundary. Try to establish 396 for fresh requests from 0–2
   and 397 for 3. Drive every case from reset. Cost only proof work.
2. Check arbitrary host capture, replacement and handoff with the
   original one-entry rule. A changed request decoder must fail.
   Check that an enabling write cannot change a grant on that edge.
   Limit the differences of a contested grant to the chosen owner,
   page and pending bits. These are stronger checks of the same RTL.

### 12:29–12:39 UTC. Every requesting machine and every word

* The first tighter timestamp proof passed structure, then stopped
  printing its first witness. The solver had removed a progress-only
  signal. Use the signals of each proof in that proof's queries.
  [Induction](../experiments/design3/fair/progress.sv) now succeeds
  with 12 host collision, overwrite and handoff witnesses and 16
  request and backlog witnesses. Substituting fixed priority for fair
  arbitration still breaks the induction. Both a first pass isolating
  a decision and a stronger [independent winner check](../experiments/design3/fair/evidence/store-equivalent.txt)
  passed both fills. Even a contested grant on the write enabling
  rotation still uses the old order. From equal state only 11 old
  next-state bits can differ on a grant, and only when the winners
  differ. Readback at 0x6b reflects the policy.
* [All eight reset runs](../experiments/design3/fair/evidence/d2-maxima.tsv)
  reached their limits. For a newly captured machine request, machine
  0, 1 or 2 starts by clock 297 and releases by 396. Machine 3 starts
  by 298 and releases by 397. All four can take 397 to grant and
  496 to release a host duplicate already queued for the active
  machine. The latter uses host writes closer together than package
  SPI can issue. [Proof and counting](../experiments/design3/fair).
  The viewer now selects the two limits for each machine.
* A [word proof](../experiments/design3/fair/words.svh) first failed
  on an overstatement about a deferred host write. On the last jump,
  a new store-window access can replace the write and leave the core
  bus free. Added this as a positive witness and proved the condition
  that actually holds. All four transfer witnesses passed. A changed
  page at offset 31, changed host data on retirement and a skipped
  offset after 7 each broke the proof. This covers arbitrarily changing
  SRAM reads. There is no guarantee of a snapshot across other writes.
* The separate [five-page test](../experiments/design3/fair/payload)
  initially counted a 33rd write during a jump. Fixed the new
  checker's offset calculation. Four clean traces of 498 samples each
  passed for both latch and flip-flop storage and both duplicate
  timings. All 160 words were checked in each. With a wrong bit in the
  SRAM image, both checks found 0x4358 in place of 0x4359 on clock
  465. Both traces agreed exactly with that one damaged input.

### 12:33–12:40 UTC. Keep a failed route and check the replay counts

* D1 at 49% [stopped before detailed routing](https://github.com/Tor1121/mimic/actions/runs/51042662174).
  The inherited guide repair found a candidate region containing a
  terminal, jumper or special net. It refused the change. Its input
  state has 45,388 instances, 735,681 µm² total area and early timing
  +5.72393/+0.464164 ns. These are intermediate estimates. There is
  no routed result at this point. Preserve the safety check.
* In that run C2 finished all 39 held-out files but the receipt
  required 733 passes. The original files have three expected caliper
  mismatches and three expected seven-toggle decoder limits. The
  [corrected receipt](../experiments/design3/checks/evidence/c2-heldout-rechecked.json)
  is a separate check of the archived log, recorder rows and tree.
  It matches every expected failure to its node ID, every process to
  its own totals and every TSV verdict to RTL. There are 727 passes
  and six expected failures, 916 chips and 128,455,369 matching clocks.
  The original job remains a failure. Ten checks of the reader passed,
  including a moved failure with unchanged counts. Rechecking the
  separate device suite reproduced the original receipt byte for byte.
* [C2 latch lockstep](../experiments/design3/checks/evidence/c2-latch.json)
  passed all 57 tests. The four-tab viewer passed 40 decoder checks.
  The display trace is from two separate simulated chips.

### 12:41 UTC. Check results and rank routing alternatives

* The repaired desktop and mobile viewer reached all eight bounds
  through the controls. Keyboard, exports and the three other tabs
  passed. The resumed-route grid reader uses an unchanged constraint's
  original absolute name as part of a checksum key. Match that key
  after verifying the source digest. Tests for the resumed case,
  damaged input, missing selection, unsafe path and newline brought
  the layout-tool total to 57 passes.
* C2's three emulator jobs finished 10,000 generated, 3,400 example and
  3,000 external cases. They compared 1,194,029, 609,513 and 500,226
  instructions respectively, without new mismatches. This is the
  inherited scope with its original exclusions and corrections. All
  70 external assembler tests passed. The separate output-control
  experiment still disagrees with the emulator in documented cases.

**Routing alternatives before another attempt**

1. Save the pre-repair database and instrument the obstacle classification.
   The D1 failure record has its hash, six antenna jumpers and 69 diodes.
   It cannot tell whether any of the jumpers participates in the conflict.
   Identify the protected geometry before choosing a fix. Keep every
   sensitive net intact and let the detailed router try it with the
   restored SRAM obstructions. Abort on any extra violation or outside
   marker. Cost another detailed route, possibly longer or congested.
2. If only a branch at the rim is protected, try a guide-only change
   that preserves access and all original branches. Prove connectivity
   at each layer before applying any edit. Continue to reject special,
   ambiguous and deep protected shapes. Cost extra planning, no new
   gates, a risk of longer wires. No supply or terminal edits.
3. For a confirmed jumper crossing the memory, try the router's
   diode-only antenna repair upstream. Extra loading, diode area and
   routing pressure make this less attractive. Require the original
   antenna, pin, rule and timing checks on the result.

### 12:43 UTC. Rank new capabilities after the two-chip demonstration

* D2 accepted the same repaired 1,489,719-clock 30-poll tape as C2.
  It includes a damaged packet, a repeat and a fresh report.
* **1. One device all the way back.** Give the chip an arbitrary
  eight-byte USB report, observe a matching Ethernet request, change
  the network response and see those new bytes carried to USB OUT.
  A judge could change either peer after setup. No further SPI. Budget
  all four machines, about 165 waveform words plus 10–14 pages and
  the single coder, with no RTL or area change. First try one transfer
  on a private link with configured peers. Check corruption, silence,
  stale data, handshake completion, precisely which fields are checked,
  and actual overlap. Combining the previous two independent images
  would exceed the 1,024-word memory. Timed host intervention fails.
* **2. Tolerate more clock error.** Try a different sampling phase
  after a missed poll. Budget one page and a retry. Test worst-case
  stuffing with ±2,500 ppm peer error. Record the measured range,
  including any silent loss.
* **3. Physical peers.** A reproducible input and capture checker for
  an external loop test. Budget two peer programs and DMA. Useful for
  hardware follow-up. No claim of a physical result from simulation.

### 12:44–12:50 UTC. Make timing and release evidence reproducible

* Added separate, source-checked restore and post-route jobs. A complete
  route needs a fresh grid measurement, rule completion, both independent
  logic fills and a changed netlist caught by the logic check, ten
  prechecks and the entire 58+6 routed list. Each job reconstructs the
  sources and checks the same input digests. Require the same initial
  placement for any extra hold pass. Also exercise both packet directions,
  the live pair, all three output layers and the page policy at the pins.
  The new workflow parsed and passed actionlint 1.7.7.
* The first check of the gate inventory in an ordinary checkout could
  see the 58 tests but missed four of the six inherited features. Those
  files come from the starting chip's staging patches. Discover cases in
  that staged tree on the runner, and check the XML independently against
  the archived C2 test IDs. Reproduced 58 in the original order with
  the original digest, six inherited features, two page tests and seven
  additional tests. This inventory verification uses RTL XML.
* D2's full repeat passed the proof, all requested witnesses, all eight
  maxima and the two unspecified-bit fills, then failed a byte comparison
  on the transcript. Icarus printed an absolute source path at $finish.
  Output buffering also put the periods at opposite ends of the C2 and
  D2 files. The new reader checks every release tuple and both periods
  and prints events in order. D2 then matched the original C2 trace byte
  for byte, and every old D2 line including its exact time was present.
* [Fault experiments](../experiments/design3/faults) started on D2.
  Five clean build checks and 2,191 expected transitions passed. The
  first detected faults include a reversed output selector at clock 518,
  a stuck-low rotation mask with fair mode still enabled at 1,598 and
  incorrect immediate eligibility at 141. Build rejections are separate.
* The first one-chip reply image assembled in 837 words. The 21 pages
  include 11 for checking the fixed Ethernet, IP and UDP fields. The
  remaining 165 words carry waveform data. No transfer claim yet.

### 12:51–13:10 UTC. What made it to the pins

* Both C2 and D2 completed the rerun of the page proof, address,
  word and release checks, witnesses and isolated equivalences. Fixed
  and rotating releases now compare byte for byte between builds.
  The [two-chip package bench](../experiments/design3/link) on B1 ran
  45,352 clocks per case. At clock 38,904 both chips were ready.
  [The clean run](../experiments/design3/link/b1-pair.jsonl) delivered
  `7fc3ff018000a601`. Inverting five line samples kept the receiver
  returning NAK on all four polls. Both transmitters had 71 clocks
  of ACK and Ethernet overlap at the source.
* All five C2 package report checks passed in 1,111,640 clocks in
  two runs. The [board image](../experiments/design3/report#arm-a-board)
  occupied 4,145 bytes. Its 833 separate SPI transactions took 265,902
  clocks. The filter stayed on. The final 53,000 service clocks had no
  host access. A timed six-poll check included 296,192 live clocks.
  These are digital package simulations, with two-state storage.
* The independent main reference matched all 20 selected metrics,
  final netlist digest, power, Magic and LVS in the ordinary build
  beside B1. [Receipt](../experiments/design3/layout/evidence/main-40.json).
  The first local prepare-only retry of D1 failed when YoWASP used
  the default home for its cache. Setting the tool home and using the
  pinned environment matched the failed D1 stage, source and merged
  config. The original obstacle script was unchanged. The extra
  runtime overlay digest started `e8dabb43b3e1`. This checks preparation
  only. Layout readers and gates passed 91 synthetic checks. Nine more
  tested the protected-guide adaptor. The 231 documentation checks
  also passed before these additions.
* [One-chip return trials and failed schedules](../experiments/design3/loop/attempts.md).
  Decoding the first output as all JSON failed on extra text.
  A separate receive decoder initially used a full bit per half bit.
  Counting half cells fixed its edge prediction. The final independent
  [wire decoder](../experiments/design3/viewer/decode_turn.py) agrees
  with all six traces. In the clean example the ACK and Ethernet TX
  enables intersect over [578,656). The remote reply ends at 7,023,
  the USB OUT token starts at 8,018 and the endpoint finishes its ACK
  at 8,688, exactly 181 µs after the service starts. The 78 clocks
  measure simultaneous enables. The first preamble cell begins at 579.
  A changed input report, changed return word and three damaged cases
  all used the same setup. Ethernet RX and USB OUT are sequential.
* [Identical tapes](../experiments/design3/viewer/roundtrip.json)
  matched A, B1, C2 and D2 for 74,346 clocks each. The three-turn
  [repeating program](../experiments/design3/loop) also matched all
  four, 39,808 clocks at short spacing and 146,944 clocks at 48,000
  clocks between triggers. It alternates DATA0, DATA1, DATA0 independently
  on each USB direction, takes turns with the links and sends no SOF.
  Neither program relies on a new gate. The initial fifth viewer tab
  passed control and width tests but drew the USB arrow backwards.
  Corrected the direction, added start and stop jumps and tested all
  71 decoder cases.
* The [fault inventory](../experiments/design3/faults) has two early
  survivors at edits 175 and 178. Separate the watchdog budget cases
  before interpreting a successful run as fault detection.

### Next experiments ranked before building, 13:10 UTC

1. Keep polling PAGE_LOAD while all four machines request pages. Make
   the timing guarantee useful to a controller watching for completion.
   Try every combination of status reads that cannot request a refill
   or seize the bus. Cost one more induction, no RTL. Reject even one
   lost request, stale status bit or increase in the bound. Retain
   the idle-only proof as a separate check.
2. Show why a user would enable both fair order and the PIO changes.
   Drive a live foreground warning over a changing background while
   two independent page programs saturate the store. Use the same
   state-machine words with and without the controls. Require a visible
   starvation case, an uninterrupted priority layer and an exact release
   edge. Budget four machines, at most eight pages and no new gates.
   Prefer a demonstration that reacts to an external event.
3. Try an actual CPU-side application as the responder in the one-chip
   return path. Allow for varying IP identification. Budget two verifier
   pages and a private local network test. Keep a fixed endpoint, verify
   all checksums and do not relax packet acceptance on damage. See the
   [program log](../experiments/design3/loop/attempts.md) for scheduling.

### 13:11–13:22 UTC. A socket and two competing output programs

* The [alarm program](../experiments/design3/alarm) requests its first
  page at edge 46. Without rotation SM3 stayed held through sample
  2,499. With rotation the first display write was at 300. Without
  sticky control the background overwrote it next clock. Both controls
  together held the warning through 659 and restored the live word at
  660. The second code held through 1,995. This was first measured in
  the model. C2 and D2 then replayed 23,264 identical clocks each on
  eight simulated chips. Polling PAGE_LOAD every clock made no visible
  difference from silence in any of the four configurations.
* The [socket program](../experiments/design3/loop/kernel_turn.py)
  fits in 901 words. A private kernel endpoint received
  `7fc3ff018000a601` and returned `a403a525a45a66da` via a frame with
  IP ID 0x5f4a. The tape matched A, B1, C2 and D2 at 12,523 clocks.
  Another ID 0x752b also worked. Damaging the IP checksum in the case
  with ID 0x9121 and a valid FCS stopped USB OUT. C2 and D2 matched
  37,569 clocks each over these three cases. The first run is stored.
  The simulator pauses for the kernel call. The 8,632 clocks through
  the first final ACK include a scheduled 510-clock gap and exclude
  the server's wall time. These are pin simulations with a real UDP
  socket. See the [program notebook](../experiments/design3/loop/attempts.md).
* The first viewer arrow test counted the lines and arrowheads together.
  After filtering out the lines it verified both directions and found
  a separate undefined colour on the failure paths. Restored that
  colour. Adding the socket case first looked for decoded rows in the
  compact file. Rebuild them from the raw tape and check the input,
  response, IP ID, application transform and counters. Seven new tests
  passed, 78 including the existing decoder controls.
* A local inspection on step 39 reached the real database reader but
  there was no routing grid yet. The first script failed on an empty
  object. Reject this case explicitly. Ten guide controls passed.
  Preparation with the new overlay `c20a00686ac3` matched the original
  D1 source, config and scripts again. No full route result implied.
* A check of the assessment code found it tested the two customary
  timing corners and ignored a smaller positive slack at another
  corner. It could also skip a failed extra job with no finished
  marker. Require all six finite slacks, grade the two minima, require
  the declared set of tests and reject any incomplete suite.
* At 13:21 the remote main was `21c88f7`. Read its objects without
  updating any tracked branch. Same source tree `63bf4ac` as the layout
  reference. Still no candidate-A tag. Its only ISA change records
  [TXSTALL on an empty nonblocking pull](https://github.com/Tor1121/mimic/blob/21c88f7e7f1ed4f8cab09aa5172944507686d4cf/verif/silicon/pio_txstall-2026-12-22.txt).
  This answers one previously open Pico question. The no-pull and
  data-ready controls stayed clear. No RTL change.

### Next checks, ranked before starting at 13:22 UTC

1. Extend the new independent instruction reference to the candidate
   machines in separate files. Check the original contract with new
   controls clear, then the strongest justifiable contract with the
   controls on. Include the instruction, divider, pending and pin state
   semantics. Budget induction per ID and counterexamples for any
   deliberately broken copies. Neither an agreement proof nor a
   simulator replaces the unmeasured Pico cases.
2. Run the two added software test files on the staged sources, retaining
   every upstream byte. Compare the independent fits survey to the
   joint USB and network programs already running. Cost simulation time.
3. Turn the alarm into a pin-level comparison where the user can switch
   either option and inspect the exact intervening clocks. Cost no
   gates, a few kilobytes and another check of captured evidence.
4. For repeated socket replies see the [resource plan](../experiments/design3/loop/attempts.md).
   Reserve one trigger, a variable header and both toggles. A verify
   path that accepts a bad checksum disqualifies it.

### 13:23–13:26 UTC. Check the limits before the next run

* D2 passed the new status-read induction. Its 19 witnesses include
  all 16 previous worst-case transitions with two adjacent PAGE_LOAD
  reads, plus STORE_PTR, STREAM_TX and STREAM_RX under load. Reading
  PAGE_ORDER continuously gave a counterexample. With word 32 due
  for retirement a target's grant and release ranks stayed at 101 and
  200. Read PAGE_LOAD to watch status. A new access can cancel an
  older deferred host operation as before.
* The fifth [viewer](../experiments/design3/viewer) panel now starts
  with the live socket. All seven cases, the direction arrows, signal
  zoom, slider, keyboard, other four panels, widths from 320 to 1,280
  CSS pixels and exported JSON passed the headless browser run.
* The first package socket run delivered all bytes but missed an
  exact overlap assertion. SPI setup led to Ethernet drive at clock
  579 versus 578 in the direct setup, 77 clocks instead of 78. Keep
  this failure and compare the idle phase before changing any guard.
* On D1 require inspection of the captured pre-adjustment database
  and both receipts. The restore tests include 11 new rejection and
  diagnostic cases, 27 passed. Layout suite 5 passed 104 checks before
  the last receipt and inspection additions. On the docs run the system
  Python lacked pytest. One attempted command from the tool environment
  went one directory too far and found no tests. Returned to the staged
  interpreter and the experiment checkout's sw directory.
* The first local fault-control check exceeded the outer 110-second
  allowance under CPU contention. With more wall time the four
  administrative controls passed. Keep the single local worker.
  In the next push, run the indexed 226-edit experiment on a second
  machine, verify the evidence independently and preserve raw outputs
  even on failure. The cost is one runner. An open result counts as
  unresolved. Give the new protected D1 route priority over additional
  layouts. Replay the two repaired held-out receipts and the C2 and D2
  link package suites on this push.
* At 13:28 the completed [layout scripts](../experiments/design3/layout)
  passed 121 synthetic checks and the document suite passed 231 checks.
  The updated workflow passed actionlint. The [report receipts](../experiments/design3/report/results.json)
  identify 2,780,846 direct C2 replay clocks, 994,694 coupled clocks
  on each of A and C2 and the separate package checks. They cover the
  final versions only. Earlier failures remain above.

### 13:29–13:38 UTC. First completed route and the host phase

* Pushed 9c0b542 to the experiment branch, checked that the single
  [draft](https://github.com/Tor1121/mimic/pull/159) still pointed there.
  [Probe run](https://github.com/Tor1121/mimic/actions/runs/51069646305)
  queues the protected D1 repair, two new package link suites, both
  held-out inventories and the separate D2 fault experiment.
* [B1, request 50](https://github.com/Tor1121/mimic/actions/runs/51025505065)
  completed the ordinary flow. Placement started at 50%, minimum
  congestion at 62.45%. Setup and hold in ns were +1.114719 / +1.016931
  slow, +5.026976 / +0.481766 typical and +5.465043 / +0.174218 fast.
  43,562 standard cells occupied 639,282 µm², SRAM 79,673.7 µm²,
  wire 3,276,384 µm. Supply drops 0.213424 and 0.323537 mV.
  Zero route violations, critical opens, antenna, LVS or overlap errors.
  One noncritical disconnect, 15 unused clock outputs, 115,231 rule
  boxes confined to the SRAM, 22 supply stripes and 9 gaps. This
  experiment predates the fair option. One density clearing the two
  thresholds leaves the series and independent checks open.
* Downloaded and checked the SHA-256 of each of the four archives.
  Fresh staging and restore matched all six saved design views,
  timing, corners and power. The separately saved nominal SPEF
  matched the final manifest as well. Started independent grid and
  physical checks using the same image already running locally, with
  networking disabled and the PDK read only. This avoids copying the
  disk image again.
* Changing pre-trigger idle time by 0, 1 or 2 clocks gave network
  starts at 578, 580 or 579. Two idle clocks matched the SPI trace
  including the 77-clock overlap on both C2 and D2. The separate
  three-exchange package case passed 182,145 clocks including
  36,864 clocks without host service. Preserve the off-phase result.
* C2 passed both newly published test files unchanged, 10 wire cases
  on 41 models and 823,248 clocks, and 69 fits checks. D2 follows.
  Measure the full 1,514-byte transmit plus 1,518-byte receive case
  next. Keep the disjoint storage case as a separate control. Cost
  roughly 59,000 simulation clocks per variant and a memory-use audit.
* An internal 48,000-clock holdoff now runs three exchanges on one
  trigger. C2 and D2 agreed over 167,961 clocks, including 164,951
  clocks of service. The measured starts were 58,493 and 58,453
  clocks apart. DATA0, DATA1, DATA0. No SOF. See the
  [bench notes](../experiments/design3/loop/attempts.md) for breakdowns.
* Adapted the independent single-step contract for all output settings,
  optional MOV and forced delay rules, and direct injection. Removed
  the unused sample-program arm left in the initial draft before
  elaboration. Started with D2 machine 0. Unchanged tests stay separate.

### 13:39–13:49 UTC. What survives independent decoding

* [The report reader](../experiments/design3/layout/explore.py)
  reproduced [B1 at 50](../experiments/design3/layout/evidence/b1-50.json)
  from the original ZIP. The [stopped D1 run](../experiments/design3/layout/evidence/d1-49.json)
  stops at step 47. Its intermediate typical estimate is distinct from
  a timed layout. The earlier B1 ZIP embeds all six path reports in
  the reports archive. This gives a way to test early header recovery
  and selection before spending time on a new route. Started a clean
  local preparation to try exactly that. The independent power grid
  check has connected VPWR, with VGND still running.
* Fresh candidate-A compilation and replay matched the six exchanges
  for 74,346 clocks. The alternative timer on C2 and D2 left the
  old 39,808 clocks identical. Dropping the last ACK raised IRQ 0x40
  and stopped the timer for the balance of 215,961 clocks, even with a
  second trigger. Eight complete series tapes and the disabled control
  passed independent decoding.
* An independent reader first dispatched each page at the pulse. That
  left PAGE_LOAD high one clock too long at 102. Dispatch at capture
  and release 99 clocks later, then issue on the next edge. The new
  reader now checks all input, worker, status and display bits, including
  re-signed corrupt samples. Four configurations, three distinct tapes.
  The new checks passed 24/24, the full viewer 102/102. Desktop and
  mobile tests passed with the 7th exchange, controls, bounds and
  downloaded raw traces. See the [viewer](../experiments/design3/viewer).
* C2 also reached all 19 witnesses for polling. Reading 0x6b each
  clock defeated progress on both C2 and D2. The new D2 latch job
  finished successfully. The independent machine step reached its
  second frame. Started the separate single-edit checks on a copy.
* At 13:46 the two reference heads still read f4c5118 and 21c88f7,
  with no advertised candidate tag.

### 13:49 UTC. Ranked before building a USB host startup

1. **From address zero to a live UDP packet without another host
   access.** Bring up a known full-speed device, use SET_ADDRESS,
   complete status on the old address, then SET_CONFIGURATION, then
   run the existing SOF, retry and overlapping transmitter. Try reading
   its descriptors and checking replies on the chip. A judge can
   see a real device change state, then vary its report after setup.
   Spend at most the 448 spare halfwords of the recovery program.
   Use the free TX stream for commands and keep the lookup port for the
   Ethernet prefix. Budget two bootstrap machines and the existing
   48,000-clock frame timebase. No RTL change. Count any unsupported
   controls explicitly. Refuse to start data service after a wrong
   response. Test bus reset and recovery at full duration separately
   from accelerated development runs.
2. If startup cannot fit, run the same low-level control transfers with
   an external register driver between transactions. Count its reads,
   writes and reload time. Require silent host service after handoff.
3. Keep an independent packet peer and the two-chip USB fixture for a
   failure control. It must be possible to reject wrong status, wrong
   address, damaged checksums, lost replies and bus contention. A
   script that simply assumes successful configuration adds no evidence.
   Fixed-address interrupt polling remains a separate, smaller result.

### 13:50–14:05 UTC. First combined layout and USB startup

* [C2 at 50](../experiments/design3/layout/evidence/c2-50.json)
  completed at 48 MHz. Recomputed from the digest-checked reports
  archive. Placement 50%, lowest congestion 65.08%. Slow, typical,
  fast setup / hold in ns were +1.097682 / +1.010216, +5.331112 /
  +0.493542 and +5.726535 / +0.185463. 43,828 standard cells,
  641,951 µm² excluding the same 79,673.7 µm² SRAM, 3,218,764 µm
  wire. Worst rail drops 0.222367 and 0.240513 mV. Zero route errors,
  antenna, critical opens, LVS or overlaps. One noncritical
  disconnect, 14 unused clock outputs. 115,229 rule markers within
  SRAM. Clears the two timing floors at one density, still subject
  to all independent tests and two more placements.
* B1 at 50 passed fresh rail connectivity on the final database,
  2,963-latch structure, 22 stripe and zero illegal overlap tests.
  A second preparation rebuilt all three absent headers and matched
  both powered and regular netlists byte for byte. With the six
  archived path reports, a **dry** selection at .330/.400 ns examined
  2,000 hold and 2,000 setup paths. 265 were below target. 355
  pins selected including the reset guard, 90 long, 119 medium,
  145 short and one small delay. Kept the ordinary layout unchanged.
  Earlier archives put the six path files directly in reports.
  The first expanded reader test command included a nonexistent
  guides/check_* glob and collected nothing. Corrected to the
  actual layout suite. Guide checks are a separate invocation.
* The D2 latch archive contains 58 passes including the same 15
  lockstep tests, two extra lockstep tests, 36 store checks, four
  candidate workloads and the output case. The two recent suites on
  D2 matched C2, 79 passes including 41 chips and 823,248 clocks.
  For the added timing probes seven checks on five chips passed
  6,610 D2 clocks. All eight schedules per setting predict equal
  PCs across restart. The delay at 31 then 30 distinguishes the direct
  path. These two [hardware observations](../experiments/design3/pico/TIMING.md)
  remain open.
* D2 machines 0 and 1 passed their 21 independent step assertions
  each. Single-edit controls continue. The C2 package fixture for one
  round trip passed 154,978 clocks, including 10,240 service clocks.
  ACK and network output coincide on [578,656). With three turns the
  two tests total 337,123 clocks. The [bench log](../experiments/design3/loop/attempts.md)
  includes the failed first timeout estimate for a 70-clock IN gap.
  In a separate ID test, C2 and D2 each matched 175,322 clocks for
  seven complete IP packets and seven errors. All 65,536 IP IDs
  passed the checksum arithmetic test.
* First bootstrap assembler attempt used a reserved name, changed
  it to bus_reset. The initial full-duration command format used
  228 halfwords without descriptors and 556 with both. Only 352
  available after adding three pages to the 576-word service. The
  accelerated small version completed 14 control-phase packets
  including SOFs and delivered 7fc3ff018000a601 at the receiver.
* Second approach used remaining space in the reset page for the
  recovery SOFs. Required 164, 312, 344 or 492 halfwords for
  neither descriptor, device only, configuration only or both.
  The accelerated 18-byte device probe passed 29 packets and
  delivered the report. Third approach folded the packet length
  into the command, put the next action in the EOP sentinel,
  preloaded one entry and moved the launch handshake to IRQ 4.
  116, 214, 236 or **334** halfwords respectively. The largest
  version uses 1,006 of 1,024 words including steady service.
  A scripted peer passed 47 packets and delivered the same report.
  These three accelerated trials ended at clock 39,278, with 8,192
  clocks per frame and one tick per recovery interval.
* Wired a second chip running the existing USB device example to
  the first. Accelerated run, both pairs released except by their
  active driver. The function saw RESET, SETUP, OUT, SETUP, SETUP,
  OUT, SETUP and queued the interrupt payload at 29,919. Address 11,
  configuration 1. The first chip never touched its host port for
  39,768 clocks. Ethernet drive [33,699,36,787), ACK through 33,761.
  The first full-duration fixture budgeted 25 ticks plus 7,000
  clocks. Recounting 11 reset, 11 recovery, 3 address recovery and
  the first serving tick gives **26**. Retain the former for control
  evidence. The second version derives its end from the SOF number
  and uses a different interrupt payload.

### 14:06–14:09 UTC. Two failures and the next trials in order

* [Fair alone at request 40](../experiments/design3/layout/evidence/fair-40.json)
  stopped in step 47 during split_signal in the long-net repair.
  The original archive includes the Tcl caller but lacks the nested
  error log. The last typical estimate before detailed routing was
  +5.141210 / +0.502639 ns. The pre-repair detailed-route trial
  had 42,296 cells, 614,799 µm², **−1.831028** slow setup and
  +0.177702 fast hold. No final STA or completed flow here.
* D2 package links, run 51047489862, job 157610858131. Overlap and
  reverse passed. In reports the harness found two requested tests
  but one result. The invocation had imported sw/tests/report_pins.py
  (an unrelated peripheral helper) before the new report_pins.py.
  Repeat passed, one-shot never ran. Preserve the rejection. The
  two probes queued from 9c0b542 have this same path order. They
  cannot substitute for a complete run.
* The pin-only cold-boot decoder verified each USB cell and every
  field of the accelerated transcript, each SOF interval and the
  outgoing checksums. Minimum gap 13 clocks, host ACK gaps 19–21.
  129 layout-reader tests passed. In the separate loop 30 rejection
  cases matched C2 and D2 for 371,730 clocks per variant, including
  an FCS-only fault and a balanced payload edit.
* **Next 1.** Isolate import resolution per suite before spending
  more simulator time. Resolve each requested module to the source
  from which the name list came. Reject a helper with the same
  name. Run the complete additional link sweep from both trees
  with no changes in any test body. Cost two RTL jobs.
* **Next 2.** Use the two exact placement targets of the other
  candidate-A baselines, 47 and 48, for the arbiter-only delta.
  A denser initial placement changes the long nets that require
  repair. Keep the flow and its failure rules identical, retaining
  nested diagnostics on failure. Budget two ordinary layout jobs
  to see the size of placement variation. The failed low-density
  attempt stays in the record. No re-run at 40.
* **Next 3.** Verify all ordinary combined layouts that meet the
  floor. Try the extra hold pass first where setup headroom is
  largest. Rebuild all evidence from the new layout for any
  improved result. A selection by itself never counts.

At 14:10, the import preflight reproduced the collision then matched
all 17 module groups on both C2 and D2 with the new selection order.
The first local XML check on Python 3.12 summed the edge durations as
202171.99999999997 ns against 202172.0 ns from Python 3.11. Rechecking
on the pinned 3.11 reproduced the [58 passes](../experiments/design3/checks/evidence/d2-latch.json),
all durations and the six log hashes exactly. Kept the raw numbers.

### 14:10–14:13 UTC. Second placement, startup controls ranked

* Pushed f46e7f9 to the same experiment branch. The four targeted
  [checks](https://github.com/Tor1121/mimic/actions/runs/51078465391)
  are two fair placements and two module-checked link jobs.
* [B1 at 49](../experiments/design3/layout/evidence/b1-49.json)
  finished the ordinary flow. 49% initial, 62.46% lowest congestion,
  +0.993357 ns setup and +0.180881 ns hold. 43,582 cells,
  640,171 µm² logic and 3,280,690 µm wire. 0.237651 / 0.210637 mV.
  115,236 rule markers, all within the memory boundary. The rebuilt
  viewer passed all widths, jump buttons, controls and downloads
  after the spacing adjustment. The live display has four separate
  recordings, including both options off.
* First three omitted responses at 17,324, 17,793 and 30,379
  clocks on the short startup each kept both pairs released and
  raised the error flag on D2. Each was 42,807 clocks including
  the final read. The accelerated good host and device transcripts
  matched D2 for 42,806 and 40,420 clocks.
1. Reject every missing control response, every altered descriptor
   byte even with a valid recomputed CRC and each altered PID, CRC,
   stuffing and EOP class. Run the real RTL for each mutation on
   the short schedule. Require the same transcript up to that packet,
   no further drive and an explicit IRQ read. Cost a few million
   clocks on each candidate. Record exceptions at the physical pins.
2. For a better independence check, use full-duration paired traces
   of *different* device outputs under the same initial upload.
   Inspect both devices at the ports and vary the second payload
   after the chip under test has been enabled.
3. If the phase margin is positive, show the exact bus history and
   decoded bytes alongside the other demonstrations. Keep the costs
   visible, including operation of a second chip by external firmware.

### 14:13–14:19 UTC. The frozen benchmark and the full bus trace

* At 14:17 the signed-off comparison became available as
  [candidate-A](https://github.com/Tor1121/mimic/tree/773f7fb7de14f41ede6586c1e976e08766734a80/experiments/design2/candidate_a).
  The annotated tag object 03cca9efea5faa901f77a161b2160f5eda9502e9
  peels to 773f7fb7de14f41ede6586c1e976e08766734a80. Fetched
  objects only, without changing any branch or creating a tag.
  The top-level src remains the control. The identity file, patch
  and staging script are unchanged from the starting commit.
  The frozen tree 755596fd and src 9ee3be29 match this experiment's
  parent exactly. Its own decision script on the three extra-hold
  records gave minima +0.762844 / +0.302820 ns and chose 47%
  (+0.974731 / +0.330563). Use this comparison in place of the
  provisional earlier layout. Main still reads 21c88f7.
* [C2 request 40](../experiments/design3/layout/evidence/c2-40.json)
  used **48%** initial density and ran to the end. Minimum congestion
  at 62.68%. +1.355931 ns setup and +0.184763 ns hold, 43,851 cells,
  642,590 µm² logic, 3,206,223 µm wire, 0.193582 / 0.178725 mV.
  115,233 SRAM rule markers. Second distinct placement over the
  floor. The independent tests and all additional layouts stay open.
* The first full startup transcript, 1,207,000 clocks, reached
  configuration 1. 59 packets. SE0 [4,528003), 528,373 clocks until
  the first SETUP after reset and 138,907 from the ACK of SET_ADDRESS
  status to the next SETUP. The independent decoder saw exactly 48,000
  clocks between SOF starts. The two early calls looking for the
  longer run's receipt preceded its creation. Repeated after the
  capture closed. Now 1,255,000 clocks, 63 USB packets, Ethernet
  drive [1248943,1252031), ACK through 1,249,005 and 62 clocks
  overlap. The received bytes were 0001027effffffaa. The host chip
  saw no accesses after the 3,097 setup clocks. The other chip used
  100,431 reads and 3,435 writes after its 652 setup clocks. The
  first queue operation began on accepting SET_CONFIGURATION at
  1,205,346, before the status ACK ended at 1,206,039. The next test
  waits another 1,200 clocks before accepting the external payload.
  Candidate-A's RTL already matched both first traces and the second
  host. Further replays in progress.
* The [round trip](../experiments/design3/loop) accepted IN replies
  through gap 69 and final ACKs through 65 on C2 and D2. The next
  clock failed in each direction. 346,948 clocks per RTL. These
  watchdog cutoffs are looser than the USB specification. The normal
  positive tests use 8–30 clocks. D2 caught all 14 independent step
  faults. The C2 controls started separately.
* Reviewed the early default branch-workflow failures. B1 omitted
  the document index entry, C2 also linked an audit reader before
  it landed. The first separate workflow also named a staged file
  as if present at the root. The later index and file link fixes
  are in 8b83dc1. The unmodified local documentation suite passed
  231 cases before this batch, now checking the new links too.

### Next validation, ranked before implementation at 14:19 UTC

1. Use the newly tagged live selector and two-endpoint SPI programs
   on both combined variants and the same measured gates. Preserve
   the input files, the comparison sources and the checks for
   intentionally introduced unknown values. One change in the gate
   harness is needed because it expects the exact storage count of
   the parent. Independently count all sequential cells in the new
   netlist, require every one to be observed and record the count.
   Price one additional set of digital gate simulations per density.
2. Replay the added host comparisons from the later main snapshot
   with their original files. Detect any missing or skipped case
   by the recorded test and clock counts. Recheck the tagged
   prefetch control on the unmodified sequential design.
3. Keep the first full check of one qualifying combined placement
   ahead of additional physical options. Test the archive reader
   on a complete set before relying on three copies. The highest
   setup margin so far is C2 with a 40% request.

### 14:20–14:28 UTC. Three ordinary PIO routes and 104 damaged replies

* [B1 request 40](../experiments/design3/layout/evidence/b1-40.json)
  started at 48%. +0.925500 ns setup, **+0.044742 ns hold**.
  43,621 cells, 640,837 µm² standard area, 3,304,443 µm wire.
  0.307136 / 0.328593 mV. 115,236 SRAM markers. This completes
  three positive ordinary layouts for B1, two over the floor.
  One below the floor rules out that set.
* Started the extra SPI trials against C2 RTL and the 40% request's
  final netlist. Its 2,761 flip-flops plus 2,963 latches give 5,724
  external state nodes for the all-driven monitor, 190 more than the
  measured parent. A first tally grep used a cell name from a
  different library. Checking the actual pinned cell types and every
  Q pin gave the counts above. The expanded route checklist includes
  the seven additional package tests, the fault and response checks
  and the inherited SPI workloads.
* All **104** D2 negative startup recordings left both pairs released
  after the changed response and gave IRQ 0x42 on the final read.
  15 missing replies, six NAKs, nine wrong toggles, nine wrong CRCs,
  four omitted stuffed bits, 43 individual descriptor bytes changed
  with new valid CRCs and 18 signalling errors. 4,451,928 clocks
  plus both unchanged controls. C2 in progress. The first 17 tests
  of the reader and the complete input set passed.
* The 59-packet control recording matched both circuits against
  candidate-A, C2 and D2, 2,417,749 clocks each. The 63-packet
  [full transfer](../experiments/design3/boot/evidence/live/receipt.json)
  also matched, 2,513,749 clocks per source. D2 SM2 passed the
  independent word step. All 231 documentation checks passed again.
  The three-turn variable IPv4 ID program matched C2 and D2 on
  39,932 clocks each. See [its working notes](../experiments/design3/loop/attempts.md).
* C2 request 40 supplied the next local dry run of header recovery
  and hold selection. Verified the original checksums of the separate
  database, physical and paths archives before using them.

### 14:29 UTC. Ranked before a live hardware experiment in the viewer

1. Put the RTL itself behind a new input field in the offline viewer.
   Let a judge choose eight report bytes **after** the setup, run the
   clocks and receive the computed datagram. Compare every cycle
   against a second Verilog compiler before shipping it. Use the
   recovery program if it fits a real-time interactive budget, then
   try the return path. No new hardware or server. Budget one small
   embedded WebAssembly image, one PIO upload and a few thousand
   simulated clocks per click. The independent peer must decode the
   pins, verify checksums and detect damaged traffic. A precomputed
   animation would not answer a new input.
2. If that works, run the same engine for the display warning. Let
   a new request land one clock either side of the handoff and show
   when SM3 runs. This spends only another upload plus a trace.
   It tests both new options in a way the starting circuit cannot.
3. Keep every current playback and export available without the
   compiler or network. Compare the added code size and latency to
   a local command-line version if the module cannot be embedded.

### 14:33 UTC. Two independent circuit runs

* Both C2 and D2 passed the [85 role and resource checks](../experiments/design3/additions).
  Each replay used 46 simulated chips and 994,598 clocks. Both recorder
  transcripts and all nine extra measurements matched. Twelve damaged
  copies failed the evidence checks as intended.
* C2 and D2 each rejected [104 different startup answers](../experiments/design3/boot/damage.py).
  The clean control came first. Each altered trial checked 42,807 clocks,
  including a final status read. All 4,451,928 clocks per build matched
  the required quiet pins and fault state after the changed answer.
  The saved inputs and both result digests agree.
* C2 at request 40 passed the local hold preparation, including regenerated
  netlist headers and all the original checksums. The 330 ps target
  identified 54 short paths and selected 98 pins, of which 15 were
  gates and 83 were data inputs. This is a plan to improve margin.
  Only a new extraction will show what it achieves.
* An isolated C++ to WebAssembly test passed with the same generated
  simulation library as the full circuit. It imported no system calls.
  Trying the complete four-machine replay top next.

### 14:34–14:40 UTC. Two moving endpoints

* An independent browser encoder and packet reader replayed all six
  exchanges against the earlier driven outputs. It generated a fresh
  peripheral response and a network waveform at +100 ppm with no
  random jitter. Replayed the resulting six tapes in D2. All 74,346
  clocks agreed. The overlap changes from 78 to 77 clocks on the
  zero report. Each tape contains the original 2,148-clock upload.
* A second driver extracted the display upload independently from C2
  and D2. All 408 clocks agree and only two bits of the command
  stream differ across the four combinations. Both are configuration
  bits. No changed program words or extra commands.
* All 153 checks of the expanded layout evidence suite passed. A
  further adversarial review of the first archives found that an edited
  typical-corner result could evade the checker when the raw clock
  annotation logs were absent. Require the archived metrics to agree
  with the last timing stage and verify their hash as well. Retain
  the raw-log check wherever available.
* The new three-transfer private socket run reached all three
  acknowledgements in both RTL builds with no external bus accesses
  for 164,900 clocks. The host software did not choose the three
  IP IDs. See [the record of the trials](../experiments/design3/loop/attempts.md).
* [Another full startup](../experiments/design3/boot/evidence/late/receipt.json)
  took the interrupt data from stdin 530 clocks after the final control
  ACK. Used eight FF bytes. The two tapes matched candidate-A, C2 and
  D2 over 2,513,749 clocks apiece. Both report runs overlapped Ethernet
  by 62 clocks. Ethernet began 28 clocks later with the additional
  USB stuffing. Neither host needed an access during service.

### 14:41–14:44 UTC. Instruction induction and cold-start checks

* All four D2 IDs now pass [21 independent instruction assertions](../experiments/design3/step)
  each, with the options free. The direct issue cases add five
  reset controls to the nine shared cases. All 14 controls passed
  in their clean form, failed on the corresponding fault, and
  produced a VCD for the correct selector. A fresh reader checked
  the command sequence, captured RTL hashes, proof modes, solver
  status and all counterexamples before producing the D2 receipt.
* The 19 cold-start tests passed, including the late choice. The
  two host recordings agree until the first differing bit of the
  USB payload, at clock 1,248,562 on the peripheral input pair.
  The firmware's first difference is a store pointer write on
  the device side at 1,205,346. The setup for each side is constant.
* A third socket reply with a bad IP checksum never started USB OUT,
  even though FCS passed. It stayed quiet on the next pulse. Across
  three synthetic and two socket runs the new repeated-ID image
  passed 644,111 clocks per circuit in C2 and D2. In this version
  transmissions take turns. The timing does not include kernel
  computation. This program has no SOF.
* The full WebAssembly export completed with a feedback warning.
  The simulation must settle all delta cycles at each phase. A
  single evaluation per edge is insufficient. Compiling the 5 MiB
  generated C++ with its public inputs and outputs only.

### 14:47 UTC. Evidence and ranked next experiment

* The strengthened archive reader rejected the deliberate +1 ns
  edit. [97 checks and two original downloads](../experiments/design3/layout/restore-notes.md)
  passed. The oldest archives lack unannotated driver names. Their
  numeric checks matched the final manifests. Later runs must also
  carry the full set of nine text reports when any are present.
* The arbiter-only design also passed the complete polling, occupancy,
  structure, idle and priority comparisons. The C2 step controls
  detected all nine edits. The slower all-word induction is separate.
* The warning model exercised five new timing trials per mode. A
  high request at 196 makes SM3 ask at 200, on SM1's handoff.
  SM3 finishes at 299. Move just the rising edge to 197 and it
  finishes at 497. The waits are 99 and 296, both within the bound.
  Check both sides of this handoff with compiled circuits.
* [The published criteria](https://blog.janestreet.com/protocol-emulator-asic-competition/)
  emphasize reprogramming after fabrication, including protocols the
  designers did not anticipate. They also distinguish the timing of
  the core from that of the oscillator, pads and multiplexer. They
  value an explanation of how to reproduce independent checks.

1. **Let the reader invent the protocol.** A new program typed into
   the offline file should run on the real RTL and communicate with
   an independently editable program on another instance. Start with
   a small self-clocking exchange. Show both sides, the recovered
   word, and a timing error the reader can cause and fix. A saved
   file should re-run on a separate Verilog simulator. This is a
   way to test reprogrammability even without a board. Costs two
   short configurations, cycle-by-cycle wiring, and an assembler
   for a clearly bounded dialect checked against two existing ones.
   Reject unsupported syntax, keep the examples executable outside
   the viewer and use no network or service. No extra cells or pads.
2. **A new circuit-level test at the pins.** Run the strongest
   exchange on a gate netlist after each layout. Give the two peers
   the same stimulus as for RTL, including handoffs one clock apart.
   Budget two external endpoints and one short gate job. Existing
   checks take priority over the optional demo.
3. **Document the complete path.** Put a short reproducible guide
   next to the comparison. Separate evidence for the program,
   the chip, the precheck and the physical board. Keep the long
   experiment notebook for the failures and the raw measurements.

### 14:49–15:03 UTC. Two programs talking over six wires

* The [pulse exchange](../experiments/design3/live/wires) ran on both
  C2 and D2. With no second writer, A sent A6, B received A6 and A
  got 59 back. Enabling SM1 with the output options off gave the
  same words. Change the output mode bit alone and B receives A7.
  The reply becomes 58. All eight choices of pulse to extend passed,
  as did the case where the selected bit was already high.
* Fourteen examples, each with 280 clocks of setup, 256 working
  clocks and final readback on each of two chips. Counted both
  machines with idle buses and again with a read every working
  clock. The Python driver checked each program word against the SDK.
  Both Verilog builds matched 30,464 clocks apiece. Saved separate
  digests for all 56 traces. The two chips share only the wires
  after setup. The Python driver uses the internal host bus.
* [Assembler trials](../experiments/design3/live/asm/attempts.md)
  include the initial dialect errors. The final editor assembled
  190 programs, 3,896 words matching the two reference assemblers.
  It diagnosed 136 rejected cases at their expected lines. The
  accepted dialect is deliberately bounded.
* A small dummy module without chip entry points exercised the
  recorded mode. It disabled the live controls. A click test
  timed out because there are now three details sections. The
  hidden program help was first in document order. Narrowed the
  temporary test selector to the footer. No change to an existing
  repository test.
* Added an independent offline browser check for new bytes and
  fault injections, PCAP header and payloads, the handoff edge,
  program edits and error selection. It will also give each
  downloaded replay to a standalone Verilog executable.
* [Rechecked the original routes](../experiments/design3/layout/evidence)
  from the archived corner reports and hashes. The two C2 results
  at initial densities 48 and 50 clear the minimum slack floor.
  The other C2 routes and all D2 routes have yet to report.

### 15:08 UTC. A new use for the arbiter, ranked before building

1. **Teach the chip a reply table on its own pins.** Let a judge
   choose the mapping *after* SPI is idle. One program should turn
   observations into executable SET instructions in SRAM. Two machines
   should load the new code while two lower-numbered machines keep
   asking for pages, then answer a stream of *new* combinations at
   one result per core clock. Send another command to teach new
   replies without the host. This combines read/write lookup with
   executable pages. The old fixed order can keep both waiting.
   Cost target is four machines, three pages, 15 four-bit keys, a
   training strobe and a mode line. Budget 24 clocks per observation,
   400 clocks for each transition and 3 clocks of lookup latency.
   Restrict generated instructions to SET PINS with four data bits.
   Discard key zero during teaching to protect the entry point.
   Compare every ordered pair of inputs and the instructions in the
   store independently. Verify the rate at the digital core before
   making any claim about the board.
2. **Give it an independent external check.** Reapply the setup
   through actual SPI, use only package pins, and try a damaged
   program and an out-of-order request. Keep gate cost bounded by
   using one short transaction sequence. If the idea works, let a
   reader change the training set and measure the cost of reloading.
3. **Close the proof across the four output writers.** The existing
   step proof checks per-machine masks and data. A separate check of
   the actual merge should compare every lane, tie, release and
   independent direction write. Include the old pad value and clear
   cases. This costs proof time, with no RTL changes.

### 15:08–15:15 UTC. One answer every clock

* [New program](../experiments/design3/learn). The first model
  test changed an inverted lookup into an identity lookup without
  stopping. All 15 keys answered. The second training session
  replaced only the 15 even instruction slots from 2 to 30.
* C2 and D2 then matched the two-session test at every edge
  (4,776 clocks apiece). The original training pairs arrived
  during operation. The first commit was at 430, with ready lines
  rising at 696 and 795. A second commit at 2,305 gave 2,478 and
  2,577. SM0 and SM1 continuously reloaded a heartbeat program.
  Both times, **99** clocks separated the two responders.
* An [independent reader](../experiments/design3/learn/read.py)
  reconstructed both tables from the pins. It checked 901 responses
  in each session including all 225 ordered pairs on both phases,
  one query per clock. Both chips produced the new answer after
  three clocks. The second session included a repeated key and two
  invalid lessons. SRAM and both 32-word instruction memories agreed
  at readback. For all 3,622 clocks of service there was no host
  transaction. At 48 MHz the digital rate is 48 million lookups/s
  or 192 Mbit/s on four wires. Pad and board limits are separate.
* Fixed priority gave the same SRAM words for the first version.
  The two respondents never became ready during those 1,747
  service clocks. With both workers disabled, fixed priority
  handled both sessions. These two controls also matched candidate-A
  (2,708 and 4,775 clocks). Full package testing has started.
* The recorded-only browser test now passes the entire older tour
  and the exports. All 190 layout reader tests passed. The C2 step
  proof passed ID 1 as well as 0.
* The new fair order trades some worst-case latency for 0 and 1
  for finite service on 2 and 3. See the exact meaning of
  [one at a time](../experiments/design3/fair) and the three-way
  example. An independent check of all 60 retirement choices found
  the same winner on all 16 singleton decisions. Of the 44 ties,
  23 select a different machine.

### 15:15 UTC. Put a different mapping on the wires

1. Give the reader control over every training byte and a query
   sequence. Have a fresh pair of circuit simulations read exactly
   the same input levels with the order bit either clear or set.
   Inspect the actual stored instructions **after** the trial.
   Show the failed fixed-order case beside the successful one.
   Price about 5,000 simulated clocks and one more offline tab.
2. Sweep the phase of the commit and the value of every generated
   instruction. Try disrupting an input both during recording and
   on the next access. The cost is simulation time. Document the
   contract on the address pins, including how to lose a turn.
3. Verify the response pair as a streaming lookup with arbitrary
   valid keys and all 60 bits of the mapping free. A short
   induction can separate the clocking guarantee once the two
   programs are in phase from the timing checks at startup.
   No extra hardware.

### 15:21 UTC. Rank the simulator build alternatives

* The circuit export has 56,039 C++ lines. One generated function
  holds over 42,000 lines. The single-function build has taken
  over 40 minutes on this shared machine, about 14 CPU minutes.
  The first 161 commit offsets have passed on the independent
  Verilog runs. The timed package compile is separate.

1. Try splitting the two largest generated methods at complete
   statement boundaries. An immediately invoked reference-capturing
   function can leave declarations, operations, execution order and
   assignments intact. Check that removing only the wrappers
   reproduces the original input byte for byte. Compare outside
   the viewer against independent Verilog. Price extra calls, some
   stack and another build check. This does not alter the chip.
2. If the unmodified C++ finishes soon, measure both load time and
   runtime as well as size and compiler effort. Prefer the simplest
   build with acceptable performance.

### 15:28 UTC. Require real witnesses

* All 198 commit phases passed on both C2 and D2. Per circuit that
  covers 405,801 clocks, 28,314 replies and all 16 possible answers
  for each key. At phase 161 the request after pulse 591 took 198
  clocks from request 596 to release 794. Delaying the pulse one
  clock produced a 395-clock wait from 597 to 992. Both ready pins
  then rose by 993, at most 401 clocks after the external pulse.
* The first C2 steady-state proof was **vacant**. The final SAT
  check reported success, but none of six phase witnesses existed.
  After full optimization a starting-state constraint had collapsed
  to constant zero. This attempt proves nothing.
* The four writers have also run together on both variants. All
  eleven records match between the variants. Both sticky writers
  yielded on clock 235 and exposed a fresh 0f with direction 33.
  The next checks are a symbolic priority check, SPI and emulator.

1. Keep all initial flop values symbolic through the proof. Remove
   the post-flattening synthesis optimization, then demand models
   of all six cases and two independently falsifiable claims.
   This buys confidence in the argument for a larger SAT instance.
2. Compare a hold repair with a slightly higher target at the first
   C2 density. This is insurance against route variation. Cost is
   one more route and some short-path delay cells. Keep the same
   constraints and report actual times even on a miss. The regular
   three-density attempt has priority for compute time.

### 15:34 UTC. Rank the remaining checks on learning from pins

* The first four phase witnesses now exist. The new setup reader
  passes the three recordings with no edits and also checks every
  warm-up and drain value, program counter read, return pulse and
  worker handoff. The pulse and restart arithmetic relies on a common
  worker launch as specified in the example. The first reader test
  sweep has at least one failed diagnostic. Record the details below.
* A fresh build of C2 reproduced the six live USB/Ethernet records
  over 74,346 clocks. The local 0.355 ns guard chose 158 sinks,
  including nine long and 22 medium delays. No timing result yet.

1. Prove the **writer** as well as the two readers. The external
   source controls four data bits. It must never be able to name
   a control instruction as its target or change an opcode. Use
   the real SM2 and symbolic keys, replies and FIFO stalls. Require
   nonempty starting cases and a deliberately bad shift. This
   costs solver time only.
2. Run continuously through all 256 possible old-to-new value
   transitions for each entry. A sequence that contains each pair
   of values lets us test every transition on every key in a few
   hundred thousand clocks. Try both parities of the return
   command and keep the workers running. Price one replay per
   circuit. A model of the bus may only prepare the initial upload.
3. Add a counterexample to misusing the interface. In particular
   advancing without waiting for both ready pins can miss an
   intermediate response, and zero is reserved. Show the earliest
   pin at which an observer can tell, at no hardware cost.

### 15:34–15:41 UTC. Every reply transition

* The reader rejected every damaged trace. The first diagnostic
  run passed 38 checks and misidentified the intended rejection
  twice. Removing commit on the first clock looked like an extra
  lesson. Replacing the last key preserved all pairs because the
  pair also appeared earlier. Kept both failure types and damaged
  a later commit clock and a unique pair. **41 passed.**
* C2's six initial cases all have witnesses with the incoming flops
  preserved. The symbolic two-edge service check passed. Rotating
  the key produced the required counterexample. Separate checks on
  data and on the writer are in progress.
* The [continuous retraining run](../experiments/design3/learn/evidence/retrain.json)
  matched C2 and D2 for 319,466 clocks each. One blank upload,
  318,504 consecutive clocks with the bus silent and one final SRAM
  readout. All 256 transitions on each of 15 keys, including writing
  a value back to itself. The 256 rounds contained 8,064 replies,
  using both clock parities for the return to teaching. Every
  re-entry kept the worker heartbeat aligned. The combined replay
  used 159 commit offsets. The separate sweep covers all 198.
* The original compiler and the split export are both still running.
  The package test is compiling. The standalone 0.355 ns guard
  selection reached the restore step on the original C2 database.
* Compared the remote identifiers again. The tag still peels to
  773f7fb7 and our last push is f46e7f99. A local diff using the
  remote-tracking name failed because this clone fetches one branch.
  Comparing by object ID covers 77 changed paths since that push.

* Flipping answer bit zero for one slot also gave a C2 proof
  counterexample. Both negative controls are required for success.
  The D2 proof has started from its own machine file.

### 15:42 UTC. Rank whole-chip runs before the next launch

1. Queue the standard 0.330 ns hold reserve on all four ordinary
   [C2 routes](https://github.com/Tor1121/mimic/actions/runs/51035967233).
   Requested 40 and 50 have finished, with minima of
   +1.355930/+0.184763 and +1.097682/+0.185463 ns respectively.
   Requested 49 and 51 are still building. Each repair requires the
   actual complete archives for that request when it starts. Missing
   views block that row. A spare density is useful if a timing margin
   falls short. Price up to four more detailed routes, without
   resynthesis, placement or a constraint change.
2. Test the same treatment on D2 after measuring it. The extra
   instruction option is worth keeping only if the hardware holds up.
   Measure the isolated change to the store separately. Cost up
   to four more repairs and two ordinary store-only layouts.
3. For one source, take the three strongest distinct placements
   through the complete checks. Prefer margins above +0.30 ns hold
   and at least +0.50 ns setup. Preserve the unmodified routes
   as a fallback, with their own checks. No pooling margins,
   corners, netlists or results from different densities.

The extra duplicate-pair rejection test passed. The unchanged
fixture now exercises 42 reader checks. The 20 writer slots each
have a SAT witness. The combined step is still running.

### 15:45 UTC. Rank an extension to real SPI traffic

* Pushed 08a804d to the experiment branch. The four
  [C2 hold runs](https://github.com/Tor1121/mimic/actions/runs/51099195898)
  are queued. The one draft remains open with its original title.
* All 20 writer instruction positions have initial models. C2
  passed the inductive transition, including a full receiver FIFO
  and arbitrary pin values. Changing IN Y,4 to IN Y,3 caused the
  expected failure. This result describes the command sent to
  the FIFO. The other half of the example uses the full chip to
  check what was written, loaded and driven.

1. A judge can now keep an SPI transaction open and send words
   during a four-way page load. Test whether that can reproduce the
   internal bus counterexample. Prove a limit on the rate of
   strobes from the actual SPI receiver and a separate limit on the
   delay each imposes. Keep the fair bit set and do not overwrite the
   request being timed. Check the decoder connecting the two claims.
   This is a stronger environment than the requested idle host.
   No new hardware. Cost a short window of SAT plus a new one-edge
   check. Preserve the original proof without changes.
2. If this holds, find a physical-connection example near the limit,
   plus a bus-level sequence reaching or approaching it. Distinguish
   allowed SPI timing from a faster digital sample stream. Report a
   safe upper bound separately from any measured maximum. Cost a
   new testbench and a few SPI frames.
3. If a complete bound fails, characterize the exact missing
   condition with an executable witness. Either way leave the
   established idle and safe-polling numbers intact.

### 15:48 UTC. First busy-host result

* The request decoder matched for all 128 addresses. No FIFO access
  targets the sequencer. Starting with arbitrary SPI state and digital
  input samples, no two emitted strobes are closer than four clocks,
  or 16 if either address is outside the eight FIFO words. Both reads
  and writes have four-clock examples. This includes clocks outside
  the board specification.
* **Failed** to extend the shorter 396-clock starting budget for
  machines 0…2 to an active host. A concurrent host STORE_DATA write
  when owner 1 was active and 0 asked left 397 clocks of budget for
  machine 0. This is a state in the stronger one-step proof and does
  not establish reachability at the pins. Keep 396 only on a quiet
  capturing edge. Require a witness for the larger budget and
  charge separately for later accesses. No change to hardware.
* All 231 documentation checks passed. The extended phase sweep
  caught both a wrong teaching bit and a changed query at exactly
  the predicted clock for all 198 offsets on C2 and D2. That is
  396 deliberately wrong replays per circuit in addition to 198
  exact matches.

### 15:52 UTC. Bound the SPI configurations as well

* With the wider starting budget, the live-bus C2 step passed.
  The remaining initial-state and changed-decoder checks are
  still running. A FIFO access can cost one extra clock, another
  access up to three. Arbitrary bus traffic can still block all
  loads. The point of the SPI proof is to bound the rate of these
  accesses when they actually come from the pins.
* All four C2 instruction proofs are finished. The strengthened
  reader matched both sets of 21 assertion sites plus eight
  assumption sites at all four IDs, exact scripts and the negative
  controls. Re-reading both prior runs produced the same counts.
  All 26 tests of the reader passed. The D2 learner passed the
  writer proof and detected a short shift.

1. Prove stronger limits with a fixed filter and physical SCK
   half-periods of at least two, three or four clocks, matching the
   separate write and read cases. Check the calculation two ways,
   by a charging argument and by exact maximization of legal strobe
   costs. No extra hardware, longer solver windows.
2. Build a demonstration using the fastest supported FIFO writes,
   clocked at one quarter of the core clock with the filter disabled.
   A separate experiment can use abusive samples, labeled as such.
   The purpose is page service. The FIFO can fill and reject writes.

### 15:54 UTC. Extend the learned-program proof

* D2 matched the first C2 service proof. Both models now pass the
  arbitrary 60-bit table check with six witnesses, the two wrong
  reader controls, all 20 writer positions and the short-shift
  control. The first service proof ties the upper 27 input bits
  to zero. Lifting that condition matters because the package
  example leaves chip select high.
1. Allow arbitrary high bits and check that changing roles is
   impossible. Prove the rearm steps and the result of presenting
   a reserved zero key, including the return page number and write
   masks. Preserve the same engine RTL. Price several more SAT
   witnesses and a separate reader for the proof logs.
2. Challenge the new argument with a program with a changed return
   page. Check that the real chip fails at the next teaching session
   even if the initial answers still agree. Price one negative replay.

### 16:04 UTC. The first reply and the return to teaching

* The early-query test failed twice while developing its expected
  trace. Clock 696 lost the one-clock query. Clock 697 accepted it
  and held the new value for **two** clocks, until the same machine
  wrote again. After changing that expectation, the return experiment
  found an off-by-one-slot error. SM1 hands off at 1,784, so the
  changed code first shows on the pins at 1,884, not 1,983.
* With those two independent predictions fixed, C2 and D2 passed all
  four good tapes and failed the corresponding bad expectations on
  the exact clocks 699, 700, 846 and 1,884. A reserved zero key keeps
  the preceding reply. Changing B803 to B003 in the program left
  the first 901 answers unchanged but reloaded page 0 instead of
  returning to teaching. No RTL or existing test changes.
* C2 proved the adjusted host charges. Eleven witnesses included
  simultaneous contention, duplicate loads and each type of stall.
  Allowing a FIFO access to act as a sequenced write broke the
  claim as expected. The pin-spacing proof with two samples per
  half-cycle passed at gaps 8 and 32. Added a separate proof that
  reset cannot hide a strobe in the ignored synchronizer prefix.
  D2 passed this reset case, its unconstrained SPI spacing and
  its core address decode. Both longer spacing cases are open.

### 16:10 UTC. Check the SPI mechanism without a long unroll

* All 101 survey entries accounted for after adding reset through
  configuration to row 317 and D2's direct issue to row 369.
  C2 passed the wider service induction and detected both the
  permuted key and the corrupted table. The first audit of that
  directory while the negative proof was running rejected the
  unfinished log. The standalone reader passed 31 checks.
* Four-machine charging proofs can use an entire SPI level trace.
  The 53-state window for a three-clock SCK half is still solving.
  The alternative below separates two small facts and also covers
  unequal high and low dwell times.

1. Prove two counts of receiver rising edges, independent of time,
   with the actual receiver's bit, byte and command state. One
   counter follows the next possible access, one the next possible
   access outside a FIFO. In parallel bound the distance between
   two detected edges, for arbitrary input samples and for physical
   dwell constraints. This avoids needing to trust long unrolls
   for the final answer. Price two short formal harnesses.
2. Validate the timing arithmetic and witness frames independently,
   including forcing a one-clock-too-fast interface as a negative
   control. Compare with the existing whole-window runs where
   available. No change to logic or area.

### 16:11–16:13 UTC. First D2 route

* [D2 50%](../experiments/design3/layout/evidence/d2-50.json)
  finished on source 3e76f18. The archive digest and two reads of
  the three STA reports agree. Minimum setup +0.910031 ns, hold
  +0.177998 ns. 44,275 cells, 648,349 µm² of logic, 3,309,967 µm of
  wire, 0.242590 / 0.186279 mV supply drop. 2,963 latches and
  115,232 SRAM markers. No errors in timing, power, macro DRC
  classification, overlap or latch checks. Needs the downstream
  checks, two more placements and a comparison after hold repair.
* The short receiver proof established both rising-edge counts
  with four examples. The first unrestricted edge proof stopped
  before solving. Yosys retained two disabled assumptions and
  the guard rejected them. Changed to a generate block to leave
  these assumptions out entirely in the raw case.

### 16:14–16:17 UTC. What the routed D2 monitor sees

* The first ad hoc count command omitted the path set by the
  original workload and could not import its monitor. Through
  the workload's own import, the monitor found **5,726** distinct
  state cells at D2 50% (2,763 flops and 2,963 latches). My
  earlier estimate from adding a single global bit was one short.
  C2 at 48% has 5,724 as predicted. Enforce the measured counts.
  All 24 tests for inherited records passed.
* The D2 physical, database and path archives also passed individual
  digest checks. The first D2 hold preflight joined all views,
  restored the route, read 2,000 paths each way at all three corners
  and selected 80 data inputs for 30 long, 20 medium and 30 short
  delays. This is a proposed repair, no new slack figure.
* C2 and D2 both passed the receiver step and eight rise-spacing
  cases with raw or fixed-filter pin samples. D2 passed the load
  charges, the eleven witnesses and the broken decoder check.
  First review of the evidence rejected a register repeated in
  initial values and displayed signals. Require identical values
  across the two blocks and unique names in each. This revealed
  a further parsing problem in the sampling windows.

### 16:18–16:22 UTC. Check from the outside

* In the window evidence the compact range names are [0] and
  [2_0]. The first range fix accepted only [0] and [2:0]. The
  next accepted the actual encoding, checked it against the whole
  vector and reconstructed both tight SCK edges for every filter
  witness. D2 passed. An empty-line damage control then raised the
  wrong exception. Rejected it explicitly. 39 reader, cost and
  waveform tests passed, including all strobe-class sequences up
  to length eight for each of the six gaps.
* C2 passed the [teaching package test](../experiments/design3/learn/package.py).
  Two-state simulation. 214 SPI writes in 50,928 setup clocks and
  zero host accesses in 3,622 service clocks. All replies matched.
  The priority control had no ready response in 1,747 clocks.
  An edited dispatch caused 2,924 pin mismatches starting at 698.
  Started the D2 experiment with four-state simulation.

### 16:22 UTC. Rank a stronger use of learning before building

1. **Learn the timing as well as the value of a reply.** Show a
   chip 15 four-wire waveforms only after the host goes away.
   Ask in a different order. Have it play back all transitions of
   the selected waveform at their original rate or at three times
   that rate. No clock, length or data field in the PIO upload
   knows the data to be played. Each trace is a 31-sample program
   built from the observed levels, with a separate valid signal
   and a fixed return. One recorder, one responder, two workers
   occupying the store, 17 store pages, four released inputs and
   five driven outputs on the bidirectional and dedicated pads
   combined, and control pins. The budget is 16 million input
   samples and 48 million burst output samples per second. Reject
   a wrong transition, early answer, hidden host intervention or
   program outside the specified opcode family. The test needs a
   timing model, new PIO and independent pin replay. No new gates.
2. If the unconstrained examples work, feed the resulting signals
   into a real protocol receiver. Compare changing the captured
   signal with editing just the query. A package run costs
   additional simulation time. Keep the response length and clock
   limits explicit. Prefer this to adding another unrelated bus.

### 16:24 UTC. A learned bus master, ranked before implementation

* The first four-wire model stored all 480 expected words. With
  worker traffic, the first trace began sampling after the strobe
  at clock 50. The query at 1,730 lowered ready at 1,734. The
  selected trace ran once and ready returned at 2,181. The 15
  different end commands were all the intended F000 word.
1. Use ready itself as an active-low chip select. That frees
   the fifth recorded bit for a clock next to four data wires.
   Keep the four-bit plus valid setting for simple measurements.
   In five-bit mode let a second, unmodified package listen on
   SPI. The learner can capture a command and three byte writes
   in a single trace, then originate them in any order requested.
   A judge can change the command, its destination, data and clock
   shape after both chips start. Check the receiver's public pins.
   Cost a second simulated device, six jumper wires, and a playback
   divider of at least three for filtered writes. No new hardware.
2. Distinguish observation, replay and reception independently.
   Change a single training sample, select a different page,
   and damage the jumpers after training. Check which device
   first sees a change. Reject any host access during service,
   except the actual SPI transactions produced by the learner.

### 16:27–16:32 UTC. Three starts clear the minimum

* The reader asked for the first recording before it was complete,
  rejected the empty directory, then accepted a complete first
  recording. C2 and D2 passed all six runs, **86,092 clocks** each,
  including the final 480-word reads. Each fair run performed 18
  queries in a different order from the lessons. The four-bit
  (plus valid) and five-bit replies worked at 16 and 48 million
  samples/s within bursts. At both rates the first playback began
  at 1,884 and ready returned at 2,181. Original priority with
  workers failed to reply in the measurement interval. Without
  workers playback began at 1,842. Candidate-A matched the same
  two priority controls in 21,696 clocks.
* For the five-wire recordings, decoded 18 SPI transactions
  from the first device's output pins. Feeding the resulting
  writes at the filter latency into another model
  produced serial frames. All three Verilog cores matched it.
  The first rising SCK completing a byte arrived at 1,931
  from cable connection. At 1,938 the start bit appeared.
  This experiment predicts the receiver register strobes.
  The dual-package run will put the SPI receiver itself in
  that path. First full builds of the chain are in progress.
* C2 and D2 passed all 20 teaching positions, the 15 lookup
  witnesses, one writer and three reader damage controls,
  and both SAT log audits with arbitrary upper input bits.
  73 local reader and mutation checks passed.
* The separate rising-edge and strobe-cost arguments both
  passed on C2 and D2, including the 33-witness review on
  each. Upper bounds through release are 530 clocks for
  arbitrary SPI samples, 454 at two fixed-filter samples
  per half, and 424 at four per half. The original full
  SPI window at three per half also passed 12 and 48
  clocks. The longest window remains independent.
* [C2 49%](../experiments/design3/layout/evidence/c2-49.json)
  reached +1.042794 ns setup and +0.212379 ns hold. 43,843
  cells, 642,372 µm² of logic, 3,216,916 µm of wire, 0.311650
  / 0.238814 mV. All 115,229 markers are inside the memory.
  No reported errors in the route checks. C2 now has three
  distinct initial densities, **48, 49, 50%**, over the floor
  on the same source. Minima +1.042794 and +0.184763 ns.
  No hold pass or post-route certification counted here.

### 16:36 UTC · Follow the recording right through the receiving pins

1. Run the six-wire link through two separate four-state packages
   with a 2.5 ns interconnect, in addition to the two-state run in
   progress. A judge can check for undriven inputs and trace a bit
   all the way to an independent receiver. Cost is one more bench and
   simulation time. No RTL changes. Try the unmodified C2 packages
   first and allow the same bench to accept a mapped pair.
2. Check all six recordings as a set. Reject a substituted key, a
   changed training sample, missing worker pulse, a shifted edge,
   a second upload, a partially read record or stale output. Capture
   each perturbation of the bus in a separate experiment. Cost is
   offline verification only. Keep receipt digests as well as the
   small amount of data a reader needs to predict the serial bits.

### 16:38 UTC · Browser compile, third approach

1. Four generated 59,060-character expressions each concatenate
   512 one-bit wires, one more template type per bit. The two
   earlier compilers are still working after 31 and 10 CPU minutes.
   Try a balanced expression tree, preserving order and checking
   *every* bit name, on just those four reads. This makes a direct
   browser model affordable if the template depth is the bottleneck.
   Use segmented functions and one optimization level less for the
   first measurement. Cost is a checkable export pass only.
2. Keep the old compiler outputs as controls if they finish.
   The same RTL references and bad-input checks apply to both.

* 16:39. The export guard rejected the first try. The generated
  member name ends in the escaped scope separator `_2e_` before
  `mem__instr`. Match that name explicitly and keep the independent
  operator and bit checks before invoking the compiler.

### 16:40 UTC · Separate signal safety from SPI success

* The C2 idle sweep put the four markers at 23,807, 23,906,
  24,005 and 24,104, then tracked the first three under a burst.
  Started the D2 sweep as well. Count neither until complete.
* The independent six-recording reader now checks the order word,
  the RX stream start, all quiet cycles, reserved bytes and the
  entire readback schedule, including the disabled state at the end.
  Same six digests and timing results. All 17 data corruptions
  were rejected even after the outer digests were refreshed.
* Next priority is proving the waveform recorder cannot turn a
  sample into a jump or a pin direction write. Check all 31
  positions with arbitrary five-bit data (and the four-bit mode),
  including a full RX queue. Cost is a separate two-edge proof,
  no silicon. It must distinguish backpressure, which can change
  *when* the input is sampled, from changes to allowed opcodes.
* Next check that playback of any of the stored words has the
  claimed effect on pins and page service. Include a bad opcode
  and changed exit as controls. This does not prove SRAM operation,
  arbitration, or an external UART receiver.

### 16:46 UTC · Measure the cost of real interconnect

1. Repeat the tagged saved-verdict timing experiment at the slow
   and fast corners of the final layouts. A reader could see
   precisely when the last reset arrives, and whether 104 serial
   replies survive actual cell and wire delays. No circuit change.
   Budget an additional pair of timed simulations per route.
   First recover the timing file on D2 at 50%, using the archived
   nominal parasitics. Require agreement with the original timing
   and physical inputs. [Bench notes](../experiments/design3/timed/attempts.md)
   will cover separate checker work.
2. Put all six setup and hold values for each of nine placements,
   including the two baselines, on the comparison page. Keep the
   full precision in the checks. Select among distinct initial
   placements only, not among request labels. Do not advance
   the recommendation on an incomplete set of checks.

* 16:50. The first table reader expected a direct IR netlist
  hash on all nine records. Main had resumed at stream-out.
  Check its frozen restored netlist *and* placement digests at
  that step, and require success before that restart. Keep the
  direct comparison for the other layouts.

* 16:51. The next comparison caught two cells beyond the delay
  elements on main at 48%. Both 48% references added two antenna
  diodes. Check the net change against the two recorded diode
  counts as well as the delay count on the frozen runs. The page
  will show net changes, including this cost.

### 16:52–16:55 UTC · Recorder proof and comparison page

* C2's recorder induction passed with 47 witnesses, including
  all 31 counter positions. Replacing the five-bit IN by six
  produced a counterexample. Testing the playback machine next.
* Nine-column comparison passed for the tagged layouts and
  the three provisional C2 routes. The two references each
  began at 46, 47 and 48%. Main's lowest slacks were +0.613985
  and +0.311212 ns. Candidate-A reached +0.762844 and +0.302820 ns.
  The first one-page rendering needed more precise distinctions
  between independent traffic and a round trip, and between the
  normal system clock and the divided tick. The next version's
  footer clearance guard fired after adding three rows. Reduced
  the row spacing, keeping type size and all values.

### 16:57 UTC · A fourth C2 density

* [C2 51%](../experiments/design3/layout/evidence/c2-51.json)
  completed with +1.001300 ns setup, +0.156756 ns hold, 43,904
  cells, 642,501 µm² of logic and 3,230,536 µm of wire. Supply
  drop and ground rise were 0.198547 and 0.172943 mV. All 115,235
  markers were inside the memory. The original checks all
  returned success. This gives another route above the floor.
  The 48, 49 and 50% starts have more hold margin and remain
  the first choices for an unmodified layout.
* Third page layout checked visually. Nine columns, all three
  timing corners, no overflow. It still says timing only for
  C2. Gate and submission checks remain separate.

### 17:07 UTC · Keep the timing controls separate

* The full ordinary candidate layout matches its tag's
  `combined/near-pins.json`, not the final software replay tree.
  The first cost reader rejected this difference. Compared
  `b06032fa` with `755596fd`. The `src` trees are both `9ee3be29`.
  The differences under flow and verification are reports,
  documentation and board captures. No layout script differs.
  The revised reader checks each of the two original identities
  separately and requires their source trees to coincide.
* The comparison reader passed all 26 checks, including mutations
  of corner slack, placement, resumes, pin counts and diode cost.
  The UART decoder passed 13 tests, including all 256 values at
  each of four destinations with both low-phase choices.
* C2 playback induction passed all 66 witnesses, including each
  instruction address in both images, a disabled machine and
  a missing divider tick. D2 proofs have started. Four D2 package
  cases so far reached final pin checks. No other host traffic
  entered the link after the initial upload.

### 17:13 UTC · Make the teaching rate a guarantee

* The six [two-chip results](../experiments/design3/learn/waveforms/link.json)
  for D2 pass the independent pin decoder, 333,480 clocks in
  all. An edit in the lesson turned all three copies of 0x09 into
  0x19. The same wire fault after recording changed one. The
  missing final edge left one nibble each time and the receiver
  emitted no corresponding byte. Four-state C2 replay with
  cable delay is still running.
* Rebuilt the four replay executables from clean staged sources.
  Six saved inputs per circuit reproduced 74,346 clocks each.
  D2 package job passed. Recomputed all 73 cases from its four
  XML reports and checked its input IDs.
* **Before the next proof**, rank a data-independent guarantee
  that all records reach the store on time above more example
  payloads. The machine proof alone allows a wait when the
  queue fills. Use the existing FIFO, sequencer and store in one
  induction, with arbitrary page traffic and one push every three
  clocks. No extra hardware. Disprove a wrong receive lane.
  Include the host read-ahead alias and page handoff in the bound.

### 17:18 UTC · A judge can change the lesson

* The post-layout readers passed 217 tests, including mismatched
  views and incomplete timing receipts. No timing simulation is
  counted by those tests. The first receive-service induction
  passed. Reachability and the wrong-lane control are pending.
* **Rank before building.** First, let a judge type a different
  short message, choose any of the four UARTs and test the
  distinction between changing the instruction at capture and
  changing one wire at playback. This extends the recorder. Cost
  is a second simulated core, the real serial port RTL, six wires
  and 15 learned pages. No chip area. Use direct bus setup to
  save browser time. Reject a result if any clock of a recorded
  UART output disagrees with the serial-boot pair on any of the
  six original cases. Second, if speed prohibits that run, show
  just the measured replies and the wire evidence for those cases.
  Prefer these two over another standalone protocol.

### 17:20–17:26 UTC · A bit can be right one clock early

* The earlier D2 digital job passed the device and example
  workflows, then reproduced all five text-capture failures from
  C2. The remaining counts for that common job were 2,815 passes
  and 32 expected failures. The two CPython runs for this issue
  are already queued. No existing test was edited.
* The C2 pin-to-bus [spacing checks](../experiments/design3/fair/traffic)
  passed the longer windows too, for either fixed filter at
  two, three and four samples per half-cycle. The minimum FIFO
  gaps are 8, 12 and 16. Corresponding other gaps are 32, 48 and
  64. The four-sample checks produced two witnesses of FIFO
  reads exactly 16 clocks apart, one per filter setting.
* The [recorder service proof](../experiments/design3/learn/waveforms/drain.sv)
  passed on the C2 queue, store and sequencer. One push every
  three clocks cannot fill the queue with these stream settings,
  even allowing a page request on any clock. Each pop takes one
  or two clocks, each write two through four. All 13 selected
  cases have witnesses. Feeding the upper halfword broke the
  induction. A new check starts at reset and looks for that
  fourth clock on the real recording, without arbitrary initial
  state. D2 has the same three modules but a different constants
  header. Repeat independently.
* I first set the experimental receiver filter to zero. The chip
  actually inverts HOSTFILT_OFF. Corrected the receiver and kept
  the other compiled port as a control. A packaging attempt ran
  before the port compiled and found no file. The completed
  builds are distinct. In the clean run, SPI writes happen 4
  clocks after the corresponding SCK edge. Turning off the
  filter saves one clock.
* A check using recorded output levels and comparing decoded
  writes by value alone missed the filter error without an
  independent simulator. Now compare every write clock as well.
  The wrong port is rejected immediately. The corrected port
  and direct setup matched the serial-boot experiment for all
  85,980 service clocks over six cases. Both complete input
  tapes replayed on C2 and D2. This covers the compiled SPI
  port. The full browser core is still building.

### 17:28 UTC · Faster offline simulation, if the evidence holds

* The unsegmented C++ build has used 40 minutes of CPU time,
  about 2.8 hours elapsed. The segmented one also has about 2 GB
  resident. The balanced read tree costs 0.35 GB so far. The
  host port alone compiled in under four minutes. A first
  combined help query joined the two command names. Reissue
  separately.
* **Rank before building.** Prefer the compact stock RTL simulator
  if the entire interactive run is fast. Next, examine a direct
  word-level export of the same RTL to cut the setup time for
  someone rebuilding the viewer. Preserve the falling-edge sample
  as well as the rising-edge state. Reject a translation that
  drops any used operation or disagrees with any replay. Keep one
  backend in the viewer. Last choice remains a captured trace.
  This is an offline tool experiment only.

### 17:29 UTC · The four-clock case from reset

* The first internal clock reader counted the external sample
  as the queue push. The D2 trace disagrees. The pad is sampled
  at 53, the capture marker rises at 54 and the push is at 55,
  because the input passes through both synchronizers. Retain
  the raw trace. Compare the queue word directly to the input
  two clocks earlier in the new reader. Cross-check on C2.
* The real circuit from reset hits the upper bound. At 297 it
  pushes 0xE001. The store takes it at 299. At 300 a page read
  uses the memory port while the next sample arrives. At 301
  the store writes 0xE001 to address 102. Four clocks from
  push to write make six from pad to write.

### 17:35 UTC · Measured under traffic

* D2 passed formal, examples and device jobs. The interface
  job passed the edge and socket checks, all nine board cases
  and all 15 original memory cases. Its extra recovery test
  used the older Python callback. That callback has no
  `__qualname__` and the simulator could not start it. The
  named wrapper change in `f46e7f9` already covers this route.
  Run the full interface job again with that change and include
  C2. The new workflow passed the static checker.
* Both variants passed the separate step proofs for recorder
  and player. The first waveform reader looked for time 1. The
  one-step solver traces use times 0 and 2, the two-step ones
  0, 2 and 3. The corrected reader also checks the initial
  slot and forced input values. For the D2 reset run the first
  audit stopped at the wrong push timestamp as expected. The
  corrected audit of the original pins found 320 pops at one
  clock and 160 at two. Of the 480 writes, 315 took two
  clocks, 160 took three and 5 took four.
* C2 [pin sweep](../experiments/design3/fair/traffic/loaded-c2.json)
  passed all 52,870 clocks, 2,902 SPI writes and 51 groups of
  four simultaneous requests. Worst times in clocks for FIFO
  writes every 16, 12, 8 and 10 clocks were 423, 397, 423 and
  440. At one sample per half outside the interface limits,
  the last marker implied release after 528 clocks. With the
  host silent the last release was at 396.
* **Rank before building.** The 12-clock burst lost only one
  clock over a four-way handoff. Find out if that can be
  guaranteed, even with skipped writes. A proof at the arbiter
  costs no gates. Next, show a useful burst with no thrown-away
  data, at a cost of one of the four machines listening to a
  FIFO. Prefer this result to a longer overflow run.

### 17:43 UTC · Check the reference points again

* The remote tag resolves to `773f7fb7`, with the same logic
  as our starting point. The six physical comparison files
  still match. Main advanced to `6034bc5c`. Its source tree is
  unchanged. The new software, board and pin checks disconnect
  the host and use a 40 MHz clock. Import them unchanged into
  disposable trees. The comparison reader now uses this commit.
  Its 26 tests pass.
* D2 held-out replay failed at the old summary reader. The
  independent reader of that same archive found 727 passes and
  six expected outcomes, 916 recorded models and 128,455,369
  clocks. Both its table and the separate 123-device table
  match C2 byte for byte. Keep the successful fresh run with
  the corrected job as a separate requirement. C2's four
  added pin-plan induction jobs passed locally.
* At 17:38 stop both long C++ builds to return 4 GB for timing
  and simulation. Neither had emitted a model after 177m36s
  and 136m52s respectively. CPU times were 42m20s and 17m04s.
  The balanced tree built in 64m13s, 9m35s CPU. First load
  failed the zero-import test. The compiler retained three
  standard file functions from the diagnostic path. Permit
  only those names and trap on every call, without connecting
  a filesystem. The first 12,391 clocks then agreed with two
  native replays. At around 30 CPU seconds to run them this
  needs a faster implementation for a demonstration.

### 17:51 UTC · Keep the data too

* C2 proved fixed-phase service with seven witnesses. Removing
  the slot restriction produced a counterexample. D2 ran
  [the complete 512-byte test](../experiments/design3/fair/traffic/bridge-d2.json)
  through its package. All four byte streams arrived, even
  under priority order where the third page client got no
  service. Aligned and gapped host bursts each cost one
  page-issue slot. Stretching every byte by just one clock
  cost 510. The new audit decodes the setup, burst and output
  wires separately. Its first version wrongly required zero
  from the unused second package after reset. That package
  raises its idle serial response at clock 98. Check that
  exact sequence. The original five captures pass.

### 18:04 UTC · First live runs

* D2 matched the fixed-slot result for C2 with the same seven
  witnesses and the same failure off phase. Nine corruptions of
  the burst experiment were rejected. They cover the host,
  marker, output, directions and record lengths. C2 passed all
  seven of main's new model tests.
* The second browser build tried two outputs. BTOR export failed
  on a synchronous read port. The word netlist before clock
  conversion preserved that port and the single falling-edge
  register. It had 5,477 combinational nodes. Packing the bits
  by their actual clock enables gave 326 register groups. The
  freestanding build took 1m41s, 13.7s CPU for compilation.
  Size 87,494 bytes, zero imports. The last warmed block of
  12,391 idle clocks used 53 ms CPU. Stop the slower C++
  checks after two complete round trips and one paired run.
  The slow and fast pairs initially shared a log name. Use
  independent filenames and keep the complete fast result.
* D2 in WebAssembly agreed with both native simulators across
  **129 replays, 427,339 clocks per circuit**. Four additional
  seeds gave 262,144 clocks against native D2, all 128 addresses
  read and written per seed. Each seed's intentional readback
  corruption failed at the selected clock. In the two-chip case,
  six package traces covering 85,980 service clocks matched both
  outputs and the cable. Sixteen fresh transactions checked with
  both native replay circuits.
* **Rank before building.** Keep the freestanding core. First try
  the same toolchain on the small receive port and check its
  outputs against the already tested C++ port. A single build
  with no library imports is easier to reproduce. If the second
  compiler disagrees, retain the two-tool check and investigate
  the difference before using either for new data. No RTL
  change or added chip area.

### 18:11 UTC · Two-chip link without runtime libraries

* The first browser link passed four independent checks of the
  exported CSV and eight native core replays. Flipping DQ0 on
  the first trip changed 41 22 0C to 51 22 0C once. Teaching the
  same mistake changed 00 F1 to 10 F1 three times. Deleting the
  last pulse of a one-byte lesson gave three idle outputs.
* The freestanding [SPI receiver](../experiments/design3/learn/waveforms/port.py)
  compiled to 2,191 bytes. All 655,360 clock responses matched
  the C++ reference, including short selects and glitches. A
  fresh build reproduced the binary. Replaced the SPI model in
  the viewer. The two native comparisons again matched six
  full runs and 16 new messages.
* The [pin-level cable](../experiments/design3/live/package) passed
  on C2 and D2. All five trial traces and all five stimuli match.
  Total 23,950 clocks on each pair. D2 took 106m27s elapsed and
  11m57s CPU.
* **Rank before the next audit.** First, make it hard to mistake
  one successful route for a qualified chip. Bind original
  replay, formal, emulator, board and pin evidence to a single
  staged source before joining three layouts. Check the
  intentional negative cases too. This costs no gates.
  Second, make the checks runnable from a fresh checkout
  without a collection of private paths. Defer additional
  interactive examples until the comparison is reproducible.

### 18:20 UTC · Check the output at the pins

* [D2](../experiments/design3/fair/traffic/loaded-d2.json) completed the
  same four-state FIFO and page test as C2. The input hash, every
  marker and the output hash agree across 52,870 clocks and 2,902 SPI
  writes. The D2 gate replay is separate and still running.
* The regenerated [viewer](../experiments/design3/viewer/mimic.html)
  passed 102 fixture tests. Checked the displays at different window
  sizes, ran all four live controls and downloaded 15 distinct pin
  recordings. Both native simulators reproduced every recording.
  The documentation suite passed all 231 checks.
* First trial of the combined evidence reader passed 44 tests and read
  six D2 archives successfully. The earlier incomplete runs failed as
  intended, including a missing receipt for the pin tests. New runs
  belong in separate directories. Do not copy a good result over
  the failed one.

### 18:25 UTC · Two ordinary D2 layouts

* [51%](../experiments/design3/layout/evidence/d2-51.json) is a
  different placement from 50%. 44,270 cells, 647,097 µm², 3,285,022 µm
  of wire, +1.031273 ns setup and +0.184668 ns hold. Supply drops
  0.243227/0.165702 mV. 115,234 memory markers. All six original
  collection checks returned zero. These are the minima over three
  corners before any additional hold repair. The independent final
  checks still have to pass.
* [Four writers](../experiments/design3/merge) exercise the instant
  two high-priority sticky writes withdraw together. The low-priority
  data and directions must both be fresh. On C2 and D2 the proof from
  the four writer ports passed 17 assertions for flip-flops and 19
  for behavioral latches with no assumptions on the inputs. All 16
  edits per storage choice were detected twice. All seven 246-clock
  uncut trials and four fault controls agreed. C2 also completed
  30,132 clean package clocks. The proof does not establish which
  masks a physical reference machine generates.
* The [delay replay](../experiments/design3/timed/attempts.md)
  wrapper passed 28 scratch tests with tool substitutes, including
  interrupted runs. Its archive reader passed 35 fixture checks.
  Diagnostic traces and regenerated delay files now survive a failed
  check. A substituted saved delay file fails the digest comparison.
* **Rank the next work.** First run hold repair at all completed D2
  placements, using the shortest paths from each placement separately.
  Then use the successful set with the best minimum hold for the
  full suite. The extra delay cells cost area and can cost setup or
  even hold at the SRAM. In parallel, derive the expected numbers
  of delay paths, wire delays and warnings independently from the
  cell library and routed netlist. That costs no gates. The control
  forecast matches 94,516 paths, 97,358 wires and 60,367 warnings.
  Check the new counts against actual simulator annotations.

### 18:27 UTC · Reopen the raw checks

* The C2 supplement passed all four pin-plan proofs. The four tests
  with pinned decoders passed in 258.71 s, 108,557 clocks. The reader
  first rejected the extra human-readable duration that pytest adds
  after a minute. Kept the exact counts, recorded TSV and success
  checks. Recognize both duration formats and reject extra output,
  duplicated logs and changed clock totals. All 37 tests for this
  reader passed. Six groups on each chip now pass the readback.
  Both repeat files have digest `f13a4015b982da92` (prefix).
* On the last push, the separate documentation, software verification
  and package workflows for the ordinary branch checkout passed. Its
  generic GDS workflow was cancelled. None of those jobs builds a
  staged C2 or D2 layout. The separate experiment jobs are still
  needed.
* **Rank before archiving.** Keep a short list of raw evidence by
  exact run, archive ID, revision and digest so a fresh checkout can
  reassemble each result. The list of passes must exclude all earlier
  incomplete versions, even when they share a name. Next, repeat
  the read using just the pinned downloads in a clean directory.
  Cost is download and disk space only.
* Repeated the read of twelve original archives in a clean directory
  using the [first manifest](../experiments/design3/checks/evidence/archives.json).
  The reassembled summaries match both earlier reads byte for byte.
  All 20 archive tests passed, including rejection of a changed ZIP
  digest and two artifacts targeting the same output. The four remaining
  digital groups for each circuit still need passing receipts.

### 18:32 UTC · Rank a second off-mode proof

1. Compare the starting chip with C2 and D2 at the ports of the
   **actual** clock gates and configuration latches as well as at
   every other register, memory command and output. The current
   frame-by-frame proof uses a flip-flop implementation plus the
   sequencer and generic latch proofs. A mismatched latch enable or
   inverted input in only the fabrication build might evade it. Cut
   the real cells out only after pairing actual instances and routing
   every data and control input to the comparison. Check every gated
   register belongs to the same clock. The digital proof must not
   depend on the sampled schedule, a friendly host or a program.
   Cost is formal runs and zero gates.
2. Deliberately perturb a latch, a gate and a domain attachment.
   The first two must make the combinational assertion fail. The
   last should fail the clock check before solving. Keep layout
   delays a separate experiment. This check cannot establish safe
   analog behaviour or equivalence of two different cell types.

### 18:41 UTC · Verify the paths and budget a backup placement

* The new comparison, digital evidence and layout readers passed
  323 checks together before the additional archive tests. A fresh
  compilation reproduced the D2 viewer binary, packed image and
  four random trials byte for byte. All 129 recordings matched the
  earlier dual-simulator comparison, 427,339 clocks.
* [Slow timing preparation](../experiments/design3/timed) from the
  new D2 50% extraction step matched 101,852 wires and 98,856 cell
  pairs before adapting the memory model, 98,841 pairs after.
  The expected counts of conditional alternatives and digital timing
  check blocks were 58,205 and 5,766. The independent count and the
  generated input agree. The delay file includes a new date. This
  was a preparation check on the timing step output. Simulation and
  comparison with the final directory are separate.
* A quick inspection attempted to read the parent JSON while Yosys
  was still writing it and stopped on a truncated string. Reading
  after extraction showed 2,455 flip-flops, 2,963 latches and 40
  clock gates. Clean extraction of both cores took 8m16s. The
  generic cut would have lost the individual clock domains. Record
  the clock source of each bit before that cut.
* The longest D2 route is near the 337-minute limit. Prepared
  diagnostic reading of the timing state and its own cell, area
  and wire counts even if the launcher cannot record the end time
  or exit status. All 12 tests passed. Such a record cannot
  establish a completed route.
* **Rank the fallback before building.** First complete repair on
  every successful D2 route, and compare against the parallel C2
  choices. If a density is lost, try a 52% start. Its geometry
  changes congestion and path lengths. It also risks another
  expensive routing repair. A second request below the minimum
  density could silently reuse the same 48% start. Count only
  distinct completed placements. Never credit a repair on data
  that did not reach its final views.

### 18:47 UTC · D2 lost a placement

* The [40% request](../experiments/design3/layout/evidence/d2-40.json)
  stopped in routing repair at the 337-minute limit. The log ends in
  the 53rd stubborn-tile iteration with three violations. All six
  collection checks failed. The last earlier estimate shows 44,226
  standard cells and 646,425 µm², with typical slacks +4.904510 and
  +0.523246 ns. These are pre-route estimates. There is no extracted
  timing and no final database. Drop this input from hold repair.
  Use the ranked 52% geometry as a fifth D2 attempt after 40%,
  49% and the two completed 50% and 51% placements. The 49% run
  still has to finish before it can supply its own repair input.
* [C2 loaded SPI](../experiments/design3/fair/traffic) completed. A
  first byte comparison used an early D2 report that had no input
  digests and stopped the wrapper. Verified that those five fields
  account for all differences. Against the saved D2 report all
  five traces match including those hashes, 212,172 clocks. The
  C2 checker caught the same nine changed traces. Resumed the
  separate six-case programmable link test with the matching pair.
* The new domain checks passed all 17 synthetic cases. The D2 cell
  proof is running. Captured compiler diagnostics separately from
  the delay simulation. All 28 timing wrapper controls passed again.

### 18:48 UTC · Two distinct backup geometries

The D2 placement log at lines 180–182 says the 40% request was
automatically raised to **49%**. C2 had used 48%. The 49% request
already running could see the very same congestion. Prefer 52% next,
then 53% for its independent placement. Each costs a full route.
Launch both and start repair only for the two completed D2 inputs.
Reconsider 49% once the final database and timing are available.
The two board reruns use the named recovery callback tested locally.

### 18:53 UTC · A second chip as a flight recorder, ranked before building

* Pushed `de9cfd8` and verified all six requested jobs in
  [the new run](https://github.com/Tor1121/mimic/actions/runs/51140592160).
  The earlier C2 link launcher was restarted after correcting the
  comparison file. All six complete two-chip trials now reproduce
  [the D2 record](../experiments/design3/learn/waveforms/link.json).
  Each runs 55,580 clocks. The separate four-state clean trial is
  still in progress.
* **First.** Let a second chip recover the whole USB-to-Ethernet
  exchange *after* it is over. Listen to just D−, D+ and one
  Ethernet level. No trigger or data sent by the host after arming.
  A judge could start the exchange after an unknown delay, then
  decode the report independently from the second chip's SRAM.
  The old queue recorder gets 380 three-bit samples after the
  trigger. The old store analyser has history but samples once
  every five clocks. Aim for **5,120 three-bit samples including
  history with no missing 48 MHz edge**, even across ring wraps.
  Two machines acquire and pack, a third detects the end of the burst.
  Budget the whole 1,024-word SRAM and one FIFO link, no new gates.
  A single skipped sample, displaced wrap or discrepancy with
  the source waveform rejects it.
* **Second.** Prove lossless acquisition independent of the number
  of wraps and data values. Then put both package instances on
  the same clock with a cable delay, read the second over SPI
  after it freezes, and recover the exchange without simulator
  internals. Deliberately change one wire. The receiver should
  find the damage without knowing the transmitted report.
* **Third.** Four arbitrary probes need four clocks per halfword.
  The first schedule has no spare instruction for a trigger and
  wrap at that rate. Prefer a continuous three-wire recording
  covering two complete protocols to a wider capture with a gap.

### 19:00 UTC · First ring captures and independent timing

* The [common rerun on D2](https://github.com/Tor1121/mimic/actions/runs/51054846520)
  finished. Archive 17571298512 passed the raw reader. The five
  capture errors are gone. **2,820 passed, 32 expected failures**,
  7,116 replayed chips, 105,554,445 clocks, 43 exclusions as before.
  The separate documentation check passed 231 tests and rechecked
  all 101 rows of the survey.
* Recomputed D2 at 50% from saved views and extracted capacitances
  and resistances. The six slacks matched the original run exactly
  at all three corners. Slow +0.910031/+1.031265 ns, typical
  +4.603737/+0.485884 ns, fast +5.223949/+0.177998 ns. No violations.
  Delay file hashes differ from the originals. Keep the regenerated
  files as separate evidence. The independent slow simulation uses
  the very same bytes as this rerun. It has started loading delays.
* The first [recorder](../experiments/design3/scope/record.pio)
  in the D2 model sampled random inputs on every edge. With an
  edge on clock 5,689 the stored window was exactly [578, 5698),
  next word 116. Freeze drains the input queue to avoid reporting
  a false overflow while the host is away. The second run used
  real output from the relay model after 7,109 idle clocks. Recovered
  all **5,120** samples at [5388, 10508), next word 54. The separate
  [decoder](../experiments/design3/scope/decode.py) recovered
  `010fffffff000ba0` from each protocol without access to either
  model. ACK [2304, 2376) overlapped the frame [2311, 5076) by
  65 clocks. The positive wire alone cannot check the complement.
  These captures use only the original instruction set and store.
  Test them on both earlier designs too.

### 19:04 UTC · Rank a third direction while the queues drain

* **First.** Carry an unpredictable network payload across a USB
  connection that starts at address zero, then transmit a newly
  generated network frame. Let a judge choose the bytes only after
  configuration. Enumerate two chips at 48 MHz. Cost two packages,
  the receive store and an explicit controller setup step on the
  device at the transition. Test an invalid datagram with correct
  frame check, a lost ACK and the 48,000-clock cadence. Prefer this
  over a preconfigured USB exchange if the handoff fits.
* **Second.** If handoff misses its slot, isolate it and test
  free-running chips after preconfiguration. This would still
  test report and retry behaviour with no host during the exchange.
* **Third.** Export unified packet traces if useful. They let
  another reader check the captures but add no hardware behaviour.
* The decision already required a complete 12-suite manifest.
  Found that the physical command used alone allowed a shorter
  self-consistent plan, e.g. removing both timed corners everywhere.
  Bound the public certification, assessment and page paths to
  the whole list too. Keep partial grades for experiments.

### 19:10 UTC · Three layouts for the full check

* The second common result, C2 archive 17581813223 from the same run,
  passed the raw reader with the same case counts, clocks and replay
  table hash as D2. Stored both lists of checksums. The older C2 links
  job ran only the repeated report, which passed. The reader rejected
  it for omitting the single report, confirming the same import
  collision already corrected for the next run. No test edits.
* A total of 121 plan, assessment, selection and comparison checks
  passed including 14 new requirements for the public readers.
  Rebuilt the C2 viewer as well as D2. The C2 module occupies 51,900
  base64 bytes. The native comparison passed.
* [Recorder replay](../experiments/design3/scope/replay.json)
  passed directly on main, candidate-A, C2 and D2 without a
  receiver model. Each ran 37 trials, 896,969 clocks, 189,440
  stored samples checked, all 14 pin bases, every trigger phase,
  the last and first words on a wrap, up to 64 laps. One wrong
  expected bit and one changed wire clock both failed a store read
  as intended. A rising edge left 3 to 13 further samples. Started
  the unbounded acquisition proof with arbitrary probe values.
* With jobs over five hours in queue, start the whole check now on
  one circuit with three already measured placements. C2 at 48, 49,
  50% initial density (requested 40, 49, 50%). Its weakest measured
  setup and hold are +1.042794 and +0.184763 ns. All three meet
  the numerical floor. Choose them ahead of 51% for both margins.
  These are exploratory until the complete checks pass. Hold
  improvements and the remaining D2 placements continue in parallel.
  Verified all fifteen parent archives exist and checked the revised
  matrix with actionlint.

### 19:19 UTC · Both packages and a new way to get the fourth wire

* Pushed [the C2 check](https://github.com/Tor1121/mimic/actions/runs/51145561890)
  from `d92ecf6`. All 36 requested jobs were present. The first
  D2 sample-to-store induction passed. Coverage and program damage
  checks are running. Rechecked main, the tag and both reference
  branches read-only. They still point to the recorded objects.
* [Two complete D2 packages](../experiments/design3/scope/pair.json)
  on one 48 MHz clock, with 2,500 ps delay to the listener. No
  register taps. In each run 80,176 setup clocks, 17,123 more
  before the challenge, 365,403 clocks including full SPI readback.
  Next word 10. Every recorded clock matched, starting 1,729
  before the request. Both decoders recovered `7fc3ff018000a601`.
  ACK overlapped the frame for 66 clocks. The first model sketch
  compared post-edge outputs and pre-edge inputs, so do not use
  its 65 for an aligned package measurement. The package test
  deliberately inverted the positive wire for one whole Manchester
  bit at [2575, 2580). Cell widths still passed. FCS rejected it.
* **First.** A new approach to the fourth probe. A judge could
  now short the unobserved negative probe high for one clock and
  the three-wire recorder would miss it. Capture both pairs for
  **4,096 consecutive clocks**, including history. The earlier
  counter needed at least nine instructions per two writes. Move
  address generation to the other two machines. Feed back five
  low address wires, use a cyclic Gray code on five IRQ flags for
  the high bits and one fixed flag for addressed write. That leaves
  four instructions per four samples including the stop check.
  Cost all four machines, five short jumpers and the whole store.
  Test raw wrap positions and wire timing at the packages before
  claiming an advantage. This is a program, with zero layout cost.
* **Second.** If collecting two pairs is feasible, demonstrate
  exactly what a single-probe analysis cannot see. Invert only the
  negative line for one clock, then separately change an entire
  bit coherently. Require different diagnoses without sender data.
* **Third.** Retain the simpler three-wire version for long history,
  fewer pins and the single-clock edge trigger. Prefer its direct
  probes to driving any part of an address through host SPI pins.

### 19:25 UTC · Four inputs at one clock per sample

* The C2 three-wire package runs reproduce the D2 receipt exactly.
  Repeated the original D2 model example on D2 packages with the
  same 7,109 clocks and report. Both copies of `010fffffff000ba0`
  survived and the aligned overlap was 66 clocks. The earlier 65
  arose from mixing before-edge and after-edge values.
* The [four-wire program](../experiments/design3/scope/quad.pio)
  uses 1, 9, 18 and 32 words. A first model run stored random
  levels at every clock of [4618, 8714), in order after more than
  two full laps. The first package command came before the compiler
  had linked the new harness. It produced a stimulus but could not
  open its executable. Requiring an executable before starting a
  fresh output directory fixed the launcher.
* First D2 package capture with **both** pairs. The 4,096 samples
  match exactly. Cursor 20, from 679 clocks before the request.
  The captured ACK [1251, 1323) overlaps the 576-bit transmission
  [1257, 4022) by 66 clocks. The last positive pulse ends at 4036.
  These clock numbers are relative to the frozen window. Three-wire
  capture has more history and five fewer feedback wires. The
  Ethernet input levels here are driven digital levels resolved
  low at idle. Both versions still need external bias and physical
  line interfaces on a board.
* Next prioritize proving that the extra address and trigger
  logic is safe for every bank and phase. Then let a judge try
  wire faults and varying request times in an offline browser.
  Budget one extra viewer panel and two instances of the existing
  compiled core. Compare every browser capture to native replay
  and the complete package evidence.

### 19:42 UTC · Real RP2040 result and revised ranking, before building

* Preserve [the two original captures](../experiments/design3/pico/measured/2026-12-22)
  as bytes. `raw.txt` is 14,160 bytes (CRLF) and the second file 4,457
  (LF). The comparison target for the probes is d92ecf66. The write to
  SM0_INSTR releases the counter **one clock after** IRQ_FORCE in 16/16
  rounds. Main and C2 have the observed timing. The direct issue
  hypothesis in D1/D2 is false for this test.
* Stop new D2 routes. GitHub accepted a cancellation of run 51140592160
  and then reported **cancelled** for both queued 52 and 53 and both
  reserve jobs. The interface checks shared that run and have to be
  submitted separately. All C2 layouts and checks continue.
* **1 · E1 on C2.** A judge can play a program that gives up a bus
  with MOV PINS, reads FIFO words with nonzero spare bits, or mixes
  injected words, EXEC children, IRQ waits and delays. Start from
  4554bf95. Keep the single next-clock issue slot. The cost to try
  is one MOV selector, one stored child stall and one 3-bit IRQ number
  per machine, enables for delay and the slot, and a block option.
  Test against the data and prove C2 unchanged with that option off.
* **2 · Reserved words.** One independent strap bit and two small
  decode inhibits let a loader request the observed RP2040 treatment
  of MOV PINDIRS and WAIT JMPPIN. With this bit clear the existing
  direction extension must remain independent of INLINE_OUT_EN.
  Preserve the explicit PEEK extension.
* **3 · Restart.** The two-PC control establishes odd parity only.
  Price a suppressed issue separately and design a longer-period
  measurement before committing the chip to an exact latency.
* Earlier capture work reached an exact offline reproduction of the
  four-probe package trace in two compiled cores. The first uploader
  found a name collision in the two different `decode.py` modules.
  Sharing only the model's clock recorder fixed that dependency.
  All four native replays accepted all three uploads. The live run
  matches SHA-256 08dc1724… over all 4,096 samples, the position of
  both checksums and the 66 clocks of overlap. The new measurements
  take priority over building the display.

### 19:48 UTC · E1 first match and launch

* E1 v1 staged and linted. Its model reproduced 62/62 interruption
  observations, 50/50 interactions, 105/106 basic rows and 287/289
  edges. The three differences here are side7, small-6 and small-7,
  which select counts above five. No attempt to infer a general
  over-range circuit from those few words. A second interpreter that
  only saw the stimulus agrees on all 62 plus the 30 branch rows.
* Before submitting a job, checking the inherited fault locations
  caught shifted line numbers. The first attempt to preserve them
  missed one at line 361. A second retained all 17 sites checked in
  the instruction decoder and pin paths, with identical Verilog
  tokens and the same model. Trimming patch context whitespace first
  left an extra blank line at EOF. Four lines of context preserve clean
  whitespace and the exact same tree on restaging. No test changed.
* [E1](../experiments/design3/measured) staged tree
  `7b1f0c7a9351f63507c05f35999b32d04a915a90`, src
  `7239f6f45000627f9e97f9d0e987a4254d120329`. The incremental state
  budget is 18 bits (2 block controls, 4 × 3 IRQ bits and 4 blocked
  flags). Bit 5 reads zero. Bits 6 and 7 are separately switchable.
  Launch 49, 50, 51 and 52 with the original placer. Requeue the
  two interface-only checks lost to the D2 cancellation. The
  101-row instruction and program-limit audit still passes.

### 20:08 UTC · Direct replay of both Pico W files

* The four staged cores completed 32 native replays, 285,232 clocks
  altogether. Of 623 observations main matched 461, C2 536, D2 530
  and E1 **618**. The last figure includes 62/62 interruptions,
  50/50 interaction rows and 72/72 feedback rows. E1 preserves C2's
  measured issue time. All four rows distinguishing C2 from the
  direct-issue design also agree with C2. Keep that timing.
* E1 differs at `side7`, `small-6`, `small-7` and the two running
  restart probes. Three use unsupported side-set counts. The two
  restarts need the host. Suppressing just PC increment would leave
  side effects such as a FIFO pop. Estimate a complete issue inhibit
  without assuming the two-address test has measured an exact count.
  A longer-loop and X-counter probe is ready for a separate board run.
* New [selector and FIFO test](../experiments/design3/measured/writes.py).
  Compare E1's bus and pad trace with 64 and 0 in the new field.
  Per mode, 512 level/direction cases cover four operations, both
  enable values, both side-set values and every enable selector.
  Ordinary and PEEK control cases each exercise 32 FIFO encodings.
  Both off controls agree exactly with C2. Removing only the activation
  from the on tests uncovers a difference in both suites.
* [Isolated SM mapping](../experiments/design3/measured/maps.json)
  grows from 58,209.1650 to 59,478.0354 µm², 262 to 266 flip-flops.
  Minimum setup +9.714163 to +9.681300 ns, hold +0.039985 to
  +0.037636 ns before clock tree and routing. Running a separate map
  for each behaviour to distinguish decode costs from state bits.
  [Four E1 layouts and two interface runs](https://github.com/Tor1121/mimic/actions/runs/51153640081)
  queued. C2 continues. Start a local E1 WebAssembly build so the
  capture display can exercise the new core on fresh input.

### 20:13 UTC · Full C2 transition comparison

* [The off-mode proof](../experiments/design3/measured/c2-off.json)
  passes with zero and one fills. All 5,608 shared state bits, every
  output, the instruction decisions and all 94 storage command bits
  agree. All original options including the page policy can change.
  The 16 new local state bits are arbitrary. The only host restriction
  is never selecting either new option. Each run also demonstrates a
  legal input and one real activation of each option.
* Send the E1 ten-part digital check, including the new random
  interruption test in both storage models. Keep the ordinary tests
  unchanged. The new D2 held-out receipt separately confirms the
  repaired result reader on 733 program tests (727 passes, six expected
  failures), 916 models, 128,455,369 clocks and no excluded models.
  Verified all 15 digital archives collected so far against their ZIP
  hashes. Only E1 and C2 remain candidates for the new circuit.

### 20:19 UTC · Cross-checks and next display choices

* The FF implementation and E1 model agreed on every edge of 10,222
  clocks in [the new lockstep test](../experiments/design3/measured/measured_lockstep.py).
  It reached all 128 legal combinations of the options. The trace
  includes 1,707 machine-clocks of forces over a pending IRQ wait,
  1,339 over a delay and eight observed blocked non-forced children.
  Start the latch version. [E1 digital checks](https://github.com/Tor1121/mimic/actions/runs/51158753845)
  are queued. For the separate SM proof, a joint SAT query was still
  running after 18 minutes. A second approach separated eight
  reachability checks from an independent bit-vector solver. Those
  checks all reached the requested combinations.
* The first compiled recorder rerun matched the four saved package
  recordings and both controls. Sixteen exchanges include 5,160 and
  65,535 clocks of quiet, both cable faults on three and four probes
  and 14 additional rejections. One wire flipped for one clock
  escapes the three-probe check. The fourth probe catches it even
  when FCS still checks. Test the new display in the browser before
  publishing it.
* **1 · Expose the E1 MOV fix in Write PIO.** Make the same two
  programs either finish a six-wire exchange or block the receiver
  by changing one control bit. Use a hidden zero bit in a MOV PINS
  source to release a shared pin. Cost is a choice in an existing
  example and one replacement instruction. No more gates. Compare
  both settings directly to RTL with a third control that drives
  the hidden bit high.
* **2 · Parked pin test.** In the merge experiment two driven pins
  keep complementary levels after the last instruction. No sampling
  instrument is needed to distinguish them. Both options gave the
  expected output at clock 235 and thereafter. Reuse those records
  and the simple viewing instructions for the static case.

### 20:26 UTC · A watchdog interaction, and an E2 candidate

* [All 944 observations](../experiments/design3/pico/measured) now
  have [per-row evidence](../experiments/design3/pico/measured/rows.tsv).
  For 300 early programs the equality is inferred from the published
  comparison. Excluding them leaves 644. Of those, main matched 480,
  C2 557, D2 551 and E1 639. For these PIO cases, supported programs
  running unattended can encounter 70, 3, 3 and 0 of the respective
  mismatches. The [independent interruption model](../experiments/design3/interruption)
  and the probe for the unresolved cases use separate inputs.
* **1 · E2, cancel the abandoned delay on watchdog redirect.**
  Independent review found an interaction outside the Pico cases.
  With E1's bit 6 on, a machine reaches the recovery PC at t1 after
  IRQ WAIT 4 [31] and an exact one-tick watchdog. The first instruction
  in the handler drives a pin at t33. With [0] it drives at t2. A
  judge could see the handler act immediately after redirection with
  either delay. Add a conditional clear to the five delay bits per
  machine, zero extra state. Include forced stalls and preserve the
  delay on ordinary release. Keep E1 and C2 intact and compare all
  three. Measure it separately before choosing any new route.
* **2 · Widths 6 and 7.** Offsetting the side-set base by the excess
  width could explain all three observations. Leaving low bits alone
  or forcing those bits high can produce exactly the same data in
  these tests. The optional D3Y test resets the previous value to
  both extremes before testing the field. Defer a gate change pending
  discrimination. Valid counts keep their original mapping.
* SM0's complete symbolic two-edge test passed with Bitwuzla, including
  both edges with unconstrained initial machine state. Forcing MOV
  always enabled made it fail. Run all four machines and ten edits.
* First browser build reused the existing waveform element ID, so
  opening Capture timed out. A distinct element name fixed it. Ten
  widths, the four stored sample files, new input, both native
  exports and a changed single wire passed. The E1 image passed
  427,339 clocks and an independent 262,144 clocks of mixed bus and
  pin traffic. The MOV experiment passed 78,248 E1 clocks, 52,158
  C2 clocks and 22 negative controls. Separately, a 55,580-clock
  four-state run verified the previously saved two-chip teaching
  trace, down to the last observed wire.

### 20:31 UTC · Emulator and later controls

* [Seven archive checks](../experiments/design3/pico/measured/test_evidence.py)
  pass, including changed or missing readings, and the comparison
  regenerates byte for byte. The pinned emulator differs from the
  actual Pico on [110 of 229 stopped-machine observations](../experiments/design3/pico/measured/emulator.json).
  It disagreed with the old predictions on only 86. For example,
  emulator MOV and held MOV are 2 and 1, predicted 2 and 2, measured
  1 and 1. The 92 new D3Y questions remain unmeasured. Six rehearsal
  and refusal checks passed on 21,603 digital clocks.
* E2 first failed to stage because a generated source edit broke
  a multiline string. The new edit preserves the line breaks. E2
  stages with [one added RTL line](../experiments/design3/variants/watchdog.patch)
  and matching code for both kinds of timeouts. Tree
  `3cc8aed88d461f8ef0844ea4de1f2a8ecbedbeb4`, source
  `70c7652aded866a2ab3667f1eb054d1de7b8c089`. The redirect is
  conditional on measured mode. All previous trees stay pinned.
* E1's live recorder and native E1 and C2 simulators now agree on
  825,820 clocks per native core, over 16 different captures. Earlier
  native and later live sender inputs remain separate. Hash the
  independent memory readout before comparing it to the package test.

### 20:43 UTC · Eight live and recorded experiments, two clocks for overlap

* Both simulations of the E1 configuration bank passed the new
  10,222-clock lockstep test. Flip-flops and latches covered the
  same 128 mode combinations, 7,753 pending-phase clocks, 1,707
  forced words during that phase, 1,339 during a delay and eight
  stalled child cases. The earlier direct two-edge SAT query on
  machine zero also finished successfully. The independent solver
  reached all eight antecedents on each of the first two machines.
* The [browser test](../experiments/design3/scope/browser.py)
  checked the revised navigation over 320–1,280 pixels, all three
  MOV selections, all four memory captures, edited bytes and exports
  from both live cores. Both native circuits accepted the downloads.
  The earlier interactive tabs also exported 15 distinct
  traces tested against both cores. In the full 129-record series,
  changing the embedded simulator to E1 preserved all 427,339 clocks
  and all recording hashes. The separate MOV trials took 78,248
  E1 clocks and 52,158 C2 clocks. The 22 wrong-upload controls
  failed at their predicted first edges.
* [Decoder checks](../experiments/design3/scope/test_decoder.py)
  passed five groups including repaired outer checksums, an intact
  USB message paired with another valid UDP report and an error
  on the previously invisible fourth wire. The first attempt to
  regenerate the setup used no software import path and stopped on
  import. With the staged E1 software on the path the C2 and E1
  setup file is identical. C2 address induction passed with all
  its witnesses and all three deliberate changes. Stream proof in
  progress. No electrical checks are inferred from digital samples.
* The two-chip cold-start experiment passed 1,545,712 host clocks
  and 1,545,189 peripheral clocks in C2. It includes a driver
  change after configuration. Seven polls return two new reports
  and one retry. The Ethernet output and USB ACK drivers are both
  on for 63 clocks and the visible preamble and ACK overlap by 58.
  The separate one-shot trace in Capture has 66 visible clocks.
  The round trip has 78 jointly driven, 72 visible. Each answer
  depends on both the program and the chosen interval. Rechecked
  all 101 survey classifications after recording the new limits.
* A second watchdog proof now tests just the selected IRQ, holds
  other flags high and distinguishes raw WAIT 1 IRQ4 in the forced
  slot from other possible stalls. The first comparison had allowed
  all flags low on release and any forced stall for that witness.
  The unqualified whole-state comparison is unchanged. The isolated
  E2 machine uses 59,715.9864 µm², 266 flip-flops, +10.091344 ns
  setup and +0.039932 ns hold with ideal clocks. The delay clear
  changed the mapped area by +237.9510 µm² vs E1. This is separate
  from the C2 and E1 route experiments. No new D2 placement.
* D2 vs candidate-A also passed both off-mode proofs retaining
  2,963 physical latches and 40 clock gates. Started the
  corresponding E1 vs C2 comparison, keeping C2 settings live.
  The elaborated PIO_COMPAT bus has a constant-zero bit 5 kept as
  an invariant before optimization. The two modes need two new
  programmable bits.

### 20:49 UTC · What is cheap, before grouping any changes

* A second full-core comparison against the tag passed both
  unspecified fills. The step equates 5,418 shared bits, the SRAM
  commands and all the outputs. Of the extra pre-optimization
  states, 37 are held at reset and 172 are unconstrained. The two
  new mode writes are separately reachable. In parallel, all 318
  replay tests on candidate-A finished. Its answers are identical
  to main over 944 observations. The comparison page now computes
  its board rows independently, omitting 300 inferred results. A
  first raw string comparison counted 16 extra differences. Those
  rows measure relative issue offsets between two calibrated paths
  with different bus spacing. Rechecking the two one-NOP controls
  and subtracting the raw counters reproduces the ledger exactly.
* All nine individual cost experiments and the three corners of
  each map finished. Arbitrary remapping can move a whole path.
  Use the generic gates entering the mapper as an independent
  measure. Enabling ordinary FIFO transfers costs two generic
  gates. Reporting the blocked child costs eight and one flip-flop.
  MOV gating costs 32. The one-issue restart hypothesis would cost
  three gates here, but the measured parity does not select it.
* **First priority for the next cost check.** Remove just the two
  requested optional fixes together and compare with E1. The judge
  would see 32 ordinary FIFO encodings restored and 12 status reads
  corrected. One additional isolated mapping and three brief timing
  runs determine whether the changes share logic. Do not touch
  staged RTL or launch any layouts. **Second priority.** Report the
  larger IRQ polling change separately from the E2 handler fix.
  The first watchdog proof passed for every machine and both fills.
  A stronger release check is running.

### 20:51 UTC · Make the board comparison inspectable

* **1.** An offline table lets the reader find every hidden MOV
  prediction, switch from main to C2 and E1, see the five remaining
  mismatches and separate ordinary program differences from host
  actions, reserved instructions and excess widths. Show each raw
  D3T vector with its calibrated offset. Use the published TSV as
  the only input, include evidence types and permit filtering down
  to the two files. This costs no gates and one local file.
* **2.** A second drawn waveform for the restart test would have
  to assume an exact number of lost issues. Skip it. Preserve both
  restart readings as parity measurements.
* Main still names `6034bc5c`. Both the peeled tag and the
  two-feature branch still name `773f7fb7`. The comparison and
  clock-domain checks pass 77 cases including five deliberately
  damaged board ledgers. The new one-page render fits and shows
  which physical checks are outstanding.

### 21:02 UTC · Count the right clock and the right changes

* The first two-frame monitor passed the instantaneous checks on
  each machine but missed a fault that kept the old sticky write.
  Inspecting the clocked assertions found that the lowered monitor
  first exposes its saved result on step 2, the third frame. Running
  just that frame on the changed circuit failed on the expected
  held-valid assertion. Retire the two-frame result. Require a
  three-frame check from arbitrary machine state and make all four
  sequential controls fail specifically on the third frame. Run
  faults before the clean circuits so an underpowered check is
  visible early. The revised test caught the stale write.
* Removing both optional behaviours and remapping together gave
  a cost of ten generic gates and one flip-flop per machine.
  Relative to the cut, E1 used 394.5186 µm² less cell area and
  gave up 0.308570 ns setup and 0.002222 ns hold before placement.
  The [table checks](../experiments/design3/measured/test_costs.py)
  caught all six damaged copies, including a reversed sign, a
  dropped row and a different limiting corner. Eight checks passed.
* The more specific E2 witness and both fills passed on all four
  machines. The [watchdog sweeps](../experiments/design3/merge/RECOVERY.md)
  checked 1,408 cases per trace over 479,572 accepted clocks in all.
  Clearing only on expiry shortened 620 delayed timeouts. The 768
  successful releases retained the full delay, including 256 exactly
  on the boundary. Both the C2 and E1 off-mode recordings passed
  unchanged on E2. No hosted layout requested for this branch.
* The [offline table](../experiments/design3/measured/readings.html)
  passed at ten widths with no offline errors. Filtering and exporting
  every row reproduced the 944-row ledger byte for byte. C2 held-out
  replay passed 727 tests with six expected failures over 128,455,369
  clocks. The corrected pair tests passed all ten cases apiece on
  C2 and D2. The independent archive index covers eighteen digital
  runs so far.
* At 20:58 UTC two running routes stopped at step 47. Re-reading
  their archive digests gives [D2 at 49](../experiments/design3/layout/evidence/d2-49.json)
  and [D1 at 49 with preserved guides](../experiments/design3/layout/evidence/d1-49-preserve.json).
  Neither has a final tool exit or a timing result. The independent
  guide check passed with 110 protected guides kept, 22 detours,
  29 on the rim and none rejected. Both fair-only jobs (47 and
  48) were cancelled in the queue with no build steps. No new D2
  runs. The four C2 reserves, the 36 C2 checks, the E1 placements
  and both interface controls remained queued at 21:02.
* **First priority.** Recover a matched pair of timing and area
  measurements at an earlier, fully completed step from existing
  archives, including the ordinary design with and without the fair
  selector. Check whether both starts, clock, chip source and
  measurement method match. Zero runner cost. **Second priority.**
  If no pair is available, measure routed copies of the isolated
  store against the same macro placement. A store comparison cannot
  pass a full-chip qualification.

### 21:05 UTC · Try to falsify the interruption rule at the edges

1. Compare the complete schedule of the next tick against a small
   independent model in the machine. Arbitrary legal or unreachable
   initial state makes it possible to stop time exactly as a force
   arrives with no active tick, in the middle of a delay or a flag
   poll. Check the retry word as well as the status bit. Test every
   machine on E1 and on E2, including the one intentional change in
   timeout handling. Price is local solver time only. Require an
   altered idle write, countdown, release, retry or issue decision
   to fail. The first ten deliberate changes already failed on E1,
   but none deleted the wait on entry to the slot while idle.
2. A longer stream of pseudorandom forced writes would sample only
   a small fraction of the phase and delay combinations. Keep the
   existing pin replays to demonstrate reachable operation and use
   the independent next-state check to cover the remaining cases.

### 21:10 UTC · Reuse the original placement records

* The source tree for the recorded 46% control in run 50691903293
  is exactly the tagged hardware. The archived log and the fair-only
  log both report 0.4600 for the first placement at a 40% request.
  Both have the preliminary timing file from step 47. The original
  ZIP contains 505,510,487 bytes. The two direct downloads stopped
  on a 403 at the archive host. The other transport has a 32 MiB
  transfer limit. No metrics obtained from this control yet.
* **Next.** Ask one short read-only job to verify the original ZIP
  digest, save the intermediate reports from it and return their
  checksums. Five local controls passed, including rejection of
  a missing step, a second copy and a different archive. Extracting
  this data needs no synthesis and no layout. Comparing the preliminary
  pass to a final repaired route would give a misleading answer.
* The [link timeline](../experiments/design3/bridge/timeline.html)
  shows when USB is active on its own, when both transmitters are
  active and when only the network frame is advancing. The new
  version passed six widths in a local browser with no network
  requests and all labels visible. The first lost ACK forces a USB
  replay with no second copy of the corresponding network frame.

### 21:14 UTC · Plan to check more of the extracted timing

* **1.** Investigate indexing the names of the elaborated modules
  in a private copy of the simulation delay reader. At 21:13 the
  reference process had reached 22,328 of about 102,000 wire entries
  after 1,863 CPU seconds in this shared machine. The loader walks
  the scope to find an instance repeatedly. In a flat chip the
  number of comparisons grows with netlist size for every lookup.
  The judge would get a direct check of the delayed traces within
  a shorter run time. This costs no cells. Keep all circuits, benches,
  inputs, SDF text, path operations and existing test launchers
  intact. Compare the output against the unmodified loader before
  using this as an additional result. Keep the standard jobs running.
* **2.** Avoid simplifying wires or replacing extracted delays with
  single representative values. They would no longer test this
  routing. Changing the clock rate would also defeat the comparison.
  No new layouts proposed. New local tool work is secondary to the
  pending placement and proof results.
* The [C2 data stream proof](../experiments/design3/scope/evidence/c2-stream.json)
  finished. Its three controls changed the stride, the address
  sequence and the trigger cursor. All failed the expected property.
  The separate E2 run matched E1 on the 318 board tests in 352
  machine instances over 156,669 clocks with the watchdog disabled.
  Turning it on in a control exposed the intentional difference on
  clock 30. No new board reading is inferred.

### 21:18–21:30 UTC · Clock inputs and next-state tests

* The [latch and clock gate equivalence check](../experiments/design3/cells/e1.json)
  finished both fills on E1 against C2. All 2,645 common flip-flops,
  2,963 latches, 40 gate enables and 94 SRAM controls agreed.
  Swapping whole clock banks failed the structural check. Crossing
  one data input, one latch enable or one clock enable each produced
  a counterexample on both fills. The domain and cost checks passed
  all 26 tests. C2 against the tagged design has one fill left.
* [All four machines](../experiments/design3/measured/properties.json)
  passed three frames from arbitrary state. Eight required cases per
  machine were possible. All ten deliberately changed machines
  failed. Two frames had missed the effect of a retained write that
  should have been withdrawn. Including the subsequent issue makes
  it visible at the interface.
* The [control comparison](../experiments/design3/fair/check_before_repair.py)
  passed three groups of tests with nine damaged inputs. Only typical
  timing is comparable at step 46. The other corners can still show
  results from an earlier step. Two C2 reserve placements started
  while the other two, all four E1 placements and the extra control
  reports were still waiting.
* The private delay reader compiled from the pinned source. For
  four and 521 pairs of cells the original, rebuilt and indexed
  loaders gave identical traces and path reports at both minimum
  and maximum delay. All 2,100 transitions had the time calculated
  from their two cell arcs and connecting wire. Each deliberate wire
  change was caught. Started a local comparison with the existing
  D2 50% slow image. This uses a completed route and creates no
  placement or qualification result.

### 21:34–21:38 UTC · New fabrication baseline, ranked before building

All layout timing above this point is **LibreLane 3.1.0rc1,
historical**. Single-unit maps and simulations are separate experiments.
The running container reported 3.1.0rc1. The new baseline is **3.1.0.dev4**.
The newer power-grid checker can produce false positives PSM-0043
and PSM-0069. Use the original SRAM LEF in every dev4 step. Leave
the grid, stripe extension, voltage-drop report, extraction and LVS on.

1. **Prove the fabrication path first.** One ordinary E1 pilot
   at 49%. Four programmed machines and the SRAM, no design change.
   Use the dev4-selected PDK `89d42ee6` and the pinned Linux image.
   Run ExtendPowerStripes, Mimic.CheckPowerGrid, the routing repair,
   native OpenROAD IR report, native Magic extraction and Netgen
   LVS. Repeat the grid check on the final database. Keep complete
   failure logs. Do not start another layout until these steps pass.
2. **Keep the evidence apart.** Record the tool and process, including
   the LEF hash, before building. Bind those fields through reopening,
   post-route checks and the three-density decision. Test rejection of
   mixed data in addition to reading historical results. Costs one
   new set of layouts and checks, no new gates. No rc1 result qualifies.
3. **Only after the pilot**, replace the remaining E1 and C2
   placements on dev4. Start a new C2 placement before any hold
   work on it. Never convert an rc1 database. Prefer three strong
   dev4 margins from a single design. Repeat the controls separately
   for an equal comparison.

The four E1 placements in 51153640081 were cancelled in the queue
together with the two interface tests on that run. The pending
automatic rc1 GDS run 51170874384 also shows cancelled. C2 requests
40 and 49 in 51099195898 were running, 50 and 51 waiting. Both
individual cancel requests returned HTTP 404. The published REST
operations cancel a whole run. Doing so now would kill both active
builds. Keep their results separate. The original post-route checks
are on existing hardware. The E1 digital runs remain independent.
The E1 schedule proof passed all four machines. All 232 existing
documentation and README checks completed in the latest local run.

### 21:40–21:49 UTC · Freeze E1, assemble one dev4 pilot

* The third [unaltered Pico capture](../experiments/design3/pico/measured/2026-12-22/pico-2026-12-22-d3y.txt)
  has 3,039 bytes and 92 rows. Both unattended IRQ WAIT probes
  read `35000000`. The first follow-up is to put the lower
  writer on the same pin as the waiting instruction in a two-machine
  program and survey existing uses. The second is to replay and
  tabulate all 92 observations against the previous hypotheses.
  Counts 6 and 7 stay unsupported, with the shift rule recorded as
  an observation. **Freeze E1**, including the instruction issue,
  watchdog and side-set logic. No further hardware trials unless
  a check fails. C2 remains the fallback.
* The REST job cancellation path returned 404 twice. The REST
  specification lists only run-level cancellation. The GraphQL
  schema has no action to cancel an individual workflow job either.
  C2 request 50 started in that same rc1 run by 21:41. Keep all
  timing from this run historical. An automatic rc1 layout on every
  push would also break the single-pilot rule. On this branch the
  independent root circuit now has an explicit control trigger and
  the same dev4 requirement. No tests changed.
* The [kit selection](../experiments/design3/layout/dev4.py) came
  from the dev4 distribution. The registry and four release archive
  digests agree with the fetched files. The raw SRAM LEF at the
  selected revision has SHA-256
  `a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a`.
  The original baseline file happens to be byte-identical. No
  substitutions are allowed in dev4.
* The first E1 preparation at 49% retained hardware tree
  `7239f6f45000627f9e97f9d0e987a4254d120329`.
  Only the layout configuration and grid checker change in the
  build copy. The power-grid Tcl now lets command failures propagate.
  Dev4 calls the LVS reports `lvs.netgen.rpt` and `lvs.netgen.json`.
  Save both. Both workflow files passed actionlint. All 30 local
  staging and rejection tests passed, including deliberate Tcl
  failures on either supply. These are readiness tests. No dev4
  physical pass is claimed here. The first pilot is the only new
  layout in the next push.
* The second C2 latch fill passed against candidate-A. The identical
  three miswirings triggered counterexamples for each fill. The
  old and indexed readers have now traversed a common portion of
  a single existing timing image. The alternate reader resolved
  44,120 modules and 203,661 wire endpoints with no fallback.

### 21:50 UTC · One layout in flight

* Pushed `698cce69`. [Run 51178911703](https://github.com/Tor1121/mimic/actions/runs/51178911703)
  contains the E1 49% pilot and two interface checks that do not
  build layouts. The separate automatic control job skipped the push.
  The pilot is waiting for a runner. Its gate requires an independently
  repeated grid check, both IR rails and the actual LVS output.
* **Next**, read the assembled configuration with the actual dev4
  Python package and inspect the step list and all input paths.
  This requires no placement. Use the selected kit to compare
  the SRAM supply map against its LEF and GDS before results arrive.
  Separately add the third log to the offline explorer. Preserve
  the exact first two file comparison and its previous checks.

### 21:59 UTC · Predictions, staged inputs and verification

* The original `followup.py --read` returned 1 as expected with
  the third untouched log. C2 misses 39 of 92. E1 misses 20, all
  at counts 6 or 7. Keeping the low bits and shifting the available
  side bits toward the top of that field explains all 92. Both
  filling the vacated positions with zeros and filling them with
  ones miss 14. This tests a prediction made before the capture.
  No change to E1. The first main replay took 6,932 clocks.
* The independent two-frame scheduler proof finished on all four
  machines in E1 and the earlier E2 proposal. Each fault-free
  instance also admitted all 12 activity queries. All 13 changes
  per design produced counterexamples on SM0. The
  [receipt](../experiments/design3/measured/schedule.json)
  fixes the input and proof hashes.
* The local configuration reader first stopped with
  `ModuleNotFoundError: No module named 'httpx'`. Installing the missing dependencies in
  an isolated directory let the actual dev4 package register 83
  steps including optional ones. The full load then passed against
  the installed kit from its release manifest. Stripe extension
  and grid are 22–23, repair 49, STA and native IR 61–62,
  native extraction 74, Netgen and LVS check 76–77. All four
  package digests and the extracted SRAM LEF digest passed.
  This did not start another layout.
* The final grid check on a restored route must follow the original
  timing path to its recorded digest. That path can refer to a
  different machine. The initial run still hashes the files directly.
  In the first new test run 37 passed and one tried creating a file twice
  (`FileExistsError`). Corrected only the new test fixture. 38 passed,
  including the stale-path test, missing keys and modified databases.
  No pilot or physical step has failed here.
* The first log comparison with the stock delay reader requested
  more bytes than the ongoing run had written (end of file at
  8,318,976). Limiting the comparison to the written length
  matched through 8,335,360 bytes. This comparison uses a previous
  rc1 route. Keep it separate from layout qualification.

### 22:00–22:06 UTC · Put the pilot first

* Recreated the supply map directly from the installed dev4 SRAM
  LEF and GDS using `macro_supply.py map --verify`. The map matches.
  GDS SHA-256 is `1ed0af3f9cc3a3455f4c0beb08394502a875dda3c54bc03123357e397b26e929`,
  map SHA-256 is `8d644d1cfb7d741ed275dfdbe2d829e9b8fda87b09f1daef857ea626c1bb37b9`.
  This is a check of the macro itself. The pilot must check the placed instance.
* Additional review of the 36 old post-route jobs found the three
  independent grid calls still invoked `Mimic.SRAMCheckPowerGrid`.
  All 36 on [run 51145561890](https://github.com/Tor1121/mimic/actions/runs/51145561890)
  were waiting with zero active jobs. Cancelled that batch as a unit,
  HTTP 202, confirmed 36 cancellations. Use all twelve suites per
  qualifying dev4 route instead. The separate C2 reserve run still had
  three running and one waiting. Neither the archives nor the running
  jobs were changed. The pilot and non-layout digital jobs are queued.
* The available space on this computer is below the size of a single
  image after unpacking. Its Docker engine uses the vfs driver, which
  also needs a full copy to run the image. Leave the current jobs and
  earlier installation intact. Use the pinned remote runner for the
  pilot. Tested restore and independent grid validation with synthetic
  dev4 evidence, including deliberate damage to the archived inputs.
  16 new and 214 existing layout checks passed. This is a test of
  the readers only.
* The [new comparison](../experiments/design3/pico/measured/all.tsv)
  appends all 92 records to the original 944 without changing a byte.
  Its digest is `e3974e39591ed4385e97851fd194a0d8624b9ba6800ca0a5b386d7efd07eb5c6`.
  Five independent circuit replays added 34,666 clocks. The 736
  individually reported observations include 83 supported unattended
  differences on main and the tag, 16 on C2, 16 on D2, zero on E1.
  E1 misses 23 unsupported widths and two host restarts. Its frozen
  circuit matches 690 of the 715 rows in the three supplied files.
* [Two-machine trial](../experiments/design3/merge/irqwait).
  Both auto rows ended at 35000000 on the Pico and E1 in measured
  mode. Legacy repeats side-set, giving 35000001 for levels and
  35000100 for direction. The competing SET at t+5 distinguishes
  them with no further host writes. All eight negative controls
  caught it. The stopped-machine emulator missed 33 of the other 68
  new readings. Also tested the three-frame side monitor, with
  11 activity queries per clean instance. All nine faults were caught.
* First new schedule record test read the main map for E2 and
  raised `KeyError: 'e2'`. Use its actual entry in the price
  experiments. All ten record and cost tests then passed. The new
  combined comparison and the decision logic passed 73 checks.
  The first browser comparison used an ambiguous shell variable
  in the temporary filename. Both exports received the same name,
  correctly failing the old content assertion. Re-run using distinct
  paths. Regeneration of the old page in isolation was byte-exact.

### 22:17 UTC · All three Pico files, original programs and hold preparation

* The two browser checks now passed in separate directories. The
  [combined page](../experiments/design3/measured/pico.html) exported
  the 1,036 observations byte-for-byte, including subsets of 623,
  715 and 92. Tested the IRQ WAIT shortcut for the two unattended
  rows and the separate shift predictions, at widths from 320 to
  1,320 px. The archived interface still reproduces byte-for-byte.
  C2 software on E1 with bits 6 and 7 clear reproduced all 715
  supplied readings in 78,246 clocks. Sixteen offline Pico checks passed.
  All 68 stopped-emulator readings repeated. The 24 SET/CLEAR pairs,
  24 SET/WAIT pairs, 36 machine controls, 16 active host races and 32
  host controls in D3E all agree at the tested alignments.
* For the one-page report the first rendering hid the minus sign on
  the cold corner. Use an ASCII hyphen, verify font coverage and read
  back the rendered text. The historical C2 preview with the actual
  combined ledger fit one landscape A3 page. Require three checked
  dev4 layouts to make a new recommendation. An auxiliary query
  for dev8 metadata from the old manual workflow was stopped before
  saving anything. All 24 new archive and restored-grid tests passed.
* Tested the original hold-preparation file comparison on the dev4
  E1 copy. Exact error: `ValueError: librelane_plugin_mimic.py`.
  Reported before any further layout. That comparison required
  byte equality with the old plugin even though the adapted plugin,
  its Tcl and the config must change. Recreate those three from
  the clean index and compare both copies against that result. Keep
  the original byte comparison for RTL and all other design files.
  This check is outside the pilot.
* Two independent preparations now reproduce the frozen E1 hardware
  tree and every flow fingerprint. A synthetic status enabled a
  file-only inspection. The actual dev4 parser loaded the independent
  resume configuration, including RestoreObstructions at 49 and
  HoldReserve at 50, with native IR, extraction and LVS. No database,
  routing or power tool ran in this check. First test fixture copied
  the index before creating the Git tree (`fatal: not a tree object`,
  7 failed and 6 passed). Next two damaged checkers were rejected
  during fixture construction (`ValueError: Changed checker
  librelane_plugin_mimic.py` and `ValueError: Changed checker
  flow/check_power_grid.tcl`). Recalculate the forged receipt from
  the modified bytes instead. All 13 tests passed including the
  historical delay test.
* The E1 serial bridge compilation ended before the runner wrote
  the first case. Verified the existing binary's inputs and started
  the case separately. The paired simulation passed in 1,542,615
  clocks with 83 USB packets, 82 SPI transactions, 193 writes and
  four reads. The paired run allowed 9,131 clocks of margin between
  switching and the first Ethernet receive. The 119 instruction
  replacements took 31,681 clocks total. Wrong clock and data failed
  at 249, and a wrong MISO bit failed at 328. The independent
  reader rejected eight transcript, three source and ten bus or pin
  changes. See [the run log](../experiments/design3/bridge/attempts.md).
* The [first source survey](../experiments/design3/merge/irqwait/attempts.md)
  covered the official release and 130 repository PIO files. Two
  mandatory side writes occurred in a single-writer transmitter.
  Only the I²C example had an official IRQ WAIT, with its side
  bit disabled. Also audit randomized test programs because a
  shared mapping alone cannot establish coincident writes.

### Ranked work while the pilot waits

1. Keep the first E1 placement first. Check all original artifacts
   on arrival and retain exact tool errors. If the pilot passes,
   replace the other three E1 placements at 50, 51 and 52 percent.
   Then check the C2 fallback on fresh dev4 layouts. Use each run's
   own reports for any hold repair. No circuit edits.
2. Check E1 against the original host-disconnect captures. A judge
   can see exactly which I²C and Ethernet outputs the two programs
   produce with no further SPI traffic. Reuse the compiled E1 core
   and SPI model. One small reader, 425,765 digital clocks and no
   new gates. Keep the direct 40 MHz trace comparison separate from
   the unmodified C2 package run already in progress and from the
   48 MHz demonstration.
3. For the long previously routed rc1 simulation, check the private
   reader against the stock reader through the full log, traces and
   every path. This costs CPU time only. Keep the unmodified signoff
   checks in place.

### 22:27 UTC · Two captures and the remaining queue

* 261 unchanged root checks passed, including the SRAM and build
  checks. The archived bytes recovered from Git agree with all three
  supplied files. The paper inputs and the searchable table both
  passed their independent readers.
* E1 disconnect attempt 1 stopped at `clock 38: MISO got 1 expected 0`.
  The recorded SPI inputs precede the rising edge, while the GPIO
  values are the return from the monitor after it has sampled that
  clock. The first snapshot is already inside CS. Changed the replay
  driver to follow those two interfaces in order. No DUT or test
  change. [Attempt 2](../experiments/design3/additions/after.json)
  matched 197,579 Ethernet and 228,186 I²C clocks. Of these,
  64,443 and 34,099 respectively followed the host cutoff. No further
  SPI registers were accessed. Flipping MISO at 8 was detected twice,
  a transmit bit at 148,007 once and SDA drive at 195,157 once.
  This checks fixed returning inputs. It does not recompute the
  external response to Mimic.
* The remaining 51% C2 hold job in the older rc1 run entered
  execution by 22:25. Job cancellation had returned HTTP 404 and
  the service offered only whole-run cancellation with three active
  jobs to preserve. All four belong to historical rc1. No new rc1
  requests. The lone dev4 E1 pilot was still queued at 22:25.
* A randomized main RTL run with retained program history had
  35 writes to a shared output from the waiting instruction and
  no coincident writes to that output. The coincident-write control
  detected the conflict on tick 5. See the [survey and scope](../experiments/design3/merge/irqwait/SURVEY.md).

#### Next checks in order

1. Reject a pair of stale timing archives even when the two corners
   have matching model files. Check the route, all four installed
   simulation models and the selected extraction. No change to the
   flow, clock period or circuit. This can save a long simulation
   if the wrong files are present.
2. Recompute the disconnect peers on E1 using the original unedited
   whole-chip tests in a disposable tree. Prefer compiled RTL to
   limit wall time while the parallel C2 interpreter runs. One
   temporary simulator, two examples, no hardware cost.

### 22:29 UTC · Check both delay archives against the same route

* The [runner](../experiments/design3/layout/timing.sh) validates
  both the original final manifest and the chosen SDF before VVP.
  It repeats the check with the simulator's model inventory on
  completion. Reject a shared wrong library even if both timed
  receipts agree. Also check that the two archived routes match.
  54 tests and 57 subtests passed on the first run. The installed
  kit test was skipped because its independent variable was unset.
  Set it to the pinned dev4 root. All 55 tests and 57 subtests
  passed, including reads of the original SRAM LEF and all four
  Verilog models. Artificial E1 archives test the readers while
  the actual route remains outstanding.
* Three independent [disconnect record checks](../experiments/design3/additions/check_disconnect.py)
  passed. The original package tests are running against E1 in a
  clean tree with compiled RTL. A launch expression had an unmatched
  brace before invoking the shell. Corrected it before the first
  run. Also verified that no command to start another layout
  appears in this update.

### 22:34 UTC · Judge the overlap geometry in each layout

* The old C2 reserve run 51099195898 ended at 22:30. All four jobs
  reported `The operation was canceled.` at 22:30:10 UTC followed by
  `Process completed with exit code 1.` in the collector. The active
  run received no further cancellation request here. Retrieved four
  partial rc1 report archives and checked their archive digests.
  Preserve any intermediate corner measurements separately. None
  can count as a finished layout.
* The draft update first lost transport twice reading the existing
  text. Checked the PR title, head and exact body using the CLI,
  updated the draft in place and reread it. There is one open draft.
  A local status check used a relative path from the wrong directory.
  Reran it from the laboratory.
* The overlap instruction arrived while all three jobs in
  [51178911703](https://github.com/Tor1121/mimic/actions/runs/51178911703)
  were queued. The pinned revision still asked Magic to stop on
  every overlap, so a later push could not correct that run. Checked
  the exact branch, SHA and queued job IDs. Cancellation returned
  HTTP 202 and the run ended cancelled. Replace it with one E1
  49% layout and the same two interface checks. A second layout
  still waits for the native dev4 pilot.

#### Priorities before placing the frozen circuit

1. Use the original LEF throughout. Turn off only the automatic
   overlap stop, as in the supplied example and draft #176. Require
   the unmodified geometry checker on the exact final DEF and
   extraction feedback. Preserve the raw count and file hashes.
   Each accepted box must describe an SRAM obstruction over a
   stripe with no metal beneath. This costs a file read and
   rectangle comparisons, with no RTL or placement changes.
2. Prove the gate can stop a wrong message, misplaced box, missing
   stripe or contact with real metal. Recheck the same feedback on
   restore and in the physical suite. Keep the other stops and
   post-route plans, including antenna and precheck. This adds
   local tests and a second read of the raw files.
3. After the one pilot passes, prioritize the other E1 starts and
   then the C2 fallback. Do not make a D2 layout.

### 22:42 UTC · Preflight for the replacement pilot

* Checked the change in #176 without changing another branch.
  Staged E1 again. The same source tree `7239f6f4` and the same
  83 steps resolve on the pinned dev4 kit. Of 430 resolved settings,
  only `ERROR_ON_ILLEGAL_OVERLAPS` differs after normalizing the
  temporary directory. It is false. Stripe extension is step 22,
  the grid check 23, antenna checks 42 and 52, native IR 62, native
  extraction 74, overlap checker 75 and LVS 76 and 77.
  Both SRAM file hashes agree with the original supply map.
* Confirmed the CLI can reject a wrong kind, a marker outside
  memory, a marker off a stripe and a real-metal hit even in a
  file with 14 good entries. The full-DEF comparison also exposed
  a boundary rounding problem. Multiplication by .005 gave
  294.77500000000003 µm for an exact contact at 294.775 µm.
  Keep the original mandatory command. Add a second closed-box
  comparison in integer nm and reject missing or damaged input.
  The first 17 archive and geometry tests passed. The next run,
  including the contact test and unchanged SRAM tests, passed all
  94. A contact fails and moving it 5 nm into the gap passes.
  The workflow linter and build script syntax checks also passed.
  These results only test the procedure. The original 14 markers
  and nine crossings belong to the fixture.
* Begin one 49% dev4 E1 pilot with this geometry check. Restore
  the two interface jobs in the same run. No change to the
  frozen circuit or prior tests. Wait for the power, geometry,
  custom, antenna and LVS evidence before placing anything else.

### C2 hold pass on 3.1.0rc1 · incomplete historical runs

The four original archives from run 51099195898 reproduce twice.
The three minima below come from static timing before DRC finished.
There is no final timing or completed layout certificate for any of
these jobs. The initial value comes from the original placement.

| Requested → initial | Setup ns | Hold ns | Last step saved |
| --- | ---: | ---: | --- |
| [40 → 48%](../experiments/design3/layout/evidence/held-c2-40.json) | +1.349884 | +0.329469 | Magic DRC |
| [49 → 49%](../experiments/design3/layout/evidence/held-c2-49.json) | +1.043905 | +0.326348 | Magic DRC |
| [50 → 50%](../experiments/design3/layout/evidence/held-c2-50.json) | +1.091635 | +0.328120 | Magic DRC |
| [51 → 51%](../experiments/design3/layout/evidence/held-c2-51.json) | — | — | Detailed routing |

The host-disconnect run also passed the seven unchanged E1
software checks in 305.24 seconds. The package check is compiling.

### 22:48 UTC · Bind the physical check to the actual extraction

* [The replacement pilot](https://github.com/Tor1121/mimic/actions/runs/51189364602)
  is at `551cceb6`. Job 158104145659 is the only placement. The
  second and third jobs are the restored C2 and D2 interface
  tests. All three were still queued at 22:48 UTC.
* [The original checker](../experiments/design3/layout/feedback_cases/)
  passed 22 controlled cases with the expected output for every
  invalid entry. Both historical DEFs have 22 relevant stripes and
  nine crossings. Their actual rc1 extraction feedback files
  were empty. The 14 good markers in the control are from a
  separate historical test. Each has 260 nm of clearance.
  Recomputing the entire map with the installed dev4 GDS and
  original LEF gave exact equality in 97.433 CPU seconds.
* Seven physical-record controls and 73 decision tests passed.
  The accepted specimen carries the 14 raw markers in the final
  metrics and in the physical result. Altering a DEF, feedback
  file, map, count or summary failed. Antenna, precheck, LVS,
  grid, opens and outside DRC controls also failed as intended.
* A malformed second command appended to a valid line evaded
  both the original parser and the first reader. Require complete
  pairs of lines and test four damaged records. Reread Q14's
  original files with the stronger reader. Do not change the
  frozen configuration.

#### Verification order while waiting

1. Repeat the main and final physical record tests. The additional
   input parser must reject the second command, an extra box and
   an invalid trailing token. Cost is reading the same files.
2. Prepare the same E1 source twice and let the actual dev4
   configuration parser load a hold-pass configuration. Verify
   both copies through the input guard, with a disposable marker
   for the prior run status. Do not route. This costs one
   additional file tree, without starting another layout.
3. Recheck the native 40 MHz host-disconnect tests through a
   package shell. Inspect any failure in the simulator itself
   separately from a protocol failure.

### 22:50 UTC · The second read and the hold configuration

* All 338 layout reader, staging and rejection tests collected in
  the first sweep passed. After adding the complete-line reader the
  focused geometry and comparison run passed 102 tests, including
  the four new cases. These groups overlap. The [corpus](../experiments/design3/layout/feedback_cases/attempts.md)
  retains both the witnesses and the initial limitations.
* Two actual preparations matched the entire staged trees and six
  flow and source records. Used a synthetic previous-check marker
  solely to exercise the file guard. The dev4 parser loaded all 84
  steps of the optional resume configuration, including steps 49
  and 50 for obstruction restoration and hold repair, IR at 63,
  Magic extraction at 75 and LVS at 77 and 78. No layout was run.
* Reread the configuration from the CLI and checked the draft again.
  It links to the replacement pilot. Review its actual feedback with
  the current complete-line reader before launching more placements.

#### Private simulator comparison, remaining checks

1. In the two runs on the same existing D2 rc1 image, compare a
   fixed 8 MiB log prefix while the stock loader is still at work.
   Verify every module and wire endpoint count, sampled handle
   counts, no fallbacks, both SDF copies, the saved VPI monitor
   and the alternate image. A prefix can only check the part
   already read. It cannot pass a timed suite.
2. Check the complete output of the alternate run when available.
   Only compare entire logs once both runs have exited successfully.
   This is separate from the standard signoff path. The controls
   use tiny files, with no further physical tool calls.

### 22:57 UTC · Additional controls and next priorities

* The installed and rebuilt simulator readers matched the four tiny
  cases and all 2,100 transitions. A changed wire failed each
  control. Four tests for the [private reader](../experiments/design3/speed)
  passed. On the archived rc1 D2 50% image the two loaders agree on
  the first 8,388,608 bytes. The index found all 44,120 cells and
  203,661 wire endpoints with no fallback. No timed verdict yet.
* Ran the original 261 repository tests again. All passed in
  318.36 seconds. E1 is still frozen.

#### Ranked while the pilot is queued

1. Restore **only the pilot** after the native steps succeed.
   Run the existing ten-part precheck and independent physical
   suite on those exact views. This adds two jobs, no placement.
   Require both to pass before launching the remaining layouts.
   An unsuccessful job keeps its original error. Use the same
   reader on held layouts, with their own feedback and DEF.
2. Show the unattended difference at the contested tick. Capture
   actual per-machine write masks before each clock and the levels,
   directions, PCs and IRQ after the clock, from unedited RTL with
   both register implementations. Compare main, C2, E1 at reset and
   E1 with the option enabled. Cost is eight small simulator builds.
   Keep the existing WAIT and IRQ SET controls and mark which
   readings are only end points on hardware. An offline display
   adds no chip area or timing paths.

### 22:59 UTC · Pilot review inputs

* Replaced the historical repair inputs in the workflow with only
  run 51189364602, E1 at 49%. A separate label selects just the
  original physical and precheck suites. An ordinary signoff still
  requires all twelve suites. Hold repairs now repeat the same
  dev4 verification command after collection.
* Workflow lint passed. All 68 focused physical record, assessment
  and private-reader controls passed. No additional job submitted.
  The three pilot jobs were still queued at 22:57 UTC.

### 23:05 UTC · Another unattended program on the shared clock

Candidate-A still resolves to `773f7fb7`. Between the measured
main reference and `2a397131`, only the comparison text and a
new software test changed. Keep the existing hardware reference
and its original timing rows. Rank the extra checks as follows.

1. Run the new reply-deadline file, with its original reference text,
   in disposable E1 and C2 trees. A judge can check the CAN and USB
   reply windows across input phases. Compare every recorded clock
   against RTL. Cost is two software runs and no hardware.
2. Compare test names and replay counts between both runs. Reject
   skipped phases or an altered source. This test uses ordinary
   programs with extensions at their existing settings. It does
   not establish any extra margin for physical timing.

### 23:10 UTC · Trace and native-reader checks

* Reused each E1 compilation across the two settings. Six simulator
  builds covered eight circuit and register combinations. The 768
  pairs of clocks matched. SM1 wrote at ticks 0 through 7 on main,
  C2 and default E1. Only tick 0 wrote with the E1 option set.
  WAIT 1 IRQ repeated in every run. IRQ SET never repeated.
  Level and direction trials agreed with the existing replay.
* The first display passed all six widths, 192 tick selections
  and 768 exported rows. Added PC0 and PC1 to make the timing
  visible. The separate data check rejected 15 altered inputs,
  including redundant writes that could escape a final value test.
* Two E1 checks from the hosted digital run started before 23:08 UTC.
  The pilot was still queued.

#### Next control, before any further layout

1. Run the dev4 feedback importer and its real overlap checker on
   the historical 14 boxes, duplicates, empty feedback and invalid
   controls. Pass the resulting count to the original geometry
   checker with the same file. Establish that the native warning
   preserves the metric and all four bad kinds stop the build.
   This needs an installed dev4 Python module and no routing,
   GDS extraction or edits to a test.
2. Confirm the final display at all six widths and repeat the data
   checks on the bytes embedded in the offline page.

### 23:11 UTC · Geometry records and the uncontested controls

* [Nine cases](../experiments/design3/layout/feedback_cases/native.json)
  went through the pinned 3.1.0.dev4 Python feedback importer and
  the actual `Checker.IllegalOverlap` step, followed by the mandatory
  geometry reader on the same bytes. The native metric survived
  every warning unchanged in the saved step output.
  Empty, 14 historical markers and two duplicate valid boxes passed
  geometry. Five different bad boxes, each after all 14 valid ones,
  failed. A separate unrelated warning gave 15 boxes and still only
  14 native overlap errors. The geometry check caught it.
  These controls use the pilot configuration and a reduced DEF.
  They do not establish a result for the pilot.
* Repeated the [shared-pin display](../experiments/design3/merge/irqwait/scope.html)
  checks after adding the PCs. Verified the embedded bytes against
  the captured trace, then all 15 rejected changes, six screen
  widths, 192 clock selections and 768 exported RTL rows.
* The full E1 package simulation has started its first disconnect
  test. The first 48 CAN phases passed RTL replay in the new
  deadline test. Both runs continue.

### 23:13 UTC · Digital evidence on frozen E1

* The [device job](https://github.com/Tor1121/mimic/actions/runs/51158753845/job/157998133728)
  passed. Downloaded artifact 17605152334, verified its ZIP length
  and SHA-256, then reread all 19 archived digital results.
  [E1](../experiments/design3/checks/evidence/e1-device-paired.json)
  passed 123 device tests in 3,860,031 RTL clocks. No model was
  excluded. The test names, clock counts, model counts and results
  match C2 and D2 byte for byte. This comparison of recorder tables
  does not compare internal waveforms.
* Four extra decodes also passed over 108,557 clocks with both
  required decoders installed. Their recorder table matches the
  earlier D2 one. The partial dossier for E1 correctly says
  `complete: false`. The 49% pilot was still queued at 23:12 UTC.

### 23:17 UTC · Which pins can safely take more delay?

All 67 checks of the digital report readers passed. The historical
C2 rc1 netlist (40% setting, 48% start) and RTL both finished the
three inherited receive windows and two injected unknowns. Their
second, two-address program is still running. Do not count a whole
suite from just the first program.

#### Ranked before interpreting a hold repair

1. Independently count and check every min and max endpoint in
   all three path reports against its placement, including the
   threshold at which a path drops out of the printed list.
   Compare the decision from fast hold and slow setup with the
   other corners, and measure how many short paths compete with
   small setup margins. A short path should not be fixed blindly.
   Start with the prior C2 data as a historical control. No
   placement or changes to the timing engine are needed.
2. Check selected pins, report digests and delay choices against
   the original C2 repair request. Try one changed report and one
   unrelated route. Repeat the analysis on actual dev4 pilot data
   when available. Keep each tool version separate.
3. Use the resulting per-route information to decide whether to
   spend a layout job on a hold improvement. Only new extracted
   results can establish the gain or cost.

### 23:24 UTC · C2 physical history and a simulator limitation

* **3.1.0rc1 only**, C2 40% request, 48% start. Independently
  parsed 12,000 printed paths. Each list contains 1,000 clocked and
  1,000 asynchronous endpoints. Some slacks decrease within a group.
  Scan all rows and leave unprinted per-pin slack unknown.
* The six digests, 98 pin requests and actual serialized list match
  the hold job. All three corners together choose the same 9 long,
  22 medium and 67 short delays. Before the repair, 54 fast paths
  had hold below +0.30 ns. Of the 98 selected pins, 47 had setup
  printed somewhere, with a minimum of +2.413161 ns. The remaining
  51 have no individual setup value in the files. Twenty tests
  passed. A changed report hash, the 49% request and an unrelated
  D2 path report were all rejected.
* The ongoing private timing replay on the **3.1.0rc1** D2 50%
  slow image printed a simulator diagnostic on standard error.

```text
sorry: multi-bit module path delays are currently not fully supported.
     : using the LSB delay for all bits.
```

This is outside the warning types checked by the existing reader.
The original preparation already combines the 16 SRAM arcs into
one vector arc with separate rise and fall bounds. The simulator
can pick one direction for a whole word. The PDK model has 10 ps
resolution. Reported this limitation before further work. No
native dev4 pilot error has been observed.

#### Ranked simulator checks

1. Drive mixed-direction read transitions through the original
   memory model in stock Icarus with a tiny testbench and the
   extracted memory path. Include opposite transitions with bit
   zero changing and held. Measure every output time. Compare the
   measurements with all 16 original rise and fall arcs. Cost is
   compiling one macro. Do not change the official tests, chip
   or installation.
2. Check a separate conservative timing envelope with one delay for
   both directions, rounded outward on the actual simulator grid.
   Test that changing the selected value by 10 ps fails the bound.
   This is an independent diagnostic only. Static timing and both
   original routed workloads remain mandatory.
3. Preserve the count of the known simulator notices beside timing
   results. Check the diagnostic separately on dev4 data once
   available. Keep the two tool versions separate.

#### 23:30 UTC · One SRAM under the stock simulator

The first scratch wrapper expanded `$c1` as one variable and got
`FileExistsError: [Errno 17] File exists: '/workspace/d3/word-probe'`.
Separate corner directories fixed that. The next compile failed
with `word.sv:6: error: Dimensions must be constant.` Declared
the word count before the memory. No change to a supplied model
or the original timing run.

Using the two independently regenerated **3.1.0rc1 D2 50%** delay
files, the third trial made 32 reads per setting through the
original macro with a 20,834 ps clock. Per corner, 23 known word
changes flipped 240 bits. In 120 cases the bit moved in the
opposite direction to the delay selected by the old bit zero.
The 120 notices correspond to bits, not whole transactions.

| Historical 3.1.0rc1 | Rise / fall in ps | Read back in ps | Observed minus individual arc in ps | One outer delay in ps |
| --- | ---: | ---: | ---: | ---: |
| Slow | 7221 / 7095 | 7220 / 7100 | −121 to +179 | 7230 |
| Fast | 2632 / 2597 | 2630 / 2600 | −57 to +33 | 2590 |

When bit zero was held low the simulator still picked the rise
delay. Held high, it picked fall. Giving both directions the same
outward-rounded delay had no notices and bounded every arc.
One 10 ps step inwards failed each bound. These figures describe
the simulated macro arc, with no claim about the chip's slack
or a dev4 result. Kept the circuit, models, stimulus and timing
test unchanged. Added a separate stream and arc review after
the timing and archive checks.

A fourth run reproduced every byte of both JSON receipts,
including the notice counts. Both raw files still gave exactly
16 bit arcs under the stricter triplet reader. The combined
timing reader checks passed 72 cases and 57 subtests, including
17 new controls for duplicate arcs, malformed messages, changed
readback and mismatched log digests. See the
[probe and commands](../experiments/design3/timed/word_probe).
No dev4 timing job has used the new diagnostic yet.

#### 23:33 UTC · Ranked review of real extraction feedback

1. While the pilot is queued, extract the already routed historical
   C2 48% DEF with the installed dev4 Python step and its original
   LEF. See the markers that Magic itself writes. Check the exact
   marker commands, counts, units, stripes and metal against this
   DEF. No placement, routing or retiming. Use a local build of the
   dev4 release's Magic version for a format check. The pinned
   image has 8.3.677. The other local image has 8.3.706, a different
   package, so it cannot supply this tool.
2. If that produces markers, try the four requested bad kinds in
   copies of the actual stream, one at a time. Check the exact
   exit status and diagnostic including the offending position.
   Cost is four geometry checks. This has no bearing on the
   E1 pilot's required checks until that layout supplies its own
   feedback. Keep the official image and PDK pins intact.

#### 23:40 UTC · Check the numbers in the one-page comparison on E1

* The frozen E1 simulator passed 26 reply-window tests at the
  upstream revision `2a397131`. Of 4,392,322 clocks, 2,028,696
  covered CAN, 2,339,712 covered USB acknowledgement and 23,914
  checked other device addresses. The model and Verilog agreed on
  all 820 instances. Recalculation from all named cases, with
  the expected phase count for each, matched the saved receipt.
  The C2 comparison started at 23:36 UTC.
* The Magic snapshot lookup returned no tree field. A first shell
  invocation had a missing space after a brace and stopped at
  `syntax error near unexpected token '}'`. Checked the exact
  release via Git instead. Source `3f1747b1` gave tree `065c39c0`.
  Loaded the native dev4 extractor, C2 configuration and both
  original view digests. The dependencies and Tcl/Tk configuration
  passed. The local build is headless. No new placement.

Ranked before the E1 replay.

1. Reproduce the two program overlap figures, 476 clocks with
   preloaded data and 78 on the live return, directly on E1.
   Current recorded runs cover C2 and D2. Verify the same delayed
   launch still gives the wrong frame check. Cost is one complete
   85-case replay using the existing tests on the compiled model.
2. Reproduce the six waveform trials with the same inputs,
   including the priority control. Check 15 recordings with
   31 samples each, the request waits, store writes and readback.
   Cost is 86,092 replay clocks. Keep the previously recorded
   C2 and D2 proof results separate from direct E1 measurements.
3. If the waveform runs agree, check the local step and receive
   arguments on the E1 sources with their original planted faults.
   Cost is three step checks plus the receive-path proof and its
   control. No new circuit options or layout changes.

#### 23:43 UTC · Independent package and interface readback

* The 40 MHz E1 package run finished both tests with responding
  devices and no SPI traffic after either disconnect. Seven
  software tests also passed. The package wrote 296 store words
  during Ethernet setup and 256 for I²C. Both new captures matched
  their originals after decompression, across 425,765 clocks.
  Reopened the simulator XML, checked the staged files and the
  upstream test sources, then compared every byte in both new
  CSVs with Git. The [receipts](../experiments/design3/additions/peers-e1.json)
  cover 48,203 and 46,485 change records respectively. This adds a
  live, responding peer to the earlier fixed-input test. The
  fallback's separate interpreted package run remains in progress.
* E1 [interface archive](https://github.com/Tor1121/mimic/actions/runs/51158753845/artifacts/17607486028)
  passed its independent readback. Six board tests at 24 MHz, three
  at 48 MHz and 15 with the memory model passed. The host logs
  show 14 pings, five datagrams and 15 edits. The two recovery and
  image checks also passed. Reopened all 20 downloaded digital
  archives using their exact digests. The E1 reader reports two
  of ten suites, still incomplete.

#### 23:49 UTC · E1 reply and waveform evidence

The [reply results](../experiments/design3/additions/REPLIES.md)
retain the upstream tests, reference hashes and each of the
26 measured lengths. The driver checked all phase groups by their
complete identifiers. The ten controls for these results and the
disconnect replay passed. The first E1 waveform replay also matched
the original records across six runs, with two control runs on
candidate-A. All 17 damaged traces were rejected despite regenerated
hashes. The step proofs and the activity inside the store are
separate checks.

Rechecked the current draft #176 geometry change at `d7801d52`.
The other checker now treats a gap of at most a millionth of a
micrometre as touching. This fixes the coincident-edge case. The
experiment still uses the pinned repository checker and a second
integer check. A real clearance on the 1 nm placement grid is
already larger than the tolerance. Neither check permits an entry
over metal.

#### 23:50 UTC · E1 package traffic and writes under contention

Reopened the seven groups of XML and raw pin logs in
[the E1 links archive](https://github.com/Tor1121/mimic/actions/runs/51158753845/artifacts/17607880779).
All ten passed. They include USB and Ethernet working together,
the return path through a real UDP socket, retries, timed reports,
recovery and the board image. Each named simulation duration in
the E1 XML equals its C2 and D2 counterpart. Checking durations
alone would miss a changed response. The pin tests compare the
actual responses too. Reassembled all 21 pinned digital archives.
The three E1 suites agree on the circuit, with seven still due.

The E1 reset run of the [waveform recorder](../experiments/design3/learn/waveforms)
reproduced the complete store event summary. There were 559 page
reads while storing 480 generated instructions in 1,730 service
clocks. The wait from push to write was two clocks 315 times,
three clocks 160 times, and four clocks five times. A fresh
audit of the raw log and input file gave the same counts.

#### 23:51 UTC · Ranked check of the extraction result

1. In the same read-only rehearsal, compare the dev4 extractor's
   actual SPICE output with the powered netlist of that same C2
   layout. The retained local copy matches the `final-hashes.json`
   digest `d270123a…` from the historical archive. Verified
   `final-hashes.json` itself against the earlier receipt. Build
   the Netgen version selected by dev4. Run the original native LVS
   step and its checker, both from dev4, using that kit and the
   original LEF. Cost is a standalone tool build and one comparison.
2. Cross-check the returned device and net counts in both circuits
   and recheck the original files afterwards. No layout step is
   being resumed. None of this transfers a result to the pilot.

#### 23:54 UTC · Ranked review of the submitted geometry

1. Inspect Metal4 in the **finished chip GDS**, separately from
   the mandatory DEF check and the map made from the original SRAM.
   Compare the actual placed SRAM instance, including mirroring,
   with every Metal4 shape of the supplied SRAM. Confirm what the
   finished chip adds over the macro at top level. First use the
   old C2 chip, then the pilot when its files are available.
   Cost is reading two existing files. No layout changes.
2. Test displaced macro metal, a missing section of stripe and
   a changed SRAM boundary, using temporary geometry only.
   Require the same marker to be covered by a top-level supply
   stripe while remaining clear of real Metal4 inside the placed
   SRAM. Keep the original overlap command and all other checks.

#### 23:59 UTC · E1 example programs

The [fourth digital job](https://github.com/Tor1121/mimic/actions/runs/51158753845/job/157998133865)
finished. Downloaded artifact 17609075142 and restored all 22
available digital archives from their original bytes. All four E1
results carry the frozen source and tree. All 70 assembler comparisons
passed. The emulator recorded zero mismatching cases in 2,303,768
compared instructions from 16,400 trials. Of those trials 10,942
reached their limit, 4,911 stopped at a known difference, 283 ran
out of data and 264 deadlocked. A stopped trial only compares its
prefix. The three variants give identical counts by instruction and
reason for stopping. The logs differ in the number of corrections to
EXEC width in the first group, 26,804 for C2, 29,067 for D2 and 27,871
for E1. Keep those numbers separate. This is a software comparison,
not a replacement for direct tests of the chip.

The dev4 E1 placement remains queued. The preliminary GDS inspection
located the mirror and 22 top stripes at the DEF coordinates. Merging
6,271 nested Metal4 polygons gives the same 56 shapes in both copies
of the SRAM. The actual supply metal covers 13 of the stripes through
the disputed band. Only nine columns have room there. Added a check
to the plan to compare all 22 locations individually with the original
checker. The standalone LVS tool built at 1.5.323 and identified
itself correctly. Still waiting for the extraction.

### 2026-12-23

#### 00:00 UTC · Check all stripes against the finished GDS

The [independent comparison](../experiments/design3/layout/feedback_cases/stream-c2.json)
on the archived C2 GDS and DEF passed. Both Metal4 differences have
zero area, for the placed SRAM against the kit and for the 22 drawn
stripes against DEF. The frozen command rejected exactly the 13
synthetic boxes on actual metal. It found the same nine clear columns
as a direct GDS intersection. The 14 historical markers have 260 nm
clearance. The six negative controls failed as intended, including
a 1 nm hole and exact contact. This checks the archived chip and
controlled markers. Its own original feedback was empty.
The E1 pilot still needs its own checks.

#### 00:01 UTC · Standalone extractor build

The parallel build completed with a zero make exit, but a search
of its log caught `Error:  Cannot open file scmos.tech.out for reading.`
The generic submicron technology file was empty. Four recipes in
the same Makefile write that temporary name. Before invoking the
extractor, rebuild those targets in serial and compare all installed
files. This is a local tool build issue before testing the archived
DEF. No E1 job used this binary.

#### 00:05 UTC · Ranked check of the proof inputs

1. Reuse the E1 player and recorder jobs to read the elaborated
   option pins. The shared step harness was written for a narrower
   port. Check the four actual bits in the solver model before using
   its results. Cost is two elaborations, no circuit or test edits.
2. Compare the receive proof sources against C2 and D2. Keep the
   E1 controls and read its actual witnesses back even for unchanged
   modules. The two machine proofs just passed with 66 player and
   47 recorder witnesses. Both changed programs were detected.

All seven standalone Magic technology files rebuilt correctly in
serial and matched the installed copies. The exact source reports
8.3.677. Started the previously planned extraction rehearsal against
the archived C2 DEF. This is independent of the queued E1 layout.

#### 00:06 UTC · C2 independent reply results

Both [E1 and C2](../experiments/design3/additions/REPLIES.md)
passed the 26 unmodified reply checks. C2 used a different replay
binary and passed the separate readback. Compared both full TSV files
against the saved one. The 26 rows, 820 instances and 4,392,322 clocks
are identical per circuit. Ten receipt checks passed with both
records present. No change to RTL or existing tests.

Both machine steps also survived a separate elaboration ending
immediately before the first SAT command. In each RTLIL file the
actual option connection reads `connect \dut.pio_options 4'0000`.
The recorder proof therefore applies to the default program. Do not
count it as proof of nonzero PIO options.

#### 00:10 UTC · E1 held-out cases and shared pin activity

* The [fifth E1 suite](https://github.com/Tor1121/mimic/actions/runs/51158753845/job/157998133832)
  finished. Restored 23 archives, including 17608973073. Checked
  all five current E1 results on the original staged tree. The
  39 held-out groups had 733 tests, 916 instances, 128,455,369
  clocks, no replay differences and no excluded models. All
  three case tables and summaries were byte-identical. Of the
  733 tests, 727 passed. The six existing expected failures
  comprise three caliper comparisons that ran no model and
  three decoder checks that each replayed 2,766 clocks.
* E1 passed [all 85 additional checks](../experiments/design3/additions)
  with options clear. The 46 chip instances ran 994,598 clocks.
  The two raw tables and nine detail records of C2, D2 and E1 agree
  exactly. Both pairs were enabled for 476 clocks with preloaded
  traffic, 70 when carrying eight fresh bytes into UDP, and 78
  on the separate round trip. The late launch control lost the
  overlap and spoiled 981 bytes as predicted. The round trip used
  the saved independent response, no new network exchange.
* The new three-way checker first failed with
  `ValueError: Stale c2 result for active_models_and_clocks`.
  All three compared JSON lists with Python tuples. The original
  bytes already matched. Use lists when returning these counters.
  The three individual rereads, combined receipt and all 12
  damaged-input controls then passed. The prior summary differs
  only by the five lines identifying E1. The chips and tests did
  not change.

#### 00:13 UTC · Ranked tests on the frozen E1

1. Check sensor-to-network operation with two actual simulated
   E1 cores, connected by the two USB pins. Choose the report
   after configuration, let each chip react to the other every
   clock, independently decode both links and try late and damaged
   reports. Cost is a host-side test jig and about 2.51 million
   core clocks per long run. No extra gates or modified tests.
   Start by reproducing the saved long recordings and 104 damaged
   startups on E1. Keep the timings of the shortened tests separate.
2. Test whether an error in any newly measured RTL can escape.
   Enumerate the standard edits on the exact C2 to E1 changed lines.
   Try shared IRQ WAIT with force, transformed MOV, ordinary and
   extended FIFO operations and EXEC child stalls first. Require
   clean controls, independent readings and real chip outputs. Then
   run the remaining edits and investigate survivors. Cost is
   repeated short simulations and selected proofs on isolated copies,
   one low-priority worker. Record any untested or unresolved edits.
   The [prior campaign](../experiments/design3/faults/attempts.md)
   covered D2 only. Its results cannot be transferred to E1.

#### 00:14 UTC · E1 receive proof complete

Rebuilt both machine proof receipts and the receive proof for E1.
The step results match C2 and D2 on all 113 witnesses. The receive
proof passed its 13 cases including the fourth-clock write and all
four starting FIFO positions. The opposite halfword failed as
required. The machine source and the register include have distinct
E1 digests. The FIFO, store and sequencer match. Rechecked every
input digest. These results use the default options and the
[specified queue configuration](../experiments/design3/learn/waveforms).

#### 00:15 UTC · First E1 latch results and live wire inputs

The [latch job](https://github.com/Tor1121/mimic/actions/runs/51158753845/job/157998133970)
passed. Reopened artifact 17609293459 and all 24 available digital
archives. E1 has six verified suites. The latch results contain
36 edge cases, 15 lockstep comparisons, four two-machine cases and
one each for the order, output and measured-mode checks. No exclusions.

For the direct two-chip test, the late peripheral run queues its
report at 1,206,569, after the final control ACK at 1,206,039.
Extract register commands only through the preceding clock.
Allow no recorded pin inputs and no bus command for the host during
service. Start each independent trial at this point. A new report
needs nine peripheral writes over 31 clocks. Set its CRC on the
peripheral side and release that bus as well. Test a wrong CRC and
a missing report as separate controls. This creates new input data
after startup without changing any chip state by hand.

#### 00:18 UTC · Earlier D2 fault campaign closed

The [raw and portable checks](../experiments/design3/faults) agree
on 226 single edits over 157 changed lines. There were 212 detected
changes at observable outputs, seven build rejections and seven
equivalent edits under the stated reset and digital assumptions.
The initial 2,191 clocks caught 210. Two watchdog errors required a
67-clock follow-up with different stimulus. Five deliberate changes
to the records failed their checks. All [attempts and individual
outcomes](../experiments/design3/faults/attempts.md) are retained.
This work uses local RTL only. It supplies no E1 coverage and no
new D2 layout.

#### 00:21 UTC · How late can the device accept the report?

The live E1 prefix reproduced both original boundary records
through clock 1,206,568. USB inputs came solely from the two
compiled RTL cores. The register program was 7,261,908 bytes and
contained no recorded pins. Four new trials drove both links.
A changed CRC, an empty queue and a publication well after IN
each left Ethernet released. A complete independent decode is
in progress.

1. Reuse the same post-configuration state to publish an eight-byte
   report one clock later on every trial, across the final poll.
   Measure the last clock that returns DATA and the first that
   returns NAK. Keep the full 31-clock device write sequence.
   Cost is 96,862 simulated core clocks per choice, no new circuit.
2. Compare each resulting wire at every clock against independently
   decoded complete DATA or NAK examples. Reject partial data, extra
   ACKs and unexpected Ethernet. Repeat around the boundary with a
   different number of stuffed bits. This is a measurement of this
   one direct-register device at the stated clock and phase.

#### 00:23 UTC · Two live E1 cores

Both cores matched the 63-packet startup and the late-choice
recordings individually, 2,513,749 simulated core clocks each
recording. They then ran as a directly connected pair. One command
file contained just register fields through startup. Its hash starts
`04d83eca`. Both prefixes matched. The program read the new report
only after the last configuration ACK.

* Four delivered reports, including a 19,001-clock delay. Each
  produced the exact requested bytes, good USB and Ethernet
  checksums and 62 overlapping drive clocks. The independent reader
  checked USB tokens, signalling and bus handoff as well as the
  Ethernet frame, IP and UDP. The all-ones host recording exactly
  matched the saved one including startup and readback.
* With the same delayed report and one flipped USB CRC bit there
  was no ACK or Ethernet transmission. The empty and too-late
  cases each returned NAK and kept Ethernet quiet. None of the
  seven made a host register access during service.
* In the valid and empty cases the host released the IN token
  at relative clock 41,905. Started 130 adjacent publication trials,
  using two payloads and sweeping 40 clocks before release through
  24 clocks after it.

#### 00:30 UTC · Live prompt and page verification

The manual run asked for eight bytes at clock 1,206,569. The
independent decoder recovered `mimic-48` at frame offsets 52–55
and 60–63. Ethernet occupied [1,248,923, 1,252,011), including
62 clocks before the end of the USB ACK. FCS bytes on the wire
were `e6 a4 f2 89`. Reopening the seven trials rejected 22 altered
records. Repeating with the typed example verified all eight trials
and rejected the same 22 changes.

Next checks in order, with no change to E1 or the layout queue.

1. Replay the exact parent page-load transactions on the lead
   chip in reset policy and after writing either choice. Thirteen
   model instances cost 6,882,474 recorded clocks plus access checks.
2. Re-run the transfer and progress proofs, worst waits and the
   complete recurring requests on E1. Compare to the predecessor
   at the SRAM and sequencer interface and to C2 on the bus. This
   costs one serial proof worker. The extra E1 state could change
   the complete-core register count in the recurrence witness.

#### 00:33 UTC · Put the two controllers on the package pins

E1 reproduced all 104 shortened startup rejection tests byte for
byte. Every damaged trial returned IRQ 0x42 without launching a
frame. The new live-pair check still has a limit. The external
controller for the USB device can use a register every clock during
enumeration. The SPI pins cannot do that.

Ranked plan, while the frozen dev4 pilot has priority.

1. Get through reset, both descriptors, the changes of address
   and configuration and one new report on two complete E1 tops.
   The USB host controller must stop after programming. Drive
   the device entirely through its real SPI pins, including reads
   in the existing control driver. Keep all 1 ms SOFs. Price
   this as PIO words, extra frames, SPI commands and clocks.
   Use the default filtered ports, four machines and 1,024
   halfwords on each chip, with no RTL change. First measure
   the existing service budget. A missed handshake or a read
   that requires knowledge of a future answer fails the test.
2. If that fits, save a short, independently decodable pin
   recording with enough checks for a judge to change the new
   report. Require exact framing, responses, CRCs and pin
   ownership. This costs one more simulated transaction and no
   extra circuit.
3. If either fails, isolate the issue by testing the real SPI
   transfer at a known endpoint with extra time for the device.
   Keep any limited result separate from cold start.

#### 00:36 UTC · First service budget and formal results

* The 19 startup archive checks passed unchanged. The original
  address assignment made five writes after the device ACK at
  1,060,742 and before the next token at 1,060,986. Five ordinary
  filtered writes at one bit every six clocks with two bit times
  between commands require 1,260 clocks. That puts even the
  write-only time beyond the 244-clock gap. A schedule that
  just replaces each register access by SPI cannot work.
* Started a Verilator build of two copies of the complete E1 top
  with commands limited to package pins. The proposed schedule
  spends three more frames and the last nine pairs of halfwords
  on gaps for the driver and the extra SOFs. The USB ACK timing
  and the timing within each transaction stay fixed.
* E1 digital suite 7 of 10. The original formal log passed, but
  the first reader refused it with `Unexpected proof outcomes`.
  All 57 lines used a space-padded hour after midnight. Enforced
  the actual two-column format and minute and second ranges.
  All 99 reader checks passed. Verified 43 layout unit tests,
  54 successful proofs or covers, 3 expected failures, 11 program
  proofs and 11 faulty programs. Reopened 25 original digital
  archives, including the new E1 result. The incomplete set
  still cannot qualify.

#### 00:41 UTC · Common tests and schedule

* Opened the eighth E1 digital archive. The common job counted
  2,820 passes and all 32 expected failures. It compared 7,116
  models for 105,554,445 clocks. The 43 excluded models remain
  excluded. Verified all 26 original ZIPs. The E1 package and
  flip-flop jobs remain outstanding.
* The new driver schedule assembled. Page 13 takes 28 instructions
  and the script takes 352 halfwords. That fills the existing
  1,024-halfword store exactly. The new command addresses spend
  7,710 or 15,934 loop clocks between transactions. An offline
  count found 37 individual accesses around address assignment in
  the earlier recording, versus five specifically between ACK
  and IN. The projected cost of 37 separate four-byte commands
  is 10,248 clocks. Short instructions, SPI bursts and polling
  change that estimate. The reader expects 66 packets including
  SOFs 0 to 17. No complete package result yet.

#### 00:47 UTC · Page traffic and first sweep

* The E1 replay matched the parent on 13 model instances from
  12 page tests, 2,294,158 clocks in each of three settings.
  It rejected the deliberately incorrect register read. The
  [new replay](../experiments/design3/fair/evidence/e1-programs.json)
  has the same set of inputs as C2 and D2.
* The first pass over one payload failed the hypothesis of just
  two pin waveforms with `Changed pins in valid trial at 41907`.
  That is 2 clocks after IN release. The 65 cases actually have
  four different complete pin records. The three late records
  each passed the independent NAK test including the two-pin
  samples, end of packet, no ACK and no Ethernet. Turnaround
  first appeared to be 11, 12 or 13 clocks. The calculation
  used post-edge release and pre-edge reception. See the corrected
  consistent measurements below. One device instruction asks for
  store word 0 to answer an empty poll. A simultaneous register
  access, write or read-ahead can delay a lookup.
* Next, test all 130 waveforms against exactly the good DATA
  recording or an empty-poll recording with 0, 1 or 2 clocks of
  extra J **before** the first K. Reject any length change inside
  the packet. Then independently account for this phasing on the
  bus. Keep the original program and timing.
* The dev4 OpenROAD binary cache returned HTTP 403 twice for
  the release metadata. Checked the pinned source
  `dcf36133a369abc8f3c5e5738cd4d82e4903c0e0` and dev4 IR script
  for the two exact success strings and both rail invocations.
  This was a format check. No OpenROAD result follows from it.
  On the archived C2 DEF the local Magic rehearsal printed
  `freeMagic called with NULL argument.` and continued to
  `Total of 12 errors (check feedback entries).` These need
  geometry checks, separately from the pending E1 pilot.

#### 00:54 UTC · Geometry result on archived C2, no placement

* The unmodified SRAM LEF in the dev4-selected kit produced
  [12 actual feedback entries](../experiments/design3/layout/feedback_cases/c2-dev4-feedback.txt)
  from the C2 DEF. Extraction finished. The native checker kept
  the count of 12 and logged `12 Magic Illegal Overlap errors found.`
  as a warning. The required original command and the strict
  contact check passed on the **full** DEF. All 12 are on nine
  distinct stretches. Added one marker of each forbidden kind
  separately to the 12 unchanged ones. All four were rejected,
  each with its own [specific reason](../experiments/design3/layout/feedback_cases/c2-extraction.json).
* The independent [full-chip GDS check](../experiments/design3/layout/feedback_cases/c2-metal.json)
  found 56 merged SRAM Metal4 shapes, exact agreement with the
  macro in the kit, 22 matching stripes and 260 nm clearance
  at the closest marker. The original route used 3.1.0rc1.
  It still has its own empty old feedback. No re-placement,
  timing margin or signoff credit. The dev4 Netgen comparison
  with the original powered netlist started from the new SPICE.
* The compact replay passed 14 tests, including each of the
  four changes before, within and after the real entries. The
  original command still runs on every layout's own full DEF.
* Consistent USB timing uses the simultaneous pin levels just
  before both chips' rising edge. The first sweep of 65 choices
  yielded 35 complete DATA0 transfers followed by 30 NAKs.
  There were 18, 7 and 5 NAKs at turnaround **10, 11 and 12**
  clocks respectively. The earlier mixed sampling convention
  added one clock. Every delayed answer matched an exact copy
  of the empty NAK with only the initial J extended. Started a
  separate read-only replay on the same compiled peripheral,
  sampling SM3, IRQ5, register writes, lookups and read-ahead
  on the clocks around each publication.

#### 00:56 UTC · Test the cause of the late responses

The separate device replay finished. It matched all peripheral
reads, outputs and enables through the decision on each of the
first 65 choices. Machine 3 reached PC 7 at relative clock
41,900. A publication on that edge was invisible to the status
read until the next edge. The original 62 control packets in the
new paced startup also matched the independent plan when decoded
from the programmed symbols, before either package ran.

1. Test a three-step calculation of each delayed NAK from the
   register command times alone. Predict the FIFO service, SRAM
   lookup and delivery clocks, and compare those with read-only
   samples of E1's actual wires and stall signal.
2. Bind the calculation to both 65-case sweeps on the USB pair.
   Save a lossless compressed copy of all 260 continuation
   recordings if smaller than a megabyte. Re-open all samples
   and reject shifted stalls, memory requests and USB symbols.

#### 01:00 UTC · Independent LVS and a corrected bus prediction

* The local dev4 Netgen step and checker both passed the fresh
  extraction of the archived C2 DEF. Netgen 1.5.323, zero errors.
  The [original reports](../experiments/design3/layout/feedback_cases#comparing-the-new-spice-to-the-original-powered-netlist)
  agree on 43,856 devices across 54 types and 43,788 nets,
  with one SRAM. The 45 top-level pins match. A literal comparison
  of subcircuit pin names found the three Verilog-escaped SRAM
  supply names. Tested those exact spellings. All 15 tests passed.
  This provides no E1 verdict or new layout timing.
* The first three-step timing prediction failed at relative
  41,909 with `Wrong FIFO or SRAM service`. It incorrectly
  counted STORE_DATA on the machine bus. E1 actually accepted
  the FIFO request at 41,907 **during** the last data write.
  The lookup then waited for read-ahead. Across 65 simulated
  traces the split-bus prediction matched every request, memory
  fetch, FIFO answer, OUT stall and branch. This correction
  changes only the calculation.
* The clean E1 control for the [fault study](../experiments/design3/faults/e1)
  passed 11,671 clocks. Logs for individual edits are separate.
  The flip-flop suite has started. Only the pilot can receive layout
  credit. Its job was still queued at 00:58 UTC.

#### 01:06 UTC · One controlled comparison, 3.1.0rc1 only

* The read-only archive [job](https://github.com/Tor1121/mimic/actions/runs/51170874373)
  verified the original control ZIP and returned the requested reports.
  The local fair ZIP was still in its original download directory.
  Verified its digest before linking it into the archive cache.
  Both sides confirm a 46% start and identical settings on the
  preliminary pass. All 433 resolved settings matched after
  substituting only the two checkout and PDK roots. Both use kit
  `e73adb40`. Only the arbiter option differs in RTL.
* Across the **whole** chip, the extracted preliminary fair route
  adds 298 µm² (+0.0485%) of standard cells and one sequential
  cell. It saves 26,975 µm of wire. Slow setup falls by 1.019650 ns
  to −1.831028 ns. Fast hold rises 0.047802 ns to +0.177702 ns.
  Both estimates fail setup before repair. Neither is final timing.
  The fair trial subsequently failed. No dev4 timing in this pair.
* Verified 58 original flip-flop tests in the ninth E1 digital
  archive. The package suite was running. The single dev4 pilot
  was still queued at 01:05.
* **1.** Preserve the ten actual intermediate reports and both
  resolved configurations in a small compressed file. Recompute all
  24 fields and differences offline without the transient control
  commit or access to a half-gigabyte ZIP. Reject mismatched steps,
  source digests and altered settings. No design change.
* **2.** Give a judge control of the last six clocks of the IN token.
  Reuse the paired 130-trial sweep to show what leaves the pins on
  each side of the cutoff and why a write can delay a NAK. No new
  simulation cost, one offline view, no hardware change.

#### 01:08 UTC · One clock changes the network output

* The [two-chip sweep](../experiments/design3/boot/direct#what-if-the-report-misses-the-poll-by-one-clock)
  passed all 130 choices at 48 MHz. Publishing the report on
  1,248,468 still produced DATA0, ACK and a valid Ethernet frame.
  Publishing on 1,248,469 gave a NAK and no frame. The last good
  write was six clocks before the host released IN. Each of two
  payloads produced 35 full transfers, then 30 NAKs. All 70 frames
  overlapped the USB ACK by 62 clocks. Publication on the same
  edge as the decision was too late. The device still had time to
  answer with a complete NAK, even with two clocks of OUT stall.
* The 260 exact continuation records compress from 201,472,960
  bytes to 42,352. The independent reader matched both ends of
  all 130 trials, compared 65 internal observations with the
  bus calculation and rejected all 25 altered observations.
  The original seven controls, one typed input and all 22
  altered versions also passed their checks. The
  [measurements](../experiments/design3/boot/direct/edges)
  use two connected digital simulations with register access.
  Package pins are a separate trial.
* The [paired route replay](../experiments/design3/fair#whole-chip-cost-before-repair-on-librelane-310rc1)
  verified all 24 measurements on both archival routes. The 19 KiB
  bundle contains the unmodified text of ten step reports and both
  resolved configurations. The three archive readers passed 16 tests
  including the seven new changes to real inputs and results.
  The 16 idle-host witnesses on E1 also passed.

#### 01:15 UTC · Earlier 355 ps reserve on C2, historical rc1 only

The running local repair reached post-route STA. Its slow setup
is +1.354101 ns and its fast hold is +0.352344 ns at the 48%
start. The original run was +1.355931 / +0.184763. The new
routing has 43,977 standard cells and 644,435 µm², up 126 cells
and 1,845 µm². Wire length grew 2,417 µm to 3,208,640 µm. These
are partial measurements. The job started before the tool change
and has not finished. No submission credit.

1. Compare the six before and six after path lists for this one
   placement. Match selected data and clock-gate pins, count shared
   delay cells, identify the worst margins remaining on other pins
   and disclose which endpoint measurements are absent. Use that
   evidence to choose the strength of a later hold repair. Keep
   the program and circuit unchanged. This adds only a report reader.
2. No new placements or repairs until the dev4 pilot passes.
   The two older interface jobs started digital checks only.
   The new USB view has all 130 measured choices and two
   windows of pin levels. Check the drawn paths against all
   six visible signals in each trial before publishing.

#### 01:19 UTC · E1 pilot active, USB view verified

* The [single dev4 placement](https://github.com/Tor1121/mimic/actions/runs/51189364602/job/158104145659)
  at 49% entered its build step by 01:16 UTC. No additional
  placements started. No dev4 timing claim.
* The [poll view](../experiments/design3/boot/direct/scope.html)
  shows 100 clocks around the decision and 100 around the ACK.
  The first offline test recovered all 78,000 plotted levels.
  On visual inspection the vertical grid over the network traces
  had the same colour as an edge. Restricted the colour rule to
  signals and marked the selected IRQ5 write in orange. Repeated
  all 130 choices at desktop width and the three cutoff controls
  at six widths down to 320 pixels. A fresh read from compressed
  traces with a new colour check also passed. No network request.
* E1 proved the status polling case with 19 witnesses. The first
  10 E1 logic edits all produced mismatches in the separate fault
  study, with at least one in each priority group.
* First local pass reading the still-running 355 ps repair stopped
  at `KeyError: 'pnl'`. This was a report reader failure. The
  early view list includes four of the seven input views. The
  powered netlist and headers are also checked in the original
  database restoration. Use that verified file for all seven,
  retaining each of the four original view checks.

#### 01:23 UTC · 156 measured hold gains and the new limiting path

* The [second reader](../experiments/design3/layout/reserve_result.py)
  checked the seven actual inputs, 43,753 placements and logic
  instances, then both sets of 12,000 paths. All 21 recorded
  routing, antenna and timing error counts were zero. The 355 ps
  C2 repair added 101 short, 16 medium and nine long delays
  serving 158 pins. All 156 matching fast hold measurements
  improved. Two have no second individual value. The worst
  remaining pin had no new delay. The global hold change was
  +0.167581 ns and setup changed by −0.001830 ns.
* Among the 1,836 other matched pins, 991 lost hold margin, up
  to 21.577 ps. Setup at all 34 comparable selected slow paths
  fell by 134–277 ps. Five reader tests passed, including absent
  measurements and changed endpoint types. These figures describe
  this [one rc1 placement](../experiments/design3/layout/hold-355-rc1.json).
  They support using a guard above 300 ps for an eventual repair
  when the design's own paths permit. Keep the dev4 decision
  conditional on the new timings.
* Pushed `25a1fff` at 01:19 and verified the draft now points to
  the new sweep, matched arbiter costs and archived checks. A
  case mismatch in the first local text substitution stopped it
  before any update. The full corrected body matched on readback.

#### 01:25 UTC · E1 fair service, including the tight bounds

* Re-ran the proof sequence in [fair](../experiments/design3/fair)
  on E1. Transfer and four witnesses passed. Wrong page, wrong host
  load and skipped offset each gave a counterexample. Structure,
  idle and status polling had 12, 16 and 19 witnesses. The old
  priority order fails the progress invariant. The occupation check
  passed. Both fills matched the existing equivalence receipt over
  236 shared state bits, 94 SRAM command bits and all old ports.
* The exact traces from reset matched all eight rows. Grant/release
  maxima 297/396 for fresh requests from 0–2, 298/397 for 3 and
  397/496 for a host-queued duplicate. The repeat matched C2 apart
  from 3,489 observed registers instead of 3,481. With fixed priority,
  machines 2 and 3 never got a turn in the 198-clock cycle. With
  rotation, each machine got a turn every 396 clocks. The verifier
  also checked 12 original programs on E1 in each of three settings.

#### Next package experiment, ranked before building

1. If the paced startup works, remove the last register-level
   shortcuts from the network demonstration. Use **two complete
   packages** from cold reset, filtered SPI for enumeration and
   the program change, and then no serial traffic. A network peer
   supplies the reports after both controllers leave. Check a
   damaged UDP checksum, two live payloads, a lost USB ACK and
   absence of a duplicate Ethernet frame. A judge could follow
   the bits at every external pin without supplying internal bus
   accesses or preloading the answer. Cost is software, the 32
   existing pages and a setup driver. No new cells. The 31,681
   clocks for the earlier switch may no longer fit after the
   slower configuration. Test the actual time budget before trying
   a shorter wait on the last control exchange.
2. Keep the direct choice of eight bytes as the simple control.
   A longer stream of prearranged packets would do less to test
   the connection between the chips. Prefer one complete path.

#### 01:27 UTC · All ten E1 digital suites verified

The package job passed 73 tests, including two page checks. Verified
the ten original ZIPs from [run 51158753845](https://github.com/Tor1121/mimic/actions/runs/51158753845)
and the previous 18 archives. The explicit ten-suite list and default
run of the [reader](../experiments/design3/checks) both returned
`complete: true` with byte-identical [output](../experiments/design3/checks/evidence/e1.json).
Common, device and held-out replay covered 237,869,845 clocks.
There were 32, zero and six expected failures respectively, and
43 deliberately altered models excluded in common. No replay
mismatches. The 16,400 emulator trials cover prefixes only.
This finishes E1 digital readback. The 49% dev4 pilot was in
the build step at 01:26. No placement result yet.

#### 01:35 UTC · Cold start through two filtered SPI ports

* The first unmodified top-level E1 pair completed address assignment,
  configuration and the report on the first run. No direct register
  wires. The separate reader matched 4,388 SPI transactions,
  1,706,494 clocks and all 66 USB packets. Both control readbacks
  and descriptor data passed. All nine endpoint-zero replies were
  fully loaded before their IN tokens. The smallest margin was
  5,214 clocks. The independent reader rebuilt all 37 FIFO words
  and rejected 55 altered commands and service times.
* For report `ad7e7f0080ff5ac3`, selected after configuration,
  Ethernet ran from 1,392,935 to 1,396,023 (end excluded), FCS
  `05359589` in wire order. USB ACK overlap was 62 clocks. The USB
  host made no more accesses after initial enable. The peripheral
  used an external controller, silent after queuing. These are
  digital timings with an ideal common clock.
* The previous switch needs 31,681 clocks. Only 27,646 remain
  between the first trial's completed control service and the
  planned first network input. The last control reply, however,
  was ready 9,618 clocks before the IN. Try the existing shorter
  wait on just this last request, saving about 8,200 clocks
  without adding any instructions. Preload the 32 network pages
  before enumeration. The control endpoint can run in resident
  instructions alone. Reuse the same compiled tops. Extend only
  the simulator to supply a network bit on each edge and suppress
  one ACK at one receiver. Repeat the original unmodified-pins
  case and compare all 15,358,446 raw bytes before relying on it.
* The scratch size scan could not read an active tool's protected
  temporary folder. No need for that folder. A shell quoting error
  stopped an initial cache compression command before execution.
  Started reversible compression of ten inactive compiler headers
  with before and after digests, keeping the active build intact.

#### 01:42 UTC · One scheduled word

The switch test bench initially lacked the repository root on
`PYTHONPATH` (`No module named 'experiments'`). The first filename
`relay.py` also shadowed the report sender and caused a circular
import. Renamed it to `cold_bridge.py`. An offline rehearsal of the
same serial driver observed 31,680 clocks including the guard,
plus zero to five for phase. The two 176-word schedules differ
only at zero-based index 164, 36,700,240 to 36,700,208. They both
request the same 62 control packets. This is a plan until checked
against both packages.

1. Try a bad UDP checksum with valid Ethernet FCS, two valid packets,
   and a lost USB ACK, through both top-level ports from reset.
   Keep all 32 receiver pages resident before starting USB. Any
   change to E1, a direct internal drive or a register transaction
   during the network test would invalidate this trial.
2. If successful, try an intact cable with different reports and
   an extra delay between service calls. Compare commands, wire
   times and publication margin. A failure should identify the
   first missed deadline. Cost is one pair simulation per trial
   and another pin record. No layout changes.

#### 01:45 UTC · Repeat the two-package control

* Reusing the same compiled E1 tops with the new cable model
  unselected reproduced every byte of both files. Compared all
  15,358,446 package bytes and 283,396 bytes of command history.
  The independent [pin](../experiments/design3/boot/pins/evidence/report/receipt.json)
  and [service](../experiments/design3/boot/pins/evidence/report/service.json)
  receipts were byte-identical across builds. Verified the lossless
  archive against the raw recording. Ten more damaged tests were
  rejected, including simultaneous drivers, altered SPI, corrupted
  USB and a shortened frame. Repeated the 55 FIFO and timing controls.
* The ten inactive cache headers verified after lossless compression.
  Their compressed total was 135 MiB. An optional process-directory
  lookup was unavailable. The running simulations have their own
  logs. At 01:42 both remaining interface runs had advanced from
  board to SRAM checks. The sole E1 49% pilot was building on dev4.

#### 01:47 UTC · Reset to a round trip over package pins

* E1 passed the first cold bridge trial. Both controllers used
  filtered SPI from reset. The host port went idle after its
  148th transaction. All 32 receiver pages were already on
  the other chip. The 62 USB enumeration packets and nine
  control publications passed, with 2,385 clocks to spare on
  the tightest IN. The switch started at 1,354,778 after USB
  launch, taking three phase clocks plus the expected 31,680.
  The reader compared every switch input and all 128 MISO data
  bits to the earlier pin sequence after normalizing the lead.
* The controllers left 5,351 clocks before the first network
  input. All three incoming FCS values passed. A damaged UDP
  payload caused no send. Valid reports `ecfe96a539a46629` and
  `ec2375e6a0662f49` each reached the far Ethernet pins once.
  At the peripheral alone the first ACK was hidden for 77
  clocks. The repeated DATA0 got another ACK. Each of the
  two new ACKs overlapped Ethernet by 63 clocks. Total
  4,426 SPI commands, 86 USB packets, 2,181,176 clocks,
  including power-up programming after reset release. A
  mistyped local inspection command stopped before execution.
  Saved the same four readbacks as JSON arrays for comparison.
* Started the second planned trial, cable intact, 96 extra
  clocks (2 µs) per service poll and reports `00017f80ff4bd25a`
  and `ffffffffffffffff`. The second forces a long run of
  USB bit stuffing. Preserve the first result regardless.

#### 01:55 UTC · Same program, intact ACK and more service time

* The second run passed all 85 USB packets and both outgoing
  Ethernet frames. Completed 776 service polls and 4,208 SPI
  commands. The minimum controller margin was 1,869 clocks.
  This switch took 31,683 clocks, leaving 4,307 to spare.
  The new reports needed two and eleven stuffed bits. Frame
  21 returned NAK as expected. The frame checksums in wire
  order were `812a48d0` and `9469dbd1`.
* Reread each lossless archive. All twelve mutations of each
  bridge run were rejected, including both sample edges of
  the ACK and a damaged half-bit in each input window.
  Recounted overlap separately from the recorded levels.
  Both runs have 63 clocks of simultaneous enables and 58
  clocks visible per new report. The SPI-supplied report has
  62 and 57 respectively. [Reproduce all three](../experiments/design3/boot/pins).
* A historical elapsed-time query first assumed the separate main
  reference shared the experiment schema. Limited it to records
  with actual stage times and exit status zero. Nine successful
  rc1 routes took 173 to 296 minutes, median 228. No dev4 time
  estimate is a measurement. At 01:54 UTC the pilot was still
  building. The interface jobs were testing the SRAM model.

#### 01:56 UTC · Ranked before the next simulation

1. **Remove the shared clock from the two-package demonstration.**
   A single timebase can hide sampling problems. Run the same two
   uploads, control service, switch and three Ethernet inputs with
   independent clock edges from reset release. Try equal clocks
   first and require the previous pin recording, including all
   4,426 commands. Then try periods on both sides of nominal and a
   fractional phase. Record both edges at each receiver and resolve
   every driven interval again in the reader. Keep one SPI clock
   local to each chip. Cost is a new external simulator, a reader
   and minutes per comparison. No gate or layout change.
2. If it works, find the exact input timing margin of these traces,
   exposing where a sample near a transition remains untested. This
   cannot prove cable or oscillator compliance. The old single
   direction experiment already found misses near ±2,500 ppm.
3. Keep all layout resources on the sole dev4 pilot until its
   physical and precheck reviews pass. No high-density experiment
   or timed gate job has priority over the pilot.

#### 02:02 UTC · Independent edge scheduler, control first

* Linked a separate two-clock scheduler to the same compiled E1
  package objects. Each SPI controller sees its target's local
  clock. Falling and rising samples are retained separately.
  The tie rule is old drive on both inputs at coincident edges.
  The independent reader works in integer time and projects
  every stable level onto both receiving grids. It also decodes
  USB in each sender's timebase.
* An initial software-only control split the original 86-packet
  recording into two equal-rate receiver tapes. Both readers
  accepted the projection and found turnaround intervals of
  13 to 21 clocks. It is a reader test. Require a fresh pair to
  match it before trying independent periods. The simulation
  reached the switch with both ports idle at 1,881,025 clocks.

#### 02:04 UTC · What to read before a second placement

* The independent edge scheduler matched all 2,181,176 clocks,
  the SPI traffic and both input levels of the original first
  bridge run. The packet and timing receipt matched the projected
  control byte for byte. Began two new runs with peripheral
  period deviations of +93 and −77 ppm, different initial phase
  and with and without ACK loss respectively. Use both checks.
* Priority while the pilot builds is verifying its two review
  archives quickly. Reuse the physical checker on the archived
  feedback and exact DEF. Recheck the ten precheck names and the
  four submission file hashes. Require the same verified layout
  as the original dev4 result. This is a read-only preview. Only
  the twelve-suite check can produce a submission certificate.

#### 02:06 UTC · Pilot review rehearsal

[The two-archive reader](../experiments/design3/layout/pilot.py)
passed 13 tests. Synthetic pilot metadata with the actual twelve
C2 markers passed the reader. Mixing a different placement into
one job, dropping a completion flag, altering the feedback, injecting
an antenna pin violation, changing the SRAM LEF or changing a precheck
file or result all failed. These are parser controls. The physical
pilot is still at the build step. A first search for a separate
certification test filename missed the existing geometry module.
Reused the existing rule-report fixture in the new tests.

#### 02:12 UTC · Two free-running clocks

* At +93 ppm of peripheral **period**, read back 86 packets
  including the missing ACK and the repeated DATA0. Both reports
  reached the wire once. At −77 ppm, with the intact ACK and
  different inputs, recovered 85 packets and the two correct
  frames. The independent reader checks both edges of the local
  clock at each receiver, including ties. Both cases had 62
  clocks of simultaneous output enable on each fresh report.
* The first pass on the faster peripheral gave
  `ValueError: Bad CSn, SCK or spare inputs`. The C++ driver
  waits twelve rising edges on the host. With the chosen phase,
  the peripheral saw eleven. Computed the exact first permitted
  falling edge on the peripheral and required equality there.
  The previous synchronous reader retains its twelve-clock
  default. The same unmodified capture then passed. A separate
  save of the synchronous control failed its immediate re-read
  with `ValueError: Different timing.json`. The missing ACK
  interval was a tuple in memory and an array on disk. Compared
  the original bytes with the earlier control and used a list
  in the reader. That same archive now passes. Neither fix
  changed the driver or any circuit.
* The original 40 synthetic clock-grid tests passed, including
  exact ties, incorrect levels on each edge, overlapping drivers
  and erasing a transfer. Added a first-select test on five
  grids, with early and late negative controls. Rechecking the
  three original recordings too. A scratch log query with
  `tail -6` on two files failed, then worked with `tail -n 6`.

#### 02:16 UTC · Thirty digital archives

* The remaining interface jobs for C2 and D2 passed on
  [run 51189364602](https://github.com/Tor1121/mimic/actions/runs/51189364602).
  Downloaded both ZIPs, verified their digests and read back all
  30 archives from scratch. The [three reports](../experiments/design3/checks)
  each contain ten complete suites. The C2 read also used its
  four decoder repeats and four extra pin proofs. The E1 report
  agrees byte for byte with the earlier one. Both final interface
  jobs passed six board checks at 24 MHz, three at 48 MHz and 15
  with the SRAM model. D2 remains a comparison. The E1 pilot was
  still in its build at 02:13.
* Linked the independent-clock driver again through its documented
  build script with the same checked hardware objects. The executable
  matched byte for byte. The 45 clock and select tests passed.
  Added a check that compares the original synchronous recording
  only with the same oscillator settings, reports and ACK loss.
  Otherwise a new pair of report values would have been compared
  to the old pair. All 46 tests passed. With drift, the first
  positive delay that changes a peer's rising-edge sample is
  4,940 ticks at +93 ppm and 16,976 at −77 ppm across both receivers.
  [Those bounds](../experiments/design3/boot/clocks) say nothing
  about when a packet will fail.

#### 02:17 UTC · Offline pin readback

Reopened all three recordings of the original pin experiment
after adding the selectable first quiet interval to its reader.
All three passed. Cleared the simulator search path and reopened
all three independent-clock captures from their saved bytes.
All three reports matched the first pass exactly.

#### 02:18 UTC · Ranked while the sole pilot builds

1. As soon as the pilot returns, verify that placement against
   its own feedback and final metal. Keep physical review and
   precheck ahead of all other placements. With a passing pilot,
   prioritize three starts of the frozen E1 circuit, then C2.
   One placement and two independent review jobs settle the
   first decision. A layout result also needs every routed test.
2. **Add a propagation time to the two oscillators.** A judge can
   ask whether a report still gets through if a bit reaches the
   receiver one sample later. Run both independent clocks from
   reset again, shifting only the peer's traffic 5 ns each way.
   Recompute receiver samples, replies and ACK loss independently.
   Keep the two zero-delay drifting captures as controls. Require
   byte-identical samples from the new driver at zero delay before
   relying on it. This costs three or four simulations plus the
   reader, with no circuit or test changes. Do not infer analogue
   behaviour or a maximum supported length.
3. Investigate the time cost of the two routed simulations on
   an unchanged simulator. Use the earlier rc1 logs, separately,
   to decide which checks to start first. Do not spend a dev4
   placement on this question or replace a required test.

#### 02:25 UTC · The control for the store measurement

1. Keep the native E1 pilot and its two review jobs first. Next
   are the remaining E1 and fallback C2 placements. A previous
   batch of 36 rc1 post jobs was cancelled in the queue. The
   displayed 171 minutes for every job cannot estimate simulator
   run time. A local rc1 stock process used 166 CPU minutes up
   to about 85,000 interconnect entries. The separate indexed
   experiment had passed loading and was still simulating after
   100 CPU minutes. Give the two stock corners an early start
   on a qualifying layout. Neither local run has a final verdict.
2. For a **whole-chip price for fair pages**, compare B2 with
   a completed C2 dev4 start. It takes one extra placement after
   the lead and fallback starts. Git trees `f4e57fc7` and
   `4554bf95` differ in hardware only in `mimic_store.v` and the
   policy bit definition in `mimic_regs.vh`. Their only other
   differences are the corresponding software constants and
   model. This keeps the output and input controls in both
   circuits, unlike the original 46% two-feature comparison
   which stopped before repair. Require matching initial density,
   kit, source settings and all three corners. Do not claim that
   the difference between full builds isolates the delay of one
   gate. No extra placement has started.
3. The delay reader and 82 clock tests passed. It recovered the
   same three published zero-delay receipts. The first new
   zero-delay simulation matched every byte and event on the
   faster grid. The second is still running. A source lookup
   initially took the revision file `ref` for a directory, then
   read the source from `ref-files`. The older proof page is on
   the verification branch. Searching for a local copy and an
   absent timing filename returned no results. A file search
   stopped on a closed output pipe, so checked the saved logs
   directly.

#### 02:26 UTC · Cable control

The second zero-delay control also passed. The new event queue
reproduced both pin streams and all SPI events exactly, covering
2,181,199 and 2,181,157 host clocks for the two trials. Compared
every other run field after excluding only the changed executable,
driver revision and explicit zero delay. Started the two 5 ns
trials from their original reset inputs, clock settings and data.
The pilot was still building at 02:25.

#### 02:32 UTC · Check the name of the unused input

* Found a mistake in the new pilot reader before the pilot
  finished. I had required both disconnect counters to be zero.
  The original [scorecard](../experiments/design2/scorecard.py)
  requires exactly one disconnected pin and zero critical opens.
  All nine completed ordinary rc1 experiment records have that
  count. The original top intentionally leaves `ena` unused.
  The preliminary geometry fixture had no signal terminals.
* [The package reader](../experiments/design3/layout/ports.py)
  matched the 45 terminals of the archived C2 DEF. Only `ena`
  lacked a cell. All 42 other signals reached cells, alongside the
  two supplies. The full local rc1 pin report independently named
  `ena`. Every dev4 physical job now checks this on the exact
  compressed DEF and the pilot reader checks it again. A swapped
  unused reset still has the right count and failed the new check.
  All 37 pilot, port and geometry cases passed. No test was changed.
  This caught a review error. There has been no such failure in
  the running dev4 layout.
* The separate [paired measurement reader](../experiments/design3/layout/change.py)
  matched the twelve Verilog and header inputs of the original C2
  archive, then refused that rc1 route for a dev4 comparison. Its
  19 tests passed, including a shared GDS, wrong settings, source,
  density, SRAM size and release. Actual dev4 measurements await
  the routes. While locating the files I first searched two
  incorrect scorecard names and a recursive scan reached an
  inaccessible tool scratch directory. Read the original
  scorecard and explicit report paths directly.
* The first 58 complete E1 fault trials each produced a mismatch.
  This is a separate experiment on temporary copies. No new
  layout or circuit revision.

#### 02:39 UTC · Ranked before a live two-chip experiment

1. The 49% dev4 pilot still has priority. It was still building
   at 02:37. Keep the two follow-up checks and all new layouts
   contingent on the preceding results.
2. **Give the judge both packages to run locally.** The earlier
   interactive circuit uses the core's public register bus.
   Compile the entire frozen E1 top including the SPI port and
   reset synchronizer. Instantiate it twice in a single offline
   page. Start both from reset. Use the recorded SPI *inputs*
   to enumerate and change programs, then stop the controllers.
   Only then choose the two reports. Supply those as new network
   signals. Suppress an ACK on the USB cable and let the chips
   decide whether to retry and whether to send another frame.
   The judge can change the bytes, check the cable and compare
   the USB and network pins. Compare every pin at every edge
   against the independent C++ runs before relying on a browser
   result. Cost is a compiler adapter, a pair of clock loops,
   several million digital clocks per trial and one local file.
   No hardware, ROM change, service or downloaded executable at
   run time.
3. First require a usable running speed on a fresh instance and
   exact agreement through reset and SPI reads. If startup is slow,
   keep it visible with progress in a worker. Preserve the existing
   core and single-port images and all existing tests.

Both 5 ns runs completed and the timing reader recovered 86
and 85 packets. Both controllers went quiet at the same times as
their respective zero-delay controls. The additional 85 tests
passed, including an arrival during local drive. Full pair
comparison and archive readback are still running.

The C2 simulation with live network and I²C peers completed both
tests. The first receipt read failed with `FileNotFoundError`
for `no-host-c2-1/audit.log`. The earlier launch had not run that
final command and had no separate outer log. Ran the original
audit on both retained captures and compared each decompressed
CSV directly. All 48,203 and 46,485 change records match E1 and
the upstream copies byte for byte. No SPI access occurred after
cutoff. The seven software tests passed too.

#### 02:44 UTC · Cable comparisons and independent readback

Both saved pairs pass [the reader](../experiments/design3/boot/clocks/README.md#what-changes-with-5-ns-in-each-direction).
Allowing both machines to respond to the change in delay moves
4,561 rising samples at +93 ppm and 3,111 at −77 ppm. Holding
the delayed launches fixed would move only 562 and 599. All
8,859 SPI requests including start clocks are identical to the
two zero-delay runs. Eleven readbacks differ, all PINS or
SM2_ADDR. The slower pair sends 86 USB packets, the faster 85.
Both good frames leave in the exact same host clock intervals
as with zero delay in each pair. Their trailing checksums agree.
All 85 clock and cable controls passed. The minimum time left
to answer a control IN at 5 ns was 1,478 peripheral clocks.
These digital results say nothing about pad voltages or analogue
timing margin.

#### 02:50 UTC · Independent generator and decoder, before browser simulation

Built the page inputs from the SPI drive bytes alone, with the
two clock plans and jitter drawn in advance. It gets two hashes
per plan for each cable setting, stopping at the last peripheral
programming clock. The JS transmitter regenerated all 6000
half-samples of each of the three network stimuli, plus the idle
times, in each of the four staggered-clock captures. The JS reader
recovered the exact frame intervals, FCS, overlap, USB packet count
and limits on interpacket gaps in all four recordings. The first
ACK loss causes a DATA0 retry in frame 21 on both slower runs.
Changing a host token, peripheral data bit, Ethernet preamble
or end pulse fails the check. These first four runs use recorded
pins as a decoder test. No claim for live execution yet.

Started another independent Verilog trial on the faster clock
with 5 ns delay, this time losing the first ACK. Chose
`00ff471180420f2a` so the UDP checksum is zero before substituting
FFFF on the wire, and `fefbf7efdfbf7fff` to exercise stuffing.
The package export is still running.

#### 02:57 UTC · Package export and first browser tests

Yosys completed the package export, including the filtered SPI
port and both reset registers. The small compiler recognized
5,744 state bits and 5,737 logic nodes, plus one RAM. The new
93,115-byte module has no imports. From a fresh instance on each
side, all three output bytes matched Verilog for the first
16,384 clocks of the 5 ns slower run. Started a complete replay
and a separate run which resolves both sides of the USB bus.

The first browser command inherited the chip toolchain Python
and failed with `ModuleNotFoundError: No module named 'playwright'`.
The browser runtime has the module. With that interpreter the
managed browser refused direct file navigation with
`Page.goto: net::ERR_BLOCKED_BY_ADMINISTRATOR`. The new test
loads the identical HTML into an offline browser via an in-memory
test origin so the worker can use Web Crypto. Direct file
navigation in this browser remains untested.

#### 03:02 UTC · Independent reference and browser checks

The new Verilog trial completed at the faster period after 4,430
SPI commands, 2,181,157 host and 2,181,325 device clocks.
[Raw records and measurements](../experiments/design3/boot/bench/evidence/checksum)
are saved separately from the page. Both good reports reached the
network once. The FCS bytes are `08a86fb6` and `a0a11cae`.
The independent reader verified 86 USB packets including a retry,
62 and 63 simultaneous enables and 57 and 58 clocks of symbols.

The in-memory browser check passed the initial example, packet
log, raw Ethernet PCAP, scope cursor, retry selection and layouts
at widths 320, 390, 800 and 1280. The first live browser test
failed its wait for `SPI stopped` because it inspected the input's
own disabled property. The input inherits the disabled state
from its fieldset. Wait on `:enabled` and check the phase text
again. The test, web page and browser harness are new. No change
to any earlier suite.

#### Next checks, ranked

1. Finish the chip-to-chip comparison with freshly resolved pins,
   including the out-of-sample checksum and stuffing data. Confirm
   both compressed downloads expand to the exact independent pin
   streams.
2. Test the other ACK choice on both clock pairs at each delay.
   A visitor can combine these settings freely, so establish a
   full two by two by two control with the original data on each
   clock pair. This costs four Verilog runs, plus readback and
   the portable comparisons. Keep the cross-checker's stimulus
   independent of the recorded outputs.
3. Measure the time needed for initialization. If a large startup
   time hinders repeated trials, keep the full cold start and
   allow another pair only from the exact same locally verified
   point just before the reports, with a fresh fault choice.
   Check by comparing every pin against a second cold run.
   Do not ship any internal state as input to the simulator.

#### 03:05 UTC · First full closed loop in portable code

The browser's next test used an expression in a string and the
strict page policy blocked the test with `Page.wait_for_function:
EvalError: Evaluating a string as JavaScript violates the following
Content Security Policy directive`. Changed the test to use element
selectors and left the policy intact. Also checked scheduling after
a supplemental fault case hit its time limit. The old B1 router
belongs to the layout container. Stopped at the owner check and
made no priority change.

The JS clock driver and both compiled chips have now matched
[the complete slower 5 ns pair](../experiments/design3/boot/clocks/evidence/slower-5ns).
All six recorded bytes match on each of **4,362,195 local clocks**.
The program starts at reset, checks both startup digests, drives
GPIO6 from the two reports, resolves USB and suppresses the first
ACK only at the device. Ethernet carries checksums `06152c9b` and
`7f93f7cf`. The run used 91.6 s of user CPU including the negative
tests and took just under eight minutes on the shared computer.
The full layout-reader regression passed 434 tests. This is a
reader result only. The sole pilot is still in its native flow.

#### Ranked adjustment before further builds

1. More useful than restarting from a checkpoint would be to send
   another pair on the **still running chips**. The host program
   is periodic and the receiver returns to waiting after an ACK.
   Try a second and third pair after the first seven polls,
   without reset, new serial commands, memory import or controller.
   Show which poll carries each and whether a previous loss or
   identical payload on a fresh toggle changes the next one.
   Cost is longer simulation, three new network windows per pair
   and checking clocks across the boundary. Use the existing
   Verilog driver, with at most one deliberately lost ACK in each
   cold capture. Prefer this over a checkpoint if it works.
2. Profile the compiled rising-edge function. Where an entire set
   of data inputs can only be used by registers with a false enable,
   avoid calculating those expressions. Leave the enable, memory
   and reset paths unchanged. Benchmark against the simpler compiler
   on identical inputs. Require agreement before accepting a speedup
   and keep the original if performance does not improve. This
   affects simulation only.

#### 03:09 UTC · Full pin replay and regression

The simpler direct-input control also reproduced all outputs
at 2,181,199 host and 2,180,996 peripheral clocks. The host's
three output bytes per clock hash to
`249f820f83c88748d96fa71696cac0eae570fedbc40df7e68a505b1f6858749c`,
the device's to
`89425d047c7072f50adcc4d9bdccade4c8db41a10316f7624b87b22620f28c51`.
This needed 85.4 s of user CPU. All 434 layout, 99 digital
receipt and 73 selection tests passed, along with workflow lint.
These 606 tests do not award a layout a pass.

Set up a longer Verilog run on the slower 5 ns pair. Keep both
controllers disconnected through 21 polls, lose the first
report ACK of group two only, and repeat the last payload of
each group as the first payload of the next. Also started the
slower, zero-delay control with every ACK delivered.

#### 03:13 UTC · Simulation cost and portable file

The unguarded WebAssembly module is 93,115 bytes. The alternative
emitter first computes enables, reset and RAM logic. It finds all
enables that consume a data node, and groups the later assignments
by that set. It evaluates a group only when one of its consumers
is active, except that sets of more than six compute every time.
There were 5,054 always-needed nodes and 676 conditional ones.
129 of the conditional nodes exceeded the limit. The module grew
to 120,658 bytes. Both reproduced the host's first 180,224 clocks.
The last two 32,768-clock blocks used 18.59 and 18.64 µs of CPU per
clock for the original, 42.72 and 34.67 µs with guards. Keep the
simpler compiler. This comparison is specific to the shared machine.

The complete standalone page regenerated byte for byte, SHA-256
`fcab65c3489e8ed0718bdc03ac76225b407c38cf3c8506c2b24612c81da4beac`.
The live browser reached the two verified SPI prefixes for the
faster device and a 5 ns cable after 456.6 s on the loaded computer.
This is wall time for simulation. The simulated interval is only
about 39.2 milliseconds.

#### 03:15 UTC · Live browser match

The [two-chip bench](../experiments/design3/boot/bench/bench.html)
finished the checksum trial. The page withheld both report inputs
until it had checked the two serial-programming digests. Both
compressed pin downloads expanded to byte-identical Verilog
recordings, covering 4,362,482 clocks. The [browser receipt](../experiments/design3/boot/bench/evidence/browser.txt)
includes the hashes. The capture download preserved both
Ethernet packets with the right timestamps and checksums. The
worker ran offline on the in-memory page. The 5 ns cable,
faster device and erased first ACK produced one retry. Both
reports reached Ethernet once. This is a simulation, with
constant delay and ideal digital input levels.

The new continuous reader initially failed two of four tests.
It compared turnaround limits from the seven data polls alone
to records including all the earlier control transfers. At
+93 ppm and 5 ns that meant 34,259,076–40,740,198 ticks against
24,552,068–42,794,888. At −77 ppm with zero delay it meant
34,038,918–39,860,762 against 24,309,314–41,717,174.
Include control traffic in its interval checks as well.
The existing clock and packet readers stay unchanged.

#### 03:23 UTC · Power on the older C2 reserve, 3.1.0rc1 only

The previously running [355 ps reserve](../experiments/design3/layout/hold-355-rc1.json)
on the C2 48% start passed its
[IR step](../experiments/design3/layout/hold-355-rc1.rpt). Both
networks were connected. At nominal voltage and temperature the
[unrounded report](../experiments/design3/layout/hold-355-rc1-rails.json)
gives 0.193335 mV worst drop on VPWR and 0.178725 mV on VGND.
The earlier flow's check-only library is still part of that run.
Stream-out started. No final qualification credit.

#### 03:23 UTC · Other ACK choice on the slower clock

The continuous reader's four tests passed after restoring the
startup turnaround intervals. The new +93 ppm, zero-delay
[control](../experiments/design3/boot/stream/evidence/slower)
delivered both ACKs, sent 85 USB packets, and kept both Ethernet
frames byte-for-byte at the same times as the 86-packet trial.
No output or input bit outside USB changed. Started the
complementary checks at both delays and both period offsets.
The first edit to introduce the next group failed in the patch
tool because two operations targeted worker.js. Combined them
before applying, with no partial file change.

#### 03:31 UTC · First six-report capture and verification plan

The slower peripheral with a 5 ns cable ran through 2,853,199 host
and 2,852,934 device clocks without another SPI command. The first
seven polls passed the original reader. Its reported margins were
4,296 clocks before network input and 1,670 before the next control
deadline. A separate count found 133 drives including reset. The
longer reader is checking those against all 21 polls. The 23 new
paired ACK controls passed.

The first multi-pair page reproduced byte for byte, but review
found a missing local configuration variable in the worker's
ready message. Restored the local binding and made a short
[worker test](../experiments/design3/boot/stream/worker_test.cjs)
with tiny fixtures for setup, three snapshot transfers, bad
commands and a damaged checksum. This passed. The corrected
221,335-byte page built twice with SHA-256
`4b01339a65dce89751d8e9752828ff5c8f052141a00e9aac5c9d237f165675f0`.
Hold publication for the real browser tests. An attempt to lower
the CPU priority of the old B1 detailed router failed with
`Operation not permitted`. Left its scheduling unchanged.

While the one pilot runs, rank verification work in this order.

1. Reopen the four downloaded ZIPs per ordinary placement in a
   temporary directory. Give a reviewer one command to reconstruct
   the exact chip, compare every source and view used to measure a
   change, and read its original power, extraction, port and timing
   evidence. Use the existing digest, restoration, hold and matched
   route readers. This costs one placement's disk space at a time
   and lets two placements be compared on a small computer. It
   starts no layout and gives no qualification credit.
2. Keep a separate archive list for the twelve post-layout checks.
   Use the actual files to recompute the placement certificate and
   compare that to the original four-archive result. Do this after
   the pilot review. All numerical gates stay unchanged.

#### 03:36 UTC · Same bytes, different USB toggles

The longer reader accepted all 132 packets from the previous run
and found six Ethernet frames, all valid. The payload
`ec2375e6a0662f49` arrived on DATA1, DATA0 and a retry of DATA0.
USB frames 22 and 27 produced Ethernet transmissions. Frame 28 did
not. The two network frames carrying that payload shared FCS bytes
`7f93f7cf`. A zero payload also made it across twice in succession,
in frames 29 and 34. The first two ACKs overlapped Ethernet enable
for 63 clocks, the other four fresh ACKs for 62. The browser's
decoder running on the recorded pins agreed at all three group
boundaries. The original browser wrapper then confirmed the error
in the superseded page, `AssertionError: cfg is not defined`.
Both corrected full-browser runs are under way.

With the faster peripheral and a 5 ns cable, hiding one ACK
produced 86 USB packets and two output frames. The first network
input came 4,116 clocks after the switch, and the control margin
was 1,478 clocks. The first complete ACK comparison at +93 ppm,
zero delay found the first changed device input at rising edge
2,031,302 and host input at rising edge 2,079,075.

All 79 checks of the new placement comparison, archive reader and
matching rules passed. A preparation-only replay is checking
whether rebuilding in a temporary clone leaves the original Git
worktree list alone. This test starts no placement.

#### 03:38 UTC · What a reviewer can see before boot

The first temporary restoration rebuilt the right E1 tree and
inputs. Its wrapper failed on a text diff of two Git worktree
lists. Different Git binaries used one extra space on each line.
All 36 paths and all whitespace-separated fields matched. Recheck
with the same Git executable and its machine-readable output.

Rank the next two page changes before rebuilding.

1. Give direct access to the six-report recording. A reviewer can
   see the same payload accepted twice and the retry suppressed
   without waiting for a cold simulation. Cost is an extra decoded
   example and a second check of the PCAP and packet downloads.
   Keep the worker unaware of both recordings.
2. A phone screenshot of the ready state showed the +93 ppm
   example above the live −77 ppm selection. Show the selected
   settings on the chip diagram and label the recording with its
   own clock and delay. Both remain testable while boot runs.
   These changes need no chip or program changes.

#### 03:45 UTC · New comparison and ranked program work

* Rechecked the refs without updating any branch or tag. The annotated
  tag still peels to `773f7fb7`. From the comparison's `6034bc5c`
  through `d369219d`, main gained 12 commits. The `src` tree is still
  `63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb` and the host library
  did not change. The new deadline test is blob `30b986e8`, the
  exact file already run on E1 and C2. The temporary dev4 build
  passed on repeat with byte-identical worktree lists. This only
  prepared the inputs.
* The second long recording delivered six frames from 132 packets
  over 2,853,157 host and 2,853,376 peripheral clocks. Both new
  six-report recordings passed the independent browser decoder at
  each of three boundaries. The new clock checker regenerated the
  GPIO stimulus for eight combinations and the checksum trial.
  The first multi-group browser check incorrectly accepted the
  example's two table rows before the live badge appeared, then
  stopped with `AssertionError` on the next-group button. The
  corrected wait requires the live badge as well as the row count.
  The 260,773-byte page rebuilt identically, SHA-256
  `26a06869fce0f356f1bbda125c71284854219c8cdc63409be3b0c6ae6abc98a5`.
  Both recorded examples and their packet downloads passed.
* **Layout priority is unchanged.** The following is a separate
  experiment after the published fourth round. The registered
  PXX1 outcome stays **not done**. The original four file hashes
  matched. The missing 256-entry table is in `radio/src/crc.h`
  at the same public revision `794b55ea`, SHA-256
  `4c2d71be4cc63a0fd9560270c896afa166eb188289b49dce9dd0cfe62917829a`.
  Use that additional wire reference openly. Do not use the
  decoder implementation as a specification or change the tests.

1. Drive a complete normal eight-channel frame from a live 16-byte
   input after the host has left. The observer sees the chip derive
   the check, insert zeros and choose each 16 or 24 µs pulse interval
   on its own. Budget three machines, one 512-halfword table,
   the shared CRC unit, one FIFO link and one line coder. Compute
   each nibble's contribution by position. Accumulate the XOR by
   shifting whole 16-bit words with polynomial 1. No precomputed
   frames. At first use IDs 55, 22 and 62, eight centre values of
   1024 and zero flags. Check pad timing directly and with the
   original independent decoder. A changed PIO word must spoil or
   change the reading. Keep all failures.
2. Connect a separate E1 receiver, recover messages from pulse
   widths and identify bad data. Budget one to three machines on
   the other package. Deliver actual transmitter captures without
   retiming, including a damaged case. No layout or RTL changes.
3. If useful, run the successful new 4B programs unchanged in
   model and RTL with options off. This measures compatibility
   only. It cannot give another blind result or change an earlier
   verdict.

#### 03:50 UTC · First pulse implementation

The [transmitter](../experiments/design3/pulse/tx/send.pio) uses
18, 23 and 22 instructions. Generated the reflected byte terms and
compared every entry against the pinned header. All 256 matched.
The first assembly stopped at line 56 with
`'one' cannot be used as a label: it is one of the assembler's own words`.
Renamed that label. The first program then waited at PCs 10 and 9
even after the input sequence. With internal loopback, input pads
read as pulled high. Removed that setting and fed back only pads
with their output enable asserted. The first two machines waited
at PCs 2 and 7 for the first rising strobe, took all 32 nibbles
and reached the check handoff. The output machine started pulsing.
No CRC or timing verdict yet. A separate receiver will measure
the pulses and use a 256-word table with the byte recurrence.

Use one PIO mutation for the bad case. Pack the nibble countdown
instead of the data on the pins, leaving the independent check
calculation untouched. This should give `fedcba9876543210` twice
and the old frame check. The first draft considered lengthening
one low interval. Dropped that idea before any decoder run, since
a receiver can still classify an imperfect pulse correctly.

The temporary [readback](../experiments/design3/layout/reopen.py)
staged the full E1 input with the intended dev4 identity a second
time. All original worktree records matched exactly in machine
format. Still waiting for the first route's own four ZIPs.

#### 03:52 UTC · Receiver and package plan

The independent receiver design uses three machines on a second
chip. Measure low widths, recognize flags and stuffing, then check
the bytes without the transmitter's position table. The 256
generated entries again matched the pinned source. A label named
`one` caused a separate assembly error at line 80. Renaming it
gave programs of 22, 32 and 28 words, plus six setup instructions.
An ID 55 model and RTL run started.

The original adapter built with preprocessor warnings for
`_POSIX_C_SOURCE`. It returned `Loaded pxx1 (1 channels)` at the
specified decoder revision. No annotation has been treated as a
pass. The first six transmission replays are running.

1. Before expanding the list of messages, show the entire transaction
   through package SPI, followed by external data with chip select
   held high. Reuse the compiled frozen package. No simulated host
   can access a register directly. Check input direction, raw pin
   feedback and all pulse widths from startup. The first three
   transmissions must match the core recordings when aligned at
   the first falling edge.
2. Once those agree, use a single boot for IDs 1 to 63 at 9 ms
   intervals with changing channel values. This costs about
   27 million package clocks. Require exact intervals on every
   frame, including a check byte ending with a stuffed zero. Read
   every unedited record with the separate decoder. This is
   simulated digital traffic. No radio hardware is present.

#### 03:58 UTC · Repeated values, with and without a retry

Both extended runs match from reset in the independently compiled
packages. Compared all six pin bytes for 5,706,133 clocks across
the two chips at +93 ppm and 5 ns, then 5,706,533 at −77 ppm and
0 ns. Each case delivered six network frames, each 3,088 clocks
long, through 21 USB polls. No controller activity during the
polls. The four remaining earlier cold starts also matched
their pin records, including the zero UDP checksum example.
The [bench](../experiments/design3/boot/bench) rebuilt identically
at 260,773 bytes, SHA-256
`26a06869fce0f356f1bbda125c71284854219c8cdc63409be3b0c6ae6abc98a5`.
Both browser tests passed offline. One verified the checksum case.
The other tested six live reports, saved both pin traces and
checked the packet logs and PCAPs after each pair. Both tested
320, 390, 800 and 1,280 pixel widths. The long example is available
without waiting for simulation. The three pairs share one reset
and one setup. [Frames 22, 27 and 28](../experiments/design3/boot/stream)
show the effect of the toggle on identical bytes.

#### 03:58 UTC · A second end for the pulse line

The first received ID 55 gave check BCA9 and residue zero in the
model. That first invocation returned no replay log. Require the
recorder explicitly on the repeat. Transmit ID 55 matched RTL
in 226,142 clocks, as did its altered program. The external
decoder read 55 with eight centred channels and BCA9, then 254
with different channels and the old BCA9. It prints the check
but does not prove validity. The independent reader computes it.
The frozen package linked to the pulse probe. Started the first
serial setup and three messages.

1. Feed actual unmodified pulse intervals from the transmitter
   to the receiving package. After programming it once, read five
   words and diagnostics and rearm during the 9 ms interval.
   Budget 12 reads and 7 writes, 5,796 system clocks. Require no
   SPI transfer during any pulse. Check a good and a changed
   capture before the long series.
2. If a short rearm fails, try a complete setup within the idle
   gap, recording the extra service cost. Reserve a fresh reset
   per record for diagnosis only.

#### 04:02 UTC · The bit between a check and the closing flag

One package boot, 648 transactions and 1,508,236 clocks. Final
controller transfer ends at clock 211,468 including the deselect
interval. Every bit from first falling edge through last high
agrees with all three clean core captures. Input strobes start at
212,236 and the first low starts 2,258 clocks after the first
strobe slot begins. Starts stay 432,000 clocks apart. All 512
halfwords decoded from the actual SPI data match the isolated
nibble contributions. IDs 55, 22 and 62 carry BCA9, 2578 and BDDF.

The native reader printed all three IDs, all 24 channels and all
three checks. For 62 it also printed `Header error` and 3F. Keep
this result. The check BDDF ends in five ones. The transport
definition adds a zero immediately after the fifth, including at
the end of the check, and then a raw 7E. The first 0 is pulse
153, from clock 132,032 to 132,800 in the core record. Treating it
as part of the flag gives 00111111. The independent pad reader
takes it as stuffing and sees 01111110. A single last pulse with
no following edge does not get a separate annotation. Do not
change the wire to silence the annotation.

Proceed with the previously ranked sweep. ID 1 includes values 1
and 2046. ID 2 repeats 2046 eight times. The last ID ends in E79F
to test this same boundary. Check the entire continuous record
with both readers. Group any other annotation misses by their
measured cause. Also require an independent receiver to reject
the same boundary with the stuffed bit missing. No change to E1.

#### 04:07 UTC · Pulse checks and negative controls

The [six recordings](../experiments/design3/pulse/tx/evidence/core)
all replayed exactly between the model and RTL. That covers
1,356,852 clocks. A second package reset and serial upload also
matched the three altered recordings, giving six comparisons
between actual package pins and core pulses. Only command 577
changed, at sample 192,012. Its three transmitted bytes were
`90 04 40` in the original and `90 44 40` in the altered run.
Same clock, reply and input data. The external reader gave
model 254 on each altered output. The first two closing flags
of both triples received correct annotations, and both final
checks produced the 3F warning described above.

* 17 archived-record checks and four arithmetic and selection tests
  passed. The arithmetic covers the byte update and accumulation
  for all input messages. Timing is verified on the captures.
* Eight fresh processes reproduced the saved annotations exactly.
  The default command-line Python had no pytest module. Supplied
  the installed pure Python test library to the test process only,
  leaving the decoder's Python 3.12 environment alone.
* The receiving machine's generated ID 55 control also replayed
  on Verilog for 138,435 clocks, including 12 diagnostic reads.
  Its independent construction matched all 63 planned series inputs.
* The [two and six report controls](../experiments/design3/boot/stream)
  passed 27 tests on the saved inputs. A second pass through all
  staged copies is running. No new layout while the pilot runs.

#### 04:11 UTC · Rank a live end-to-end check while the pilot runs

The only active dev4 layout is the 49% E1 pilot. Its next two
independent checks are physical inspection and precheck. Other
placements still wait for both. The companion build currently
changes a source-directory hash. Its two software jobs each
reported one failure in `test_the_front_pages_name_one_build`.
Our branch still has the recorded main source ID `63bf4aca`.
Keep the existing test and the front pages unchanged.

1. Connect two compiled E1 packages directly through one resolved
   wire. Choose the channel values after startup. See whether the
   reader accepts them and inspect the check through SPI. Flip
   one bit of the packer's program word in the serial upload and
   repeat with the same inputs. This time the receiving hardware
   should reject the bytes even when the waveform is well formed.
   Cost two instances of the existing 93,115-byte module, one
   setup on each, then 432,000 clocks per chip per frame. Compare
   every transmitter pin and every receiver SPI response against
   the independent package captures. No change to hardware or to
   submitted tests. Begin with the transmitter while the separate
   Verilog receiver run completes.
2. If the two-package link agrees, let a reader choose the final
   check pulses and see how the two possible flag alignments
   differ. Keep the observed 3F warning and show 7E at its actual
   location. Reuse the same samples and leave recorded and new
   runs clearly distinguished. Cost one offline page and a
   browser verification.
3. Check the three other published 4B examples for compatibility
   with extensions off. Use only the unmodified files. This is
   lower priority than timing, the live link and the measured
   exceptions. No extra credit for a post-draw run.

#### 04:20 UTC · Both chips on one wire

The [receiver](../experiments/design3/pulse/rx) has now consumed
all six unedited core recordings. Model and RTL agree for 1,349,538
receiver clocks. Three accepted with IRQ 18 hex and zero residue.
The changes gave IRQ 1C hex and residues E44C, 7D9D and E53A in
55, 22, 62 order. The receiving chip handled the final inserted
zero in the 62 case. The table check and 864 receiver sampling
windows passed. Testing continuous package readback separately.

The portable sender reproduced the three original transmissions.
The [live pair](../experiments/design3/pulse/live) also delivered its
first ID 55, with IRQ 18 hex and zero residue. For this first run,
recorded MOSI from the receiver's arm and rearm calls using the
model's register bus to plan setup. Reserved 12 fixed read
transactions for each response. The portable receiver starts on
its reset pins and sees only serial input and a single resolved
data line. Check the preliminary schedule against both unmodified
package captures, including every setup and service read and the
exact 97,820-clock programming prefix, before publishing it.

The three additional compatibility tests use fresh copies of the
published files directly from object `d369219d`. Each protocol gets
a separate interpreter and scratch directory. The receiver and
sender trials, negative controls,
all sample files, annotations, error streams and cycle counts are
to be compared with the archived results. The 63-message pulse
sweep is still in progress.

#### 04:29 UTC · Six sender traces and a second reader

The portable sender reproduced all six package traces (3,016,472
clocks, five bytes per clock) and the two pulse digests. All three
original transfers through the two compiled chips delivered the
expected ID, interrupt 18 hex and zero residue. Running the altered
program next. Of 22 receiver checks, 20 exercised a model and a
Verilog chip. All 2,628,213 clocks agreed, including the 1,349,538
from the six core records above. Two arithmetic checks used no chip.
Removing just the final inserted zero caused a receive error, even
with zero residue. The closing flag is a separate constraint.

The first JS check placed the last inserted zero at the core time
of 132,032. Package samples are relative to the strobe slot. The
first falling edge moves from 2,240 to 2,258 and the two zeros
move to 132,050 and 132,818. Checked the two short pulses byte for
byte across both coordinates. All six archived pin streams then
passed the new reader, including negative cases for malformed
edges, a missing zero, a changed flag and SPI timing.

The unchanged first 4B example passed 20 tests and 42,196 replay
clocks. Checking its raw records separately. The dev4 workflow
proposal for the next placements passed actionlint in scratch.
No new layout started. The 474 local layout verification tests
passed. These tests check the readers and their failure paths.
The pilot's own routed geometry still has to pass.

#### 04:30 UTC · Check the adapter's Python path

The first additional compatibility run matched all 15 first-protocol
sample files and decoded annotations. Its strict archive comparison
failed at `Changed fsi/bad-33/judge.err`. All 15 error streams had
an extra `Could not find platform dependent libraries <exec_prefix>`
at startup. The simulator tool bundle's Python was first in PATH
while the unchanged adapter linked to the local Python 3.12 library.
Asking for python3-config in that same shell selected the bundle
again. One direct test with the linked Python's bin directory first
then matched both streams. Repeat in a separate directory using
that PATH throughout. Preserve the original attempt and keep the
comparisons byte-for-byte. The E1 circuit remains unchanged.

The digital record reader passed 99 tests and the decision reader
passed 73. With the 474 layout tests that gives 646. Workflow
lint also passed on the current branch.

#### 04:33 UTC · Rank the remaining checks while the pilot runs

1. Bind each of the two pilot checks to its own archive digest,
   the restored input, all three corners and the matching final
   views. Later, accept those same two archives with the other ten
   only if all twelve record one identical layout. A held version
   has to supply all twelve again. This lets a reader reproduce
   the review from the job IDs even if a later job ran on a
   different documentation commit. Cost one temporary extraction
   at a time, with no hardware, new placement or change to the
   qualification tests.
2. On a pass, put the remaining E1 placements first, then the
   fallback and a matched B2 control for the page arbiter. For
   a pilot inside the floor but below the preferred hold margin,
   check the original and try the separate 330 ps delay selection
   using its own six path reports. Keep the original as a distinct
   result. The earlier 355 ps run is historical only.
3. During that work, finish the independent two-package pulse
   comparison and the full 63-ID run. The receiving package passed
   an initial 545,916-clock trial on the two 55 recordings,
   including the invalid control. Its reset and programming
   commands matched the portable run.

#### 04:35 UTC · Stop the expansion and test the router locally

A new observation at 04:34 changes the previous queue plan. With 50
global routing iterations, main spent 4 h 58 min in that step in
dev4 and timed out during detailed routing. That observation is
about main. The E1 pilot (run 51189364602) is still active. Leave
it to finish. Do not release other densities even if the pilot
passes. Follow the same three choices as the separate exploration
in run 51246483913, on E1 at the pilot's 49% request.

1. Try five overflow iterations with the original half-tree clock
   rule. This limits work per relaxation while retaining spacing.
2. Try ten iterations with the same tree. This spends more time
   to try to reduce Metal3 congestion.
3. Try no extra spacing on the clock tree, with the original 50
   iterations. This removes the relaxation loop at the cost of a
   possible change in clock delays and hold margin.

Compare the duration of OpenROAD.GlobalRouting, the actual Metal3
overflow, and which clock nets lose the rule. Share only an
identical input before the affected step. No Verilog, PDK, LEF,
clock, verification or grid changes. An early stop after routing
is only a local measurement. Require a whole dev4 flow with ample
time remaining, the timing thresholds, physical review and precheck
before releasing more densities. The new two-job and twelve-job
archive reader passed twenty local checks, including mixing held
and original layouts and moving receipts between archives.

The local Docker storage driver would make a full uncompressed
copy per image and per running container. The disk had 3.8 GiB
free, short of even one full unpack. Use the exact amd64 dev4
layers, verify both digests and the selected PDK, and keep the
working tool files in temporary storage. The first range request
returned 512 bytes and the 2,373,235-byte top layer passed its
digest. Fetching the large layer.

#### 04:49 UTC · Dev4 inputs and local controls

* The pinned second layer and the 1,625,305,398-byte first layer
  both passed their SHA-256 checks. For the main layer, all
  175,225 entries occupy a 5,704,325,120-byte tar stream including
  padding. Its digest is
  `ef4c90c56101114e3a6478a4fe62dfd0e1b71fcf63cc2a4418162084a4b0036e`,
  matching the uncompressed reference. The first inventory treated
  absolute tar names as relative ones. Stopped it and read the
  headers and digest in a single pass. Truncating the sorted display
  with head after that produced a broken pipe. The inventory and
  final digest were already on disk.
* Imported the small top layer locally with no network access in
  the container. The first transport, piping decompressed bytes
  through the Docker client, moved only about 2 MiB/s. Stopped
  that copy with `/tools/tar: Unexpected EOF in archive` and
  restarted extraction from byte zero, reading the verified layers
  directly from a read-only mount. The tools and original settings
  come from dev4. This local container has a different Docker image
  ID. It can supply exploratory routing data only. Use the pinned
  official image for a final build. Compressed the old temporary
  copies of captures and earlier archives and gave the older
  local B1 detailed router lower CPU priority. It continues running.
* Staging E1 reproduced the frozen source and tree, the original
  plugin fingerprints and the pilot configuration, SHA-256
  `327bf56cd14042091a7c1c682e353592dfcc5438c6b9dab8429d2fe481279536`.
  The [three settings](../experiments/design3/layout/grt_profile.py)
  only affect the merged configuration. Both 5 and 10 use the
  original half-tree rule. The third keeps 50 iterations and sets
  the rule to none. The same selection is read back for later
  verification or delay repair. Physical and digital checks stay
  enabled. The [report reader](../experiments/design3/layout/grt_read.py)
  read the final congestion table, the three sequences of 15, 18
  and 50 iterations, and nine distinct clock-rule removals on a
  historical B1 rc1 log. That is a parser control only.
* The separate compatibility rerun now matches all 45 and 24
  files for the first two protocols, including stderr. Its 29
  unchanged tests replayed 165,892 clocks. The six pulse links
  also matched all sender samples and all 936 independent
  receiver serial replies. The 468 receiver requests were identical
  in both trials. Exactly 18 replies changed. Four screen widths
  and all twelve downloads on the recorded view passed. The
  four ACK controls and the two longer captures of the USB
  bridge passed from the staged copies too.

#### 04:57 UTC · Try ordinary clock spacing first

* Dev4 resolved the four configurations and listed the same 83
  flow steps for each. The changed keys against the 49% pilot
  were exactly `CTS_APPLY_NDR` from half to none or
  `GRT_OVERFLOW_ITERS` from 50 to 5 or 10. All 86 focused
  reader and setting checks passed before adding archive support.
* The separate 46% trial on main (run 51246483913) with no
  extra clock spacing spent about 4.4 minutes on global routing
  (5.5 to 9.9 minutes on the job clock), Metal3 overflow 6,319
  and total 6,551. Detailed routing was in progress. These
  figures only motivate the order. Start E1 locally with the
  same one change, then measure both shorter caps. No other
  density until we have evidence of a complete flow within
  the budget and the necessary margins.
* Compare ordinary spacing against the default on E1 using
  extracted timing at the same density. Keep all three corners
  and signed setup and hold skew separately. The summary skew
  can select a less extreme value than the slow corner. Skew
  reports include uncertainty and clock reconvergence adjustments.
  A pre-route estimate cannot fill in a missing detailed route.
  If the hosted default stops, look for its saved database at
  the input to the repair step. Reuse only after checking
  provenance against the original run.

#### 05:09 UTC · Account for all the routing time

* Inspected dev4's `rsz_timing_postgrt.tcl` and the actual E1
  settings. Both `RUN_POST_GRT_RESIZER_TIMING` and
  `GRT_RESIZER_RUN_GRT` are true. There are two more invocations of
  the router inside the timing repair after the initial global
  route. The 46% reference on main has no such repair step in its
  status listing. It reaches the first trial detail route in about
  11 minutes. Its total flow time cannot be inferred from that.
* Added [per-corner skew and slack readback](../experiments/design3/layout/clock_compare.py)
  with extraction checks and [repeat-route accounting](../experiments/design3/layout/grt_read.py).
  Kept both clock-skew reports and hashes of the three inputs to
  clock synthesis and global routing in future hosted reports.
  The 65 setting and readback controls passed, then all 67 with
  the repeat calls and a timeout during the last call. Checked the
  six signed skew and six slack reports from a prior local rc1
  route and read both repeated calls from the B1 rc1 timing
  repair as parser controls. Lowered the old local rc1 detail
  router priority again while dev4 loads. All old jobs continue.
* The external package sender finished the [63-model run](../experiments/design3/pulse/tx/evidence/series/receipt.json)
  at clock 27,428,236. The independent reader found 10,165 pulses,
  85 inserted zeros and correct checks throughout. The native
  decoder reported 63 opening flags, identifiers, channel groups
  and check fields, 61 normal endings and two header errors
  (28 and 63, as predicted). The JavaScript reader agreed on
  all slots and caught all 72 readback changes. Packaging the
  paired simulation against the archived receiver logs reproduced
  the identical 215,119-byte offline page. The altered live trial
  passed at 390 pixels with IRQ 28.
* The first compatibility attempt ended with
  `ValueError: Changed fsi/bad-33/judge.err`. The earlier
  `Could not find platform dependent libraries <exec_prefix>`
  line also appeared before the other decoders' usual diagnostics.
  The rerun with a matching Python environment is still running.

#### 05:18 UTC · Local 49% placement started

* Both dev4 layers finished extracting with status zero. The
  runtime reported LibreLane 3.1.0.dev4, OpenROAD
  `dcf36133a369abc8f3c5e5738cd4d82e4903c0e0`, PDK
  `89d42ee6d2fd9b50b86a1aada6fee6673c3e6008` and the
  unmodified SRAM LEF hash
  `a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a`.
  Reclaimed the large download once both layers had loaded.
  The shared 49% E1 placement began at 05:13:50 UTC. Lint
  and its three checkers passed. The real resolved configuration
  and the preliminary resolution from the dev4 wheel differ only
  in the installation path of `FALLBACK_SDC`. The shared run
  ends before the first use of the clock rule.
* Staged a fresh full build with `PREPARE_ONLY=1`, 49%, E1,
  original guide planner and `ndr-none`. Its merged input has
  SHA-256 `dc13ed5ea78c522681c4564eb79a5bd23ee474c030382d257ae2e9d9ce592af1`,
  identical to the local trial. Every Verilog and header digest,
  the base configuration, PDK and custom step hashes matched.
  A separate one-row workflow draft passed actionlint. It has
  no other density. No new hosted layout was started. All 539
  layout controls passed, plus the two new resizer cases in the
  focused run. A status read before `runs` existed produced a
  missing-directory error. The flow was still checking the kit.
* The nine cold-start bridge comparisons passed across
  [39,261,190 host plus device clocks](../experiments/design3/boot/bench/evidence/nine.json).
  These include all four opposite ACK decisions, 18 reports in
  total. The compatibility rerun passed all 41 unchanged tests
  over 2,772,484 clocks and reproduced all 105 archived files.
  [Results and input archive hashes](../experiments/design3/pulse/compatibility/comparison.json).
* The first pulse sweep test failed with
  `ValueError: Different channels`. The decoder swaps the low
  two nibbles of odd channels. The raw byte field matches on
  all 1,134 body and check bytes. Checked the packing in
  `pxx1.cpp` lines 130–134 against the decoder at lines 231–232.
  Kept the raw output and the original field check unchanged.
  The [new test](../experiments/design3/pulse/tx/check_series.py)
  requires that specific failure on each of 63 frames, checks
  every payload byte independently, and predicts all 233
  differing labels on channels 1, 3, 5 and 7. It passed. The
  original all-1024 messages could not expose this. The browser
  also passed two live messages on a single boot, changing to
  model 1 with eight fresh values on the second send. Its wire
  hash matched slot one of the independent 63-model run.

#### 05:26 UTC · Interrupted route controls

* Pushed the first three settings, extracted timing reader and
  independent replays in `fa9e91e` and its parent. The route and
  GDS workflows were skipped as intended. The 99 verification
  tests and 73 comparison tests passed, as did actionlint.
  The current pilot is still building. Restricted the older
  local layout and simulator jobs to three of the five logical
  CPUs. This reserves time for dev4. Its thread settings remain
  those of the hosted job (four flow workers, five OpenROAD
  threads). Local wall times include contention.
* Local E1 lint recorded zero errors, zero timing constructs and
  214 warnings. Of these, 166 were unused parameters, 39 unused
  signals, eight power pins on library cells and one undriven
  SRAM black-box output. The three lint checkers passed.
* The [stopped-run reader](../experiments/design3/layout/partial_grt.py)
  needs both original archives with matching run, revision and
  flow log. One of its first eight synthetic cases failed with
  `Failed: DID NOT RAISE <class 'ValueError'>`. Joining a cut
  line directly to a new command had left only one command
  anchored at a line start. Both readers now reject that join.
  All 55 focused checks passed. Cutting real historical B1
  logs immediately before the last iteration preserved the
  preceding complete calls and left the interrupted time and
  overflow empty. No new layout figures come from this control.

#### 05:33 UTC · Plan for the default comparison

1. Use the original hosted 49% pilot as the half-tree, 50-iteration
   reference if it reaches extracted STA. Compare the normal-spacing
   pilot with the same E1 source and flow. This costs one new 49% run.
2. If the job limit prevents a comparison, preserve the default
   input to global routing. The first 5-iteration trial already has
   the entire half-tree placement, clock and timing repair. The
   dev4 scripts first read the cap in `common/grt.tcl`. The two
   shorter caps and the original cap can therefore use that
   identical checkpoint without repeating placement or CTS.
   Require a different approach to the timeout, and keep the
   default's full routing and all subsequent checks. A partial
   result, a different chip or a shorter cap cannot stand in for
   default timing. Continue to hold other densities.
3. Compute local time from each complete process report as well
   as from the router log. The local machine has four CPUs of
   quota and five visible CPUs. Two short samples of host CPU
   steal showed 53% and 62%. Keep hosted and local wall times
   separate. Started reversible compression of 53 inactive local
   intermediates, checking each uncompressed SHA-256, so that
   the three router trials can retain their input databases.

At step 6 of the local 49% flow the sequential mapping contains
2,783 flip-flops, 2,963 latches and 40 clock gates. This is before
combinational mapping. The area printed here omits all unmapped
gates and cannot be used as a whole chip figure.

#### 05:39 UTC · Retain the clock-tree inputs

* In the [reference experiment](https://github.com/Tor1121/mimic/actions/runs/51246483913)
  on main at 46%, step 41 went from minute 5.5 to 9.9 with
  `none`, and 9.4 to 30.0 with `half` and a limit of five.
  The respective final Metal3 overflows were 6,319 and 6,653.
  Total overflow was 6,551 and 6,800. The step timings are
  differences of rounded progress readings. They do not include
  detailed routing. These are dev4 reference observations only.
* Added an optional local `original` cap to the shared half-tree
  route. Verify the actual command in the CTS log as well as
  the resolved rule. Check the complete state on both sides of
  the step boundary. The new [placement reader](../experiments/design3/layout/placement.py)
  also saves both headers, all three pre-route SDFs, physical and
  logical netlists, ODB, SDC and DEF. Checked the file naming on
  an existing B1 checkpoint, then ran 79 passing routing and
  timing controls. The revised one-row workflow draft passes
  actionlint. It remains unlaunched.
* On the historical D2 50% rc1 archive, the separate indexed
  SDF experiment completed in 28,398.78 wall seconds with
  8,092.00 CPU seconds. The checks on 8,388,608 common log bytes
  and on the alternate runner's complete output passed, including
  243 commands, 8,920 pin samples and 104 SRAM read responses.
  Two diagnostic lines from the unmodified SDF preparation child
  preceded the JSON. Kept that output. Redirected the child's
  diagnostics to standard error in the comparison command.
  Started a second audit over 29,360,128 common bytes. The
  original simulator continues independently.

#### 05:54 UTC · Recovery and ordinary clock spacing

* The machine disconnected during step 12 at about 05:41 UTC.
  The exact transport error was `exec-server transport disconnected; failed to resume exec-server session: recovery timed out after 45s`.
  The E1 records from steps 1–11 survived. Both local containers
  exited 255 when the workspace restarted. The hosted default
  pilot did not stop. The two incomplete legacy rc1 runs stopped
  at B1 routing repair and C2 355 ps Magic streamout. Their
  existing measurements remain historical. No new rc1 launch.
  The partial C2 address jobs each left the line
  `Three receive windows and two fault controls passed` and no
  address receipt. Do not count those as completed.
* Recovered the dev4 runtime, PDK and original LEF at 05:48:09.
  The first independent comparison of five restored directories
  failed with `AssertionError` because the first archive uses
  absolute names beginning with `/nix`. After accounting for
  that prefix all 2,911 entries matched, including the hashes of
  all 2,554 regular files totalling 2,479,193,350 bytes. The
  version, PDK, OpenROAD and LEF selections also matched the
  first launch byte for byte.
* Verified compression of the interrupted 34th inactive file,
  completed the other 19, then losslessly compressed 126
  inactive rc1 intermediates, 2.9 GiB down to 578 MiB. All the
  recovered hashes matched. The archive prefix audit and
  regression jobs had no exit records. Repeated both from
  scratch. All 573 layout tests, 99 verification tests, 73
  comparison tests and actionlint passed. The indexed audit
  agreed over 29,360,128 bytes. Restarted the original simulator
  using the same image, VPI and delay hashes with a fresh output
  directory. The alternate output is a separate control.
* Rebuilt the identical E1 placement inputs at 05:48:12 UTC.
  The [synthesis statistics](../experiments/design3/layout/routing/e1-49-synthesis.rpt.gz)
  and the netlist both matched the first launch byte for byte.
  The netlist SHA-256 is `8eb6d66f7e3e765f9fe63b8c039b4e67414367eec6b87338d8e0c76f71f1e1c0`.
  Final counts are 2,779 flip-flops, 2,963 latches and 40 clock
  gates. This is the expected 5,742 bits for timed tests. The
  mapped area is 482,798.61 µm² before placement, excluding SRAM.
* [GeneratePDN](../experiments/design3/layout/routing/e1-49-generate-pdn.log.gz)
  reported `[ERROR PSM-0069] Check connectivity failed on VPWR.`
  and `[ERROR PSM-0069] Check connectivity failed on VGND.`
  **before** the SRAM stripes existed. The flow continued. Kept
  both raw diagnostics. [ExtendPowerStripes](../experiments/design3/layout/routing/e1-49-stripes.txt)
  replaced six tile stripes on each supply with eleven stripes
  following the macro pins in 1.412 s. The required
  [Mimic.CheckPowerGrid](../experiments/design3/layout/routing/e1-49-grid.txt)
  started with that step's exact output, confirmed both nets
  connected, and left two empty error reports in 0.710 s.
  The later checker at step 32 passed. Both measured counts and
  their sum were zero. All 35 step boundaries up to detailed
  placement matched. Reported the two early diagnostics before
  starting the next step.
* The shared run ended successfully at 05:53:48. Initial placement
  density was 49.00%. At 05:54:00 UTC launched local CTS with
  ordinary spacing. Matched all ten input views, confirmed the
  only resolved change was `CTS_APPLY_NDR` from `half` to `none`,
  and verified `-apply_ndr none` in the actual command. Added a
  [continuation](../experiments/design3/layout/grt_finish.sh)
  through all remaining native steps. The reader verifies the
  handover into the first antenna check and every state through
  extracted timing. All 86 routing and clock controls passed.
  Hosted qualification still requires its full independent job.
* The [receiver](../experiments/design3/pulse/rx) preserved
  38 rows before interruption. Repeating the run from reset
  reproduced all 38 and completed all 63 in 27,313,820 package
  clocks. The MISO data recovered 504 of 504 requested channel
  values. All CRC residues were zero, including both trailing
  stuffed zeros. See the [receiver attempts](../experiments/design3/pulse/rx/attempts.md).
* The [fault campaign](../experiments/design3/faults/e1/results.md)
  detected 117 of 120 independent edits of the E1 changes. Two
  bad reset edits did not build. Four split controls, 16 proofs
  and 16 expected counterexamples resolved the one timeout.
  Edit 80 preserves behaviour when the wait phase is clear on
  entering measured mode. Switching modes during an armed wait
  without restart can expose the change at clock 50. The
  [attempts](../experiments/design3/faults/e1/attempts.md) include
  recovery of 116 completed records after the restart. All ten
  damage and readback tests passed. E1 itself did not change.

#### 06:00 UTC · Direct checks on the shared placement

* The alternate archive round trip used the actual ten CTS inputs
  in a relocated experiment directory, 128,213,125 bytes in all.
  Hid the old runner path and recovered all ten hashes. Checked
  the revised one-row workflow with actionlint. Its placement
  artifact has a separate name from the archives downloaded by
  the twelve post-layout jobs.
* The current 580 layout tests, 99 verification tests, 73 decision
  tests, four lookup tests and ten E1 fault tests passed. Read
  back the 504 channel values independently from the compressed
  receiver evidence. The browser file in the delivery folder and
  the committed two-package build have identical bytes. The
  two alternate timed audits give identical results. Both
  detector injections appeared, 200 ps apart.
* Main's 46% dev4 trial with ten iterations per sequence went
  from minute 6.4 at the end of step 40 to minute 45.7 at the
  end of step 41. Metal3 overflow was 6,140 and total overflow
  was 6,277. All three reference trials are in routing repair.
* E1 used twelve CTS delay buffers and inserted 4,763 hold
  buffers before global routing. Its first ordinary-spacing
  global route started at 05:57:04. Record the final congestion
  table once it is complete.

#### 06:04 UTC · First E1 route with ordinary clock spacing

The [local dev4 measurement](../experiments/design3/layout/routing/e1-49-ndr-none.json)
took 398 seconds in the global router, 402.432 s for its step,
456.918 CPU seconds and 587 seconds from CTS to the end of that
step. The [log](../experiments/design3/layout/routing/e1-49-ndr-none.log.gz)
contains one 50-iteration sequence. No clock net required a
relaxation. Metal3 had 31,341 overflow out of 32,291 total.
`[WARNING GRT-0115] Global routing finished with congestion. Check the congestion regions in the DRC Viewer.`
The step was successful. E1 had 43,889 routed nets and occupied
727,044.39 µm² at this point. The typical-only estimate **before**
global routing was +5.511657 ns setup and +0.562118 ns hold.
The other two corner values in the incoming state date back to
pre-placement analysis. None is an extracted timing result.

Started the downstream antenna check from that first route and
the 5-iteration run from the same detailed placement. The new
clock command uses `half`. The only change to the default
resolved configuration was the iteration budget. The initial
antenna scan on the ordinary route found 66 net and 67 pin
violations before diode repair. Check the final layout separately.

#### 06:09 UTC · Isolating the cost of double spacing

The half-tree run reached global routing at 06:07:51. Started
the 10 and 50 iteration references at 06:07:56 from the 5
iteration run's exact input to the router. The only resolved
differences from the default are the separate caps of 5 or 10,
or ordinary clock spacing in the first trial. These local
routes overlap in time, sharing four CPUs. Report both CPU time
and elapsed time. Use a whole hosted job to assess the time limit.

[Compared the clock trees](../experiments/design3/layout/routing/e1-49-spacing.json)
after CTS and again after hold repair. Each had the same 12
delay buffers. The netlist and SDC match. At both points the
entire DEF matches after accounting for 42 rule definitions and
91 assignments to the same clock nets. All seven comparison
tests passed, including a changed pin, a changed spacing and a
rule assigned to a data net. Only `common/grt.tcl` reads
`GRT_OVERFLOW_ITERS` in the dev4 OpenROAD scripts. Verified
the four values in the step environments. The ordinary trial's
antenna repair added nine jumpers, 61 diodes and another 12
jumpers. Its count went from 66 to 58 to 11 to zero before
the reroute. Check antenna violations again at the end. The handover
state matches at every boundary from that first global route
through the input to timing repair.

#### 06:13 UTC · Reading clock costs separately from spacing

* Found the cause of the repeated sequences in dev4's
  [router source](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/fastroute/src/FastRoute.cpp#L1588-L1757).
  The counter has already advanced when the limit test runs.
  With cap 5, the early sequences show 1 through 4, then
  `GRT-0273` and another 1. A rise counter can also end a
  sequence early. The [warning](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/fastroute/src/FastRoute.cpp#L1863-L1900)
  means the router marked a net soft and reset its edge cost
  to one. Check the output DEF to find the surviving rule
  assignments. The first 36 warnings in the raw five-iteration
  log each identify a different net in the input list of 91.
  Ten reader tests passed. The ordinary route gives zero for
  both counts.
* Compared the four typical timing reports at the input to
  global routing. The files match exactly between the trees.
  A precision check using the post-route reader on *mid-route*
  data failed on 5.51166 versus 5.511657064532493. The
  single-corner OpenROAD step rounds its state to six significant
  digits. The separate three-corner OpenSTA step kept full
  precision on all six checks in the pre-route test. Keep the
  exact comparison for the final three corners.
* Compressed and read back 45 inactive log, report and duplicate
  snapshot files, from 882 to 95 MiB. SHA-256 matched for each.
  Reread the ordinary global route and compared the clock trees
  again on the preserved outputs. Both reports were unchanged.

#### 06:20 UTC · First half-tree result and progress on ordinary spacing

* [Five iterations per sequence](../experiments/design3/layout/routing/e1-49-iters5.json)
  finished at 06:19:03. The router reported 666 s, the step
  671.164 s and the process 537.040 CPU seconds. The
  [raw log](../experiments/design3/layout/routing/e1-49-iters5.log.gz)
  has 101 iterations in 25 sequences, 34,688 Metal3 overflow
  and 35,210 total. All 56 warnings named distinct clock nets.
  [Checked the output DEF](../experiments/design3/layout/routing/e1-49-iters5-rules.json)
  and found all 91 assignments intact. Ordinary spacing used
  80.122 fewer CPU seconds and gave 3,347 less Metal3 overflow.
  First `GRT-0273` appeared after 30, 83 and 563 seconds
  of step time on the 5, 10 and 50 iteration runs, respectively.
* Timing repair on the ordinary tree ran the global router
  again, 694 s, 33,661 Metal3 overflow out of 34,670 total.
  `[WARNING RSZ-0062] Unable to repair all setup violations.`
  was the setup resizer's result against a 1.20 ns target.
  The final estimate at this stage was +1.078 ns on
  `_51215_/D` after 13 inserted buffers, 28 upsizes and
  five pin swaps. The hold repair estimated +0.250 ns on
  `_51783_/D`. During the second reroute in this step,
  `[WARNING EST-0026] Missing route to pin hold19237/A in net _00000_.`
  was the first of a series ending at the 1,000-message
  limit. The warnings came during iteration 3. Check the
  extracted connections and the real timing separately.
* The local stock simulator completed at 06:19:04 on the
  historical D2 50% rc1 slow image. The [entire comparison](../experiments/design3/speed/full.json)
  passed. Both 32,289,452 log bytes and 3,320,652 path bytes
  matched. Stock elapsed time was 1,810.581 s with 1,361.559
  CPU seconds on the replacement machine. No timing speedup
  can be inferred across the machine change.
* Prepared a separate local precheck environment from the
  recorded support revision and its Python requirements.
  The old environment's KLayout Python package was 0.29.12,
  below the required range. The new one uses Python bindings
  0.30.14 and the dev4 KLayout executable 0.30.12. Ran the
  unchanged upstream checker self-tests for this technology,
  21 passed and 54 skipped. The actual submission precheck
  still needs all ten tests with no skips, using the hosted
  environment's pinned dependencies. All 69 current controls
  for clock comparison, route logs and SDF lookup passed.

#### 06:25 UTC · Locate Metal3 demand on the die

* The plain Python environment did not contain the OpenDB module.
  Used `openroad -python` in the same dev4 image to read all
  23,422 grid cells of each completed local global route. The
  first ordinary map had a combined positive excess of 31,340.
  The router's directional sum was **31,341**. The five-iteration
  route gave 34,688 by both methods. Checked the formulas in the
  corresponding source revision. The [map](../experiments/design3/layout/routing)
  uses stored cell values. The measurement table uses the actual
  final congestion report.
* Ordinary spacing spread the excess over 10,300 cells versus
  7,921 at five iterations. Only 63 ordinary cells needed at
  least eight more tracks, compared with 1,485. The peak was
  17 for both. The local file writer initially rejected the
  two extensions on the HTML template. Corrected the file
  name check. Both offline browser passes compared the colour
  of every cell, moved to a chosen coordinate with the keyboard
  and tested the 8+ filter at desktop and phone widths. The
  second pass used the more compact phone legend.
* The two interrupted tagged workloads on the historical C2
  gate netlist finished after 302.363 s. The request at 40%
  started at 48% on rc1. Checked the netlist hash before
  starting. All three receive windows and two fault controls
  passed, followed by the second workload. Started the RTL
  check against the same tag.
* Used a historical C2 rc1 archive to exercise the new final
  [connectivity reader](../experiments/design3/layout/connections.py).
  It matched all 43,897 nets and 144,781 terminals, with 270,442
  resistors. All 16 controls passed, including a broken resistor
  path, a changed pin, the wrong unused port, and incomplete
  reports. This tests the reader only. The 607 layout, 99
  verification and 73 decision tests passed along with actionlint.

#### 06:27 UTC · Timing repair done, custom step stopped

* Ordinary spacing's last global routing call took 491 s.
  The [full repair log](../experiments/design3/layout/routing/e1-49-ndr-none-repair.log.gz)
  has 32,151 Metal3 overflow and 33,084 total, with 44,189
  routed nets. The three calls took 1,583 seconds. The combined
  timing repair step cost 1,322.287 wall seconds and 1,333.439
  CPU seconds. The final placement at that step had 44,302
  instances. All 334 distinct pins named by `EST-0026` remained
  on the recorded 157 nets. Every one had positive overlap
  with a Metal1 guide in the actual database. A guide proves
  no electrical connection. Check all nets on the final SPEF.
* At 06:27:43, `Project.RepairRouting` stopped in
  `Mimic.AvoidSRAM`, `verif/layout/obstacle.py:118`.
  [Full failure](../experiments/design3/layout/routing/e1-49-avoid-error.log)
  on `tech = block.getDb().getTech()` with
  `AttributeError: 'dbBlock' object has no attribute 'getDb'. Did you mean: 'getDft'?`
  Informed the user before continuing. Kept the original step,
  exit code 1, inputs, logs and settings.

#### 06:31 UTC · Direct technology lookup for dev4

* Read the available methods on the actual OpenDB objects.
  `block.getTech()` returned the very same object as
  `db.getTech()`. Changed that one lookup in the design3
  **build copy**. Verified the entire planner before and after
  by digest. The first local manifest write failed with
  `FileExistsError: [Errno 17] File exists: 'evidence/flow-inputs.json'`.
  Kept the initial manifest separately, reinstated the original
  planner and repeated the adaptation. Only the extra file hash
  distinguishes the two manifests.
* The comparison on independent database loads changed 14
  boxes on two nets and moved one short connection horizontally
  with each method. Both serialized outputs matched exactly.
  Resumed at the failed step at 06:29:33 using the saved
  incoming state. The live guide step produced the same
  [database bytes](../experiments/design3/layout/routing/e1-49-avoid.json)
  a third time. The detailed route started. This local recovery
  cannot qualify a placement or provide an uninterrupted job time.
* The six new adaptation controls first looked for the planner
  before staging and failed with `FileNotFoundError`. Rebuilt
  it in scratch from its two original patches. All six controls
  and the existing 30 dev4 checks passed. A clean preparation
  of E1 at 49% with ordinary clock spacing reproduced both
  manifests, the planner, all source hashes and the resolved
  choice of the dev4 PDK. No additional layout was started.

#### 06:42 UTC · The last of the short global routing trials

* The 10-iteration profile finished at 06:40:35. The router took
  1,952 s and the full step took 1,957.032 s wall and 1,601.519 s
  CPU. There were 25 sequences of nine iterations and one of ten.
  [The log](../experiments/design3/layout/routing/e1-49-iters10.log.gz)
  shows 31,007 Metal3 overflow out of 31,384 total. This was the
  lowest excess on Metal3 of the three trials. Ordinary spacing
  finished 25 min 54 s sooner for 334 additional units of excess.
  The estimates are from four shared CPUs.
* Both caps softened costs for 56 nets, 55 of them in common.
  The outliers are SM1 FIFO clock nets for words one and two.
  All 91 nondefault assignments remained on each DEF. The two
  DEFs matched byte for byte and the databases differed. Checked
  [the three maps](../experiments/design3/layout/routing#where-is-congestion-concentrated)
  offline in a browser. All 70,266 cells matched. At ten
  iterations no cell exceeded capacity by more than seven.
  At five, 1,485 cells needed eight or more extra tracks. The
  count for ordinary spacing was 63.
* The restored guide step's incoming state matched the last
  original output exactly. Added an archived control to the six
  lookup tests. Repeated all 34 spacing, lookup and continuity
  controls with the third run present. All passed. Compressed and
  checked 14 inactive files from the five-iteration trial.

#### 06:49 UTC · Interrupted local jobs and a hosted timeout

* The machine disconnected around 06:43 UTC and returned on a
  fresh boot at 06:48:55. The ordinary-spacing detailed route
  had reached 30% of iteration zero in the temporary guide test.
  The local default had entered iteration three of its fifth
  sequence, 199 starts in all. Neither yielded an output. Moved
  the two interrupted steps to a separate directory. Preserved
  both logs, all completed states and the guide inputs. The C2
  RTL replay had passed the first of the two workloads. Only
  three of the eight ten-iteration scratch files had finished
  compression and verification.
* At 06:49:21 the [hosted default at 49%](https://github.com/Tor1121/mimic/actions/runs/51189364602/job/158104145659)
  stopped with `The action 'Build the frozen E1 circuit at 48 MHz with LibreLane 3.1.0.dev4' has timed out after 337 minutes.`
  Collection then printed `ValueError: Missing or duplicate project-repairrouting`
  and `Process completed with exit code 1.`
  [Exact lines](../experiments/design3/layout/routing/e1-49-hosted-default-errors.log).
  Reported both failures before proceeding. The log endpoint
  initially returned `BlobNotFound` during upload. Obtained
  the full log after the job finished.
* Read [both archives](../experiments/design3/layout/routing/e1-49-hosted-default.json)
  twice with the SHA-256, run, revision and flow log checks.
  The first global route took 10,607 s, 10,611.66 s for the
  full step. It reported 32,109 Metal3 overflow of 32,453
  total. **Corrected at 09:49.** The log displayed 1,000
  iteration starts from 21 sequences before suppressing
  further messages. At least 1,006 starts and 22 sequences
  were needed. Costs fell on 57 nets. The second call stopped at 728
  starts with 46 nets relaxed. Step 45 was still in progress.
  No final congestion table there, no detailed route, no
  extracted clock data and no verdict on the remaining checks.
* Restored the dev4 tools from the two original archives after
  checking both sizes and digests. The first source digest
  command ran from the wrong directory and reported
  `no file was verified`. All inputs passed from the chip root.
  All 2,554 saved tool files matched. The directory comparison
  stopped on 11 extra entries under KLayout, six Python cache
  files in five directories. Moved those caches aside to
  repeat the full comparison. No binary or library was edited.

#### 06:51 UTC · Keep the two comparisons at 49%

* All 2,554 tool files and the directory listings matched on
  the second read. At 06:50:56 restarted both interrupted
  steps on the same inputs. Compared the serialized incoming
  states for both and checked the new guide database byte for
  byte against the one saved before the disconnect.
* Launch only the 49% hosted ordinary-spacing pilot. The
  default job provides a first global route for comparison.
  It cannot supply the extracted reference. Preserve the new
  pilot's placement at the clock tree input for replay. The
  default local run continues from the original common clock
  tree with all 91 rules and a 50-iteration cap. The 113
  routing, archive and connection tests passed. The workflow
  passed actionlint. No other density is enabled.

#### 07:03 UTC · Measure the congestion at its source

* [Hosted ordinary spacing at 49%](https://github.com/Tor1121/mimic/actions/runs/51269938222/job/158372051856)
  on `fbce177` began at 06:54:33 UTC and its build at 06:54:53.
  One layout job. No other density. Rechecked both local
  continuations. All inputs and the chain of states into the
  custom step matched. The eight inactive files from the
  ten-iteration run compressed from 146 to 22 MiB. Verified each
  digest after decompression. At 06:56:14 confined the local
  default router's main thread to CPU 1 and the ordinary-spacing
  probe to the other four virtual CPUs. They continue to share
  the same four-CPU quota. OpenROAD still has five threads per
  command. Local times include that competition for CPU.
* Found a reason to read each skew report separately. On the
  [pre-placement control](../experiments/design3/layout/routing/e1-49-skew-control.json)
  the unqualified fields matched the fast corner while the slow
  one was worse. This is a test of the reader only. All six
  signed skews matched the raw corner entries within 0.0000004 ns.
  The six slack values matched exactly. The reader now names every
  limiting corner and records clock pin names and edges to show
  when the worst pair changes. The first inspection looked for
  a mid-route corner subdirectory. Those reports are one level
  up. All 36 clock and continuation controls passed.
* Counts from the guides alone were ambiguous. Counting horizontal
  cell boundaries using nominal width gave 246,539 on Metal3.
  Correcting the oversize last cells gave 246,164 horizontal and
  seven vertical. They do not reproduce the router's 246,180,
  so keep the official table. A separate estimate based only on
  Metal1 guides peaked at 1,509. Replaced that shortcut with a
  [direct geometric bound](../experiments/design3/layout/routing#why-is-ordinary-clock-spacing-still-crowded).
  Count each net only once per vertical cut, and only when two
  complete pin boxes lie on opposite sides. Verified the boxes
  against every terminal shape in a second pass. The first pass
  and the shape-checked pass agree at all 238 cuts at each stage.
* The maximum is 1,502 nets before timing repair, at 568.8 µm.
  Only 22 are clock nets. After repair it is 1,522 at 612.0 µm,
  with 23 clocks. The 30% reserve leaves at most 1,100 preferred
  horizontal tracks on an ideal unobstructed cut in this model.
  127 of 238 cuts exceed that budget at both stages. This does
  not count detailed wires or predict their spacing violations.
* The 17 new controls include a direct comparison of all
  21,952 ordered triples of positive-width intervals on an
  eight-point grid. Repeated the browser checks over all 70,266
  grid cells. The new cut plot matched the recorded signal and
  clock counts at every position before and after repair, at
  desktop and phone widths, for six displayed budgets. Only
  the original 30% was used for these runs.

#### 07:06 UTC · Rank the next checks before changing anything

1. Finish ordinary spacing at 49% and read the actual worst
   paths. This can demonstrate a complete hosted build under
   six hours. The default continuation is needed separately to
   quantify the change in skew. No change to the circuit, clock
   constraints, density or checks.
2. Locate where the 1,502-net peak develops by reading the
   existing placements at fixed coordinates. This costs a few
   database reads. It can distinguish extra wire introduced
   during placement from crossings introduced by clock and
   timing buffers without running another layout.
3. If congestion defeats a real route, prefer reducing physical
   demand at 49% over reporting more estimated capacity. The
   [earlier experiment](architecture.md#lesson-1-getting-it-to-fit-at-all) found that
   reducing the reserve on every layer from 30% to 20% raised
   the first detailed routing count from 48,900 to 57,500
   despite eliminating reported global overflow. In dev4
   `gpl.tcl` also reads layer adjustments before placement.
   Changing them can move the cells. Either a placement test or
   a change on Metal3 alone would need its own full build and
   checks. Neither has started.

All 639 layout tests, 99 verification tests and 73 decision
tests passed. Actionlint passed. The default local router logged
the same six cost reductions on its first restart as before the
machine interruption.

#### 07:11 UTC · Follow the same vertical line through placement

* Read six existing databases at the first route's 238
  coordinates. No new build. The design repair before detailed
  placement and the detailed placement wrote identical databases.
  The early databases have no routing grid. Checked that they
  have the same die, database units and track count, and that
  every instance is placed or fixed before using the later grid.
* At 568.8 µm, the count goes from 1,417 to 1,452 during design
  repair and placement. The clock tree adds 17 there. Timing
  repair after clock synthesis adds 33. All 238 signal counts
  and 238 clock counts agree before and after the first global
  route. The peak moves to 612.0 µm during the next timing repair.
  [All five stages](../experiments/design3/layout/routing#when-does-the-peak-form).
  A separate reader rebuilt the printed table from the archived
  arrays. All 54 projection, clock and continuity checks passed.
* The placer increased the area used in its internal congestion
  model by 47.76%. Its minimum weighted congestion during the
  nine routability iterations was 1.3410 at an internal target
  of 0.7383. After placement the score was 1.2993. These are
  independent of the 49% initial placement request. The observed
  effect is specific to this placement. On the separate dev4
  main trial the placer's inflation was 79.03% with considerably
  less Metal3 overflow. Inflation alone cannot rank designs.
* The local global router restarted its 50-iteration sequence at
  07:04:22. Its step log was still buffered. Compared the first
  six relaxed net names through the live flow log. All matched
  the six from before the interruption. The provisional detailed
  route reached the same intermediate count of 13,233 at 30%
  of iteration zero on both machines. This is a progress count
  inside the router. No design rule verdict yet.
* Checked the native dev4 IR step's inputs. It requires a SPEF
  and the database. Wait for actual extraction before reading
  either rail. No proxy supply measurement was attempted.

#### 07:27 UTC · Distinguish the first extraction and trace the branches

* Rechecked both local resolved configurations. The only changed
  key is `CTS_APPLY_NDR`. Verified every step handover from
  global routing through the SRAM guides on the ordinary run.
  The default is still inside the first global route. At
  07:17:33 confined the five detailed routing threads to three
  CPUs to reduce competition with the router. This changes wall
  time. The tools, five-thread setting and output checks are
  unchanged. Reversibly compressed 11 older inactive files from
  547 to 63 MiB, checking every expanded SHA-256.
* The separate [probe reader](../experiments/design3/layout/clock_local.py)
  recovers signed skew and slack per corner from
  `trial-metrics.json`. This file survives when the custom step
  discards the first detailed route. Require a real routed wire
  length and count of violations. It correctly refused the
  current in-progress run at the missing file. Twelve older
  records served only as file format controls. The 47 tests
  include refusing to compare the first route to a final
  extraction. No first or final extraction for E1 yet.
* Read the positions from two DEFs. A scratch search first
  included nets among the instances and then misread escaped
  brackets. Restricted the search to components, removed the
  escapes and repeated it using both actual databases. An early
  trace mistook 19 intentional clock loads for broken buffers.
  Count a clock load as a receiver and still require every other
  buffer to have both pins. One exploratory expression broke
  when embedding a regex end marker. Ran it again with the
  literal pattern. Matched both databases at every cut against
  all the earlier terminal projections.
* [After timing repair](../experiments/design3/layout/routing#which-signals-need-those-crossings)
  1,325 distinct connections at 612 µm have terminals on both
  sides after following buffers and delays. An extra 194 branches
  of those trees and 10 other nets must cross. Seven connections
  have no individual net with pins on opposite sides. The total
  is 1,522, of which 23 are clocks. Instruction bits all occupy
  the right end of the die. Neither the instruction latches nor
  the five PC bits per machine directly drive a net that needs to
  cross here. X, Y, ISR and OSR contribute 107. Logic gates
  separate trees. This is no evidence that moving a whole bank
  would solve congestion. No new layout launched.
* Adding tables to the map broke its existing row count at
  `assert page.locator("tbody tr").count()==len(rows)`. Changed
  the cursor's details to description lists. Both map and section
  checks passed unchanged. The additional browser check initially lacked
  `playwright` in the chip environment. Ran it in the browser
  environment and checked all eight branch numbers at all 238
  points in both stages at 1,280 and 360 pixels. All 7,616
  displayed values matched the archive. No external requests.

All 669 layout tests, 99 verification tests, 73 decision tests
and actionlint passed. No existing test, chip input or layout
control changed in this investigation.

#### 07:31 UTC · Check the newer programs for the observed IRQ WAIT case

Repeated the original [instruction census](../experiments/design3/merge/irqwait/SURVEY.md)
without altering its scanner or old receipt. Added three local
files since the original snapshot. The two new pulse files
both contain IRQ WAIT and a side-set declaration. They are in
different programs within each file. Addresses 14 and 24 issue
`c320` and `c025` with no side field. Still only two active
IRQ WAIT side writes among 6,804 local words outside the demo.
The 26 official example and five SDK files, the board and
Python images, and the inventory of 18 captured uploads remain
unchanged. Read the seven additional fourth-round sources
directly from `d369219d`. Both assemblers agreed on 409 words in
21 programs. None was IRQ WAIT. A second census matched both
new receipts. Local program checks do not establish the absence
of dynamically constructed instructions.

#### 07:33 UTC · Ranked physical checks while routing continues

1. Keep the two local routes and the single hosted 49% pilot
   first. Finish the current detailed routing, repair, extraction
   and native checks unchanged. No other density is running here.
2. Check the signal connections in the actual GDS against its
   routed netlist. This is independent of the DEF and SPEF check
   and of the accepted SRAM outline explanations. The [upstream
   extractor](../experiments/design3/layout/README.md#did-every-signal-reach-the-right-pins-in-the-gds)
   at `fd01b0dc:verif/final/layout.py` extracts
   Metal1–4 and the intervening vias, using the SRAM's pin shapes.
   The judge gets a direct test of the delivered geometry,
   sensitive to an extra short even if no earlier file changed.
   Rehearse first on the old C2 40% request and a damaged copy.
   Cost is two extra local reads, a temporary copy and no
   placement or circuit change. The scratch reader matches
   Git object `2271afe93fc893ceca6ef76005036e3bb4720df5`. Use
   isolated graph libraries. Never modify the original GDS.
3. Defer longer repeats of the inherited waveforms until one of
   the routing processes releases CPU. Both active runs share a
   quota of four.

#### 07:44 UTC · First complete optimization iteration inside the probe

* On the local 49% dev4 trial with ordinary clock spacing,
  [iteration 0](../experiments/design3/layout/routing/e1-49-ndr-none-probe0.log.gz)
  took 48 min 55 s wall and 2 h 24 min 23 s CPU. Saved the raw
  flow-log section through the start of iteration 1. Its expanded
  SHA-256 is
  `0c58c7d1905e2c914df845c6227ae9a3f5abddec7ac90f87755afe02733e9d92`.
* The progress line at 100% said 53,785. The completed iteration
  recorded **68,369** markers, exactly 14,584 more from the
  recheck row. Use the latter. Summing the five rows gives
  3 cut spacing, 11,713 metal spacing, 1 off grid, 14,584
  rechecks and 42,068 shorts. The layer totals are 66 Metal1,
  52 Via1, 43,237 Metal2, 139 Via2, 22,367 Metal3, 32 Via3 and
  2,476 Metal4. The first scratch parser had a quoted newline
  in the layer pattern. After correcting it, both sums matched.
  These are issues raised in an intermediate search. Neither
  signoff DRC nor extracted slack is available. No other density
  started. The default router had started more than 260 iterations.

#### 08:39 UTC · GDS comparison with a deliberate fault

* On the C2 40% request, 48% start, **3.1.0rc1 only**, the
  upstream extractor matched 43,787 signal nets, 43,852 cells
  with labelled pins and 43 ports. It took 56.536 s of CPU
  in 30 min 27.778 s of wall time at low priority. Added a
  [second check by physical location](../experiments/design3/layout/pin_graph.py)
  to distinguish even equal cells with the same pin counts.
  The first read stopped at `Bad component` on a filler carrying
  `+ SOURCE DIST`. Inspected all entries and handled that field
  and `+ SOURCE TIMING`. Unrecognised fields still fail.
* All 104,229 locations and orientations agreed, including the
  SRAM and 60,377 filler or decoupling placements. All 43,771
  connected nets agreed on the exact identities of their 144,529
  pins. Only `ena` and 15 isolated clock-load outputs have one
  terminal. The second independent extraction reproduced the
  first digest in 63.945 s CPU, 29 min 10.646 s wall. Verified
  the original inputs again. [Control record](../experiments/design3/layout/rc1-c2-40-pin-graph.json).
* On a disposable copy only, the stock Metal4 bridge joined
  clock and reset. Their labels moved onto the same extracted
  net. The first comparison stopped as expected with
  `ValueError: net count mismatch 43786 vs 43787`. All placement
  entries still agreed, then the second stopped with
  `ValueError: Different physical connections on 2 nets`.
  All 36 pin and resistor comparison tests passed. These checks
  abstract the SRAM to its pins. No E1 GDS yet.
* E1 **3.1.0.dev4** at 49% remains on the first detailed route.
  Local optimization iteration 1 took 42 min 01 s wall and
  1 h 59 min 37 s CPU. It left 39,214 markers, 29,730 on Metal2,
  8,690 on Metal3 and 794 on Metal4. The progress reader first
  assumed seven columns. This table lists only layers with
  markers, so read the header and check the sum. The first two
  iterations took 90 min 56 s combined. These are local times,
  separate from the hosted trial. A direct comparison of the
  console warnings initially found no names because they had
  wrapped. The raw step log confirmed the first 33 spacing
  reductions in order against the hosted default.
* At 08:00 the earlier root verification runs for `fbce1775`
  and `13cfca02` showed cancellations on all six jobs, with no
  failed step. The dedicated hosted E1 pilot kept running. No
  root cancellation was requested here.

Repeated the complete reader suites and the stored negative check.
All 690 layout tests, 99 verification tests, 73 selection tests
and actionlint passed. Root tests and documentation for `5ef9cf27`
are green. Its verification jobs are still queued. The live raw
step log has since confirmed the first 41 spacing reductions.

#### 09:14 UTC · Local routing and next physical choices

* The ordinary 49% dev4 routing probe completed iteration 2 in
  42 min 57 s wall, 2 h 01 min 58 s CPU. The first three
  iterations took 2 h 13 min 53 s. The count fell by just 2,556
  to 36,658. Metal2 had 27,625, Metal3 had 8,203, Metal4 had
  828 and Via2 and Via3 had one each. Neither the hosted pilot
  nor either local comparison has extracted slack yet. The
  buffered step log matches the first 46 names in the hosted
  default's clock cost reductions.
* Read the [last global routing grid](../experiments/design3/layout/routing/e1-49-ndr-none-resized-metal3.json.gz)
  before the SRAM detour. Of 63 grid cells needing eight or
  more extra tracks at first and 91 at the end only five were
  in both sets. Added a comparison to the map. The original
  three maps and all 23,422 bins of the extra one passed in
  the offline browser, including the threshold counts and
  reset on a narrow screen. Use the router's 32,151 for the
  last overflow. The cells sum to 32,149.
* In a scratch copy only, prepared the 10-iteration option at
  49% for the hosted pilot. The bundled interpreter lacked
  PyYAML. Used the system copy. Verified the job condition and
  single router selection were the only semantic differences.
  Actionlint passed. The merged input and the independent
  result from the saved run matched byte for byte. No dispatch.

Ranked options for the same 49% request, before any new trial.
Keep the ordinary and default comparison running and keep **all**
checks. The other densities remain on hold.

1. **Delay placement buffer retention.** The first timing pass
   at 0.632 overflow retained 4,627 extra cells. At 0.193 the
   placer deleted 4,630 and created 4,626. With ordinary clock
   spacing, test retaining changes only below 0.30. Timing
   feedback remains on. Let the placer work on wire congestion
   before it commits that early buffer tree. A judge could see
   the same design complete routing with less horizontal wire.
   Cost one global placement first, about 37 MB of local data,
   then compare pin crossings at the same 238 cuts. A poor
   result stops here. No claim of timing from a placement.
2. **Change when the placer measures congestion.** If necessary,
   measure it closer to the finished placement. Keep the initial
   49%, normal spacing and the original buffer settings. One
   more placement. The same pin comparison measures how much
   the physical distribution changes.
3. **Use ten routing iterations.** Already measured on the
   unmodified placement. It had the smallest peak excess at
   seven but removed only 334 units of Metal3 overflow at an
   extra 25 min 54 s of router time on the first call. That is
   a weak reason to spend a whole hosted job while almost all
   crossings at the peak are ordinary signals.

A useful physical change should reduce both the peak and the
sum of excess crossings. Signoff still needs a whole build from
source. These tests do not change the circuit, adjust the track
reserve or provide a way around a checker.

#### 09:22 UTC · What changed after the first three routing iterations

* Checked the [strategy](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/drt/src/dr/FlexDR.cpp#L1570-L1581)
  in the pinned source. The first three request full rip-up.
  Iteration 3 switches to repairing violations. The [new reader](../experiments/design3/layout/routing/iterations.py)
  checks the layer and category totals separately. The
  [local excerpt](../experiments/design3/layout/routing/e1-49-ndr-none-probe2.log.gz)
  includes the whole earlier excerpt and ends at the start
  of iteration 3. Verified ten tests including the incomplete
  tail, extra rechecks and a return to iteration zero.
* **3.1.0rc1 control only.** In four C2 archives, iteration 2
  to 3 of the initial probe went from 24,617 to 2,611 at a
  48% start, 26,556 to 2,360 at 49%, 25,296 to 2,281 at
  50% and 25,209 to 2,312 at 51%. Read all 132 summaries
  from 16 invocations. Each invocation ended at zero.
  Some skipped iteration numbers. Do not infer that E1
  will see the same reduction.
* **3.1.0.dev4 only.** Confirmed equal results for the
  [original placement](../experiments/design3/layout/routing/e1-49-place-base.json)
  on the 238-cut reference before testing any change. At
  09:15:43 started the [retention test](../experiments/design3/layout/routing/place.sh)
  from the checked output of step 29. Kept E1 at 49%, used
  ordinary clock spacing and changed one resolved value from
  unset to 0.30. The input to the placer matched byte for
  byte and the same large clock fanout warning occurred. The
  minimum congestion estimate improved from 1.3410 to 1.2092.
  After the second timing pass the **final** estimate instead
  rose from 1.2993 to 1.3071. A lower interim score can mislead.
* At 09:22:04 [the pin count](../experiments/design3/layout/routing/e1-49-place-retain.json)
  confirmed 11,641 excess crossings against the earlier
  15,036, a 22.6% reduction. Peak 1,460 at 590.4 µm, up
  from 1,417. The 86 cuts over 1,100 compare with 103.
  Cells increased by 32 and cell area by 248 µm². The step
  took 374.282 s wall and 351.939 s CPU with low priority.
  No further steps on this placement. At 09:22:12 started
  the second diagnostic at the same density, resetting the
  buffer control and asking for a congestion check at 0.21.
  That number controls when to measure, leaving the reserved
  tracks and the 49% placement target unchanged. All eight
  new map and reference tests passed.

#### 09:25 UTC · One different approach to placement

1. **Ask the router where to spread cells.** The present
   estimate can improve while the busiest cut worsens.
   OpenROAD [accepts a placement flag](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/gpl/src/replace.tcl#L19-L27)
   to use its global router for the in-placement estimates.
   The [implementation](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/gpl/src/routeBase.cpp#L305-L319)
   does a first assignment at each check. A judge would see
   the same chip if that reduces the demand for horizontal
   wires enough to route within the job limit. It costs a
   series of estimates during placement. It does not change
   how many iterations the subsequent real router may run.
   Test the one option locally after the 0.21 screen. Keep the
   original 49%, all timing feedback, and the 30% reserve.
   Use one subclass of the dev4 step because the option is
   absent from its public configuration. Verify its Tcl against
   the installed version and the one expected option. Leave
   both active flows and the normal build unchanged.
2. **Stay with the original placement.** No added step.
   Prefer this if it completes with the required margins and
   the first option does not measurably reduce crossing demand.
   A measurement of congestion is still far from a timing result.

#### 09:34 UTC · Second placement and a check on an archived DEF

* At 09:30:30 the [later congestion test](../experiments/design3/layout/routing/e1-49-place-later.json)
  finished. Minimum 1.3118, final 1.3128, 36,199 instances,
  516,598 µm² excluding the macro. The 238 cuts required
  211,984 crossings, 13,395 above the ideal track budget.
  The peak at 568.8 µm rose by 25 to 1,442. Its 486.636 s
  step took 350.990 s CPU. No further steps. Confirmed the
  only difference to its actual placement command was
  `-routability_check_overflow 0.21`.
* Loaded the exact dev4 placement command file with SHA-256
  `b293515d3bf5ac4bdd45498f9de9d842926f16eeb078c78ec48bfc683dffb547`.
  The [router-feedback screen](../experiments/design3/layout/routing/router_place.py)
  uses a new file with one extra argument. Confirmed the same
  step input and every setting on the original 49% placement.
  Started it locally at 09:30:34.
* Rank a further check ahead of any new build. Use the same
  archived C2 DEF as for the extraction feedback control. Read
  that file with the unmodified dev4 LEFs. Check the imported
  grid with empty initial metrics. Extract a new SPEF directly
  from the DEF in dev4 and use it to test both rails with its
  native IR reader. Cost a local conversion, RC extraction and
  grid analyses. No new placement or route. This can find a
  reader or supply failure before waiting for a new GDS.
  The step needs a routed file. Neither an unrouted E1
  database nor a historical SPEF supplies these inputs.
  Confirmed selection of the native steps, original C2 source
  and exact DEF and SDC digests at 09:33:54. E1 still needs
  its own extraction.

#### 09:35 UTC · Feedback from the router during placement

* The experimental dev4 placement step returned the exact
  same settings and input state apart from its step name. It
  took 277.412 s in the process report, 216.789 s CPU. The
  Tcl copy SHA-256 was
  `027bdf78177a72f93f505b120d6654b801f048d527d68d25f422166f76c09691`.
* The separate crossing reader stopped at
  `ValueError: Different grid or die`. Reported it before any
  further layout. The older reader expected the placer to leave
  no routing grid. The new step left one in its output. No
  change to any placement or check. Inspected the saved
  database and required 239 × 98 coordinates, all 23,422
  capacities, 1,691 tracks, the same scale and die and
  placements on every instance. All matched. Used the actual
  grid for the read. That included 36,179 placed cells and
  one fixed macro. The reader now handles this case.
* [Router feedback](../experiments/design3/layout/routing/e1-49-place-grt.json)
  increased both counts. The peak grew to 1,508 crossing nets
  at 604.8 µm, excess to 18,124. There were 111 cuts above
  1,100. The step used 516,460 µm² of standard cells. Stop
  here. The original placement remains the only one in the
  routing comparison. The three extra controls used only the
  global placement stage. All 20 focused tests passed.
* At 09:35:44 started the archived C2 supply control. Its
  def-to-database conversion completed with the selected LEFs.
  The archived database and SPEF were absent from the input
  directory. This is independent of the frozen E1 builds.

#### 09:41 UTC · Native IR reader checked with the previous DEF

* [Fresh dev4 read](../experiments/design3/layout/feedback_cases/#can-dev4-read-both-supplies)
  of the same existing C2 layout used for the Magic check.
  Loaded its DEF and constraints, with digests checked against
  its old receipt. The two power checks had no inherited
  counters and no errors. Native RCX extracted 43,772 nets.
  The unused `ena` has one pin. Matched every other pin
  and the full resistor connectivity separately, 43,771 nets,
  144,529 terminals and 270,084 resistors. The new SPEF and
  database hashes differ from the historic copies.
* The dev4 IR step returned zero with both rails connected.
  At nominal 1.2 V and 25 °C the worst drops in the report
  were 0.193 mV for VPWR and 0.175 mV for VGND. Program
  [warning retained](../experiments/design3/layout/feedback_cases/c2-supply-control/warning.log).
  No source locations were provided, so the values can be
  inaccurate in a packaged part. The control took 5 min
  27.563 s at reduced priority. The grid, RCX and IR steps
  took 91.647, 45.279 and 181.152 s. No new C2 layout and
  no inferred E1 result.
* The 710 layout, 99 verification and 73 decision tests and
  actionlint all passed. Two more tests passed on the control
  report and its inputs. The live default step had matched the
  first 50 names in the original hosted warning list.

#### 09:50 UTC · Correct a limit in the default router log

The local run reached `[INFO GRT-0102] message limit (1000)
reached. This message will no longer print.` and kept working.
Reopened the original two hosted archives and verified their
digests. Their first route has that message as well. The earlier
count of 1,000 was the number printed. The [source and bound](../experiments/design3/layout/routing/#hosted-default-at-the-same-49-request)
show at least **1,006** actual starts and **22** sequences
on the hosted default. Six more nets appear after printing
stops. Changes can apply to a group, so do not count six
sequences. Corrected the earlier entry and added the separate
visible count and lower bound to the reader, stopped-run
archive and interactive view. The actual runtime and all
overflow figures are unchanged.

The first 941 individual starts visible in the buffered local
step log include 50 clock cost reductions in the same order as
the hosted job. The local flow log has also printed 1,000 starts
and 51 names. The original three routing results, including the
ordinary timing repair, reread exactly. All 46 focused tests
passed, including inherited suppression on a second call,
a stop before a final table and three malformed logs.

#### 09:58 UTC · First targeted repair on the ordinary clock route

* The [new local excerpt](../experiments/design3/layout/routing/e1-49-ndr-none-probe3.log.gz)
  extends the earlier bytes through iteration 3. It took
  47 min 33 s wall and 2 h 00 min 47 s CPU. Four iterations
  total 3 h 01 min 26 s and 8 h 26 min 45 s CPU. The first
  targeted iteration removed 61.6% of the markers, leaving
  14,080, including 10,297 shorts, 3,778 metal spacing,
  four rechecks and one off-grid marker. There were 10,089
  on Metal2, 3,453 on Metal3, 536 on Metal4 and two on Via2.
  These numbers cannot substitute for final design rule checks.
* The archived default flow log occurs twice in its report ZIP,
  so the initial search for one filename ending in `flow.log`
  stopped at `ValueError: too many values to unpack (expected 1)`.
  The two hashes agree. Read the timestamped end of
  `evidence/flow.log` and checked it against the raw step log.
  Its last six clock warnings are 384–390 seconds apart.
  The gap between the first warning after the message limit
  and the final congestion warning is 2,332 s. The corresponding
  first post-limit local warning came at 09:52:24 UTC.
* Rechecked storage before extraction. The first scratch
  destination already existed. The next command had unescaped
  parentheses. On a new path 19 inactive local copies
  compressed from 411 MiB to 77 MiB and rechecked by SHA-256.
  No input to the two active flows changed. All 718 layout,
  99 verification and 73 selection tests passed. Actionlint
  passed. The routing pilot is still running on the hosted
  runner.

#### 10:00 UTC · Which router should be the fallback at 49%?

1. Continue ordinary spacing and the true default with full
   timing and signoff work first. The push `782452a` kept
   both jobs running and triggered no new layout. The one
   draft now names the archived power checks separately.
2. Extend the existing local ten-iteration measurement just
   through timing repair. Its first global route had the lowest
   Metal3 overflow and no cell eight tracks short. The most
   crowded cells of the ordinary route moved during repair.
   Check the same point for ten before spending a hosted job.
   This reuses its actual complete global-route state and
   matches both antenna steps, diodes and the timing resizer.
   Cost two calls inside the resizer, on spare CPU at reduced
   priority. It cannot qualify a layout or give extracted skew.
3. Hold the five-iteration run at its current boundary. It
   already needs 3,681 more Metal3 tracks in overflowing edges
   than ten and has 1,485 cells short by at least eight tracks.
   No new density, hardware, track budget, or check setting.

#### 10:04 UTC · Change the start of placement, still at 49%

The ten-iteration timing repair is active at low priority.
The first placement puts the 2,048 instruction latches on
the right. In the pre-placement DEF the two largest nets
are reset and clock. The next four are bit zero of the four
program counters with 219 to 226 terminals. Then come all 16
shared instruction inputs with 152 to 164. There is a gap down
to 134. The initial conjugate-gradient solver uses a 200-pin
cutoff and skips at equality. This suggests two distinct tests
of the initial conditions. Keep both timing and routability
feedback, all 31,587 nets in the design and the rest of the
flow intact.

1. Use 150 for the first solve only. This removes the pull
   between the banks from the shared inputs during that solve.
2. If needed, include each machine's busiest program-counter
   net instead by moving the cutoff to 257. Only reset and
   clock will be above the limit.
3. Judge both by crossings before clock synthesis. Seek a
   reduction in both the peak and the sum above 1,100 at the
   original 238 coordinates. Charge one placement step each.
   A promising result would still need global and detailed
   routing and every check. Keep priority for the original
   clock measurements. No other hosted job or density.

#### 10:08 UTC · Preserve the first route's signed clock pairs

* The ten-iteration continuation started at 10:01 UTC. Its
  starting receipt matched the earlier one byte for byte.
  It passed the first antenna check and entered the repair
  of antennas. The original probes retain just a summary,
  so a separate [local reader](../experiments/design3/layout/probe_reports.py)
  now waits for the temporary snapshot of the ordinary
  first detailed route, without editing the run or keeping
  its directory open. It saves state and text reports only.
  The attempt started at 10:07:49. No provisional timing yet.
* Queried all nine original class names and the snapshot
  order inside dev4. Added checks for the state chain,
  all three corner reports, and identity to the metrics
  used by the repair. A broken join, different metrics,
  missing report or altered skew must fail. All 56 focused
  checks passed. These extra reads never supply a final
  timing result.
* Counted the pins on the actual pre-placement DEF. The
  sixteen shared inputs each drive the corresponding 128
  instruction latch D pins. Ran the first solve at 150 from
  10:04:58. The solver had the same 31,552 movable cells
  starting at the centre and a different first residual,
  0.00371459 against 0.00368234. Verified the second command
  at 257 without running the placement yet.

#### 10:13 UTC · First reduction in both measures at 49%

* The 150-pin placement finished at 10:11:33. The separate
  placement reader initially reported `AttributeError: 'NoneType'
  object has no attribute 'getGridX'`. It had treated the
  name of the diagnostic step as proof the step invoked the
  router. Reported the exact error before the second trial.
  Use the one actual command line to distinguish the router
  trial from both initial solvers and reject mixed commands.
  Read the same output against the reference grid and verified
  the two DEF and ODB hashes. No repeated placement.
* [The 150-pin result](../experiments/design3/layout/routing/e1-49-init150.json)
  was 393.816 s wall, 288.428 CPU, 36,198 cells and 516,594
  µm² excluding the SRAM. The peak was 1,314 at 590.4 µm
  instead of 1,417. Sum above the ideal 1,100 fell 48.8%
  from 15,036 to 7,699 even though all crossings rose 1.0%.
  Machine 2's instructions moved near the centre. Started
  257 at 10:12 UTC. All 64 focused tests passed.
* Next, measure the best of these two directly through its
  first global route with ordinary clock spacing. Break ties
  by the sum of excess, then total crossings. Use the exact
  placement output with all intermediate steps through clock
  synthesis and post-clock repair. Compare Metal3, total
  overflow and time. Cost one global route at reduced
  priority, no new hosted job or density.

#### 10:18 UTC · Include all four program counters in the first solve

The [257-pin log](../experiments/design3/layout/routing/e1-49-init257.log.gz)
uses just one extra argument to global placement. The step
took 381.768 s, 286.879 CPU, 36,192 cells and 516,554 µm² of
standard cells. It improved every crossing measure against
both the 150 result and the control. Peak fell from 1,417 to
1,270. Only 60 cuts were above 1,100. The sum of excess fell
57.2% to 6,442 and total crossings fell 0.3% to 214,448.
The DEF now puts the instruction banks of machines 0 and
2 in the middle and right, with machines 1 and 3 on the
right. Verified both against the original input database.

At 10:18:36 started the [local route measurement](../experiments/design3/layout/routing/initial_route.sh)
for 257 only. The grid checker passed after the header step.
The original trials sharing a single placement are still the
exclusive source for the clock comparison.

#### 10:24 UTC · Review the one pilot without assuming an outcome

* All 733 layout checks, 99 verification checks, 73 decision
  checks and actionlint passed. The 257-pin continuation
  reached clock synthesis. The ten-iteration variant reached
  the resizer after both antenna steps.
* Made an [interim working page](../experiments/design3/decision/progress.py)
  showing the two pinned references, observed and inferred
  Pico rows, local E1 routing times and separate blanks for
  results that still require extraction. It can display
  one stage of extracted timing at a time. The separate
  qualification command remains unchanged.
* The CAD Python environment lacks ReportLab. System Python
  has version 4.3.1. Its first render rejected the Unicode
  minus sign in the temperature because the font lacks it.
  Used the same signed temperature notation as the decision
  page. Checked the rendered A3 page and extracted the text.
  It has one page, a blank author, 12 historical timing and
  repair rows, the measured Pico totals and no selection.

#### 10:34 UTC · Where the time went on the first main comparison

* The [first ordinary reference](../experiments/design3/layout/routing/#does-a-quick-first-route-suffice-on-main)
  ended with `gave up after 335 minutes`, despite the green
  wrapper. Informed the user. Checked the 20,784,551-byte
  archive by digest. The first global route took 258 s,
  overflow 6,319 on Metal3 and 6,551 overall. Iteration
  52 left five shorts. Seven complete stubborn iterations
  and an eighth still working at 80% cost at least 198
  minutes together. No final timing. This was another
  circuit at a different start with no post-global-route
  resizer. No change to that branch.
* The local E1 ordinary route completed iteration 4 in
  30 min 57 s, down from 14,080 to 8,241 markers. It left
  6,111 shorts and 2,130 spacing markers. Their metal-layer
  counts were 5,756 on Metal2, 2,117 on Metal3, 365 on
  Metal4 and three on Via2. Only in-progress routing.
* The version pins are in the two LibreLane
  `nix/openroad.nix` files. The initial search under the
  dependency repository returned two 404s. Confirmed dev4's
  `dcf36133` with its guide patch for local nets. Read
  [the detailed router](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/drt/src/dr/FlexDR.cpp#L1101-L1162).
  Stubborn tiles can test nine cost pairs for each expanded
  box. A small number of markers does not bound runtime.
  No tool, option or check changed.
* The [257-pin placements](../experiments/design3/layout/routing/e1-49-init257-cuts.json)
  still reduced excess by 45.6% at the input to routing.
  The peak fell by only 3.4%, 1,502 to 1,451. Compared all
  238 counts after placement, clock synthesis and hold repair.
  The separate reader repeated the three measurements on the
  same input files byte for byte. All 12 focused checks passed.

#### 10:40 UTC · Ranked next steps for the six-hour limit

1. Finish the ordinary and default comparisons unchanged.
   Their initial clocks and source netlists are controlled.
   Read the 257-pin route before drawing a conclusion about
   the first solver. The five-iteration main trial also
   ended with `gave up after 335 minutes`. Verified artifact
   17652779461. The last 55 markers were 25 shorts and 30
   spacing markers. The first global route took 1,231 s
   with 6,653 Metal3 and 6,800 total overflow.
2. If the 257-pin placement still has more than 10,000
   overflow on Metal3, try a different way to supply the
   horizontal wires. The dev4 technology LEF defines Metal1
   as a horizontal routing layer with 1,691 tracks. The
   original settings reserve it for cell connections and
   power. The SRAM LEF obstructs the entire macro there.
   Test the unused gaps between cell obstructions and rails
   on the original ordinary route's input state, same 49%.
   Start signals on Metal1. Set the non-leaf clock range
   to Metal2 through Metal4, same 30% reserve, all
   obstructions, actual power stripes and checks. Cost one
   local global route. This estimates demand only. Risks
   include pin access, antenna, rail spacing, min-area,
   density and additional RC. A clean table alone would
   not suffice for any selection.
3. Do not retry the five-iteration case as a full layout.
   The public reference stopped during the same phase
   which is consuming time here. Retain the 60-iteration
   detailed route and the original antenna budget. Inspect
   actual violations before changing how they are repaired.

#### 10:47 UTC · The new placement helped, but congestion remains

* The 257-pin trial at 49% finished global routing at
  10:46:42. The post-placement continuation took 28 min
  7 s at low priority. The [router](../experiments/design3/layout/routing/e1-49-init257-route.json)
  took 817 s in an 824.142 s step, with 588.580 s CPU.
  Metal3 overflow fell 36.0% to 20,070, combined overflow
  to 21,002. Estimated wire decreased 21,693 µm to
  5,209,999 µm. It still reported `[GRT-0115] Global routing
  finished with congestion. Check the congestion regions in
  the DRC Viewer.` This is a warning. The step returned zero.
  Reported it before the next diagnostic.
* The continuation reader verified all 11 handovers, the
  resolved settings, clock command, input, step log and the
  pre-route pin counts. The 10,000 threshold for testing
  extra tracks was exceeded. On the original ordinary input
  the new diagnostic began at 10:46:53. A configuration
  query had first used the old name `FP_PDN_RAIL_LAYER`.
  The actual field `PDN_RAIL_LAYER` remains Metal1.
  The full macro outline is obstructed on Metal1. The
  default 30% adjustment leaves 37,612 global resources
  there. The minimum for non-leaf clock nets is still Metal2.
  [Leaf clock nets can also use Metal1](../experiments/design3/layout/routing#which-clocks-can-use-metal1).
* The ten-iteration reference on main also ended with
  `gave up after 335 minutes`. Reopened artifact 17653662555,
  checked its hash and retained the exact excerpt. The last
  complete count was 16. At 90% of iteration 43 the log
  reported 12. The main timing stays unknown. Reported
  all three timeouts and tested the three archive reads.

#### 10:55 UTC · Measure the full clock rule on exactly the same cells

* The [local default](../experiments/design3/layout/routing/e1-49-original.json)
  reached the end of its first global route at 10:50:46 after
  14,379 s of routing, 14,386.290 s for the step and 14,209.150
  CPU seconds. The end of the [flow excerpt](../experiments/design3/layout/routing/e1-49-original-tail.log.gz)
  is 58 min 14 s past the first visible cost reduction after
  the 1,000-message limit. At least 1,006 starts in 22 sequences.
  The warning was `[GRT-0115] Global routing finished with congestion. Check the congestion regions in the DRC Viewer.`
  The step returned zero. Its parsed layer totals, net count,
  wire length, cost reductions and visible iteration sequence
  all agreed with the hosted default.
* The [four local trials](../experiments/design3/layout/routing#first-global-route)
  show a 36.1-fold reduction in time and 768 less Metal3
  overflow with ordinary spacing at the cost of 520,653 µm
  of estimated wire. All 91 default rule assignments survived
  the 57 cost reductions. Rebuilt and tested all four
  congestion maps, the second ordinary map after resizing,
  238 cuts, and the tree counts at two screen widths.
* Started the default continuation at 10:50:52. The first
  antenna repair went from 127 violations through 122, 21,
  one and one to zero. It used 144 diodes and 28 jumpers.
  The ordinary and ten-iteration runs used 61 diodes and 21
  jumpers, and 108 diodes and 24 jumpers respectively. Both
  reached zero. These are the global routing repairs only.
  At 10:53:27 the default started the timing resizer, which
  calls the router again. Gave that process the earlier
  router's CPU. Continued the other two runs. Reversibly
  compressed 37 inactive files and verified each expansion.

#### 10:58 UTC · Rank one more way to use the 49% floor

1. **Start with connected logic together.** Keep the two
   clock trials as the first priority. Try an independent
   starting placement at 49% while they run. The judge would
   see the same E1 circuit, with a better chance of finishing
   the clean layout within the available time. Cost one
   graph partition and one timing and routability driven
   placement. Group the existing movable cells by connectivity
   and area. Order the groups to reduce the number of nets
   across the busiest vertical cut. The pads and SRAM are on
   the left. Give the placer starting coordinates only. Keep
   all cells movable, all nets, both placement feedback loops,
   the normal density and the 30% reserve. Risk longer wires
   to shared control logic or no lasting change. Measure the
   same 238 cuts. Only continue if the peak and total excess
   both beat 257, which had 1,270 and 6,442.
2. **Keep the cheaper starting hint.** The 257-pin solve needs
   one Tcl option and no grouping. Prefer it if a different
   start does not pay for itself. The Metal1 diagnostic can
   measure extra routing resources on either placement, but
   first test it in isolation on the original one.

A scratch trace over all 31,587 signal and clock nets at the
input to placement found 1,236 named machine 0 register outputs
and 1,187 each for the other three. Treating the drivers as
belonging to that machine and propagating ownership until the
next register left many gates shared. A rough assignment from
both directions still needed 1,333 nets between the first two
groups and the rest. No placement used those labels. The
[partitioner](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/par/src/TritonPart.cpp#L220-L269)
is present in the pinned image. Two optional commands for
writing partitions were absent. The ordinary hypergraph command
already writes a file. The [placer](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/gpl/src/initialPlace.cpp#L158-L167)
can start at the supplied positions.

The ordinary detailed route completed iteration 5 at 10:57
after 30 min 7 s. It left 4,473 short and 1,627 spacing markers,
down to 6,100 total. The first six iterations cost 14,550 s
wall and 38,455 s CPU. No RC extraction yet. The probe's
directories are private to the container. Read the live log
there and retained the exact flow excerpt through the start
of iteration 6.

#### 11:05 UTC · A second horizontal layer for short signals

* On the original ordinary input the [Metal1 route](../experiments/design3/layout/routing/e1-49-signal-floor.json)
  took 1,048 s in a 1,057.296 s step and used 633.190 s of CPU.
  Compared with ordinary spacing, Metal3 overflow fell from
  31,341 to 8,202 and total overflow from 32,291 to 10,499.
  Metal1 itself reported 1,943. The route still warned
  `[GRT-0115] Global routing finished with congestion. Check the congestion regions in the DRC Viewer.`
  No failed step. Reported this warning and the new risk.
  Re-read the identical incoming state, resolved settings,
  SRAM obstruction, grid count and raw log. No STA yet.
* In the separate grouping test, the partitioner read 31,552
  vertices at 10:59:11 with 266,137 sites and 31,475 nets
  between two or more cells. `[WARNING PAR-0003] Timing-driven mode is not supported! Disabling timing aware.`
  applies to the **standalone graph partitioner**. It takes
  only edges and areas and has no timing input. The actual
  placement includes its original timing feedback. Two
  scratch inspections assumed a script argument was a full
  path and looked one directory too high. Repeated both at
  the correct paths. The first 24 focused checks and 53 more
  profile and clock checks passed. Gave the ten-iteration
  resizer access to the CPU the Metal1 router released.
* **Next at 49%.** Check whether allowing Metal1 during
  placement changes the result. This costs one placement.
  A changed placement needs its own first global route before
  the 8,202 figure can guide any choice. If placement is
  unchanged, favour the same settings for the next complete
  pilot unless the new grouping shows fewer required
  crossings. DRT still has to compete with cell pins on
  Metal1. Keep the original 60 iterations and every check.
  Neither clock trial nor any other density changes.

#### 11:10 UTC · Check the three sets of settings independently

* At 11:06:00 started `place.sh` with `signal-m1`.
  The 50-iteration default, the two short global routing caps
  and ordinary spacing still use Metal2 through Metal4.
  The new signal setting has its own name in the build and
  in the route reader. It keeps the non-leaf clock minimum at Metal2
  and the upper limit at Metal4. The archived raw first
  route is unchanged. Only the two added settings and the
  profile name differ in the reread. Real checks on this
  trial await a full build.
* The new test first looked for the incoming checksum inside
  the route table instead of at the top level. It also
  expected an extra colon in the lower layer message.
  Fixed both against the untouched evidence. All 751 layout,
  99 verification and 73 decision tests passed. Actionlint
  passed. The hosted ordinary pilot was still in the build
  step. No new hosted layout or other density launched.

#### 11:17 UTC · Recheck placement and catch an uneven partition

* The Metal1 setting changed placement. Its [12 rounds](../experiments/design3/layout/routing/e1-49-signal-m1.log.gz)
  reported a minimum of 1.2301 and a final congestion estimate
  of 1.2032. The initial placement step itself took 617.782 s
  with 312.770 CPU seconds and returned zero. The warning
  `[GRT-0281] Net clk has a large fanout of 1541 terminals.`
  was also present in the original. There were 1,422 required
  crossings at 568.8 µm against 1,417 before. The number of
  cuts over 1,100 stayed at 103. The sum of excess fell from
  15,036 to 14,275. Continued this placement through the first
  global route at 11:17:06. No change in density or clock
  configuration.
* The standalone partitioner returned zero at 11:15:38.
  The subsequent reader stopped at
  `ValueError: Unbalanced partition`. Reported this before
  continuing. Supplying 2 as the balance parameter gave groups
  occupying 10.500 to 14.492% of the total area, too uneven
  for the equal bands. No placement used that answer.
  The raw order 5, 0, 1, 7, 3, 4, 6, 2 had 151, 659, 911,
  937, 948, 849, 570 and 172 nets spanning the boundaries.
  A job lookup initially omitted the individual run IDs and
  then assumed that each summary repeated the commit ID.
  Read the IDs from the list for the exact push. Both layout
  workflows skipped on the ordinary commit.
* **Next try a different algorithm for the uneven groups.**
  Move cells between neighbouring bands, preferring the moves
  which introduce the fewest new crossings. The pair totals
  are close enough to keep every group inside the original
  10% tolerance. Recompute the best order and recheck every
  group. The extra cost is a graph calculation before the
  same placement. Keep the previous peak and excess limits
  for continuing beyond placement. Keep and check both the
  original answer and the balanced labels.

#### 11:23 UTC · Rebalance before placement

* Recorded the [unmodified answer](../experiments/design3/layout/routing/e1-49-bands.part.gz)
  from the 16 min 28 s graph calculation. The new algorithm
  moved 635 cells across one boundary each. It kept the same
  order and used between 30,612 and 35,926 sites per group.
  Each one passed the original test. The busiest boundary rose
  to 1,058 nets. The true placement peak can be much higher.
  Checked the reader including fixed terminals in both
  directions and two impossible balances. All 13 grouping and
  placement tests passed. The updated continuation reader
  also reproduced the unmodified result for the 257-pin case.
* The dry run set all 31,552 movable positions while keeping
  the SRAM fixed. The measured placement began at 11:18:20.
  OpenROAD reported all 31,552 starting locations from the
  database with zero placed at the core centre. The command
  includes 49%, timing feedback and routability feedback.
  The Metal1 placement passed the grid checker and reached
  clock synthesis by 11:23. Reversibly compressed 17 old
  inactive results from 249 to 21 MiB. Read and compared
  every expanded checksum.

#### 11:33 UTC · A better 49% placement and how to repeat it

* The [grouped placement](../experiments/design3/layout/routing/e1-49-groups8.json)
  completed in 769.113 seconds, using 297.528 CPU seconds.
  Its peak was 1,234 at 878.4 µm. Only 26 of 238 cuts were
  over 1,100. Sum of excess 1,841, down 87.8% from the
  original and 71.4% from 257. Total crossings fell 6.0% to
  202,294. The placer reported minimum 1.2942 and final
  1.2641. These figures beat both thresholds for continuing.
  Its only step warning was again
  `[GRT-0281] Net clk has a large fanout of 1541 terminals.`
  At 11:31:40 started the continuation through global routing
  on Metal2–4 with ordinary clock spacing.
* Iteration 6 on the original ordinary local placement
  took 28 min 14 s. Its final count was 5,195. The step is
  still inside the first detailed route. The default had
  restarted its own 50-iteration sequence twice during the
  second pass at global routing.
* **First choice if the actual routing improves.** Try the
  new seed in a separate dev4 step before the standard
  global placer. A judge gets the same circuit and the
  ordinary flow, with a shot at a shorter route. A stored
  2.5 KiB partition substitutes for the 16-minute grouping
  search. Reconstruct the hints from the actual incoming
  cell list, full graph and cell widths. Require a match
  with the measured assignment. Hand them to the unchanged
  dev4 placer via its initial placement option. Cost one
  additional database write and read. First test the extra
  step locally and compare outputs with the earlier diagnostic.
  Second choice is the ordinary clock setting with signal
  tracks on Metal1, contingent on the changed placement.
  Any other density stays on hold. No new hosted run yet.

#### 11:43 UTC · Stage the grouped start and repair an upstream link

* The first preparation tried to write the extra flow manifest
  over the existing one. It stopped with
  `FileExistsError: [Errno 17] File exists: '../evidence/flow-inputs.json'`.
  Reported it, preserved that original as
  `flow-inputs-before-groups.json` and tried a fresh directory.
  The new trial had the same E1 source tree `7239f6f4`, same
  pre-group manifest and same kit. Its merged settings identify
  `groups8` before and after dev4 resolved them.
* At 11:35:24 [Mimic.SeedGroups](../experiments/design3/layout/routing/groups_plugin.py)
  completed in 2.627 s. The output DEF matched the standalone
  experiment byte for byte. Removing only the 31,552 new
  coordinates recovered all 6,744,011 incoming bytes. At
  11:35:42 started the native placement on its output. The
  comparison requires the ODB, DEF, both netlists and SDC.
  Fourteen new placement checks passed. The map passed four
  overflow comparisons and all 238 positions in each of six
  placement comparisons on both 390 and 1,280 pixel screens.
* The earlier branch replay stopped on the documentation test.
  `AssertionError: codex-experiment-3.md names verif/final/layout.py, which is not there`.
  The extractor lives on the upstream revision. A local
  revision lookup also failed for that abbreviated hash in
  this checkout. Used the verified reference in the layout
  instructions and linked it explicitly. All 231 unchanged
  documentation tests passed locally. The SPI mismatches
  earlier in that job were from its deliberate fault control.
  The frozen circuit and existing tests are untouched.
* A space check found no identical compressed files of the
  same mode in the old preflight folders. Kept those files.
  Re-read the first Metal1 diagnostic with the new profile
  reader and matched the committed record exactly.

* All 769 layout, 99 verification and 73 decision checks passed
  locally, plus actionlint. Compressed 16 inactive diagnostic
  copies from 221 to 36 MiB and verified each expanded hash.
  No hosted layout on this push.

#### 11:47 UTC · Check optional hold preparation against the actual staged sources

* An independent review found a latent mismatch. A temporary
  dry copy first hit `[Errno 13] Permission denied` on an
  interpreter cache owned by the layout image. Read only
  inputs after that. The source-only fixture then stopped on
  `ValueError: verif/layout/obstacle.py` before using any
  paths. Reported the error. The two real staged copies
  contained the dev4 accessor. The original index correctly
  had the earlier one. Now require matching manifests, check
  each against its own files and derive the single allowed
  change again from the clean index with both pinned hashes.
  Refuse mismatched placement inputs. The actual ordinary
  and grouped E1 preparations both passed this dry copy and
  the reserve configuration validation. No delay was selected.
* The first new fixtures looked for a planner before staging
  it. Ten failed with `FileNotFoundError`. Reused the actual
  two source patches. The next three lacked `VERILOG_FILES`
  when simulating the configuration merge. Added the two
  template values to the new fixture. All 73 focused checks
  passed, including mixed copies and two matching corruptions.
  Independent tests in the timing directory found
  `ModuleNotFoundError: No module named 'grt_profile'`
  when reading tool pins by path. Limited that import to
  validating grouped configurations. All five binding tests
  now pass with the selected PDK. No change to existing tests.
* The earlier software run had 2,433 passes and one failure
  from the same upstream file reference. Its replacement
  has passed the docs job. The held-out replay remains open.
  A scratch search for a literal `drt_run 0` failed. Reading
  the dev4 Tcl shows `drt_run $i` starts with zero and
  `DRT_SAVE_DRC_REPORT_ITERS` supplies `-drc_report_iter_step`.

#### Before the next pilot · rank the remaining 49% options

1. Finish comparing the two new placements through clock
   and timing repair and the first global route. Prefer the
   best measured routability on Metal2–4. The cost is the
   current pilot's remaining compute plus one full run.
   Record detailed routing markers even if the job times
   out, so the next change can address real violations.
2. If too many crossings survive placement, fit the strips
   to the eight original groups using **actual legal sites**
   in the DEF. The SRAM leaves fewer rows on the left.
   Test whether keeping the original 948-net boundary peak
   instead of moving 635 cells reduces real demand. Cost
   one more global placement only if all site and area
   checks succeed. No new partitioner run. Continue through
   clocks only on an improvement in both peak and excess.
3. Keep the Metal1 placement as a separate alternative if
   its own global route earns a full test. Shorter guides
   may help, but access to cell pins can still defeat it.
   The original clock trials continue without any of these
   changes. Keep the other densities on hold.

#### 11:53 UTC · Measure the real site distribution and recover periodic reports

* The DEF has 92 rows with 3,064 sites and 94 with 3,580.
  [Fitting the strips to the original groups](../experiments/design3/layout/routing/e1-49-strips.json)
  uses all 618,408 available sites to distribute 266,137
  sites of cells. Each group's share differs from the
  ideal by at most one column. The 24 tests include a
  direct enumeration of every site and the 5,197 summed
  crossings. At 11:49:20 the in-memory Tcl trial placed
  31,552 movable cells with one fixed SRAM. No additional
  solver run or layout yet.
* The Metal1 placement kept the grid count at zero across
  its continuation. The initial hold repair ran for
  1,373.298 s on a shared machine and inserted 4,746 hold
  buffers. [Required crossings](../experiments/design3/layout/routing/e1-49-signal-m1-cuts.json)
  peaked at 1,446 after legalization, 1,468 after clock
  insertion and 1,499 after timing repair. The same peaks
  on the original were 1,455, 1,472 and 1,502. The sums
  of excess over 1,100 fell from 17,862, 21,750 and 27,516
  to 16,431, 19,767 and 23,511 respectively. We still
  need the actual routing table. Rebuilt the offline map.
  It passed all nine available profile comparisons at 238
  positions and two screen widths, plus all four grid maps.
* Confirmed the router writes a numbered report at positive
  multiples of the configured interval. Its scratch folder
  can be private to the container. A [read-only collector](../experiments/design3/layout/routing/save_markers.py)
  can package the files that survive a stop. It uses the same
  image, preserving the probe, outer route and antenna rounds
  separately. The first patch used an outdated step label and
  applied nothing. Corrected against the actual workflow.
  Five tests passed, including rejecting symlinks. The current
  ordinary probe had the expected empty index with no interval
  selected. A deleted or interrupted report proves nothing.
  Use completed log tables to report marker counts.

#### 11:54 UTC · Check the standalone tests before the next layout

* The local run passed 795 layout tests, 99 verification
  tests and 73 decision tests, plus actionlint. All seven
  design3 jobs skipped on the last ordinary push.
* One [inherited network test](https://github.com/Tor1121/mimic/actions/runs/51323789488/job/158553391583)
  stopped at `FAIL: answered [1, 3, 4, 5] of 1 to 5`.
  The branch's 40 MHz reference model answered ARP, then
  four of five ICMP requests with seven extra IPv6 frames.
  There is no frame-by-frame trace. The first reply took
  1,463 ms on the simulated link and the next ping was due
  after 1,000 ms of wall time. This leaves room for a burst,
  but does not establish a cause. The same model, network
  program and workflow passed at `782452a`. Verified that
  the three inputs have no changes through `1279f22`.
  Reported this and started a separate offline check of
  closely spaced requests. Repeat the unmodified job as well.
  No result from this check can certify a physical route.

#### 12:05 UTC · Check a short idle gap, then measure the grouped positions again

* The [eighth completed iteration](../experiments/design3/layout/routing/e1-49-ndr-none-probe7.log.gz)
  of the original ordinary-spacing repair probe took 29 min
  53 s locally and left 4,500 markers. The previous iteration
  left 5,195. In 5 h 00 min 37 s the count fell from 68,369
  at the first complete summary to 3,342 shorts and 1,158
  spacing markers. The next iteration started. No extracted
  timing from either clock rule yet.
* The grouped timing repair used 1,257.165 seconds and
  inserted 4,681 hold buffers. Its [three later placements](../experiments/design3/layout/routing/e1-49-groups8-cuts.json)
  had peaks of 1,254, 1,271 and 1,277. The number of cuts
  over 1,100 grew from 26 before legalization to 79 after
  timing repair. Sum of excess 4,874 compared with 27,516
  originally. All 12 comparisons passed at 238 locations
  on both screens. The original overflow maps passed too.
* The first offline network diagnostic stopped before
  simulation with `ModuleNotFoundError: No module named 'pytest'`.
  Repeated in the installed environment. Three model trials
  passed on 203,964 clocks. Expanded the [burst comparison](../experiments/design3/link/README.md#what-if-two-pings-are-already-waiting)
  to both drivers and both spacings on each of candidate-A
  and E1. All observations matched and all 543,928 clocks
  replayed identically on the Verilog. The checkout's two
  model controls also passed in 135,964 clocks. Queueing
  two IPv4 requests gave 436 idle clocks and reproduced the
  missing second reply on the shared FIFO. Delaying only the
  second restored all five replies. The store driver answered
  all five at both gaps. This is a test of the existing driver
  choices. The failed run did not record packet timings.

* The [new run of the unchanged Linux job](https://github.com/Tor1121/mimic/actions/runs/51325906947/job/158560598248)
  passed at 12:04:09. It received five of five replies on
  the quiet link, five of five with six IPv6 frames, four
  of four through SPI, and five UDP datagrams. The number
  of extra frames also changed. Keep the earlier failure.

#### 12:19 UTC · Reproduce the grouped start with the native placer

* The [native placement](../experiments/design3/layout/routing/e1-49-groups8-native.json)
  finished at 12:17:38. Its only step warning was
  `[GRT-0281] Net clk has a large fanout of 1541 terminals.`
  Time 2,497.365 s including scheduling at low priority,
  CPU 341.729 s. Routed wire and extracted slack remain
  unknown. The ODB, DEF, two netlists and constraints were
  byte identical to the standalone grouped placement.
  The handover check linked the template, seed step and
  native placer outputs using the step names of a complete
  run. Both input states, all starting positions, the native
  command and the continuing zero grid error count passed.
  At 12:17:57 used that free slot at lower priority for the
  separate proportional-strip placement.
* Read the 257-pin trial's Metal3 grid back with the same
  23,422 cells and capacity as the four untouched starts.
  It has 8,538 cells over capacity, 54 needing at least
  eight extra tracks and 21 needing at least ten. The sum
  of 20,070 matches the router. The new map buttons and
  all nine reading and corruption checks passed.
* **Before the next hosted trial**, look at total overflow,
  the number of cells needing at least eight extra tracks
  and the largest excess. The latter two check for extreme
  local concentration. Prefer the ordinary Metal2–4 range
  if the overall congestion is close. The Metal1 trial also
  competes with pin access. No choice qualifies without
  finishing both detailed routes and the final checks.

#### 12:23 UTC · Rank the next tests at 49% before spending more route time

1. Use the best of the two measured first global routes for a
   complete build if the ordinary pilot cannot finish. Favor a
   lower total and fewer severe local peaks at the same reserve.
   Both inputs have passed the grid step. Allow at most one
   hosted pilot at a time. Its own route, extraction, checks and
   time are the decision. No other density.
2. If both still show substantial congestion, test whether
   reducing crossings and finding extra horizontal tracks work
   together. Start from the **same grouped clock tree and repaired
   cell positions** that entered its first global route. Allow
   signals on Metal1 and keep non-leaf clocks on Metal2–4. Cost one local
   global routing step. This isolates the effect on guides. It
   cannot qualify a flow that changes the placer too. Even a
   large improvement still needs the native placement, clock
   tree, actual detailed routing and all checks in a fresh build.
   Keep the 30% reserve throughout. There is no benefit in
   claiming less overflow simply by exposing more of the same
   tracks when the pin connections need that space.
3. Continue the legal-site comparison only under the earlier
   two placement conditions. No branch of this work changes
   the two clock measurements, the logic or the existing tests.

The 804 layout, 99 verification, 73 decision and 231 documentation
tests passed. The workflow passed actionlint. Replayed the stop
reader on the two original default archives. Both hashes and the
two copies of the flow log matched.

#### 12:29 UTC · Check the Metal1 placement through its own global route

* At 12:29:22 the replacement placement finished global
  routing. The [layer log](../experiments/design3/layout/routing/e1-49-signal-m1-route.log.gz)
  again warned `[GRT-0115] Global routing finished with congestion. Check the congestion regions in the DRC Viewer.`
  All eleven steps after global placement handed over the
  expected state with zero power-grid errors. One group of
  50 iterations and no reductions. Router time 2,145 s,
  whole step 2,163.992 s, CPU 588.260 s on the shared host.
  Estimated wire length 5,059,620 µm for 43,533 routed nets.
* Overflow by layer 1,281, 87, 5,618, 187 for a total of
  7,173. The [grid](../experiments/design3/layout/routing/e1-49-signal-m1-metal3.json.gz)
  confirmed 3,356 Metal3 cells over capacity, six at or
  above eight with one at or above ten and a peak of 11.
  This improves on both the original at 32,291 and the
  same-input Metal1 diagnostic at 10,499. Neither route
  can establish access to the cell pins in detailed routing.
* Replaying the ordinary Metal1 control with the extended
  reader reproduced its saved record byte for byte. Cross-checking
  the comparison table against the log caught a transcription
  error for the 257-pin route. Its actual Metal2 and Metal4
  counts were 533 and 399. Peak 13, with 21 cells at or
  above ten. Added an independent test of the complete table.

#### 12:32 UTC · Ordinary clock spacing saves global routing time but misses the limit

* [E1 dev4 at 49%](https://github.com/Tor1121/mimic/actions/runs/51269938222/job/158372051856)
  reached step 47, the provisional detailed route, before the
  [337-minute stop](../experiments/design3/layout/routing/e1-49-hosted-ndr-none-errors.log).
  Reported all four error lines before another build. The collector
  stopped at `ValueError: Incomplete project-repairrouting`.
  The diagnostics upload encountered a private scratch directory.
  The job log returned HTTP 404 twice while it was still being
  written. The final log and three other artifacts survived.
* The [reports](../experiments/design3/layout/evidence/e1-49-ndr-none.json)
  replayed against their recorded SHA-256. The first router
  took 474 s, compared to the hosted default's 10,607 s.
  Timing repair used another 611 and 505 s in global routing.
  The three calls added to 26 min 30 s. All three matched the
  corresponding local result for wire length, layer counts,
  nets and iteration starts.
* [Fifteen complete iterations](../experiments/design3/layout/routing/e1-49-hosted-ndr-none-drt.log.gz)
  took 17,372 s wall and 63,895 s CPU. All eight archived local
  summaries matched the corresponding hosted layer and category
  counts. Last complete count 1,282 including 910 shorts.
  The first attempt to compare the two logs found they were
  different lengths. Verified that the earlier copy is an
  exact prefix of the later one. The final 324 bytes are
  progress at 30% and 40% in iteration 15 with 1,270 markers,
  archived separately. Neither copy has a result for that
  iteration. No RC measurement, final grid, IR-drop result,
  overlap review, LVS, final antenna result or precheck
  from this pilot. The original local jobs continue.
* The separate [placement check](../experiments/design3/layout/placement.py)
  verified all ten views. The database, DEF, two netlists,
  SDC and Verilog header matched locally. The JSON header
  differed only at 39,711 checkout paths. A scratch check
  over-escaped the SDF date pattern. Correcting the expression
  showed that the only difference in each SDF was its date.

#### 12:36 UTC · Recover the diagnostics without walking private directories

* Reproduced the private directory locally, mode 0700. The new
  [collector](../experiments/design3/layout/routing/diagnostics.sh)
  leaves all permissions as they are and hands the runner a
  new copy. The image reader collected ten logs including
  the private detailed router file. Verified the resizer log
  byte for byte. Its periodic index was correctly empty with
  the original settings. This tested the reader in the local
  dev4 container. A hosted stop must test the upload itself.
* The [comparison](../experiments/design3/layout/routing#hosted-ordinary-spacing-at-49)
  passed both replay checks. The diagnostic, periodic-report
  and placement checks passed 31 cases. The layer table and
  route readers passed 16. Four clock maps and both alternative
  placements passed at two widths on all 23,422 cells.
* Prepared `signal-m1-logs` at 49%. The only change against
  the merged Metal1 configuration is saving a DRC report at
  five-iteration intervals. The grouped profile already asks
  for those. All 47 configuration, clock-reader and starting
  placement checks passed. The staged Verilog and flow files
  matched their pins. No additional pilot yet.

#### 12:41 UTC · Select one 49% pilot from three changed placements

* [Grouped placement](../experiments/design3/layout/routing/e1-49-groups8-route.json)
  finished global routing at 12:40:40 with the same
  `[GRT-0115] Global routing finished with congestion. Check the congestion regions in the DRC Viewer.`
  The router used 2,012 s. Whole step 2,027.015 s wall and
  677.299 s CPU. Estimated wire 5,035,075 µm for 43,692 nets.
  Layer overflows 0, 44, 9,165, 116. The [grid](../experiments/design3/layout/routing/e1-49-groups8-metal3.json.gz)
  gave 5,498 cells over capacity, four at eight or more,
  three at ten or more, worst 13.
* Choose `signal-m1-logs` for the next pilot. Its own
  placement led by 2,152 total overflow and two tracks at
  the worst cell, despite two more cells at eight or above.
  Keep non-leaf clocks on Metal2–4. Run all checks on 49% only.
  Both alternatives exceeded the main reference's 6,551.
  At 12:40:53 also started the independent local test of
  Metal1 on the input state of the grouped global router.
* The local repeat passed 810 layout, 99 verification,
  73 decision and 231 documentation checks. The draft
  comparison sheet fits both hosted stops and the local
  comparisons on one page, separated from rc1. The optional
  workflow matrix inspection first stopped at
  `ModuleNotFoundError: No module named 'yaml'`. Repeated
  with the system interpreter. Confirmed exactly one E1 row,
  49%, the original guide plan, 337-minute step limit and
  359-minute job limit. Actionlint and all 13 focused tests
  passed after adding the final grouped result.

#### 12:45 UTC · Check what the routing layers mean at the pins

* Started [one E1 pilot](https://github.com/Tor1121/mimic/actions/runs/51334817332/job/158590919195)
  at `e811d30`. Only the signal-layer setting was selected.
  Verified six skipped jobs and one build at 49%, and checked
  the updated draft. The four clock maps and the three other
  placements passed at both widths. Rebuilt and inspected the
  one-page review. No mixed rc1 and dev4 timing rows.
* The PDK has Metal1–4 and TopMetal1. The support kit at
  `a329b99e`, `tech.py` lines 227–236, reserves TopMetal1
  for power. Leave it alone. Read the stored layer limits
  and the actual Metal1 guide spans on the existing databases.
  A Metal1 rectangle under a clock pin alone does not show
  horizontal routing on that layer. This read costs no new
  placement or route. If the two changes significantly reduce
  congestion together, check the combination from the actual
  placement step before deciding on a full build.

#### 12:51 UTC · A signal layer can also carry the last clock branches

* The ordinary repair probe finished its tenth [local iteration](../experiments/design3/layout/routing/e1-49-ndr-none-probe9.log.gz)
  at 3,700 markers after 5 h 52 min 38 s. All ten completed
  tables agree with the hosted job by layer and category. The
  default is still in its second global route. No RC timing.
* Reopened the four C2 ZIPs against the hashes in the
  [historical receipts](../experiments/design3/layout/evidence).
  The question was how much time a working flow spent in
  the first detailed route. These are **3.1.0rc1 only**.
  No new run or claim of comparability to E1.

| C2 rc1 request | First probe iterations | Time in those iterations | Markers at iteration 7 | Last markers |
| ---: | ---: | ---: | ---: | ---: |
| 40% | 19 | 4,283 s | 21 | 0 |
| 49% | 11 | 4,648 s | 25 | 0 |
| 50% | 13 | 4,242 s | 22 | 0 |
| 51% | 24 | 7,785 s | 92 | 0 |

* The first OpenROAD command on C2 at 49% asked for the
  same 60-iteration limit and seed 42. The clock rule,
  flow version, tool versions, circuit, placement and host can
  all affect convergence. This comparison isolates no one cause.
* **Correction to the Metal1 prediction.** The first design
  plan assumed the clock minimum applied to every clock net.
  The read-only [database check](../experiments/design3/layout/routing#which-clocks-can-use-metal1)
  measured the requested ranges, but found 255 horizontal
  Metal1 intervals on 81 clock nets for the new placement.
  Traced the exact dev4 `getNetLayerRange`, `isNonLeafClock`
  and `isClkTerm` code. Eighty nets feed 682 flip-flop clock
  inputs. One feeds the memory clock. None of the remaining
  477 nets uses a multi-cell Metal1 guide. The fixed-placement
  trial had 61 affected clocks. Neither original clock rule
  nor the grouped control showed any. A first scratch read
  assumed a `LIB` key in the step. The resolved configuration
  uses `CELL_LIBS`. Read the actual input terminals from each
  ODB. Cross-checked the spans on **every clock** in all
  five text guide files with zero differences. Six tests
  passed. Corrected the draft, documentation and map. No
  inference about the final wire or clock skew.
* The [proportional strips](../experiments/design3/layout/routing/e1-49-strips8.json)
  reduced the placement peak to 1,178 and the sum of excess
  to 1,148 for 28 cuts above 1,100. They beat both placement
  thresholds. Low priority 1,713.907 s and 354.549 CPU seconds.
  Minimum placer congestion 1.2820 and final 1.3093. This
  separate estimator was worse than with equal strips.
  Reconstructed every seed and verified that the equal-strip
  route reader still produced its original bytes. At 12:47:34
  continued through clocks and global routing with Metal2–4.
  Verified 13 start comparisons at both widths, the four
  main maps and all three placement alternatives.

#### Before another build · Rank the next 49% measurements

1. The two constraints are still the 337-minute build clock
   and timing after real routing. Finish the active pilot.
   Save the first complete marker counts if it stops. Compare
   the count by layer and the time in targeted repairs, not
   just global overflow. It is the only active hosted pilot.
2. The original and grouped starts both become crowded over
   their most demanding cuts. If grouped positions with Metal1
   beat 7,173 total overflow, check the same settings from
   **before** global placement, including the native template
   and seed steps. Cost one local continuation to global
   routing. The minimum clock layer still permits Metal1 on
   leaf nets. An improved guide count must survive the actual
   placement, the grid checks and timing repair. It cannot
   by itself qualify a layout.
3. If the proportional placement leads after timing repair
   with Metal2–4, compare its actual overflow before trying a
   second signal range. Do not apply the native grouped recipe
   to a different density or graph. All these starts use the
   same 31,552 movable cells. No change to the circuit or to
   the existing tests.

#### 13:00 UTC · Recheck the SRAM planner and the combined profile

* The fresh `groups8-m1` preparation reproduced the staged
  tree `7b1f0c7a` and E1 source `7239f6f4`. The merged
  configuration SHA-256 is
  `eff7cc083cc7c26c6d8de897682c67b360cb0750f182542ce8f406aa11feb229`.
  Only the signal and clock layer settings differ from the
  grouped control. The clock rule, real SRAM LEF, design
  checks, group inputs, density and routing budgets are
  unchanged. No combined placement launched at this point.
* Replayed the staged `detour` function on in-memory copies
  of the Metal1, grouped and fixed-input Metal1 **first**
  global route databases. Each had zero deep through nets.
  The short-link pass moved 3, 0 and 7 links respectively.
  The ODB hashes were unchanged. This is an early check of
  accepted input layers. The real step runs later on each
  build's own timing-repaired database.
* Ninety-eight focused checks passed. Documentation passed
  231 tests. The complete layout suite first had 827 passes
  and `ValueError: not enough values to unpack (expected 1, got 0)`
  in the overflow table check. It found another table under
  the same heading. Reported the failure and moved the clock
  table to its own section. All seven focused tests passed,
  followed by 828 layout, 99 verification and 73 decision
  tests, actionlint and the whitespace check. No test changed.

#### 13:05 UTC · Check the detailed routing counts independently

* The ordinary route completed iteration 10. Its first 11
  summaries match the hosted run by layer and category.
  Latest 2,633 markers, including 1,859 shorts. At 90%
  the progress line still showed 2,737. The local time for
  these iterations was 22,138 s against 15,709 s hosted.
  No extracted result yet. The documentation rerun passed
  all 231 checks.
* Tested the [marker reader](../experiments/design3/layout/routing/marker_grid.py)
  separately from the build. A synthetic fixture using
  `dbMarker.addShape(odb.Rect(...))` failed in the Python
  binding with `TypeError: Wrong number or type of arguments for overloaded function 'dbMarker_addShape'.`
  Loaded the synthetic report with OpenDB's own `fromTR`
  parser and wrote it with `writeTR` instead. Reading
  10,001 synthetic shorts preserved only 10,000. Verified that
  the database input hash did not change. The reader withholds
  a location summary on a capped or unfinished iteration.
  Thirty-five focused tests passed, including multiple antenna
  passes, altered archives, duplicate reports and boxes at
  the die edges. This is a diagnostic only.

#### 13:09 UTC · Metal1 on the eight-group placement

* The [controlled reroute](../experiments/design3/layout/routing/e1-49-groups-floor.json)
  finished at 13:06:36. Rechecked the same three input hashes
  and all handovers through clock synthesis, with no change
  in the netlist or SDC. At 49% on dev4 the first call took
  1,498 s. Step 1,533.262 s, CPU 465.779 s. Metal1 to Metal4
  overflow 163, 8, 878 and 15. Total 1,064 against 9,325.
  Resources on Metal1 36,185, demand 25,618. Estimated wire
  4,620,412 µm across 43,692 nets. Kept the 30% reserve
  despite `[WARNING GRT-0704] Try reduce the layer adjustment from 30.000002% to 12%`
  and `[WARNING GRT-0115] Global routing finished with congestion. Check the congestion regions in the DRC Viewer.`
* Total overflow beat 7,173. At 13:06:52 started the planned
  independent `groups8-m1` run from synthesis through the first
  global route. It uses the already prepared full-flow profile
  on the frozen E1 circuit at the same density. No other hosted
  build started. Compressed 29 inactive files from 467 to 64 MiB
  and rechecked the uncompressed hashes.
* The Metal3 peak fell from 13 to 3. Counted 788 cells over
  capacity, 455 shared with the old grid. Metal1 spans on
  81 clock nets, 740 flip-flop inputs and one memory clock.
  Both representations agreed on every clock, 253 intervals.
  An initial map comparison for the older ordinary control
  reported `differ: byte 782, line 20`. The raw first receipt
  predates the `signal-m1` profile name. The only differences
  were that name and the two explicit layer settings. Re-read
  the live input, settings, output and report with the current
  script. The result matched the corrected archive byte for
  byte. No replacement of the old run.
* Added both fixed comparisons to the offline map. Twenty-six
  focused checks passed. Checked the four original maps, three
  changed placements, both fixed comparisons and all 13 sets
  of 238 cuts at desktop and phone widths.

#### Before continuing at 49% · Which results could change the choice?

1. Finish both clock comparisons and the only hosted pilot.
   These are the routes that can provide detailed timing or
   actual wall time. The earlier data show why an iteration
   limit alone cannot predict either.
2. Test whether the 1,064 total survives antenna repair and
   timing repair. Use the completed grouped signal-floor
   output with the same settings on both further router calls.
   Budget about 1,000 CPU seconds at low priority and about
   200 MiB in the local workspace. If it stays low and the
   placement using Metal1 from synthesis is worse, preserve
   the earlier placement for the next trial. If it rises, use
   the final guides to locate what changed before spending a
   hosted run on it.
3. Complete the proportional strips comparison before adding a
   signal range there. Use the same controls as for eight equal
   groups only if it reduces the repaired peak and the total
   overflow at the first global route with Metal2–4.

#### 13:11 UTC · Start the antenna and timing continuation

* The diagnostics directory `suites-13` already existed.
  Kept the earlier logs. Fresh run 14 passed all 858 layout,
  99 verification and 73 decision tests. The 231 documentation
  tests, actionlint and whitespace check passed too.
* Verified the 1,064 result and all three input and output
  hashes again. At 13:11:11 continued this exact state
  through the antenna checks and post-global-routing
  timing repair. It is a local measurement along with the
  separate start from synthesis. Neither substitutes for
  completed detailed routing, extraction and signoff.

#### 13:13 UTC · Separate the clock control from extracted timing

* Joined each native mid-flow timing step to the preceding and
  following states. Before the first global route the four
  slack and signed skew reports were byte-identical between
  clock rules. The typical hold skew after three ordinary
  routing calls was −0.893729 ns. Its source is now the
  memory clock. All [four numbers](../experiments/design3/layout/routing/README.md#a-control-before-detailed-routing)
  are estimates. These steps use one timing corner. Entries
  for the other two in cumulative state can date from before
  placement. Read the step reports and its own metrics. The
  three-corner reader rejects all three single-corner records.
  Forty-eight focused tests passed.
* Compressed 18 more unused local copies from 445 to 72 MiB.
  Each expanded hash matched. The two live reference runs
  and their input database files stayed in place.

#### 13:17 UTC · Independent build inputs, antenna and reference checks

* Verified the fresh build's resolved configuration against
  the ordinary experiment's base. Only the planned profile
  and root of the checkout differ. Compared all 11 Verilog
  files, the template and the power-grid configuration by
  hash. The original memory LEF and GDS hashes match.
* The fixed grouped route reported 82, 76, 24, 6, 2 and zero
  antenna violations during its first repair. Inserted 6,
  26 and 2 jumpers and 79 then 11 diodes. Detailed routing can
  create new violations. The later check remains necessary.
* Rechecked the remote references without updating them.
  Candidate-A still resolves to `773f7fb7`. The comparison
  of `6034bc5c` and `96fb3bd7` lists 52 main commits and 286
  changed files, none in `src` or `verif/layout`. Kept the
  original measured revision on the page. Added the two
  fixed-placement results, regenerated the one-page interim
  review and checked both rendering and text, including the
  separation of dev4 trials from historical rc1 rows.
* Three subsequent Linux checks passed with the same RTL,
  harness and workflow. After the old replay job finished,
  requested only the Linux test on `1279f224` again for an
  independent run. Retain the original loss of reply 2.

#### 13:19 UTC · Check the old failure against a fresh runner

* The [Linux job on the same commit](https://github.com/Tor1121/mimic/actions/runs/51323789488/job/158614699565)
  passed. The three ping counts were 5 of 5, 5 of 5 with IPv6
  traffic and 4 of 4. All five socket datagrams arrived.
  All six verification jobs on that revision have now passed.
  This does not rule out a lost reply on a slower simulation.
* Added a mutually exclusive `--strips` input to the diagnostic
  reader for a possible second comparison. Re-read the actual
  ordinary reroute with the updated script. Its bytes matched
  the archive. Thirty-nine focused tests passed. No reroute
  of the proportional strips has been started.

#### 13:26 UTC · The better starting positions did not survive timing repair

* [Strips by area](../experiments/design3/layout/routing/e1-49-strips8-cuts.json)
  stayed ahead through legalization and clocks, with peaks of
  1,197 and 1,214 at 892.8 µm. Then 4,804 hold buffers and
  legalization moved the peak to 1,288.8 µm. Peak 1,356, 83
  positions above the line, 7,701 excess, 222,197 total.
  The equal-width peak was 1,277 with 4,874 excess. Do not
  launch the second signal layer range for strips.
* Projected both measured databases again after folding
  buffers and delays. At the new peak, signal crossings rose
  from 1,081 to 1,334 with clocks fixed at 22. The
  [four changes](../experiments/design3/layout/routing/e1-49-strips8-branches.json.gz)
  are +142 connections by original endpoints, +91 extra
  branches, +25 excursions and −5 through cells. The first
  helper had a quoting error (`grep: Unmatched [, [^, [:, [., or [=`).
  The corrected expression confirmed the final log count.
  A shell substitution inside the first analysis wrapper also
  failed to parse. Used the directory basename and read
  the original files. Thirty-one tests passed, including both
  sets of 238 cuts. The map passed 16 stage comparisons and
  both matched layer comparisons at two screen widths.

* With the criterion missed, removed the unused `--strips`
  reroute option before committing. Kept the proportional
  placement data, the original route in progress and the
  diagnostic explaining the outcome.

#### 13:33 UTC · Extend the matched ordinary clock run

* The [first 13 completed local iterations](../experiments/design3/layout/routing/e1-49-ndr-none-probe12.log.gz)
  agree with the hosted run in every layer and category.
  Their times total 23,683 s locally and 16,558 s hosted.
  At iteration 12 the router counted 1,722 markers, with
  1,239 shorts and 483 spacing violations. No RC result.
* The fresh suites passed 862 layout, 99 verification,
  73 decision and 231 documentation tests. Actionlint
  and whitespace checks passed. No new layout on push.

#### 13:38 UTC · Independent build through power and I/O

* The native `groups8-m1` experiment mapped 31,553 instances
  to 482,798.610 µm² at synthesis, with zero unmapped.
  The synthesized netlist is byte-identical to the control
  with SHA-256 `8eb6d66f7e3e765f9fe63b8c039b4e67414367eec6b87338d8e0c76f71f1e1c0`.
  Both the DEF and database from ExtendPowerStripes also
  matched exactly. There are 44 supply and 43 ground stripes.
  The next step was Mimic.CheckPowerGrid with the unmodified
  LEF. Reread both rail reports and metrics. All three counts
  were zero. Verified the handovers through step 28.
  These checks precede placement. The final grid, IR drop,
  extraction, feedback, DRC, antenna and LVS remain open.

* Step 30 reproduced the exact grouped seed file and
  [position receipt](../experiments/design3/layout/routing/e1-49-seeds.json).
  Native placement reported `Odb location = 31552`, with
  zero starts at the core or region centre. The only fixed
  macro is the SRAM.

#### 13:41 UTC · Compare the first antenna repairs

* Read back the initial and repeat reports for the
  [four global antenna repairs](../experiments/design3/layout/routing/e1-49-global-antennas.json.gz).
  Verified the configuration, input hashes, inter-step handovers,
  instance changes, diode area, jumpers and zero pins and nets
  on each repeat. All four replay tests passed.
* With this placement held fixed, ordinary spacing needed
  61 diodes and 21 jumpers against 144 and 28 with the default.
  That saves 451.786 µm² of diode area at this step. Ten
  iterations needed 108 and 24. The different grouped
  placement needed 90 and 34 with Metal1 available. Final
  counts and extracted clock comparisons remain open.

#### 13:44 UTC · Is the clock tree taking the detours?

1. First keep the tools working on actual routing and extraction.
   Read the two existing guide files against each other. The
   control established identical clock connections and positions
   going in. Compare the 57 clock nets whose costs changed in
   the default router, the other 34 assigned nets and the
   remaining clocks. Use spans of whole guide intervals. Check
   against both databases. This costs a few seconds of CPU
   time and requires no additional layout.
2. Check the same clock map after ordinary timing repair. An
   early attempt to read the saved map before the writer exited
   gave `JSONDecodeError: Expecting value: line 1 column 1 (char 0)`.
   Read again after exit 0. The same 598 clock names remain, but
   one register on `clknet_leaf_8_clk_regs` has changed from
   `dfrbpq_1` to `dfrbpq_2`. Keep those results separate.
3. A third job using half spacing on a different placement would
   compete with the two controls and change the experiment. Give
   the original pair priority. Final skew is measured in time
   after detailed routing and extraction, never inferred from
   guide boxes.

#### 13:45 UTC · The guide lengths changed even beyond the 91 clocks

* Matched 598 clock nets in the two first global routes.
  [Read the rectangles](../experiments/design3/layout/routing/clock_spans.py)
  directly and matched the layer totals from each database.
  Thirteen tests passed. With ordinary spacing 149 clocks
  had a smaller span sum, 245 the same and 204 a larger one.
  Only 121 kept identical boxes up to reordering. The two
  SRAM branches have the same interval counts, but the last
  turn on `delaynet_8_clk` moved from x = 165.6 to 151.2 µm
  measured by its left edge. Of the 507 clocks with no NDR
  assignment, 302 changed their interval counts.
* The default has 13,446 clock intervals, ordinary spacing
  14,017. The difference of 571 includes an increase of 903
  on Metal4. These are guide spans. No clock delay or timing
  margin follows from them.

#### 13:48 UTC · Read the last ordinary global clock guides

* Replayed the raw guide file on all 44,189 routed nets and
  compared the 598 clocks with a separate OpenDB reading.
  The [final global call for ordinary spacing](../experiments/design3/layout/routing/e1-49-ndr-none-resized-clocks.json.gz)
  had 14,353 intervals. The SRAM leaf still used two
  intervals on Metal2 and eight on Metal3. Against the first
  ordinary call 304 nets kept their total, 283 their per-layer
  totals and just 158 their exact boxes. Added a fourteenth
  clock test for the repaired data and the one change of
  drive strength. All 14 passed.
* The container's process-list command failed with
  `runc did not terminate successfully: exit status 1: unable to get all container pids`.
  Reading its own process counters confirmed that all six
  active local OpenROAD processes continued. No layout failed.

#### 13:56 UTC · All 15 completed ordinary iterations reproduced

* The [local probe through iteration 14](../experiments/design3/layout/routing/e1-49-ndr-none-probe14.log.gz)
  agrees with [the stopped hosted pilot](../experiments/design3/layout/routing/e1-49-hosted-ndr-none-drt.log.gz)
  on 15 of 15 iterations by layer, category, iteration type
  and number. The final count in both was 947 on Metal2,
  285 on Metal3 and 50 on Metal4. In all there were 910 shorts
  and 372 spacing violations. The local route took 25,275 s
  of elapsed time and 59,877 CPU seconds, the hosted route
  17,372 s and 63,895 CPU seconds. Iteration 15 is open.
  The real detailed router must finish before extraction.
* The first native grouped timing iteration landed on the same
  244th step as the grouped placement with Metal2–4. Matching
  half-perimeter wire length of 1,636,168,680 nm and 5,596
  inserted buffers. The first congestion estimates then
  diverged at 1.3551 for Metal1–4 and 1.4660 for Metal2–4.
  The placement engine selected minima 1.2122 and 1.2942.
  This is a different placement from the 1,064 fixed result.
* All 95 large temporary simulation and old layout files were
  compressed and verified by SHA-256. Recovered 461 MiB.
  Fresh suite 16 passed 879 layout, 99 verification and
  73 decision tests. The documentation run passed 231.
  Added the post-resizer clock test during that suite.
  Run all tests again before the next push.

#### 13:59 UTC · Native placement and the comparison checkpoint

* The combined native placement used 1,268 iterations.
  The last congestion estimate was 1.2086. The step took
  1,230.212 s. At 849.6 µm the busiest cut needed 1,239
  crossings against 1,422 with Metal1 alone and 1,234 with
  groups alone. Summed across 238 positions, 199,983
  crossings and 1,875 over budget in 34 positions. Keep
  measuring through the clock tree and the three router
  calls. Stage 33 passed the grid check.
* Verified the matrix of individual counts for all 15
  iterations of the ordinary pilot as well as **every**
  wire length and via count by layer. The new test passed.
  Iteration 14 finished with 3,548,968 µm of wire and 425,738
  vias. The 40% progress line of iteration 15 agrees too,
  at 1,270. The new 49% hosted pilot continues. Its six
  independent verification jobs have all passed.
* Suite 17 passed 880 layout tests. The additional full-table
  test passed separately. Also passed 99 verification,
  73 decision and 231 documentation tests, actionlint and
  whitespace checks. This checkpoint will trigger no layouts.

#### 14:08 UTC · The proportional strips miss both thresholds

* At [the first global route](../experiments/design3/layout/routing/e1-49-strips8-route.json),
  2,397 s in the router, 2,413.673 s elapsed and 755.800 CPU
  seconds for the step. It used 5,043,636 µm of estimated
  wire on 43,861 nets. Overflow was 0, 190, 12,275 and 309
  respectively on Metal1 to Metal4, 12,774 in total. Logged
  `[GRT-0115] Global routing finished with congestion. Check the congestion regions in the DRC Viewer.`
  The [grid](../experiments/design3/layout/routing/e1-49-strips8-metal3.json.gz)
  has 5,924 cells over on Metal3. Peak 13, 43 cells at eight
  or more, 17 at ten or more. Rechecked the raw guide file on
  all 578 clocks. None has a multi-cell span on Metal1.
* With the same signal layers, the earlier placement with
  equal widths won by 3,449 overflow units and 8,561 µm of
  wire. Stopped at the planned measurement. There is no
  timing result or further layout planned for the strips.
* For the combined native run the legalized peak is 1,247 at
  849.6 µm. There are 38 cuts over 1,100 and 2,324 excess.
  Clock synthesis is next.

#### 14:15 UTC · Check the changes after the clock tree

* The measured combined placement had a peak of 1,263 at
  849.6 µm after CTS. There were 56 positions over 1,100
  for 3,324 excess. Total 208,025 crossings. The equal-width
  start without Metal1 had 1,271 peak and 3,028 excess.
  Both are well below the single Metal1 change with 1,468
  peak and 19,767 excess. Preserve the two combined options
  separately through timing repair.
* In the fixed grouped placement, the second router call,
  after antenna repair and before timing changes, took
  3,393 s. Overflow rose to 296, 14, 1,362 and 19 across
  Metal1–4, total 1,691. Estimated wire 4,770,237 µm.
  The ordinary placement without either change had
  34,670 at the same step. An initial log query with
  `rg -E` returned `unknown encoding`. Reread with
  the regular expression as the pattern.
* Checked the enlarged interactive map. All four shared
  clock routes, four alternative placements, the two matches
  on identical inputs and all 16 comparisons of 238 cuts
  passed at desktop and phone widths. The 29 archived
  intermediate files for the strips compressed from 458
  to 62 MiB, all hashes verified.

#### 14:26 UTC · Count real hold cells for the area comparison

1. The grouped placement with Metal1 enabled just for routing
   has a positive estimated setup margin before the third call.
   One upsizing raised +1.032 ns to +1.310 ns. The hold resizer
   reached its +0.250 ns target from +0.050 ns. Its log
   reports 18 insertions, after reporting 1,007 endpoints below
   target. The ordinary control reported two but its instance
   count grew by 300. Check both database transitions before
   comparing costs.
2. Read the two DEF component lists and both Verilog netlists,
   then use dimensions from the dev4 cell LEF for the difference.
   This takes seconds with the files already in the workspace,
   no new layout. The pinned [hold repair code](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/rsz/src/RepairHold.cc#L641-L659)
   sets the running insertion counter to zero upon a rollback.
   Report the log counter and actual changes separately.
* A first probe with exactly one space after each cell name
  missed escaped names. Allowing extra whitespace left just
  61 antenna cells missing from the **input** Verilog, which
  still refers to the netlist from before antenna insertion.
  All 44,302 instances match after the step. Count the antenna
  cells only once. The raw DEF on the input already includes
  them. A separate text search included a suffixless path
  by mistake. Repeated it on the existing Markdown files.

#### 14:27 UTC · Recount actual post-global changes

* Six after-CTS counts all agree with DEF. The unchanged
  placement with either spacing added 4,763 delay cells.
  The other counts were 4,681 with groups, 4,804 with
  proportional strips, 4,746 with Metal1 from placement and
  4,602 with the 257-pin cutoff.
* In contrast, the [ordinary post-global step](../experiments/design3/layout/routing/e1-49-ndr-none-repair-cells.json.gz)
  has 287 added delay cells and 13 buffers despite its
  reported hold count of two. A further 26 retained
  instances changed cell type. Total 2,693 additional
  standard cell sites at 1.8144 µm², or 4,886.1792 µm².
  The rounded design areas grew by 4,887 µm². The resizer
  tool reported 28 resizing operations on the way there.
* The lookup under the global route did not find an
  output Verilog file. Followed the actual input state to
  the post-CTS Verilog. Identified the one changed clocked
  register as `_50698_`, the CRC set-bit register on
  `clknet_leaf_8_clk_regs`, now drive 2. All 12 tests of
  the [area reader](../experiments/design3/layout/routing/repair_cells.py)
  passed. Kept all tool settings unchanged.

#### 14:35 UTC · Combined placement through clock repair

* [Actual placement](../experiments/design3/layout/routing/e1-49-groups8-m1.json)
  and [three subsequent snapshots](../experiments/design3/layout/routing/e1-49-groups8-m1-cuts.json)
  from the new build. Verified the unseeded inputs byte for
  byte against the original, the seed positions and the
  continuous handovers through step 40. The first reader tried
  to find `identity.json` relative to an unresolved path.
  Repeated using the absolute parent directory after
  `FileNotFoundError`. All four databases checked.
* The post-CTS resizer retained every instance and type and
  inserted 4,843 delay cells. 43,585 instances in all. The
  peak rose 12 to 1,275 after timing repair, with 71 cuts over
  the reference and 5,076 excess, 215,028 summed crossings.
  The peak is 224 lower than Metal1 alone. Compared to equal
  groups without Metal1 the peak is two lower and excess 202
  higher. No post-route slack yet.
* Five tests of those snapshots and the 12 cell accounting
  tests passed. Checked the new interactive chart at two
  widths across 20 comparisons of all 238 positions, including
  both peaks. The four clock-map checks passed too. Regenerated
  and inspected the interim one-page view with the strips
  result and verified the tool versions on each row.

#### 14:38 UTC · Bound what the timing estimates tell us

* Read the actual placement estimates for all six starts
  from `OpenROAD.STAMidPNR`. Checked the two handovers
  around each step, its timing corner and the ODB, Verilog
  and SDC hashes. Decompressed the retained 257-pin and
  Metal1 inputs to calculate their hashes directly.
  [All 24 figures](../experiments/design3/layout/routing/#what-can-the-placement-tell-us-about-timing)
  match the archived reports. A test rejects feeding these
  single-corner estimates to the three-corner comparison.
* The grouped placement with Metal1 after post-CTS repair
  estimates +5.528406 ns setup, +0.565843 ns hold, +0.687315 ns
  setup skew and −0.483156 ns hold skew. All **before**
  global routing at the typical corner. The difference of
  0.011303 ns from highest to lowest estimated hold across
  the six placements is less than the change of 0.124395 ns
  on ordinary clocks alone after global routing. Keep the
  extracted comparison as the criterion.

#### 14:42 UTC · Maintain room for the real routes and extraction

* The remaining space was 2.0 GiB during global routing.
  Compressed 24 completed timing reports, logs and old
  diagnostic files. They occupied 424 MiB before and 59 MiB
  afterwards. Verified each by digest after decompression.
  Left the current routing inputs and all active output
  directories intact. The 49% hosted job is still running.

#### 14:47 UTC · The shorter clock-rule sequence lost the Metal3 lead

* The ten-iteration cap completed its second router call at
  low priority in 4 h 25 min 16 s. It took 226 visible
  iterations in 25 sequences, with 56 net cost reductions.
  On 43,889 routed nets estimated wire was 4,608,439 µm.
  The four overflows were 0, 241, 33,897 and 195. Total
  34,333. Ordinary spacing at this point had 33,661 on
  Metal3 and 34,670 total. The ten-iteration run is now
  236 above ordinary on Metal3, having been 334 lower in
  the first call. These local wall times include CPU
  contention and the low scheduling priority. Keep the
  third call as a test of whether the gain survives.

#### 14:57 UTC · Do not extrapolate the first 17 iterations

* The ordinary [first detailed route](../experiments/design3/layout/routing/e1-49-ndr-none-probe17.log.gz)
  fell to 957 markers at iteration 16 and returned to
  2,749 at iteration 17. On that iteration dev4's
  [router](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/drt/src/dr/FlexDR.cpp#L1590-L1596)
  switches from targeted rip-up back to `RipUpMode::ALL`.
  Metal2 went from 755 to 1,781, Metal3 from 169 to 789,
  Metal4 from 33 to 179. The 18 complete iterations cost
  28,764 s of wall time and 66,734 s of CPU time.
* Ten iterations per global sequence now reached estimated
  setup +1.250 ns and hold +0.246 ns against the final
  resizer's +1.20 and +0.25 ns targets. The last hold row
  lists zero insertions. A zero counter suppresses
  `RSZ-0032`, so the area reader requires an explicit zero
  in the tool metrics if that message is absent. The 13
  area tests and full marker-table check passed.

#### Before the next measurement · Rank the choices at 49%

1. Preserve both local clock controls through real routing
   and keep the sole hosted Metal1 pilot going. Neither the
   placement estimates nor its antenna counts can supply
   the required timing. Only the existing 49% run can yet
   demonstrate that the full flow fits on the runner.
2. If the combined start remains ahead of Metal1 alone after
   the first global route, continue its exact state through
   the antenna and timing steps. Recheck all handovers,
   both subsequent global calls and their CPU and wall times.
   Budget two router calls, roughly 1,200 CPU seconds and
   about 200 MiB. Compare it to the fixed grouped result at
   the identical point. Prefer the simpler native flow if
   both keep the repaired congestion low. Preserve full
   checks for the eventual detailed route.
3. If both placements become crowded again, locate where the
   additional demand originates. If the hosted pilot finishes,
   compare the real wall time, margins and checks before
   selecting any next trial. Do not change density, circuit,
   reserves or checks.

#### 14:59 UTC · New grouped placement with Metal1 from synthesis

* Verified all 42 step handovers against the pinned source
  and kit, checked clock settings and read the post-stripe
  [grid report](../experiments/design3/layout/routing/e1-49-groups8-m1-grid.log.gz).
  The earlier generator warned `Grid check for VPWR failed: PSM-0069`
  and `Grid check for VGND failed: PSM-0069` before stripe
  extension. The required check after it passed with zero
  on both rails. Verified the generic fallback SDC and
  the unmodified LEF. A wildcard query for a PSM file
  found no such filename. Read both reports and the step log.
* [First router](../experiments/design3/layout/routing/e1-49-groups8-m1-route.json)
  1,233 s. The step took 1,240.308 s with 483.048 CPU seconds.
  Cumulative 6,710 s on this shared machine. Overflow by layer
  241, 16, 999 and 44. Total 1,300 compared with 7,173 for
  Metal1 alone. Wire 4,563,972 µm for 43,528 nets. The
  [grid](../experiments/design3/layout/routing/e1-49-groups8-m1-metal3.json.gz)
  has 941 over on Metal3. Only 58 need two extra tracks,
  none more. The fixed grouped case had 788 over, peak three,
  with 85 cells in common. Still `GRT-0704` and `GRT-0115`.
  Kept the reserve. The initial high fanout warning about
  clk precedes the clock tree.
* Confirmed the [95 leaf clock nets](../experiments/design3/layout/routing/e1-49-groups8-m1-layers.json.gz)
  using Metal1 out of 556. These feed 752 register clock inputs
  and the SRAM clock. Replayed all spans against the independent
  guide file. This is the same comparison as for the earlier
  runs. Continued this exact global state through antenna
  and timing repair at 14:58 UTC with all settings unchanged.
  No other density or hosted run started.

- 15:03 UTC, 49% dev4, grouped with Metal1 throughout.
  Antenna repair after the first global route reduced 71
  violating nets and 73 pins to zero. The rounds reported
  71, 66, 19, 3 and 0. They inserted 5 and 17 jumpers and
  75 and 3 diodes, for 424.570 µm² of diode area. Verified
  all three [logs](../experiments/design3/layout/routing/e1-49-groups8-m1-antenna.json.gz),
  the state handoffs and the recheck. This is before the
  timing resizer. The final antenna check is still required.
  A quoting error in a separate compression command stopped
  before reading any layouts. Limited the corrected list to
  unused intermediate placement files and copies, excluding
  every path in the active states.

#### 15:04 UTC · Check the grouped control after timing repair

* The late Metal1 control finished the [resizer](../experiments/design3/layout/routing/e1-49-groups-floor-repair.json).
  It used 6,407.214 wall seconds and 1,908.059 CPU seconds
  at low priority. The two extra router calls took 3,393
  and 2,462 s. First, middle and last Metal3 overflows
  were 878, 1,362 and 1,082. Total overflow was 1,064,
  1,691 and 1,380. Compared with the ordinary run after
  repairs, Metal3 overflow fell 96.6%.
* The resizer estimated setup +1.032 to +1.310 ns and hold
  +0.050 to +0.250 ns in separate passes. These are internal
  estimates before detailed routing. Its log reported 18 hold
  additions. [DEF and the netlists](../experiments/design3/layout/routing/e1-49-groups-floor-repair-cells.json.gz)
  show 336 new delay cells and one larger NOR, 5,494.0032 µm²
  in all. The estimate of area agrees with the change from
  723,163 to 728,657 µm² to the precision of the database.
* The 1,000 recorded `EST-0026` messages cover 23 SRAM pins
  and 14 top level ports, including the SRAM clock. Extended
  the read-only pin inspection to boundary terminals. All 37
  had [guides on their own layers](../experiments/design3/layout/routing/e1-49-groups-floor-guides.json).
  This leaves connectivity, suppressed warnings, detailed
  routing, extracted delays and all final checks open.
* The [grid](../experiments/design3/layout/routing/e1-49-groups-floor-resized-metal3.json.gz)
  has 948 cells over capacity, two with peak excess four.
  Only 298 of those 948 were over before resizing. The first
  browser test exposed an overlong selection at 390 pixels.
  Shortened the label and constrained the selector. All
  23,422 cells, keyboard controls and the grouped comparisons
  passed at both widths. Verified all 50 recompressed files
  byte for byte, 536 to 92 MiB.

* At 15:08 UTC the fresh suites passed 914 layout, 99
  functional, 73 decision and 231 documentation tests.
  The workflow linter passed. Checked the three controls
  in the map, the four alternate placements, 20 comparisons
  at 238 cuts each and the one-page interim comparison.
  No circuit, check, density or job selection changed.

#### 15:08 UTC · Next decisions for the 49% pilot

1. Finish both local clock controls at their current settings
   and let the one hosted run finish. The most important open
   measurement is signed skew and setup and hold at each corner
   on actual extracted clocks. Preserve the repair probe and
   the final route separately. This costs the remaining router
   time, with no repetition of completed stages.
2. Check which clock guides still touch Metal1 after resizing.
   Recount the clocks in each grouped database and in the
   independent guide files, including the memory clock. This
   takes seconds and does not invoke placement or routing.
3. If the native grouped case keeps congestion low through
   resizing and the hosted Metal1-only trial runs out of time,
   prefer the native group option for the next 49% pilot.
   Check the stop reason and any saved detailed markers first.
   If pin access rather than congestion is the problem, use
   the marker locations to decide what to try instead. No new
   hosted run or other density in this checkpoint.

#### 15:10 UTC · Which guide changes survive timing repair?

* The [iteration controls](../experiments/design3/layout/routing/README.md#how-far-do-the-clock-guides-run)
  have the same placement and all 598 clock sinks match by
  net and input type. The first global route gives 13,446
  intervals for default spacing, 14,017 for ordinary,
  13,411 for the five-iteration limit and 13,302 for ten.
  Replayed every guide against the separate OpenDB counts.
* On the grouped control, the [last clock guides](../experiments/design3/layout/routing/e1-49-groups-floor-resized-clocks.json.gz)
  cover 13,736 intervals against 13,834 in the first call.
  Only 66 of the first 81 nets with spans on Metal1 carried
  them again. Another 19 joined them. The memory retained
  five intervals on Metal1 and two on Metal2. These are
  routing guides and cannot establish final skew.
  All 26 targeted tests passed.

#### 15:12 UTC · Retain the extracted networks of the first route

* The temporary detailed route disappears after it supplies
  the timing repair plan. Started a separate, read-only
  [capture](../experiments/design3/layout/probe_wires.py) for
  the ordinary run. It waits for the same snapshot as the
  signed skew reports. It keeps the DEF, SPEF and six full
  path reports outside the temporary directory. It requires
  identical RCX and STA states and a match with the independent
  timing capture before it follows extracted resistors.
* This costs local storage and one read of each file, with
  no change to any layout stage. It can check the 334 named
  pins and the rest of the network even if the second route
  has not finished. All 38 capture and connectivity tests
  passed, including changed files, partial sets and an input
  from a different layout. No extracted figures yet.

#### 15:37 UTC · First detailed route and the native repair

* The first ordinary [detailed route](../experiments/design3/layout/routing/e1-49-ndr-none-probe22.log.gz)
  has completed iterations 0–22, 8 h 39 min 56 s locally
  and 19 h 39 min 21 s of CPU. The last five totals are
  1,377, 1,049, 767, 573 and 414 markers. Of those 414,
  357 are on Metal2, 41 on Metal3 and 16 on Metal4.
  The separate count by type gives 278 shorts and 136
  spacing markers. All 13 focused tests passed. There is
  still a second route after this probe and extraction.
* The native grouped run with Metal1 reported 1,631 Metal3
  and 2,071 total overflow on its second global call.
  Setup rose from +1.035 to +1.342 ns and hold from
  +0.129 to +0.250 ns in separate internal estimates.
  It found 144 endpoints below the hold target against
  1,007 for the late Metal1 control. Check the true cell
  count after the final global call.
* Reversibly compressed 37 unused placement and setup
  outputs, excluding every file in the active states.
  Expanded hashes matched. This saved 342 MiB for extraction.

#### 15:50 UTC · E1 at 49%, ordinary spacing and Metal1, dev4

* Hosted run 51334817332 stopped at 15:50:12 after 187 min.
  [Exact errors](../experiments/design3/layout/routing/e1-49-hosted-signal-m1-logs-errors.log)
  in `Project.RepairRouting` and the collector respectively
  were `ValueError: Expected units, a corner and three libraries`
  and `ValueError: Incomplete project-repairrouting`. Both
  exited 1. Reported the failure before starting any new layout.
  This was a reader failure after the extracted trial, before
  the repair plan. There is no finished layout.
* [Global routing](../experiments/design3/layout/routing/e1-49-hosted-signal-m1-logs.json)
  took 274, 379 and 388 seconds in the three calls. Metal3
  overflow was 5,618, 6,845 and 6,101 respectively. Totals
  were 7,173, 8,771 and 7,890. The [detailed log](../experiments/design3/layout/routing/e1-49-hosted-signal-m1-logs-drt.log.gz)
  records three passes with 17, 9 and 5 completed iterations,
  all ending at zero markers. Their timers add up to 2 h
  30 min 26 s, excluding work between them. Antenna failures
  fell from 51 to 3 to zero after 52 and 3 diodes. Wire length
  was 3,399,178 µm, with 44,042 standard cells at 647,129 µm².
* Both archives have identical [trial metrics](../experiments/design3/layout/routing/e1-49-hosted-signal-m1-logs-trial-metrics.json.gz).
  This profile allowed Metal1 from placement. It is a separate
  experiment from the local same-placement comparison. Values
  below are signed ns after detailed routing and extraction,
  **before** the custom repair. They miss setup by a wide
  margin. There were 82 setup violations, −75.927036 ns total,
  zero hold violations, 17 slew, 110 fanout and one capacitance
  violation. A clean router count says nothing about final LVS,
  rail connectivity, physical checks or timing.

| E1 49% dev4 Metal1 trial | Setup | Hold | Setup skew | Hold skew |
|---|---:|---:|---:|---:|
| Slow | −3.276657 | +1.078372 | +1.294656 | −0.928815 |
| Typical | +5.585658 | +0.577726 | +0.950867 | −0.808850 |
| Fast | +5.810164 | +0.298318 | +0.762948 | −0.718888 |

#### 15:53 UTC · Native group placement after sizing, dev4 at 49%

* All [three calls](../experiments/design3/layout/routing/e1-49-groups8-m1-repair.json)
  finished locally. The third took 1,390 s with 1,158 Metal3
  and 1,468 total overflow. Compared with the hosted Metal1
  trial this removes 81% of final global overflow. Local and
  hosted seconds are not a speed comparison. 1,074 Metal3
  cells overflow, 322 in common with the first call. Maximum
  excess is three. The first 1,000 estimator warnings refer
  to 42 distinct pins. All 42 intersect a guide on their own
  layer. This tests neither pin access nor the rest of the log.
* [Layout differences](../experiments/design3/layout/routing/e1-49-groups8-m1-repair-cells.json.gz)
  account for 43,663 to 43,749 cells. Added 86 delay cells,
  774 sites, despite a message reporting two. Two resizings
  added nine sites. Area rose by 1,420.6752 µm² against
  5,494.0032 µm² in the late Metal1 control. Of 556 clocks,
  95 then 93 had spans on Metal1, with 75 in common. Memory
  clock guide intervals on Metal1 through Metal4 changed from
  5/2/0/0 to 4/2/1/0. No final clocks are implied.

#### 15:54–16:02 UTC · Repair reader compatibility, no layout

* dev4 logs the library paths without the old echoed commands
  and no longer leaves the resolved SDC used by the parser.
  The [staged reader](../experiments/design3/layout/strength_setup.py)
  checks the exact three libraries, constraints, units, corner,
  netlist and extracted parasitics. It reads the pinned base
  SDC with propagated clocks and the same full precision. The
  repair policy and the 0.0002 ns reference check stay intact.
  Kept the original and adapted flow input receipts separately.
  The first 23 reader tests passed.
* Reused a historical C2 DEF imported for a dev4 extraction
  control. This is only a reader test. A premature comparison
  raised `FileNotFoundError: [Errno 2] No such file or directory: '/workspace/d3/grt/local/rails-1/sta-reader-1/runs/wokwi/09-openroad-stapostpnr/nom_slow_1p08V_125C/ws.max.rpt'`.
  The report subsequently agreed with the replay at +1.356101
  ns. The standalone dev4 reporting step failed with
  `KeyError: 'odb'` while filtering unannotated nets because
  the fixture omitted the database. Reported this, restored
  the matching imported database and DEF and started another
  control with the same netlist, constraints and parasitics.

#### 16:05 UTC · Order for the next 49% test

1. Verify that the dev4 reader reproduces the known reference
   and completes the original follow-up search. A few minutes
   on saved data can protect both local clock trials and
   avoid another three-hour parser failure. Use the same reader
   in each untouched future repair stage. Keep both sets of
   flow hashes and compare each original routing measurement.
2. If the reader passes, try only native eight-group placement
   with ordinary clock spacing, Metal1 from placement and the
   50-iteration cap at 49%. It retains the lower congestion
   after sizing and needs less hold area than the late control.
   This costs a full hosted pilot. We still need measured
   setup, hold, both skews, runtime and all physical checks.
   Avoid repeating the ungrouped floorplan with 82 failing
   endpoints and avoid spending the budget on other densities.
3. Continue ordinary versus default locally on their common
   placement. These are the only clean clock-spacing controls.
   Their clock nets and extracted path delays can explain a
   trade even if the default misses the time budget. The
   timing requirements and all checks stay unchanged.

#### 16:07 UTC · Checkpoint before staging the dev4 reader

* The second compatibility run finished all three dev4 STA
  corners with the matching database. The slow corner reports
  +1.3561010476175779 ns and the separate reader reports
  +1.356101 ns. Exercising the complete follow-up search on
  these views before touching either future repair.
* Independently opened the local ordinary timing capture, wire
  and path capture, and a spare read-only copy of the probe
  databases and reports when their snapshot becomes available.
  Only the observer reads these files. The temporary directory
  is still managed by the tool. The previous control's twelve
  large reports shrank from 311 to 39 MiB with exact expanded
  hashes.
* All 970 layout, 99 functional, 73 decision and 231
  documentation checks passed. The workflow linter and the
  one-row guard passed at 49%. Rebuilt the offline map and
  checked all bins, filters, keyboard, grouped and fixed
  placements, resizing and the 20 cut comparisons at two
  widths. The ordinary local detailer finished iteration 24
  with 326 markers. Both clock controls are still running.

#### 16:08 UTC · Control passed, proceed with the grouped 49% pilot

* The original dev4 sizing search ran 273 candidate commands,
  selected four gates and gave +1.571884 ns on the control's
  unchanged wire loads. It reproduced the measured reference
  within 0.000001 ns. A separate direct test of the follow-up
  path and slew queries changed one gate and restored it.
  Setup returned from +1.372664 to +1.356101 ns. Neither
  diagnostic is E1 or a timing claim for a new placement.
* At 16:08:28 UTC installed only the verified reader in the
  unused future repair stage of the shared local build copy.
  Neither route had written trial metrics or imported that
  module. Both staged files match the tested pilot copy.
  The flow input manifest went from `fb27c0f159a6` to
  `43498bcf7d25` and both receipts remain available. Verified
  all source hashes. The configuration stayed `327bf56cd140`
  and both prior routing measurements regenerated byte for
  byte, `e9ecf6c926cd` and `c11567998782`. No restart, circuit
  change, timing constraint change or check removal.
* The first interim page with the extra hosted row stopped at
  `ValueError: Text reaches footer`. Keep the current page
  until the extra row fits and passes inspection.
* Start only the 49% `groups8-m1` pilot from synthesis,
  dev4, PDK `89d42ee6`, stock LEF, all checks. The staged
  configuration hash `eff7cc083cc7` matches the local
  grouped screen. The 337-minute build limit still applies.

#### 16:09–16:12 UTC · Check clock loads before another full layout

* Pushed `8cb8d099`. Run 51377657190, job 158738802423, is
  the only new layout, E1 49% grouped from synthesis. All
  other layout jobs were skipped. The draft is still open.
  Reduced row height on the interim sheet and inspected
  the new hosted row, margins and one-page PDF. The 12
  historical rows stay separate. Recompressed the second
  compatibility control's reports, 311 to 39 MiB. All twelve
  expanded hashes match.
* The previous trial's log has **109 clock fanout violations**
  and one on a signal. In a read-only examination of two
  saved databases after resizing, the ordinary and grouped
  controls each have **106** clocks above eight loads. The
  worst had 19 and 18 loads respectively. A separate slow
  OpenSTA report on each netlist with the original constraints
  showed 106 fanout violations. No parasitics are needed to
  count pins. The eight-input limit comes from the library.
* Replayed the existing guard on the first clock. Both returned
  `expected a routed internal signal on clknet_leaf_0_clk_regs`.
  In the grouped case it has 14 loads. The first condition
  rejects a CLOCK even before checking the presence of a wire.
  Reported this before another experiment. It predicts a
  failure if those loads remain on clocks in the detailed
  probe. Do not infer the hosted run's outcome. Keep all
  active routes and the post-route captures.
* The pinned CTS log describes a best **size eight** but
  also says `Sinks will be clustered based on buffer max cap.`
  In this version an explicit cluster size disables that
  selection by capacitance. Looking for the upstream CTS
  script as `cts.tcl` returned HTTP 404. The option
  dispatch is in `TritonCTS.tcl` and `CtsOptions.h`.

Ranked experiments, all with frozen E1 at 49% on dev4.

1. Reopen the identical detailed placement in a separate
   folder. Set just `CTS_SINK_CLUSTERING_SIZE=8`. Check
   actual fanout, clock area, sinks, buffers and legality.
   This costs one clock-tree pass. Fix the violation before
   any clock reaches a repair intended for data signals.
2. If eight fails or leaves no room for added diode loads,
   reserve one load in each cluster. Compare the cost of
   size seven against the new distribution. Only continue
   from a clock tree that clears the library check to
   investigate routing congestion and timing.
3. Keep clock splitting, fanout overrides and clock filters
   out of the repair. Only a complete run with the original
   electrical limits and all checks can qualify.

#### 16:12–16:18 UTC · Check explicit clock sizes on one placement

* Copied the compressed input views of step 38 into a
  separate directory. All expanded hashes match the earlier
  log. The original and new STA netlists, DEF, physical
  netlist, DB and constraints at entry are identical. The
  original output of detailed placement equals the original
  input of CTS. Only paths to the four expanded copies move.
  The clock input database begins `b0d8920a5cf1`.
* Clock size eight completed locally in 64 seconds including
  flow overhead. Clock size seven took 143 on the same four
  shared CPUs. Kept every check in the configuration. These
  short diagnostics stop after clock synthesis and its
  first timing step. The separate slow fanout reader agrees
  with the database on every violating clock. The dev4
  typical timing step confirmed zero fanout errors at both
  sizes, versus 106 with automatic clustering.
* All three controls have 42 roots and 2,820 sinks as
  counted by CTS. The count in parentheses below is the
  number of `clknet_leaf_` nets exactly at eight loads.
  Areas are standard cells at this stage, before hold repair.

| E1 49% dev4, eight placement groups | Inserted clock buffers | Cells | Area µm² | Clocks | Worst load | At eight | Over eight |
|---|---:|---:|---:|---:|---:|---:|---:|
| Automatic | 506 | 38,741 | 561,751 | 556 | 18 | 45 (5) | 106 |
| Size 8 | 696 | 38,962 | 567,735 | 745 | 8 | 173 (133) | 0 |
| Size 7 | 714 | 39,011 | 568,609 | 763 | 8 | 42 (2) | 0 |

| E1 49% dev4, typical placement estimate in ns | Setup | Hold | Setup skew | Hold skew |
|---|---:|---:|---:|---:|
| Automatic | +5.722700 | −0.492691 | +0.687332 | −0.483156 |
| Size 8 | +5.714804 | −0.494897 | +0.689545 | −0.515502 |
| Size 7 | +5.707157 | −0.498198 | +0.686036 | −0.515409 |

* These are early estimates before the normal sizing and
  hold stages. Only the typical corner is new in this step.
  Continue **size seven** through CTS timing repair and the
  first global route. Compared with eight, it leaves 131
  fewer leaf nets at the load limit for 49 more cells and
  874 µm². The separate hold estimate is 0.003302 ns lower.
  If the resulting route has poor congestion, measure the
  smaller tree as a second option.
* On the original local ordinary trial the [26 completed
  iterations](../experiments/design3/layout/routing/e1-49-ndr-none-probe25.log.gz)
  took 9 h 19 min 19 s and 20 h 42 min 7 s of CPU. Iteration
  25 increased the remaining count from 326 to 696, with
  530 shorts and 166 spacing markers. Preserve the increase
  as well as the reductions. Verified 32 more compressed
  copies of inactive final views, 513 to 69 MiB.

#### 16:20–16:26 UTC · Test the supplied dev4 corner recorder, reverted at 16:42

* Fetched `build/librelane-dev4` and cherry-picked
  `92d4f51b2362857a611aae35357acd9bb60b0630` as
  `4e4a4fbc`. The exact [stopped run](../experiments/design3/layout/routing/e1-49-hosted-signal-m1-logs-errors.log)
  was 51334817332. **51377657190 started before this pick**
  and uses the earlier independent replay. The two local
  clock controls were already running too. Leave these jobs
  in place to collect their first routes.
* The frozen build starts from a separate index. Replacing
  the whole plugin there would lose `Mimic.AvoidSRAM` and
  `reserve=True`. Applied the actual three-file diff with
  one line of context to a separate copy of the candidate.
  The [staging code](../experiments/design3/layout/dev4.py)
  must now reproduce that plugin byte for byte, SHA-256
  `0c3def0daa2683e062a3083b9c86b91dbffff06ca2e9f5449d0688818d832697`.
  It installs both new files in every physical copy and
  preserves the candidate's original `strength.py`. Removed
  the previous replay from the new layout command. The
  checks reject a mixture. The first edit to the restore
  guard used the wrong local variable name, `inner` instead
  of `clone`, and failed to apply. Corrected it before staging.
* The first fresh preparation with the pick was E1 at 49%
  with eight groups, Metal1 and clock size seven. The
  configuration remains `fcb447d1f953`. E1 source remains
  `7239f6f4`. Also prepared ordinary E1 and the C2 fallback.
  All three plugin files match the separate application of
  the diff. These are **preparations only**. No new layout
  or density was started for these tests.
* Ran both pytest and unittest discovery in `verif/layout`.
  All **25** tests passed in the branch. All **44** tests
  and **42** subtests passed in each prepared chip. The
  first new test fixture applying the candidate's hold patch
  separately failed with `error: patch failed: src/librelane_plugin_mimic_repair.py:66`
  and `error: src/librelane_plugin_mimic_repair.py: patch does not apply`.
  The two neighbouring lines were already changed by its
  guide patch. Rebuilt the fixture using the single matched
  reserve edit and asserted the full candidate hash. All 33
  recorder and earlier-reader tests passed.
* The first use of the supplied code was an isolated control
  on saved data at 16:22:45, with the exact provisional STA
  constructor from the new E1 copy on dev4. Each of three
  corners wrote a resolved SDC and five setup commands,
  including all three libraries. Test the sizing search on
  the result. Keep this control separate from any layout run.

### 23 December 16:28–16:31 UTC · the unchanged sizing search on dev4

* The provisional timing constructor with `92d4f51b` took
  340.391 seconds for the [saved control](https://github.com/Tor1121/mimic/blob/3839a8c4c6ffc8a10bf9bff7379d28f7eaa0d38b/experiments/design3/layout/feedback_cases/c2-supply-control/corner.json).
  It used the imported DEF, new dev4 database and nominal
  parasitics from the earlier grid check. The three SDCs are
  identical after the four-line timestamp header. Each includes
  a propagated clock, 0.25 ns uncertainty and a 20.8333 ns
  period. The input period is 20.833333 ns.
* The original `strength.choose` with follow-up enabled replayed
  +1.356066 ns against +1.356101048 ns measured. The gap of
  0.000035048 ns passes the existing 0.0002 ns check. The search
  picked the same four edits as the independent reader and
  estimated +1.571849 ns. No edits were applied. This checks
  dev4 compatibility on C2, without qualifying any placement.
  The 13 recorder, staging and replay tests passed.
* Run 51377657190 started before the supplied fix. It and both
  local controls keep their existing readers. The first copy
  prepared with this fix was the seven-sink E1 copy, followed
  by C2 and the ordinary E1 control. No full layout has used it
  yet. The first control above was timing only.
* One of 231 documentation checks failed when a failed upstream
  filename lookup looked like a repository link. Kept the cause
  and corrected the reference. All 231 passed on rerun.
  Before adding the three replay checks, 991 layout checks, 99
  functional checks and 73 comparison checks passed.
* The [ordinary E1 route](../experiments/design3/layout/routing/e1-49-ndr-none-probe27.log.gz)
  finished iterations 26 and 27 with 594 and 462 markers.
  The latter were 354 shorts and 108 spacing violations.
  Its 28 complete iterations took 9 h 34 min 32 s locally.
  Detailed routing and the default control continue.

### 23 December 16:33–16:36 UTC · the next check on clock fanout

* Pushed `4e4a4fbc` and the staging and load checks at
  `3839a8c`. The local suites passed 994 layout, 99 functional,
  73 decision and 231 documentation tests. The push skipped all
  seven physical jobs. The earlier grouped pilot is still running.
* [Typical estimates after hold repair](../experiments/design3/layout/routing/e1-49-clock-cluster-hold.json.gz)
  on the same grouped 49% E1 placement, dev4. Explicit seven
  still has zero fanout violations against 106 with automatic
  sizing. It adds 27 hold buffers and the total standard cell
  area difference is now +7,300 µm². With seven, setup and hold
  were +5.525269 and +0.569916 ns. The signed skews were
  +0.686036 and −0.515409 ns. The corresponding automatic
  numbers were +5.528406, +0.565843, +0.687315 and −0.483156 ns.
  Two new checks read the actual reports and verify all four
  numbers per tree. These estimates precede routing. They cannot
  establish the worst extracted slack or qualify a placement.

### 23 December 16:42 UTC · keep the design3 reader

* Correction received while the seven-sink diagnostic was still
  in global routing. Reverted the earlier cherry-pick in
  `3d6d950c`. Removed its staging path and its test fixtures.
  No layout ran with `92d4f51b`. Only the saved timing control
  exercised it. The circuit, layout plugin, signal-only check
  and original tests match `8cb8d099` byte for byte.
* The active pilot 51377657190 was the first hosted E1 run
  with [the design3 reader](../experiments/design3/layout/strength_setup.py).
  The original control with that reader reproduced +1.356101 ns
  against +1.356101048 ns measured. Each fresh build copy
  must now match its library checks and full-precision setup.
* Repeated preparation only for grouped E1 with seven sinks,
  C2 and ordinary E1. The 24 repository layout tests passed.
  Each copy passed 43 tests and 42 subtests in the layout suite.
  The grouped input manifest and pre-reader manifest match
  the earlier independent builds. The archived recorder trials
  are excluded from all continuations.

### 23 December 16:43–16:47 UTC · trace the clock in the repair list

* Before continuing the seven-sink run, read the same
  4,325,883 bytes of flow log from both artifacts of
  [51334817332](https://github.com/Tor1121/mimic/actions/runs/51334817332).
  The [electrical trace](../experiments/design3/layout/routing/e1-49-hosted-signal-m1-logs-electrical.log.gz)
  has 110 fanout violations per corner. Sorting the 117 unique
  proposed nets by the original priority and name puts 109
  clock branches first. `clknet_leaf_0_clk_regs` leads with
  12 loads, eight allowed. The other clock loads reach 19.
  No clock on that list has a diode. The final fanout entry
  `net15343` has three. All three detailed passes reached
  zero markers. An early stop after four iterations is not
  required to reproduce clock fanout on E1.
* This is the electrical part of the list. The hosted sizing
  error prevented the final settings file. Separately the
  [frozen pin reader](../experiments/design3/layout/routing/repair_pins.py)
  joined the actual slow fanout failures to the saved netlists
  and OpenDB types. The ordinary and grouped runs each propose
  106 clocks after global resizing. The first drives 11 and 14
  loads respectively. At clock synthesis on the grouped start,
  automatic sizing gives 106 and explicit seven gives zero.
  The unchanged Tcl rejected the first automatic branch with
  `expected a routed internal signal on clknet_leaf_0_clk_regs`.
  Its CLOCK type alone is sufficient. The pre-route control
  also has no detailed wire. No filter, retagging or increased
  limit was used. Reported the finding before the next step.
* At 16:45:24 the [seven-sink global route](../experiments/design3/layout/routing/e1-49-groups8-m1-s7-route.json)
  finished with Metal3 overflow 1,227 and total 1,550,
  up 228 and 250. Router time was 710 seconds, 716.006 for
  the step, 504.338 CPU seconds, 50 iterations. Continued at
  16:45:42 from the matching state through the antenna and
  resizing steps only. Its fresh copy uses the independent
  reader. The input configuration matches byte for byte.
  No new hosted run. The first 12 order, pin and route checks
  passed. The independent reader and clock checks passed 62.
* Reverting the recorder also restored the independent staging
  path in `a8d94728`. The original layout sources remain
  unchanged. The only additional grouping switch selects
  the explicit clock size controls.

#### 16:47–16:49 UTC · count every pin after the first antenna repair

* Repeated the frozen slow-corner fanout query before and
  after the [initial antenna repair](../experiments/design3/layout/routing/e1-49-groups8-m1-s7-antenna.json.gz).
  At global route, 44 nets and 44 pins failed. Violating
  nets fell from 44 to 36 to 21 to 4 to zero. Both counts
  were zero on the independent recheck. Added 28 jumpers
  and 47 diodes at 255.83 µm² of diode area.
* The first archive comparison stopped on `AssertionError`
  comparing the generic base configuration with the new
  seven-sink copy. The global step actually used the separate
  seven-sink input. Compared that file against the new copy,
  including its recorded digest. The four resolved paths that
  changed have identical file contents at both locations,
  with only the copy's directory name substituted.
* The [database before](../experiments/design3/layout/routing/e1-49-clock-loads-s7-global.json.gz)
  and [database after](../experiments/design3/layout/routing/e1-49-clock-loads-s7-antenna.json.gz)
  differ. The logical netlist alone is unchanged. All 763
  driver and clock load records match, with no diodes, a
  maximum of eight loads and zero violations. The original
  pin reader again produced an empty clock list. The second
  and third global calls are still open.

### 23 December 16:50–16:54 UTC · ten iterations per attempt

* The lower priority ten-iteration control finished on the
  original E1 placement. The [two global routes in resizing](../experiments/design3/layout/routing/e1-49-iters10-repair.json)
  took 15,916 and 7,039 seconds. Metal3 overflow was
  33,897 then 31,463. Total overflow was 34,333 then 31,879.
  With the first global route that is 24,907 router seconds
  here. CPU time in the resizing step was 7,334.029 seconds,
  wall 23,487.361. Do not use these elapsed times to predict
  a hosted job. Kept this a global measurement only.
* Found 133 added delay cells, nine other buffers, 20 drive
  changes and +2,311.5456 µm² from the actual cells. The log
  counter was zero. All 334 pins in 1,000 warnings had guide
  overlap. None of the 598 clock nets changed sinks. Two new
  checks passed including both calls, cells, maps and guides.
  The full local map passed its browser checks, including both
  ordinary and ten-iteration before/after comparisons.
* Pushed the reverts and the first 109 clock repairs at
  `e440d210`. All seven physical jobs skipped on that push.
  The post-revert suites passed 993 layout checks plus two
  new antenna checks, 99 functional checks, 73 comparison
  checks and 231 documentation checks. Added a read-only
  electrical capture for the local probes and checked the
  planner replay on a small fixture. All 34 capture and trace
  tests passed. The fixture contributes no measured result.

#### 16:55–16:57 UTC · library limits and the grouping log

* Compared the [Liberty and clock-tree records](../experiments/design3/layout/routing/e1-49-fanout-limits.json)
  at the three dev4 corners. Each standard cell library sets
  a default fanout load of one and maximum of eight. No pin
  overrides either. The global constraint is ten but the
  observed violation limit is eight. The automatic placement
  log reported a best size of eight while all 41 register
  trees used the maximum capacitance rule. The explicit
  size trials used their count limit 41 times each.
* The ordinary local [first route](../experiments/design3/layout/routing/e1-49-ndr-none-probe30.log.gz)
  reached 332 violations after iteration 30. That is 242
  shorts and 90 spacing markers in 10 h 00 min 53 s over
  the first 31 iterations. No post-route estimate yet.

### 23 December 17:12–17:20 UTC · one remaining signal

* The first attempt to extend the local ordinary route table
  to [iteration 33](../experiments/design3/layout/routing/e1-49-ndr-none-probe33.log.gz)
  stopped on `AssertionError`. The formatter assumed all
  remaining markers were shorts and spacing. Recounted all
  categories. The actual 568 include 422 shorts, 144 spacing
  and two `NS Metal`. The earlier 31 iterations are an exact
  prefix of this record.
* The [two calls after global routing](../experiments/design3/layout/routing/e1-49-groups8-m1-s7-repair.json)
  with the seven-sink control took 835 and 796 s. Metal3
  overflow was 1,832 then 1,328. Totals were 2,265 and 1,687.
  The entire resizing step took 1,729.999 s wall and 1,822 CPU,
  including both calls. The first and second calls inside
  resizing suggested a lower layer adjustment. Kept 30%.
  The global estimate showed no setup violations. It did
  have 293 endpoints below the hold target. The [cell comparison](../experiments/design3/layout/routing/e1-49-groups8-m1-s7-repair-cells.json.gz)
  found 87 added delay cells, zero resizings and +1,420.6752 µm².
  The log count was four. All 47 named pins in the first
  1,000 warnings had positive guide overlap. None of this
  measures extracted slack.
* At 17:18 the separate read-only comparison stopped with
  `ValueError: DB and STA fanout violations differ`. Reported
  this to the user. Kept that check and its failure. Repeated
  on saved data. The clock count still showed no overloads,
  but STA reported `wire15985/X` with ten loads, eight allowed.
* The [full readback](../experiments/design3/layout/routing/e1-49-clock-loads-s7-resized.json.gz)
  counted 763 clocks and 43,087 signals. The sole violation
  was an internal SIGNAL, `net15985`. It acquired three diodes
  on top of seven logic inputs. The physical database changed
  at diode insertion. The logical netlist only showed the new
  connections after resizing. Two independent STA calls had
  byte-identical reports. All clock input counts were unchanged.
* On actual locations, the existing Tcl branch selector proposed
  a split of six and five including the buffer input and all
  diodes. That would meet eight. No split was applied or
  detailed wire assumed. The same Tcl guard still rejects clock
  nets. All 14 signal, clock and initial antenna checks passed.

#### 17:21–17:22 UTC · reproduce the independent count

* Ran the documented read-only command against the resized
  seven-sink database and the pinned dev4 image. Both the
  clock and signal summary and the STA output match the
  earlier pair byte for byte. The local suites now pass
  1,007 layout tests, 99 functional tests, 73 comparison
  tests and 231 documentation checks.
* The [ordinary route](../experiments/design3/layout/routing/e1-49-ndr-none-probe35.log.gz)
  ended iteration 35 at 230 shorts and 125 spacing
  violations. The first 36 iterations took 10 h 26 min 56 s.
  Both controlled layouts continue.

#### 17:42–17:52 UTC · Linux integration and the two spacing controls

* The [older verify job](https://github.com/Tor1121/mimic/actions/runs/51383033726/job/158757510595)
  passed five pings on a quiet link. With seven IPv6 frames
  the job stopped at `5 packets transmitted, 4 received, 20% packet loss, time 4028ms`
  and `FAIL: answered [1, 3, 4, 5] of 1 to 5`. ARP succeeded.
  The first reply took 1,087 ms with a 1,000 ms interval.
  No SPI was involved. Its input frame order is unknown.
  The [offline control](../experiments/design3/link/queued_echo.py)
  reproduces this sequence with a burst on the 40 MHz FIFO
  driver. That is a possible explanation only.
* The [next verify job](https://github.com/Tor1121/mimic/actions/runs/51386715824/job/158770352768)
  passed all four checks. It answered all five pings with
  six IPv6 frames and a 944 ms first reply, all five on
  the quiet line, four of four through SPI, and delivered
  five UDP datagrams. The software, Linux test and verify
  workflow are byte-identical from `8cb8d099` through
  `b1c7a01`. Neither run is a test of the E1 layout.
* The default local dev4 second global call took 6 h 54 min
  01 s. The Metal3 overflow was 34,996 of 35,373. The setup
  estimate went from −0.716 to +1.208 ns after 14 buffers,
  39 resizings and four pin swaps, with 15 initial endpoints
  below target. For hold, 541 endpoints were below the
  0.250 ns internal target. The estimate rose from +0.105
  to +0.244 ns. At 17:48:31 the tool reported
  `[RSZ-0064] Unable to repair all hold checks within margin.`
  The third global call started. No target was changed.
* The first 40 iterations of the ordinary
  [detailed route](../experiments/design3/layout/routing/e1-49-ndr-none-probe39.log.gz)
  took 10 h 55 min 10 s. Iteration 39 ended with 162 shorts
  and 63 spacing violations. Both local layouts continue.

#### 17:54–18:05 UTC · Could delay or capacitance select a clock too?

* Replayed the dev4 mid-route timing step on saved global
  guides. The first control was the ordinary 49% route at
  its original typical corner. All 15 reports matched byte
  for byte. Timed the grouped automatic and seven-sink
  trees on their respective resized databases in separate
  processes. Only the requested library corner varied within
  each tree. The ODB, netlist and SDC hashes matched each
  tree's global routing record. The estimator read its ODB
  and the pinned base constraints. No SPEF and no edits.
* At seven, slow setup was +1.266200 ns. Fast hold was
  +0.134084 ns. Among 2,000 printed fast paths, four ended
  below +0.15 ns and 459 below +0.30 ns. The four are bit
  3 of FIFO words 4 to 7 in machine 3. All use the same
  write data. The smallest setup estimate among those four
  was +5.871877 ns. Automatic grouping had 73 below the
  floor and 883 below the preferred margin, with +1.420776
  ns slow setup and +0.091087 ns fast hold.
* Dry runs of the existing optional hold selector on seven
  used only these estimates. At 300 ps it selected 459
  pins. At 330 ps the exact stop was
  `ValueError: Unexpected short path to u_core.u_store.u_sram/A_WEN at RM_IHPSG13_1P_1024x16_c2_bm_bist`.
  The SRAM write enable estimate is +0.306900 ns. Reported
  the stop and kept the guard. No hold repair ran.
* A read-only question about propagation exposed a formatting
  problem. The clock report says `Virtual: yes` and
  `Propagated: no`. At lines 378–379 dev4's
  `openroad/sta/corner.tcl` writes the answer to the
  propagation question into the virtual flag. The script
  SHA-256 is `e0096884c1929ed80506366ecc3e809c78c8493180e366fc095e2b09f5c36f53`.
  A first attempt to display that section found
  `bash: line 1: sed: command not found` in the image.
  Read it with head and tail. On both the seven-sink slow
  corner and ordinary typical control, the direct query
  returned `Clock query: clk 0 1` for virtual and propagated,
  in that order. Both reported routes present, and both
  repeated all 15 reports byte for byte with the extra
  query. Did not edit the tool.
* The [older software job](https://github.com/Tor1121/mimic/actions/runs/51383033726/job/158757510208)
  failed one of 2,434 ordinary checks at 17:59:16 with
  `record a complete build of the new src/ tree`.
  `4e4a4fb` had changed the tree to `f9bec1977f1e` by
  touching the plugin in src. The earlier revert
  `3d6d950c` restored `63bf4aca2ea9` through the latest
  checkpoint. The two unchanged build-record tests passed
  locally at 18:03:23. The old failure stays in this log.

#### 18:05–18:07 UTC · Check the corners and preserve both readings

* At 18:05:32 the last grouped corner completed. In all
  three independent checks the automatic tree had 106
  clock fanout hits. With seven there was only the signal
  `net15985`. Neither tree had any slew or capacitance
  hits. Each step used its corner’s standard cell, I/O and
  SRAM libraries from the pinned PDK.
* Independently parsed 28,000 printed endpoints in the
  seven timing steps. Both readers agreed on the pins,
  cell types and slacks. All 91 automatic and 154 seven-sink
  unannotated drivers were the unused enable or clock
  load cell outputs with no connection. No partially
  unannotated drivers.
* The first two partial collections exercised the ordinary
  control and the slow and fast seven-sink cases.
  The first combined archive stopped at
  `ValueError: No identical control for the extra query`.
  The raw bytes matched for each of the 15 reports in
  each pair. The collector had hashed a compressed copy
  of the two large path files. Switched to the uncompressed
  bytes. The first retry stopped at `TypeError: 'dict' object is not callable`
  because the local input digests shared a name with the new
  function. Renamed the local variable. The next collection
  kept both pairs with all 15 report hashes identical.
* The new FIFO test first read the cell type as the
  instance. It failed with `sg13cmos5l_dfrbpq_1/D`
  in place of the four pin names. Corrected the new
  reader and checked both fields independently. All
  19 new [tests](../experiments/design3/layout/check_mid_estimate.py)
  now pass against the [saved estimates](../experiments/design3/layout/routing/e1-49-after-clustering.json.gz).
  No circuit, existing test or physical check changed.

#### 18:08 UTC · Repeat the archive after compression

* Repeated the full collection on the nine saved timing
  directories with the large reports losslessly compressed.
  The complete archive matched byte for byte. SHA-256
  `c425749c158339626b3d45715d440b3aeff727e23132abc1479747a3d5c32d44`.
  The suites passed 1,026 layout, 99 functional, 73 comparison
  and 231 documentation checks. The workflow linter passed.

#### 18:50–19:15 UTC · Check the inherited tests and the first full repair list

* The [software job](https://github.com/Tor1121/mimic/actions/runs/51386715824/job/158770352853)
  passed on the restored tree. The main suite reported 2,434
  passed, nine skipped and 32 expected failures. The
  [older replay](https://github.com/Tor1121/mimic/actions/runs/51383033726/job/158757510627)
  stopped at `AssertionError: record a complete build of the new src/ tree`
  with 2,367 passed and one failure. It saw the same old
  plugin hash mismatch. The planted watchdog fault test did
  detect its fault separately. No change to existing tests.
* The [full E1 pilot](https://github.com/Tor1121/mimic/actions/runs/51377657190/job/158738802423)
  with eight placement groups and Metal1 was the first hosted
  run with the independent dev4 timing reader. The three global
  calls took 292, 459 and 456 s. Metal3 overflow 999, 1,631,
  1,158. Total 1,300, 2,071, 1,468. The [three detailed passes](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-drt.log.gz)
  took 8, 5 and 4 iterations. All finished with zero markers.
  Antenna rechecks went from 51 nets and 53 pins to four of
  each to zero.
* Dev4 at 49%, first extraction only. Slack −2.864230 ns
  setup, +0.164878 ns hold, signed setup and hold skew
  +1.066387 and −0.805626 ns. 43 setup violations, none
  for hold. Wire length 3,210,388 µm. Standard cells 43,810
  occupying 643,018 µm². The signal check then stopped the
  build at 19:15:01 with
  `Error: mimic_repair.tcl, 266 expected a routed internal signal on clknet_leaf_0_clk_regs`.
  Collection reported `ValueError: Incomplete project-repairrouting`.
  [Exact errors](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-errors.log)
  reported before another layout. No credit for later checks.

#### 19:16–19:18 UTC · Compare the proposal and select the next 49% trial

* Verified both ZIPs, the identical flow logs and both metric
  copies. The first offline trace reader invocation preceded
  archiving the metric file and returned
  `FileNotFoundError: [Errno 2] No such file or directory: 'e1-49-hosted-groups8-m1-trial-metrics.json.gz'`.
  Preserved the inputs and repeated the read.
* The [actual proposal](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-repairs.json.gz)
  has 122 nets. The first 106 are exactly the clocks predicted
  on the saved post-resize database, including each driver,
  load, limit and diode count in all three corners. The first
  has 14 loads against eight allowed. The next eleven are
  signals from slew or capacitance, then five hold nets for
  seven pins. All 60 strength changes were proposals. The
  guard stopped the first split. No change to that guard.
* First choice after this stop is explicit seven-sink clock
  clustering. It cleared those 106 clock hits locally with
  two leaves at the limit. Eight would leave 133 there. A
  fresh staging of seven reproduced the frozen E1 tree,
  independent reader and configuration. Its layout suite
  passed 43 tests and 42 subtests. Another 48 checks passed
  including the new replay of the emitted plan. Enable only
  this 49% pilot. Retain every check.

#### 19:18–19:23 UTC · Explicit seven-sink hosted pilot

* Pushed `6f1892f` at 19:18:54 after the signal-only stop had
  been reported. [Run 51417143192](https://github.com/Tor1121/mimic/actions/runs/51417143192/job/158876009531)
  is E1 at 49% on LibreLane 3.1.0.dev4 with its PDK,
  original LEF and the same checks. The only change in the
  layout configuration is `CTS_SINK_CLUSTERING_SIZE = 7`.
  The six other workflow jobs stayed off. Updated the one
  draft. No other density was submitted.
* The previous [clean replay](https://github.com/Tor1121/mimic/actions/runs/51386715824/job/158770352811)
  completed at 19:19:35. It replayed 97,561,839 clocks on
  6,727 simulated chips. Forty-two intentionally modified
  models were left out. The suite reported 2,368 passed,
  75 skipped and 32 expected failures. All six verification
  jobs, both test jobs and documentation passed on this
  restored checkpoint.
* [Cost of the rejected proposal](../experiments/design3/layout/routing#what-did-the-complete-grouped-repair-list-contain)
  using dev4 cell widths only. Eleven proposed signal buffers
  cost 159.6672 µm², five delays 81.6480 µm² and 60 larger
  cells 273.9744 µm² extra. The clock guard prevented all
  of them. Checked the existing cells in the two local
  post-resize netlists. All 60 originals matched in both.
  Six of seven proposed hold pins were still on their old
  signals at seven. `_51954_/D` was on `net20472` behind
  `hold20473`. Each run computes its own list.
* The first page update stopped at `ValueError: Changed estimates`.
  The pinned digest was for the compressed file while the
  reader checked the decoded JSON. Checked each separately,
  pinned the decoded JSON, inspected the rendered interim
  sheet and aligned the three timing lines. Text and one-page
  checks passed, including the distinction between measured
  extraction and global estimates.

* 19:25 UTC. The original-layer local ordinary-spacing control
  finished iterations 40–46 of the first detailed pass. The
  [47 complete tables](../experiments/design3/layout/routing/e1-49-ndr-none-probe46.log.gz)
  take 45,013 s of wall time and 93,384 CPU s. Markers fell
  from 225 through 223, 223, 214, 211, 211, 188 and 181.
  Of these, 154 were on Metal2 and 19 on Metal3. There were
  131 shorts and 50 spacing markers. Default spacing remained
  in its third global call. Neither has a matched extraction yet.

* 19:26 UTC. Rechecked the new receipts, the report and the
  trial workflow. All 1,029 layout, 99 functional, 73 decision
  and 231 documentation tests passed. The workflow lint and
  the whitespace check passed.

#### 19:26–19:35 UTC · Preserve the same detailed pass on both clock controls

* The remote shorthand for a local diff gave
  `fatal: bad revision 'origin/exp/design3'`. Used the exact
  pushed object `6f1892fe`. All five files were in the
  report, trial receipts and notebook. Reopened the zipped
  reports for run 51377657190. The grid read zero on both
  rails and its inputs matched the stripe step. The placer
  took all 31,552 seeds. No later physical pass is implied.
* Disk work. Two inventory commands reached a private scratch
  directory and one listing ended at a closed pipe. The
  first duplicate survey lost the command session. Checked
  both live processes and resumed with a streamed inventory.
  A quoting error in a compression helper stopped before it
  ran. Used the earlier compressor with hashes on 47 inactive
  files. The two live jobs shared earlier clock data. Restored
  both upstream views and confirmed that both global receipts
  still reproduce exactly. Free space reached 2,512 MiB.
* [Measurement before antenna rerouting](../experiments/design3/layout/routing#a-measurement-before-antenna-rerouting).
  The dev4 script saves the first database before the antenna
  loop. Started a read-only observer on the local ordinary
  run. Preserve that checkpoint as well as the full native
  extraction. The live run and all checks continue unchanged.
* The first API check used `DesignFormat.ODB`. Dev4 raised
  `AttributeError: Unknown DesignFormat or Type[DesignFormat] attribute`.
  The native key is `odb`. Copying the state without explicitly
  passing the metrics dropped them. The reader now requires
  the full original state with just the copied DB path changed.
  A negative control using the saved global database stopped
  with `Error: export_first.tcl, 14 no detailed wires for CLOCK`
  as intended. The first copy test read the clock period as
  both decimal and binary floating point. It stopped at
  `ValueError: Different routing controls`. Used the same
  JSON representation on both sides and retained the exact
  decimal check against the native configuration. All 33 new
  tests passed, including mismatched passes and corrupt files.

* 19:36 UTC. The complete new extraction test run passed
  1,062 layout, 99 functional, 73 decision and 231 documentation
  tests plus the workflow lint and whitespace check. On the
  hosted seven-sink checkpoint the formal job passed. The
  physical run is still building.

#### 19:42–21:03 UTC · Check the seven-sink commit and both local controls

* Reattached to the running local jobs. The command session
  had closed. The container process listing gave `unable to
  get all container pids` on the system's cgroup path. The
  process table showed the original two OpenROAD processes,
  both LibreLane drivers and the five capture processes still
  running. Verified their identities and CPU progress. Neither
  local trial restarted. The hosted pilot stayed in the build.
* [All six standard verification jobs](https://github.com/Tor1121/mimic/actions/runs/51417143152),
  both test jobs and documentation passed on `6f1892fe`.
  Software reported 2,434 passed, nine skipped and 32 expected
  failures, then 18, 63, two and 26 passes in separate suites.
  The positive replay control passed all 35 tests. Its deliberate
  mutation failed 34. The normal replay covered 97,561,839
  clocks in 6,727 instances, excluding 42 modified models. It
  reported 2,368 passed, 75 skipped and 32 expected failures.
  These jobs use the branch checkout. [E1's ten original
  suites](../experiments/design3/checks/evidence/e1.json)
  exercise the separately staged frozen design.
* Local ordinary spacing reached 158 markers in iteration
  50, down from 181 at iteration 46. Iteration 50 alone
  spent 45 min 42 s to clear three. Default spacing had
  relaxed 52 rule assignments in the third global call
  at 21:03 UTC. No timing inferred from either partial pass.

#### 21:38–22:10 UTC · Both original-layer controls finished all three global calls

* The monitor detached again at 21:38 UTC. Confirmed the
  original process IDs and CPU progress, reattached and left
  the running routes alone. At 22:07:36 the default reached
  the next STA step. The middle global call took 24,841 s
  and the third took 15,540 s, relaxing 58 clock rules each.
  All three [default calls](../experiments/design3/layout/routing/e1-49-original-repair.json)
  took 54,760 s against 1,583 s for ordinary spacing.
  Metal3 overflow on the last call was 32,251 versus 32,151.
  Total overflow was 32,628 versus 33,084. Both used 50.
* The default had 1,000 printed pin warnings. All 334 pins
  on 157 nets had guides over the pins. The custom guide step
  rerouted five nets, replacing 41 boxes with 39, and moved
  one short link onto horizontal tracks. At 22:08:20 the
  detailed router had started pin access. Attached the five
  read-only observers. No change to either layout.
* Recounted 82 added delays, 14 other buffers and 33 retained
  cells with new strengths, +1,567.6416 µm². The internal
  hold margin warning remains. All 598 clock nets kept their
  sinks. [Matched typical estimates](../experiments/design3/layout/routing#a-control-before-detailed-routing)
  moved by +0.199505 ns setup, +0.028778 ns hold,
  +0.031390 ns setup skew and −0.114555 ns hold skew with
  ordinary spacing. Each skew comparison changed one pin.
  Neither control has a post-route result at this point.
* Verified all four first grids and the resized grids in the
  offline viewer. The comparison at 360 pixels and all
  23,422 colour bins passed for default resizing. Despite
  similar final Metal3 totals, no cell was short by eight
  tracks or more in both grids. The four new tests passed.

* 22:14 UTC. The complete local suites passed 1,066 layout,
  99 functional, 73 decision and 231 documentation tests.
  Workflow lint and the whitespace check passed. Both long
  local jobs were in detailed routing.

### 23 December 22:29–22:36 UTC · Seven sinks passed the clock guard, then LVS failed

* [Run 51417143192](https://github.com/Tor1121/mimic/actions/runs/51417143192),
  job 158876009531, frozen E1 at 49%, LibreLane 3.1.0.dev4.
  The [two archives](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-archives.json)
  matched their digests. Branch CI passed two test jobs,
  six verification jobs and documentation. The physical job
  failed about 3 h 10 min in. No other densities started.
* The [three global routes](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7.json)
  took 201, 306 and 286 s in the router. Metal3 overflow
  1,227 / 1,832 / 1,328 and total 1,550 / 2,265 / 1,687
  repeated the local counts. The initial detailed route and
  two antenna passes took 4,506 / 257 / 123 s and 8 / 5 / 4
  iterations. The repaired route took 414 s and 7 iterations.
  All reached zero router markers. No antenna nets or pins
  remained.
* The unchanged repair guard accepted the
  [plan](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-repairs.json.gz).
  Zero clock nets at each of three corners, 12 signal splits,
  no hold splits and 60 size changes. The
  [trial](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-trial-metrics.json.gz)
  had −3.354742 ns slow setup, +0.241165 ns fast hold and
  signed slow setup / hold skews +1.217399 / −0.896638 ns.
  Extracted after repair, +0.027377 ns slow setup and
  +0.243365 ns fast hold, slow skews +1.218809 / −0.899420 ns.
  Positive, still 0.472623 ns below the setup bar. Routed
  wire 3,232,256 µm. Reported standard cell area 650,542 µm²,
  total power 7.031686 mW. The post-stripe grid check and
  IR report ran with the original LEF. Worst VPWR and VGND
  drops 0.187 and 0.132 mV.
* Magic reported 349,229 errors including 233,706 Metal1
  spacing and 286 Metal1 width errors. Metal1 markers span
  the die. SRAM stripe policy cannot excuse them. Extraction
  reported 13 overlap entries. No final DEF was published.
  The automatic overlap check lacked its design and cannot
  count as a pass.
* At 22:29:27 the [exact failure](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-errors.log)
  was `json.decoder.JSONDecodeError: Invalid \escape: line 102369 column 54 (char 2526589)`
  in `netgen.py` line 265, followed by
  `ValueError: Incomplete netgen-lvs`. The unparsed mismatch
  names include `"\VDD!"` and `"\VDDARRAY!"`. Netgen's text
  report already gives `Final result: Top level cell failed pin matching.`
  Both sides have 44,087 devices, but 37,076 layout nets vs
  44,016 reference nets. Kept the failure. Reported it before
  further layouts. No LVS or DRC exception added.

#### Next 49% pilot, ranked before launch

1. Retain seven sinks, eight placement groups and ordinary
   clock spacing. Restore Metal2–4 for signals by removing
   exactly two layer overrides. The cost is pressure on
   Metal3. The earlier grouped start with automatic clustering
   had 9,165 first-call Metal3 overflow, against 1,227 here
   with seven and Metal1. This is a risk estimate with two
   differences. The new run isolates the layer change.
2. If this cannot finish or meet timing, use the failed step,
   its congestion and the worst extracted paths to choose a
   placement or routing change. Keep each check and all
   60 detailed iterations available. No further general
   Metal1 trials on these inputs.
* Staged a fresh copy. Configuration SHA-256
  `8ea72b8d0b07676ee2b18fca1a01cf1d82e9fd7d32411d17864494b50cac23a3`.
  The independent dev4 reader remains in place. All 43 layout
  tests plus 42 subtests passed on the copy. Added a diagnostic
  upload for late failures only. It binds each extracted view
  to its timing state and checks that job's Magic feedback.
  It cannot issue a passing receipt. The new negative test
  first expected `overlap count` instead of the actual
  `Overlap entry count differs from Magic`. Fixed only the new
  assertion. All 63 focused checks passed.

### 23 December 22:37–22:46 UTC · Standard layers with seven sinks and a replay of the failed run

* Pushed `b9c8db6d` to the experiment branch. The sole
  [49% job](https://github.com/Tor1121/mimic/actions/runs/51454922147/job/159005415821)
  started at 22:37 UTC on dev4. The workflow skipped the other
  six design3 jobs. Neither the circuit nor any existing test
  changed. The same draft now reports the clock result and
  the physical rejection. Locally 1,091 layout, 99 functional,
  73 decision and 231 documentation tests passed. Workflow
  lint and the whitespace check passed.
* Reopened all four relevant ZIPs of the previous run with
  SHA-256 and revision checks. Wrote the DEF from the
  pre-repair capture. Its 9,599,026 bytes matched the recorded
  input digest `79889da8`. The SRAM projection and 22 stripes
  match the existing geometry fixture byte for byte. The
  unmodified checker accepted its 13 feedback entries on
  nine stretches and separately rejected 233,992 DRC boxes
  outside the SRAM, all Metal1. The first failure is
  `FAIL: outside every macro: "Metal1 width < 32 (M1.a)" at (235.965, 704.655) to (236.015, 704.680)`.
  The [exact log](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-outside.log)
  and the earlier timing digest remain separate. The DEF used
  by timing starts `bb109267`. The mismatch rules out a pass.
* The [first package](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-failure.json)
  reproduced the incorrect Netgen escape and the text mismatch.
  Repacked with deterministic ZIP dates. Per-file hashes and
  checker log matched. Three new tests check the original
  grid, timing, LVS and DRC evidence, including a negative
  check that the pre-repair overlap result cannot be used
  for the timing DEF.
* Read all 12,000 printed paths. Sixteen printed fast hold
  endpoints missed +0.30 ns. None missed +0.15 ns. Of 20
  slow endpoints under +0.50 ns, twelve begin at the CRC
  control bit and eight at a program counter. The initial
  excerpt showed only five delay gates, about 3.7 ns. The
  [complete worst path](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-paths.zip)
  has seven totalling 5.237567 ns. The correction was
  reported. Only six of the 38 affected gates occur on any
  printed fast path. No gate has been removed. After checking
  asynchronous paths too, both the JSON and ZIP reproduced
  byte for byte. All three new path tests passed.
* The complete dev4 [corner table and replay instructions](../experiments/design3/layout/routing#what-did-the-seven-sink-pilot-measure)
  distinguish the initial extraction from the one after repair.
  The longest local controls are still in their own detailed
  routes. No attempt to attribute the grouped result to
  clock spacing alone.

### 23 December 22:47–22:48 UTC · Add the rejected layout to the interim comparison

* The one-page comparison now gives all three corners, cell
  and macro area, length, voltage drops, checker results and
  repair changes in separate dev4 rows. The page reads the
  timing and placement logs from the retained ZIP. The
  experiment's selection groups remain empty for E1. The
  reference rows are still marked as historical.
* Initial 49%, best congestion at 65.58%. Against this
  trial's first extraction the repair added 12 cells,
  432 µm² and reduced routed length by 9,005 µm. Computing
  from the unrounded values gives +3.382120 ns setup
  and +0.002200 ns hold. Corrected the +3.382119 ns
  subtraction of rounded numbers in the routing notes.
* Rendered one landscape page. Compared the text with the
  six historical placements and the failed extraction. Checked
  the separate row labels, precision and absence of a
  recommendation, then inspected the complete page.

### 23 December 22:49 UTC · Next timing checks ranked before any changes

1. Ask the fast corner about paths through each of the 38
   suspect delay gates on the saved grouped database. The
   local resized netlist matches the hosted pre-repair one
   exactly (`1f553c67`). The guide estimates cannot replace
   extraction. A small new timing run could show why reducing
   the whole chip's hold reserve is risky. No layout, cell
   change or change in thresholds is needed.
2. Quantify how much of the worst path was already in the
   global estimates, including which launch bit and final
   pin matched. This needs one slow timing query and the
   printed path blocks. Keep any difference resulting from
   repair separate from the global-versus-extracted comparison.
3. If the standard layer run misses setup, prefer a better
   choice among legal drive strengths to removing delay cells.
   Charge the cost of placement, reroute and new extraction.
   A clock, changed connection, weaker verification or
   optimistic use of an unprinted hold path invalidates the
   attempt. Assess the need from the new layout before changing
   the layout recipe. The long local clock controls and the
   only hosted 49% layout continue.

* At 22:54 UTC all 1,097 layout, 99 functional, 73 decision
  and 231 documentation tests passed together. Workflow lint
  and whitespace checks passed. Reconstructing the failed
  layout initially looked for `image.txt` in the preparation
  directory and returned `FileNotFoundError`. Preparation
  records the image in `toolchain.json`. Read `image.txt` from
  the actual build as the normal reader does. All six staged
  files matched. `restore.inputs` accepted the diagnostics,
  then correctly rejected the normal read with
  `ValueError: Layout tool did not finish`.

#### 22:55–22:58 UTC · Ranked setup study on a saved database

* The same dev4 database, DEF and logical netlist match the
  hosted input to repair. While reading both guide sets, the
  first summary assumed a `query` field on every row and
  returned `KeyError: 'query'`. Repeated using the actual
  views and path dictionaries, which are present in every
  corner. The printed setup estimates on all 20 endpoints
  that later fell below +0.50 ns were between +1.266200 and
  +2.632444 ns. They all exceed the current +1.20 ns target.
  This observation includes changes from the subsequent
  repair as well as physical routing.
* A direct fast query found `hold20812` on another machine 1
  data path with 0.321440 ns estimated slack. The gate itself
  accounts for 0.275706 ns there. Subtracting that delay alone
  gives just 0.045734 ns. This is an exposure estimate, not
  a prediction of the result after moving a cell.
1. First repeat the placement tool's own three-corner timing
   analysis on the saved guides. Ask how many endpoints would
   be targeted by +1.20 and +3.20 ns. The higher target
   includes all 20 observed shortfalls plus 0.56 ns on the
   endpoint with the most apparent margin. Use no new wires.
2. If the tool reproduces the guides, compare the two
   optimization targets in memory. Keep the hold requirement
   and native setup and hold commands. Count cell changes,
   slack and any new violations. The endpoint counts alone
   cannot justify changing a full build. No Metal1 layout
   will be repeated. A future decision needs the Metal2–4
   pilot and full rerouting with every check.

#### 23:05 UTC · Measured setup windows on the saved guides

* The dev4 resizer read all three corners and estimated the
  guided parasitics again in memory. It returned +1.266200 ns
  setup and +0.134084 ns hold, with one fanout violation and
  zero capacitance or slew violations. All five input files
  still match the hosted step's SHA-256 digests. This database
  is from **before** detailed routing. The hosted `before.odb`
  is byte-identical to it and cannot be used to reconstruct
  the extracted wire delays.
* Each sorted list contains 2,000 clocked and 2,000 asynchronous
  endpoints. There were zero below +1.20 ns setup, 17 below
  +2.00 and 55 below +3.20. The last 55 are all register data
  inputs and include the 20 that later missed +0.50 ns. There
  were four below +0.15 ns estimated hold and 141 below +0.25,
  one of those on a gate enable. These numbers are prior to
  signal repair and extraction. Neither the estimated hold
  minimum nor the counts describe the finished layout.
* At 23:05:09 started the +1.20 control from identical saved
  guides in a new process. The native setup and hold invocations
  see the original +0.25 hold margin. No routing, writing views
  or changes to any layout in progress.

* The [control query](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-budget-count.log.gz)
  reproduces all 2,000 common setup endpoints and 2,000
  common hold endpoints of the independent timing runs to
  six decimals. The one non-data pin below +0.25 ns is the
  enable of machine 2's X clock gate (+0.242521 ns). The
  [resizer](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/rsz/src/RepairSetup.cc#L202-L241)
  compares maximum-delay slack against the setup target even
  when all slacks are positive.
* The first offline command check against a hand-built
  header stopped at `ValueError: Different native commands`.
  The substitute introduced a newline. Reading the script
  directly from the dev4 image matched all three expected
  hashes. The first log reader expected a bare corner name
  and stopped at `ValueError: Wrong corners`. The native
  line ends in an ellipsis. The reader now requires it and
  checks the three library hashes separately at each corner.
  All three [control tests](../experiments/design3/layout/check_budget.py)
  passed, including deliberate truncation, duplicate outputs
  and a mismatched path type.

#### 23:12–23:14 UTC · First complete default iteration and fast estimates

* The dev4 [default control](../experiments/design3/layout/routing/e1-49-original-probe0.log.gz)
  finished its first detailed iteration in 3,609 s using
  10,554 CPU seconds. The count after the connectivity check
  was 67,638 including 42,415 shorts. The ordinary control
  had 68,369 and 42,068 respectively. The busiest two layers
  moved in opposite directions. Metal2 increased by 1,862,
  Metal3 decreased by 1,400. Both routes are still running.
* At 23:12:31 the [fast query](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-fast-estimate.log.gz)
  finished. Its 15 ordinary reports match the earlier reports
  byte for byte. Its 20 direct hold estimates agree with the
  resizer queries at the same pins. None of those 20 was in
  the first 1,000 clocked paths of the normal fast estimate.
  The minimum across the 38 delay queries was +0.321440 ns.
  Subtracting the queried gate's own delay leaves 4 below
  +0.15 ns and 16 below +0.30. On the six gates also found in
  the extracted fast paths, the same arithmetic left +0.085937
  for `hold21189` and +0.124543 for `hold20812`. The latter
  uses different receiver pins at the two stages. No changes
  were made to the delay cells or the hold margin.

* The control rerun finished at 23:14:16 UTC. The entire
  first window (262,679 bytes) matched the count-only
  result. No setup repairs were proposed. Hold repair added
  49 delay cells and left +1.266200 ns setup, +0.250013 ns
  hold and the same one fanout violation. The 20 direct
  register queries were unchanged in both directions.
  Checked the actual cell difference against the log.
  This is a second optimization on the saved **output** of
  the resizer, excluding placement and routing. The initial
  route's 87 cells and 1,420.6752 µm² came from the real
  resizer before this study.
* Started the paired +3.20 run at 23:14:34 with identical
  input digests, all three corners and the same native
  setup and hold commands. Only the setup target changes.
  This setting also protects more setup margin during hold
  repair. It can leave work for the later hold repair.

#### 23:31 UTC · Setup pressure changes all 20 estimates

* The [higher target](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-budget-3.2.log.gz)
  gave +3.251131 ns setup and +0.250013 ns hold after both
  commands, against [the control](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-budget-1.2.log.gz)
  at +1.266200 and +0.250013. All 20 setup estimates rose
  by +0.953911 to +2.051305 ns. Machine 3 PC bit 2 gained
  0.976711 ns. Eight pins lost hold slack, at most 0.065564 ns.
  Of each sample of 4,000 fastest paths, 304 had less than
  +0.30 ns against 301. Still one fanout violation and no
  excess slew or capacitance. Each pass began with identical
  records and finished with the same input view digests.
* Cost from the [count comparison](../experiments/design3/layout/check_budget.py)
  against the pinned cell LEF. The resizer reported 44 upsizes,
  18 buffers and 12 pin swaps. Initially described 44 cells as
  strengthened. That is the operation count. There are 26 net
  moves to stronger logic cells and 18 more buffers. These
  cost another 66 plus 90 placement sites, 283.0464 µm², over
  the control. Both inserted 49 delay cells, 800.1504 µm².
  CPU time increased by 68.799 s. Both archives reproduced byte
  for byte. The six offline tests passed. No winner from this
  study alone. The 49% Metal2–4 pilot is unchanged. In the
  event of a timing shortfall carry this target forward for
  comparison on its own standard-layer guides.

#### 23:36 UTC · Compare the same receiver before and after routing

* The [second direct query](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-slow-estimate.log.gz)
  finished. All 15 native reports at the slow corner and 15
  at the fast corner are unchanged. Both sets contain an
  additional path for each of 38 delay gates and 20 register
  inputs. The [paired readings](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-estimates.tsv)
  match by register input. Nineteen setup launches stayed the
  same. Seven of those paths followed the same gate sequence.
  Five hold paths were visible at both stages. The others
  have empty measured fields.
* Machine 3 PC bit 2 went from +2.321176 to +0.027377 ns
  on a path with all 53 outputs in common. Four changed
  drive. The extra time was concentrated in the loaded logic
  and buffers (+1.926726 ns). The seven delay gates accounted
  for +0.214978 ns of the increase, despite their much larger
  absolute time. The [breakdown](../experiments/design3/layout/routing#where-did-the-setup-margin-go)
  compares all arc sums and clock-relative time stamps.
  All 14 new tests passed. Keep setup pressure as an option
  if the standard-layer pilot needs it. No physical setting
  has been selected from these estimates.

* The first staged TSV failed `git diff --cached --check`.
  Fifteen lines ended with tab characters for the missing
  fields. A final `extracted_path` column now says `reported`
  or `unreported`. The earlier columns compare byte for byte.
  Whitespace checks passed.
* Replaying from a reduced dev4 file set first failed with
  `ModuleNotFoundError: No module named 'measure'`. The next
  copy used the wrong path for `reserve`. Both come from
  `experiments/design2`. The third lacked `identity.json`.
  Restored the repository structure, including that identity.
  The fourth pass reproduced the native commands, all five
  retained log digests and the paired table
  (`0e6edd6c2a05fc67`) in the pinned image. The underlying
  views had not changed. Compressed the two sets of inactive
  timing reports and 26 earlier, inactive layout files after
  checking live state references. All 32 decompressed hashes
  match.

#### 23:39 UTC · Rank alternatives for the two remaining physical risks

1. Complete the standard-layer pilot with every check. If
   it fits in time and has clean geometry but setup is short,
   first measure the earlier setup target on its own guides.
   Use the standard legal layers. Cost one in-memory comparison,
   then one 49% layout if justified. No extra densities yet.
2. Prepare for a different outcome, a route too slow to
   finish. Test a change of **initial positions only** on
   the stored placement graph. Let any two adjacent groups
   exchange connected cells while keeping each group between
   92% and 108% of its equal area share. Keep the best legal
   prefix of moves for each boundary. Cost a few graph scans.
   To earn a placement measurement the starting peak must
   fall by at least 10%, total crossings must also fall and
   no boundary may become busier. These are tests of the
   starting hint only. The measured peak after placement,
   clocks, buffering and actual route time still decide.
   Do not start another layout on this evidence alone.
3. Changing the router's reserve remains lower priority. It
   cannot create an extra horizontal track. The existing
   study showed how an apparent improvement at global routing
   could increase the detailed router's work.

#### 23:40–23:42 UTC · Adjacent exchanges on the same connectivity graph

* Six deterministic sweeps changed the starting band of 970
  movable cells. The first had 1,125 accepted moves. A cell
  can move again at another boundary. The sixth sweep made
  no improvement. The largest boundary count fell 18.5%,
  from 1,058 to 862. The sum fell from 5,351 to 4,609. No
  boundary count increased. Runtime was 7.65 CPU seconds.
  Reconstructed the [starting positions](../experiments/design3/layout/routing/e1-49-refine8-seeds.json)
  independently with the earlier partition reader and the
  exact DEF, standard-cell LEF and graph. Recomputed the
  minimum peak over all group orders. It agreed on all cuts,
  areas, and the order. The fixed SRAM was unchanged.
* Proceed to a **local placement measurement only**. The
  criterion to beat is the equal-width placement at 1,234
  peak crossings and 1,841 total excess over 1,100 on the
  original 238 lines. Require both figures to improve.
  Only consider proceeding beyond placement if the standard
  pilot needs it. Do not start a route or any other density
  here. Restored four original inputs to their original hashes.
  The measurement copy carries the independent timing reader,
  E1 source, original LEF and dev4 PDK. The state begins
  with the earlier post-stripe grid check at zero. The dry
  command accepted all 31,552 starting positions. Keep timing
  and routing feedback in the native placement step.

* At 23:41:28 UTC the 1,111 layout, 99 functional, 73
  decision and 231 documentation tests had passed. A new
  layout suite including the seven adjacent-exchange tests
  is running. The independent exhaustive small-graph test
  recomputes every candidate move from all nets. The stored
  answer and coordinates were also regenerated from scratch.
  All four files compared byte for byte at 23:44:37.
  The low-priority dev4 diagnostic started at 23:42:19 from
  the verified 49% input. The only new physical measurement
  requested here is global placement. The two local clock
  controls and the hosted pilot retain their full budgets.

* At 23:49 UTC all 1,118 layout, 99 functional, 73 decision
  and 231 documentation tests passed. Workflow lint and
  whitespace checks passed. The local placement is still
  running. The earlier grouped start is unchanged in the
  hosted build.

### 24 December 00:11–01:24 UTC · reject the exchanged starts

* The placement-only trial finished at 00:10:55. Measured on the
  original 238 lines, its busiest cut fell from 1,234 to 1,224
  nets. Cuts over 1,100 rose from 26 to 36. Total excess rose
  from 1,841 to 2,018. The trial failed the second criterion.
  Do not route this placement. Nine focused tests and the 231
  documentation checks passed. The full local retest was still
  running when access stopped. Its status is unknown.
* At about 00:18 UTC the local session reported
  `write_stdin failed: Unified exec process failed: exec-server transport disconnected; failed to resume exec-server session: recovery timed out after 45s`.
  The last ordinary-spacing observation was 155 markers after
  iteration 52, with iteration 53 in progress. The default
  still had 43,999 markers after iteration 1 and was in iteration
  2. Neither first detailed route had a closed database at the
  last observation. No extracted timing or skew can be inferred
  from these counts. Their run directories and the new placement
  files were on that machine.
* Repeated terminal connections returned `409 Conflict, environment_offline`.
  Recovery from 00:50:19 to 01:20:19 ended with
  `exec-server connection attempt failed: environment unavailable: timed out recovering environment readiness from ERS`.
  The [49% pilot](https://github.com/Tor1121/mimic/actions/runs/51454922147)
  was still running independently. No second density was started.
* Prepare a new input only. `groups8-s7-t32` changes the setup
  margin used by the resizer after global routing from +1.20 to
  +3.20 ns. The earlier in-memory comparison supplies the reason
  to test it. It leaves the +0.25 ns hold target and the 48 MHz
  clock in place. It keeps Metal2 through Metal4, seven sinks,
  ordinary spacing, the original 60 detailed iterations and all
  checks. The full comparison uses two fresh E1 copies and
  demands equal tool inputs apart from this one field. Run the
  layout tests and replay the earlier seven-sink evidence with
  the new reader. These steps do not invoke a router.

### 24 December 01:26–01:33 UTC · repeat the earlier extraction record

* [The comparison](https://github.com/Tor1121/mimic/actions/runs/51482166043/job/159097151806)
  verified 24 original layout tests, 43 on each new staging
  copy and 1,126 experiment layout tests. Both E1 copies kept
  the same source and layout plugins. The two merged inputs
  differed only in the setup target, 1.20 versus 3.20 ns.
* The [reader](../experiments/design3/layout/review_saved.py)
  opened 3,270,780 bytes of reports and 19,728,580 bytes of
  diagnostics from 51417143192. It checked each archive
  digest, both copies of the flow log and the recorded
  routing table. The four detailed passes took eight, five,
  four and seven iterations, each ending at zero markers.
  The proposal still has 12 signals, 60 sizes and zero hold
  pins. Final extraction gave +0.027377 ns setup and
  +0.243365 ns hold again. This is the rejected Metal1 route.
  The two PSM-0069 messages belong to initial grid generation.
  Both rails passed after the stripes. Magic and LVS failed.
* [The six verification jobs](https://github.com/Tor1121/mimic/actions/runs/51468761213)
  for the midnight commit all passed. The standard-layer
  49% pilot was still running. The other densities remain
  on hold.
* New question for a saved database only. At +3.20 ns setup,
  how many cells does it take to move the hold target from
  +0.25 to +0.35 ns? Require the first process to reproduce
  the archived timing windows. Require identical starting
  measurements for the second. Keep the native resizing
  commands, clock, parasitic model and nine timing libraries.
  All changes are in memory. No new physical placement, route
  or extraction is requested here.

### 24 December 01:38 UTC · include both readers in the timing container

* [Run 51483535954](https://github.com/Tor1121/mimic/actions/runs/51483535954/job/159101701679)
  passed 1,135 experiment layout tests, 24 original layout tests
  and 43 in each staged copy. It verified the archived Metal1
  measurements and downloaded the pinned dev4 image. The new
  measurement stopped before loading a database with
  `ModuleNotFoundError: No module named 'measure'` in
  `metrics.py` line 13. The read-only mount of the layout
  directory lacked the shared reader in the previous experiment.
* Check both dependencies before launch and mount both experiment
  directories read-only. Keep the archived database and kit
  read-only, with networking disabled in the measurement process.
  Same targets, no change to the running layout.

#### 01:39 UTC · a second ping is lost on the inherited Linux test

The unmodified 40 MHz register-bus test on
[3c26f079](https://github.com/Tor1121/mimic/actions/runs/51484321252/job/159104320127)
passed all five quiet-line pings. ARP worked with IPv6 enabled.
The next lines were `5 packets transmitted, 4 received, 20% packet loss, time 4037ms`
and `FAIL: answered [1, 3, 4, 5] of 1 to 5`. The job stopped
before the SPI and UDP cases. This is a test on the reference
model, separate from the staged E1 circuit.

| Identical program and test | First echo ms | Additional IPv6 frames | Echo replies |
| --- | ---: | ---: | ---: |
| [cf16d754](https://github.com/Tor1121/mimic/actions/runs/51468761213/job/159052295108) | 731 | 6 | 5/5 |
| [cfb84347](https://github.com/Tor1121/mimic/actions/runs/51482166021/job/159097152095) | 899 | 6 | 5/5 |
| [bc865b62](https://github.com/Tor1121/mimic/actions/runs/51483536034/job/159101702554) | 908 | 6 | 5/5 |
| [3c26f079](https://github.com/Tor1121/mimic/actions/runs/51484321252/job/159104320127) | 1,588 | 7 | 4/5 |

Only experiment layout files, the design3 workflow and this
notebook changed in that interval. The first reply exceeded
the one-second interval in the fourth job. Wall time does not
give the order at the pins. The [queued input control](../experiments/design3/link/queued_echo.py)
reproduces the same missing reply with seven additional frames
and a 436-clock idle gap. Changing the gap to 4,148 clocks
recovers the second reply. The failed job does not log this gap.

### 24 December 01:56 UTC · the price of +0.35 ns on the saved guides

* [Both read-only processes](https://github.com/Tor1121/mimic/actions/runs/51484321464/job/159104321227)
  finished. Both used the captured seven-sink database at 49%
  with signal routing allowed on Metal1. This is the **rejected**
  route. It is useful here because there is a known answer for
  the first timing window. The 24 original layout tests, 43 on
  each new stage and 1,135 layout experiment tests passed.
* Verified the database and constraints against the same run,
  the source against the staged E1, the kit, the three libraries
  per corner, the native timing commands and both incoming
  windows. The +0.25 ns control reproduced every byte from the
  first window through the end of the saved log. Its SHA-256 is
  `78719bb4ec551afde6652375803c267ad323e3ce999872b6d12ba17edd828ceb`.
  Both trials start at 44,016 instances. The 4,000 setup and
  4,000 hold samples start at minima of +1.266200 ns and
  +0.134084 ns. The internal setup target stays at +3.20 ns.

| Guide estimates on dev4 | Setup ns | Hold ns | Hold below +0.30 ns | Extra delays | Added cells | Added area µm² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Target +0.25 ns | +3.251131 | +0.250013 | 304 | 49 | 67 | 1,083.1968 |
| Target +0.35 ns | +3.252955 | +0.350066 | 0 | 548 | 566 | 9,231.6672 |

* Difference of 499 delay cells, or 499 × 9 placement sites
  × 0.48 × 3.78 = 8,148.4704 µm². The measured changes in
  estimates were +0.001824 ns setup and +0.100053 ns hold.
  One fanout violation remained in each case. No slew or
  capacitance violation was reported. [The two observations](../experiments/design3/layout/routing/e1-49-hosted-groups8-m1-s7-hold.json)
  retain the log and window hashes and the checksummed archive.
  This is a second pass in memory on the same guides. It cannot
  establish the price of an actual first pass or of routing on
  Metal2 through Metal4. Keep the smaller target pending the
  standard-layer extraction.

#### 02:21 UTC · check the readback without running a layout

* The post-stripe grid, iteration times, skew and IR now
  have a second reading path through the same zipped reports.
  Compare the hold trial's two full logs and all cell counts,
  independently of the area totals printed on the runner.
  Keep the original clock guard and every physical check.
  The only long physical run in progress is still
  [51454922147](https://github.com/Tor1121/mimic/actions/runs/51454922147)
  at 49% on Metal2 through Metal4.

#### 02:22 UTC · catch the combined log reader in a test

* [The Linux job on 7910e837](https://github.com/Tor1121/mimic/actions/runs/51490719133/job/159125590543)
  passed the four checks. The first IPv6-enabled reply took
  861 ms. All five requests received replies and six additional
  IPv6 frames arrived. The failed run on the earlier revision
  remains a separate result.
* [Run 51490719076](https://github.com/Tor1121/mimic/actions/runs/51490719076/job/159125590488)
  passed 24, 43, 43 and 1,138 layout tests, then stopped in
  `review_saved.py` line 113 with `TypeError: 'dict' object is not callable`.
  The variable for the build record hid the function for
  iteration costs. Rename the variable and exercise the archive
  reader with both kinds of result in one invocation. No change
  to any existing test or to the running placement.

### 24 December 02:24–02:35 UTC · check the replay and prepare the single rc1 exception

* [The combined reader](https://github.com/Tor1121/mimic/actions/runs/51491026913/job/159126623063)
  passed all 24 checkout tests, both sets of 43 staged tests and
  1,139 layout experiment tests. It recovered four detail passes
  from the rejected Metal1 run. Completed iterations took 4,506,
  257, 123 and 414 seconds. It reproduced zero post-stripe grid
  errors and both voltage drops. The independent cost check agreed
  on all 499 additional delay cells.
* [The unchanged Linux check](https://github.com/Tor1121/mimic/actions/runs/51491026860/job/159126623264)
  passed with IPv6 off, then logged
  `5 packets transmitted, 4 received, 20% packet loss, time 4006ms`
  and `FAIL: answered [1, 3, 4, 5] of 1 to 5`. Seven extra IPv6
  frames arrived. The first reply took 1,435 ms. As on the
  earlier failure this was the checkout model. The gap at
  the pins was not logged. Keep the failures with any reruns.

#### Ranked before the next layout

1. Keep [the 49% dev4 pilot](https://github.com/Tor1121/mimic/actions/runs/51454922147)
   running unchanged. It is the only active dev4 layout.
2. The single authorised **3.1.0rc1 trial** asks whether the
   frozen E1 logic can close at 48 MHz with main's exact flow.
   Price one 49% layout, up to a runner's six hours, with the
   original 60 detailed iterations. No extra densities. First
   verify the inputs without placing a cell. Take the build
   scripts, repair planner, checks and settings from main at
   `b28388b3b1e3d49fcabc32c83ba64a982abfddc4`.
   Overlay just the Verilog and header from the checked E1
   source tree `7239f6f45000627f9e97f9d0e987a4254d120329`.
   Check every file, including the top and the macro model.
   Keep the 48 MHz project file. Only the placement request
   changes from 40% to 49%.
3. Use the rc1 image with PDK `e73adb40`. Leave clock spacing
   at half and the cluster size automatic. No Metal1 signals,
   seed groups, additional timing recorder, guided detour step
   or post-global setup override. Retain the stripe step and
   the three check-only LEF steps. Record setup, hold and
   signed skews in every corner on both extracted routes.
   Preserve the final views before any further checks.
4. A successful layout earns the separate dev4 replay of
   grid, IR, extraction and LVS with the original LEF.
   Use only the saved layout. This costs no second placement
   or route. The two versions have separate results. A passing
   replay is still a trial pending the ruling.

#### 02:41–02:46 UTC · ready for one rc1 placement

* [Input job 159132956306](https://github.com/Tor1121/mimic/actions/runs/51492945182/job/159132956306)
  passed without calling the placer. It verified the full E1
  source ID, all 12 Verilog and header files, the project file,
  the settings and the supply map regenerated from the selected
  kit. The image reported
  `3.1.0rc1 e73adb4045731ddec21634146d536380057f6a26`.
  Results were 24 checkout tests, 24 in main's flow, 43 on the
  frozen tree and 1,160 in the layout experiment.
* Use the [single-run procedure](../experiments/design3/layout/rc1).
  A new job must reproduce the preparation. The trigger accepts
  only the first attempt from this exact parent. Save the final
  directory separately before analysing the reports. Bind every
  review to its digest list. A clean result starts only checks
  on those same files, including the independent six-step
  dev4 replay at `d0daca0f`. No rc1 repeat and no other density.
* The earlier [Linux check](https://github.com/Tor1121/mimic/actions/runs/51484321252)
  finished its other five jobs. Requested one rerun of just the
  failed job. The [check on the input commit](https://github.com/Tor1121/mimic/actions/runs/51492945158/job/159132956318)
  had the same stop on the checkout. It received all five replies
  with IPv6 off, then `5 packets transmitted, 4 received, 20% packet loss, time 4058ms`
  and `FAIL: answered [1, 3, 4, 5] of 1 to 5`. The first reply
  took 1,469 ms and there were seven additional IPv6 frames.
  The check does not load the staged design.

#### 02:47–02:57 UTC · both 49% jobs active, one on each toolchain

* [The single rc1 build](https://github.com/Tor1121/mimic/actions/runs/51494483092/job/159137994664)
  left the queue, repeated the preparation successfully and
  entered the 60-iteration layout step. Its triggering parent
  is pinned. The [dev4 pilot](https://github.com/Tor1121/mimic/actions/runs/51454922147)
  continues untouched. Still no other density. The pinned
  replay matches the six steps used in
  [51467790123](https://github.com/Tor1121/mimic/actions/runs/51467790123/job/159049005655).
  That control had zero grid and LVS errors, both rails
  connected and 11 overlap entries on nine empty stretches.
  These counts describe main's layout only. The support tools
  differ from that run by one CI file only.
* [The Linux rerun on 3c26f079](https://github.com/Tor1121/mimic/actions/runs/51484321252/job/159135527527)
  had a different failure. Five replies with IPv6 off, then
  `5 packets transmitted, 4 received, 20% packet loss, time 4015ms`
  and `FAIL: answered [1, 2, 3, 5] of 1 to 5`. The first
  three replies took 1,246, 1,086 and 1,162 ms. Seven IPv6
  frames also arrived. The prior two-packet experiment
  demonstrates one loss mechanism. It cannot locate this loss.
  No test or driver changed between the two attempts.

#### Read the physical clock types before the next placement decision

* The first question after a timeout is whether even the
  saved database can tell us which nets exceed the load
  limit. Reopen the archived 49% seven-sink input. Read all
  OpenDB net types and count every input including antenna
  cells. Export the netlist and require its original digest.
  At three corners compare the individual violating pins
  with the netlist, OpenDB and the timing counters. The
  existing control has one signal above eight and no clock.
  Compare all 12,000 pin samples, worst timing and signed
  skews to the saved local control. These are guide estimates.
  No placement, routing, splitting or repair in this check.
* Independently read the electrical part of a completed
  proposal in planner order. For a stopped job, read each
  surviving marker file with its own detailed step and
  antenna round. Keep incomplete iterations separate. This
  uses only the saved reports of the rejected Metal1 pilot.

#### 03:14–03:19 UTC · the single rc1 trial stopped in its first detailed route

* [R1 at 49%](https://github.com/Tor1121/mimic/actions/runs/51494483092/job/159137994664)
  used 3.1.0rc1 with `e73adb40`, the frozen source tree `7239f6f4`
  and main's layout files at `b28388b3`. Preparation passed
  24, 24, 43 and 1,164 checks. Only the requested density changed.
  Half spacing, automatic clock grouping, 60 detailed iterations,
  Metal2 to Metal4 and zero Metal1 demand. Native elapsed time
  was **17 min 49 s**, 02:56:47 to 03:14:36, exit 2.
* Exact stop in the first probe, `drt.tcl` line 109,
  `[DRT-0218] Guide is not connected to design for net _16068_`.
  Metal3 demand was 219,746 of 243,591 (90.21%), overflow
  7,964 of 8,161 overall. This is global overflow. Detailed
  routing failed before a completed error count or extraction.
  Setup, hold and both skews at every corner are unavailable
  before and after repair. No final layout exists for a dev4
  recheck. [Tables, reports and partial views](../experiments/design3/layout/rc1/README.md#49-outcome-on-310rc1).
  Read back both ZIPs and inspect the net in the existing ODB.
  No new rc1 launch. The dev4 pilot continues separately.
* [The Linux check on R1](https://github.com/Tor1121/mimic/actions/runs/51494483007/job/159137994415)
  passed with six extra IPv6 frames and the first reply at
  1,224 ms. A first reply later than one second alone does
  not predict packet loss.
* [The saved dev4 comparison](https://github.com/Tor1121/mimic/actions/runs/51496094713/job/159143261066)
  passed 24, 43, 43 and 1,173 tests, then stopped at
  `ValueError: Skew report differs`. Check the two reports
  before relying on the new readback. No placement ran in
  this comparison.

#### 03:19–03:24 UTC · read-only guide inspection on rc1, independent timing read on dev4

* [The rc1 inspection](https://github.com/Tor1121/mimic/actions/runs/51499368374/job/159153949952)
  opened the saved ODB read-only. It found 43,886 nets and
  514,833 guides. All three pins of `_16068_` touch terminal
  guides. None of its 95 guides reaches the SRAM. A graph
  using preferred directions isolates `_42294_/A2` at a
  horizontal Metal2 connection. An unrestricted graph joins
  all three. Check the existing planner on those coordinates
  only. No changes to the guides or to E1.
* The archive reader stopped separately with
  `ValueError: Log copies disagree`. It mistook the run log
  in `runs/wokwi` for a copy of the console log. Both files
  are in the original hash-pinned ZIP. Read each independently
  and match the net geometry to the archived ODB inspection.
* The dev4 guide read at seven sinks reported setup skew
  1.0427512481960264 ns at the slow corner. The text shows
  1.042751 and the JSON shows 1.04275. Comparing the rounded
  values directly was a reader error. Verify both against
  the full-precision line and do the same for slack. Keep
  the original half-unit test for the six-place skew report.
  Require exact six-significant-digit JSON and cover the
  control and altered records. This affects only the
  pre-route diagnostic. Signoff criteria are unchanged.

#### 03:35–03:37 UTC · the rc1 readback passed, including both rails

* [Verified the three archives](https://github.com/Tor1121/mimic/actions/runs/51500020305/job/159156083900)
  by size and digest. The two different log files each contain
  `DRT-0218` and `_16068_`. The two netlists, DEF, ODB and SDC
  match the last state entering repair. No final files, GDS
  or SPEF. The job log including preparation and uploads spans
  20 min 43 s. The native build took 17 min 49 s.
  Global routing took 413.383 s. Placement started at 49.00%
  and the last density target was 65.52%.
* The stripe step took 1.307 s, then the SRAM grid check
  took 7.624 s and reported zero on VPWR and VGND. Both
  rails were connected. The [receipt](../experiments/design3/layout/rc1/stopped-readback.json)
  pins the times, partial files, separate logs, grid and
  geometry calculation. The preferred-direction graph has
  139 vertices in two pieces. The pinned planner's one
  horizontal Metal3 link with two via guides gives 141
  vertices in one piece. No physical guide changed. No rc1
  rerun or independent dev4 extraction of these partial files.

#### 03:35 UTC · separate dev4 control

* The same job passed 24 original checks, twice 43 staged
  checks and 1,183 experiment tests. On the **rejected**
  dev4 Metal1 control, the three guide readings and 12,000
  pin samples reproduced exactly. Of 763 clock nets,
  42 had eight loads and none had more. The only net above
  eight was `net15985`, ten loads including three diodes.
  Every one of the twelve planned splits was a signal in
  OpenDB. These counts belong to the control alone.

#### Ranked before further dev4 work at 49%

1. Leave [the running pilot](https://github.com/Tor1121/mimic/actions/runs/51454922147)
   alone. A clean route with insufficient setup would justify
   measuring the 3.20 ns setup target on its own saved guides.
   If it fits, the first choice keeps both routing budgets.
2. If it runs out of time on the **temporary** route, assess
   the cost through iteration 9. The first three iterations
   request full rip-up. Iterations 3–9 cover all seven offsets
   of the first targeted repair. Another full rip-up is
   scheduled at 17. Main's [16-iteration trial](https://github.com/Tor1121/mimic/actions/runs/51399288231/job/158814104327)
   spent 282.4 min in repair and another 27.1 min in the
   final router. It left 103 errors. Shortening both is
   unattractive. Test construction of the dev4 objects with
   the earlier setup target and a shorter **measurement only**.
   Leave the final route at 60, antenna repair at six on both,
   and all checks on. The risk is less accurate repair input
   and more work for the final router. No layout in this test.
3. For a stopped first route, compare the periodic markers
   with the Metal3 grid of that same repair input. Count
   overloaded cells, immediate neighbours and the rest.
   Require agreement with the completed iteration and
   preserve exact repeat counts. A changing marker location
   and a fixed blockage suggest different remedies. Costs
   one read of the saved database. No setting chosen yet.

#### 03:35–03:50 UTC · the shorter measurement is available for testing

* [Resolved on the pinned dev4 image and its own kit](https://github.com/Tor1121/mimic/actions/runs/51501976971/job/159162501166).
  The control and earlier setup target share all source hashes.
  The third copy differs only in the temporary route policy
  in the repair plugin and the corresponding setting. The
  real step constructors report last iterations 9 and 60.
  Each uses six antenna repairs and a 15% detailed antenna
  margin setting. Every other key of the two step
  configurations matches. No step ran in the constructor test.
* Passed 24 checkout checks, 43 on each of three staged copies
  and 1,190 experiment checks. The original rc1 archive reader
  reproduced the logs, grid counters, partial view digests,
  placement targets, runtimes and disconnected graph from
  the checked-in record. The clock protection remains in place.
  No circuit change or new density.
* Requested exactly one retry of each earlier failed Linux
  job at 03:46 and 03:49 UTC, after all five other checks
  finished. This selects those two software jobs alone.

#### 04:02 UTC · both Linux retries finished

* [The first](https://github.com/Tor1121/mimic/actions/runs/51491026860/job/159168404127)
  passed every phase, with 6 IPv6 frames and the first
  response at 707 ms during the background traffic test.
  [The second](https://github.com/Tor1121/mimic/actions/runs/51492945158/job/159166661990)
  passed with IPv6 off, then received 7 extra frames. Replies
  1 through 3 took 1,332, 874 and 1,192 ms.
  `5 packets transmitted, 4 received, 20% packet loss, time 4083ms`
  and `FAIL: answered [1, 2, 3, 5] of 1 to 5`. The original
  attempt on this revision lost number 2. The log cannot
  establish the actual arrival order. Both jobs run the
  checkout's older driver. No further repeats. The Linux
  checks on the rc1 trial commit and the four subsequent
  updates all passed the first time.

#### 04:12 UTC · one more rc1 trial authorised, gated on the whole saved design

1. Run the original planner from `33cdce2e` on a memory
   copy of the [stopped database](https://github.com/Tor1121/mimic/actions/runs/51494483092/artifacts/17731712845)
   first. Use rc1's database lookup. Count all 43,886
   nets. Check preferred directions and layer transitions,
   require physical pin contact and compare every net's
   terminals, protected guides and wire class. Require the
   original split on `_16068_` as a negative control.
   Keep per-net records. A failed preflight means stop before
   routing. No layout in this check.
2. Only a clean result can release one further 49% rc1
   build. Carry over the complete previous configuration,
   60 detailed iterations, half spacing, automatic grouping,
   Metal2 through Metal4 and every check. The single change
   is to run the same guide planner before both detailed
   routes, including after any incremental global routing.
   No replacement timing recorder. A finished layout can
   then face the independent dev4 checks.

#### 04:14 UTC · the separate dev4 pilot reached its time limit

* [51454922147](https://github.com/Tor1121/mimic/actions/runs/51454922147/job/159005415821)
  ran undisturbed. At 04:14:40 UTC the job printed
  `The action 'Build the frozen E1 circuit at 48 MHz with LibreLane 3.1.0.dev4' has timed out after 337 minutes.`
  The collector then raised `ValueError: Incomplete project-repairrouting`.
  The workflow ended in failure. No final timing. Use the
  four surviving uploads to read back the actual iteration
  costs, guide estimates and marker locations. This is not
  another dev4 layout. No other density.

#### 04:20 UTC · second, independent connectivity test before routing

* Use the same saved database and the same pinned rc1 image
  in separate processes with and without the guide planner.
  [Load the guides](../experiments/design3/layout/rc1/native.py)
  with the router itself. Call only pin access and `initGuide`.
  Require the original `DRT-0218` on `_16068_` in the control.
  Check the number of guides against the complete inventory and
  require the planned case to finish guide and pin indexing.
  Require unchanged nets, guides and wire presence on readback.
  No track assignment, placement, routing or signoff in this job.
* The preferred-direction screen and the native guide loader
  answer different questions. The loader can join touching
  intervals, add bridges and use pin access points. Retain both
  records. Do not route on an unresolved split.

#### 04:21 UTC · stopped before the second rc1 layout

* [Full inventory before the planner](https://github.com/Tor1121/mimic/actions/runs/51507497893/job/159180639879)
  verified the saved input, all 43,886 nets, 514,833 guides
  and the split at `_16068_`. The strict grid graph found
  43,824 single components, 59 candidate splits and three
  nets without guides. These are **input** counts. A split
  in that graph alone is not a router failure.
* The exact `33cdce2e` planner stopped at line 141 before
  changing any guide or calling `sideways`.
  `ValueError: a special net or a pin would be disturbed`
  There is no after count for this entry point. Do not
  start a layout from it. The [raw log](https://github.com/Tor1121/mimic/actions/runs/51507497893/artifacts/17737150351)
  and [native control](https://github.com/Tor1121/mimic/actions/runs/51508285282)
  are separate from any layout.
* Read-only diagnosis. Count all the nets that trigger that
  exact guard. Compare the previously tested
  [preserve entry point](../experiments/design3/layout/guides/README.md)
  on two fresh memory copies. It runs the same pinned
  definitions with whole protected nets held fixed, checks
  every protected guide fingerprint and rejects deep supply
  crossings. Keep the same strict graph test and independently
  load all guides using the rc1 reader. Neither path writes an
  ODB or starts routing. This comparison cannot release a job.

#### 04:30 UTC · 3.1.0.dev4 at 49%, readback after the time limit

* [Independent readback](https://github.com/Tor1121/mimic/actions/runs/51507497893/job/159180640440)
  verified the two [router archives](../experiments/design3/layout/routing/e1-49-hosted-groups8-s7.json)
  for run 51454922147 and the saved [placement and ODB](../experiments/design3/layout/routing/e1-49-hosted-groups8-s7-guides.json).
  The three layout suites passed 24, 43 and 43 tests.
  The experiment suite passed 1,192. The dev4 grid check after
  stripe extension found zero errors on both rails.
* The first global routing step took 375.203 s. It used 229,759
  of 242,921 Metal3 resources (94.58%), with 9,518 excess
  on Metal3 and 9,737 overall. Post-route resizing took 954.692 s.
  Its last call used 231,385 of 242,921 (95.25%), with 10,116
  excess on Metal3 and 10,414 overall. The probe was still
  in its first detailed route when the 337-minute limit elapsed.
  Iterations 0 through 37 took 17,347 seconds in aggregate.
  The two logs agree through iteration 34. The marker count
  fell from 53,148 to 1,433 at iteration 16, then climbed again.
  Iteration 37 ended at 2,524 markers, comprising 1,880 shorts
  and 644 spacing errors. Iteration 38 had started. No completed
  probe, repair list, final route or extracted timing.
* [Marker locations](../experiments/design3/layout/routing/e1-49-hosted-groups8-s7-readback.json)
  in the six matched samples at 5, 10, 15, 20, 25 and 30 show
  11,777 of 11,778 marker centres in a Metal3 over-capacity cell
  or one of its eight neighbours. This area covers 60.82% of
  the grid. At iteration 30 all 1,680 were at x below 72 µm and
  y from 504 to below 648 µm. Only four matched the exact
  markers from iteration 25. This is a concentration in a
  region. It does not identify the nets responsible. The
  iteration 35 periodic report lacked a matching completed
  summary in the separate diagnostic log. Exclude it from
  the location comparison.
* [Read-only timing replay](https://github.com/Tor1121/mimic/actions/runs/51507497893/artifacts/17737860182)
  on dev4, using the global guides before the probe. These are
  estimates with no detailed extraction. Zero fanout, capacitance
  and slew violations at each corner. One fast-corner hold path
  falls below +0.15 ns.

| 3.1.0.dev4 guide estimate, ns | Setup | Hold | Setup skew | Hold skew |
| --- | ---: | ---: | ---: | ---: |
| Slow | +1.159801 | +1.017070 | +0.989227 | −1.019509 |
| Typical | +5.862350 | +0.462058 | +0.827493 | −0.898767 |
| Fast | +6.029929 | +0.144320 | +0.763710 | −0.812449 |

In two scratch copies, a +3.20 ns setup target and +0.25 ns
hold target estimated +3.207239 ns and +0.250710 ns at an
extra 2,153.6928 µm². Raising the hold target to +0.35 ns
estimated +3.222136 ns and +0.350036 ns at an extra
11,265.6096 µm². Neither change was routed or applied to E1.
These estimates cannot qualify a layout.

#### 04:36–04:51 UTC · checking connectivity before a single release pilot

* The [raw rc1 reader](https://github.com/Tor1121/mimic/actions/runs/51508285282/job/159183249255)
  rejected `_16068_` exactly as in the first layout. The
  separate full planner again stopped at line 141. One net
  triggered the guard. Three guides on `net16502` reached
  inside the inset while its protected SRAM input `A_DIN[4]`
  lay on the rim.
* [Preserve all protected nets](https://github.com/Tor1121/mimic/actions/runs/51508613501/job/159184328422).
  The [full inventory](../experiments/design3/layout/rc1/connectivity.json)
  shows two edits to short horizontal links. No change on any
  of 110 protected nets. The strict box test flagged 57 unchanged
  nets and stopped the job. On a fresh copy the native guide
  reader accepted all 514,836 guides. All 145,363 terminals on
  43,883 guided nets have contact. Preserve both outcomes. No
  layout. The three archives contain the whole per-net record.
* The single extra layout now targets **3.1.0**, superseding
  the rc1 launch. Require the reader to export the guides it
  actually selected into a disposable database on rc1 first.
  Rebuild the preferred-direction graph on every such path.
  Require a single component on every net and all pin contacts.
  Only then repeat with 3.1.0 on the same input using the
  release's CLI twice and compare every result. This is still
  a preflight. Keep the circuit and all layout checks frozen.

#### 05:02 UTC · inspect the actual rc1 guide paths

* [The rc1 reader](https://github.com/Tor1121/mimic/actions/runs/51512647554/job/159197498951)
  exported 367,939 spans to a disposable database. All 59
  nets flagged on the original input have a single connected
  path, including the two changed nets. The protected memory
  input also has one component. All 145,363 terminal contacts
  are present. No spans cross a tile boundary on Metal1 or
  leave the permitted layers. The three prior archive checks
  and 31 local checks passed.
* The independent graph of preferred-direction spans alone
  joined 43,356 of 43,883 guided nets. It stopped with
  `ValueError: Incomplete preferred-direction guide graph`
  on 527 others. The 3.1.0 step was skipped. No layout.
  [Keep this result](../experiments/design3/layout/rc1/path-reference.json)
  and every remaining net's pin and guide geometry.
* The reader uses both guide nodes and pin nodes in
  `GuidePathFinder::constructAdjList`. Check the missing edges
  on those same archived shapes. Admit an edge only when
  both groups have positive contact on one continuous piece
  of the same terminal on the same layer. Reject a gap, a
  corner alone, or two different terminals. Require a witness
  for every join, re-read the original database in rc1, then
  apply the release planner twice and compare all paths and
  witnesses. No switch to unrestricted guide directions.
