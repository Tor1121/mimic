# Experiment 3 · One chip, two live links at 48 MHz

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
