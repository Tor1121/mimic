# The USB report bridge · December 22

* Before the first build I ranked the two tests with the experiment.
  Poll one endpoint at 12 Mbit/s, then put only an accepted report on
  Ethernet at 10 Mbit/s. First use SPI. Then replace the host transfer
  with a linked queue and a CRC32 calculation while the SPI host sleeps.
  Disqualify stale data, malformed packets with an ACK, an invented
  Ethernet payload or any change of clock.
* The test-first command selecting the assisted case stopped at the
  missing relay module, as expected. I added the programs and a
  reference transfer. Both assemblers accepted the four programs.
  A direct-bus test carried the eight bytes unchanged. The SPI model
  also passed. Between arming and the frame the host used four reads
  and 148 writes. The calculation and all 145 store words came from the
  host. Nothing here yet showed independent transfer.
* First autonomous run passed with the eight-byte sample. Both
  assemblers agreed on the 90 resident words and the 28-word overlay.
  All 85 reference tests replayed on candidate A. 85 chips matched all
  497,518 clocks. A toggle or corruption produced neither ACK nor frame.
  Changing each of the 64 report bits separately changed the recovered
  payload and FCS.
* A clock trace with unrelated data already in the tail buffer showed
  the 40 writes on clocks 698 through 1,643. Their reads occurred on
  2,402 through 3,150, at least 1,507 clocks later per word. ACK began
  at 572. Ethernet began the preamble at 579. Both pairs drove during
  clocks 578 through 647. The SPI host slept through capture, checking
  and delivery.
* A separate predictor drove one full transaction directly into the
  Verilog and checked every resulting pad and direction. The first
  two randomly chosen payloads and four clock-offset cases agreed for
  all 4,746 clocks each. Started a package simulation with the same
  sample as the clock trace.
* Before trying repeated service I chose to keep the setting fixed and
  rearm on-chip. Four machines have to cover three checks, two wires,
  a data-dependent FCS and cleanup. Two machines divide a single
  output waveform exactly at the first report bit. One holds a prefix
  fetched by address from SRAM. One sends words over a queue fed by a
  page-switched encoder. Success should advance the PID, any error
  discard uncommitted words, and the next poll start from idle without
  a second SPI access.
* Both assemblers agreed on the eight programs for repeat service.
  The first run produced the right ACK bits with the last one five
  clocks long. A capture placed the extra sample immediately before
  SE0. Moving the loop continuation to the taken branch gave exactly
  four clocks to every bit, including the last. Two distinct reports
  then passed in order with DATA0 and DATA1. For the first, the ACK
  began at 575, USB released at 651, Ethernet drove at 782 and released
  at 3,870.
* A new end-of-packet probe found that either program would accept one
  K bit in place of the required J before returning to idle. The
  earlier D- check saw the idle state later. Both receivers now fold
  one more decoded line sample into the guard result. After SE0 the
  idle J decodes as one. SE0 would suppress that shift so check for
  it on the next clock too. Both receivers now accept J and reject K
  with unchanged valid timing. Added explicit tests for three errors
  in this last bit.
* Rejecting a bad PID left flags 3, 5 and 6 set after cleanup, then
  lost the next good report. The receive side armed again before the
  rejected packet finished. Instead it now waits for cleanup on the
  watchdog vector itself. Delay only failed polls by 2,731 clocks to
  outlast the rest of a maximum 64-byte interrupt packet.
* The PID failure, a good DATA0, a 64-byte rejection and a good DATA1
  then passed without a write. The direct Verilog predictor also passed
  four polls on one setup, including two errors and a negative control.
* Ranked the next step before building. Let the existing WAIT watchdog
  issue a poll after 48,000 idle clocks, with the request held low.
  Same instruction count. This makes a live endpoint sufficient after
  setup. The idle time is fixed, the total interval includes work.
* Stopped the first, obsolete package run at 698,897 ns of simulation
  before the first report. SPI was still loading the original receiver.
  Inspection exposed a bench error. MISO continues to show FIFO status
  with CS high, so requiring every dedicated output to stay zero was
  wrong. Require MISO to be binary and all other dedicated outputs
  zero. The replacement bench starts with an empty memory via the
  cold-start procedure, bursts instructions and store words together
  and runs writes at 12 MHz after disabling and checking the SPI filter.
  Reads stay at 6 MHz.
* A longer independent test passed 665,190 clocks on the RTL. On one
  setup the chip sent 128 fresh frames and rejected all 16 invalid
  replies. The deliberately wrong ACK expectation failed at clock
  2,247. I interrupted the separate model replay after two passes and
  part of the third to switch Python runtimes and compile a reusable
  package simulator. Only the two completed cases count.
* The rejection fix above parked the receiver on its watchdog vector.
  That would set a watchdog debug bit even during good service.
  Reuse the last two bits of the preload constant for its high part.
  The saved instruction lets the receiver poll flag 2 until cleanup
  finishes instead. Recheck the same good, damaged and long cases.
* The next timer trial is ranked for a precise 1 kHz poll interval
  even with different transaction lengths. Keep one countdown running
  during USB. A successful poll pauses it for a fixed Ethernet launch
  and send. A bounded faster loop compensates for the pause. Estimated
  cost is one grant instruction in SM0 and nine more slots in SM3.
* The independent assembler agreed on the periodic timer and both
  installation words. The timer replaces one wait and one NOP. With
  one less startup delay it now needs 1,550 turns of the faster loop.
* Ranked SOF generation after exact periodic timing. Put a full-speed
  frame token before IN. Advance an 11-bit frame number modulo 2,048
  on every poll, including after rejection. Four additional pages
  would bring the total to 512 store words. The hardware CRC profiles
  are already occupied. Compute USB CRC5 in PIO and send the result
  through the report queue before it carries any data. Traverse all
  token words with only this machine running, then check full timed
  packets starting two frames before wrap.
* The first process lookup to schedule the timer trial failed on the
  compiler name, so no simulation ran. Selected the single compiler
  process in that build and paused it during the serial probes.
  Both assemblers agreed on 21 programs including all six additions
  for SOF. The watchdog-only timer then passed all 361,516 clocks in
  an independent prediction against the RTL. Six polls included a
  bad CRC and a missing packet. Consecutive enables were 51,421 to
  52,231 clocks apart. Expecting the third USB transmission one clock
  late failed at clock 153,514.
* Four periodic polls passed 241,321 RTL clocks at exactly 48,000
  clocks per poll, alternating failed and successful transactions.
  The isolated SOF generator got all eight initial words right,
  including the transition from 2,047 to zero. Flipping a CRC5 bit in
  the check failed at clock 3,370. Full SOF, IN and report traffic on
  the same four polls passed 241,587 clocks. The late expectations
  failed on the third poll at clocks 145,326 and 145,592 respectively.
* The repeated handoff audit failed its old page ordering check
  after the receiver started polling instead of using the watchdog
  vector. It now waits longer to request page 9. Check that page 1
  comes first and that the watchdog never fires during normal parking.
* SOF worked, but SM0 timed out waiting for the end of IN during the
  extra SOF packet. The flag was cleared before IN. To avoid the
  unnecessary watchdog event, rank a ten-instruction replacement for
  the start of the run guard. Reuse the mirror flag to mark a pending
  IN and skip SOF entirely. Wait 14 clocks after IN SE0 to monitor the
  response, then 181 clocks after acceptance for the Ethernet grant.
  No more store words. Retest with minimum and maximum reply gaps.
* The two assemblers agreed on the ten guard instructions too.
  Three correct polls at gaps of 8, 30 and 14 clocks, across the
  frame number wrap, passed 193,588 independent RTL clocks and the
  post-run interrupt status read. No watchdog flags. Waiting one
  extra clock in the checker failed at 145,592.
* The handoff audit with page 1 before page 9 passed. The receiver
  had no watchdog event. Two report words crossed at 360 and 488.
  The prefix ended at 3,085 and the first live half bit followed at
  3,087. All twenty queue words arrived at least 308 clocks before
  use. Only the producer waited, for 1,666 clocks on the full queue.
* Ranked the existing interrupt IN program as a live sender for a
  third chip. It can supply one report from seven store words, in
  addition to 64 words of handshakes. The sender application chooses
  the eight bytes only after loading all three instances, then does
  nine writes on its own chip. First prove this over a shared pair
  of logic pins and one TD+ level. Then include the periodic SOF.
* Ranked an exhaustive check of the transmitted SOF waveform too.
  Keep the ordinary SOF generator and transmitter, use the register
  bus to return both to their start pages and skip idle time between
  tokens. About 2.5 million clocks buy all 2,048 frame numbers with
  their actual stuffed NRZI, EOP and output enables. The separate
  periodic tests remain necessary to establish the 1 ms interval.
* Ranked fixed timing for IN itself after SOF. Earlier SOF starts
  were exact, but stuffing changed the interval from one IN to the
  next. Keep IRQ 1 high over two turns of the SM1 polling loop. Its
  falling edge synchronizes the machines. Reserve 316 clocks from
  that edge via the existing 78 count before SM1 sets flag 5.
  SM2 always has time to finish SOF and load the IN page. SM1 can
  load the receive page during IN. Estimated cost is eleven slots
  on page 12 and two on page 5, still 512 store words. Recheck both
  intervals, all arrival gaps and long malformed responses.
* Timing reference lookup. The USB specification index returned HTTP
  403 even on retry. Two public mirror paths were absent. Continue
  the independent pin checks and seek the published specification.
* The official base USB 2.0 PDF was available from another public
  archive. Verified SHA256
  `d39698a33486c399124af92bd02e4f978fd9a836b5cf4e52e6e4633eb1d89f61`.
  Section 7.1.18.1 measures inter-packet delay from SE0→J to J→K.
  Host ACK must take 2 to 7.5 bit times. The SOF and IN transactions
  are separate so their gap has a two-bit minimum and no maximum.
  Section 7.1.19.1 calls for the listener to wait 16 to under 18 bits
  before declaring a missing response. The short-link version has a
  shorter wait because its receiver and run guard shared the 29-tick
  limit. Check a dedicated longer wait on the SOF profile.
* The candidate package compiled. The first one-shot run visited all
  4,032 wire samples and then failed the test's elapsed-time assertion.
  The setup returned on the first falling edge, so the last sample
  really was 4,031 periods later. Measure precisely from the first
  sampled edge to the last. Repeat the two-state run with this check.
* Rank a longer response window for the SOF program after fixing
  the two starts. Poll the end-of-IN flag and D+ in a three-cycle
  loop before watching run lengths. D+ also distinguishes the return
  to J from SE0 after the D− wait. Keep 29 clocks for run checking.
  Let SM1 alone apply the start-of-packet deadline. Try 61 stalled
  ticks there to include the fixed time between J and its WAIT.
  Reuse the same ten guard slots. Keep the existing short-range
  reference and externally triggered programs unchanged.
* On that same package run the repeated-program test passed all
  four 4,608-clock windows and the final IRQ and page-busy reads.
  The first trace matched the handoff model's digest. ACK first K
  occurred at 575, none, 567 and 615 respectively. The suite failed
  overall from the one-shot clock count above.
* Both assemblers agreed on the 26-slot arm_data and 20-slot
  send_frame. The isolated frame counter passed eight words again.
  Installing the combined timing change stopped before running
  the wire probe. The STATUS selector can read flags 4 through 7,
  so it cannot read flag 2 directly. Swap the start and run-complete
  roles of flags 5 and 2 for SOF only, with explicit assembled patch
  words. Test the low six flags together while parking so the old
  mirror bit cannot release the next frame early.
* The combined wire and periodic clean probes both stopped on the
  invalid STATUS selection before any timed packet. After swapping
  flags, the exact-timing program passed 241,587 independently
  predicted RTL clocks. Frames 2,046 and zero carried damaged
  reports and got neither ACK nor Ethernet. Frames 2,047 and one
  carried the next accepted DATA0 and DATA1. All four SOF starts
  and all four IN starts matched their predictions exactly. Each IN
  started 323 clocks after SOF. The deliberately late expectation
  failed at clock 145,598.
* The model VCD utility uses a whole number of nanoseconds per sample.
  At 48 MHz that would show 21 ns per cycle. Preserve the utility's
  signal selection and convert its cycle indices to picoseconds by
  rounding absolute time. Add a timed capture option to exercise
  this through real 48,000-clock frame intervals.
* Extend long-reply coverage from 9 and 64 bytes to every size
  through 64 on the framed profile. The deliberately loose upper
  bound on a 64-byte reply at nominal speed is 544 packet bits,
  90 inserted bits and three EOP bits, or 2,548 clocks. Test at the
  longest predicted accepted return delay. Give the longer replies
  a plausible eight-byte report and its valid CRC as a prefix, then
  continue without EOP. Keep the maximum report all ones for maximum
  payload stuffing and supply fresh good reports between groups.
* Three models now carried `7fc3ff018000a601` from the USB sender
  to a second USB bus through one TD+ level. Only the source saw the
  nine writes supplying this value. Its reply started 27 clocks after
  J, which is 6.75 bit times and therefore needs the captive-cable
  timing limit. ACK began at 585, Ethernet drove from 590 through
  3,375 and the receiver published after 3,730 receive clocks. Its
  sequence of replies was NAK, NAK, DATA0 and NAK. The receiving
  endpoint observed the host's ACK.
* The two assemblers agreed on all 22 programs after the flag swap.
  Checking eight SOF words and then their actual stuffed wire
  emissions passed 11,152 and 12,461 independent RTL clocks. The
  two negative controls failed at 4,007 and 4,294 respectively.
* Rank a board loader after the linked transfer. A Pico with the
  existing SPI interface should be able to arm the chip without an
  assembler, packet data, or the desktop model. Generate a few KiB of
  register commands on the development machine. Include checked
  reads, explicit idle times and a whole-file SHA256. Record the
  ordinary cold-start procedure as part of the image. Reject bad
  images before the first bus access and an active chip before the
  first write. Verify the loader with MicroPython and compare every
  command, followed by a live transfer on the model.
* The fixed-phase framed profile passed 193,588 clocks across wrap
  with no watchdog event on three clean polls. Its first arrival probe
  passed 289,587 clocks. The host saw K at clocks 8 and 66 from J,
  rejected the complete replies at 67 and 72 without ACK or Ethernet,
  then accepted another reply at eight clocks. Both probes detected
  a one-clock late expectation at 145,598.
* The repeated compiled-package run now also passed the one-shot test.
  Its 4,032 post-arm samples had a 15-clock ACK gap and 71 clocks with
  both outputs enabled. Ethernet released at sample 3,363.
* Next after the board loader, rank recovery from a lost host ACK.
  USB 2.0 §8.6.4, Figure 8-47, requires the receiver to ACK a valid
  retransmission, discard the bytes and keep the same expected toggle.
  An error in that retransmission still requires silence. Use an optional
  SOF profile with SM1 queueing both legal headers and the observed one.
  Two more SM2 pages can classify them and prepare ACK during the payload,
  for 576 store words total. Demand the same IN and SOF times, recovery
  in both directions across frame wrap and no Ethernet on a duplicate.
  Keep the strict profiles for comparison.
* After validating the host retry path, try coupling it directly to
  the Ethernet receiver on another instance. Cost one additional chip,
  all four machines and 32 pages there. Wire D− and D+ together, drop
  one ACK at the device and let it retry. Require distinct outbound
  Ethernet for each accepted input and none on the repeat. Return one
  recorded TD+ waveform to the receiver and require a NAK. Its accepted
  flow uses the reverse MAC and IPv4 addresses and ports, a different
  payload marker and a UDP length of 26 instead of 34.
* The compiled two-state package rerun passed both modules. Four more
  request windows gave ACK at 575, none, 567 and 615. Ethernet release
  was 3,870, none, 3,862 and 3,910 respectively. This checks SPI and
  package levels using initialized logic and memory, without unknown
  states, cell timing or the physical pads.
* The first retry profile used a short patch program to encode a jump
  to slot 19 in the destination program. The independent assembler
  checked the bounds of the patch itself and rejected the jump. Use
  the existing local jump and patch its condition by clearing X at
  IN EOP. The original unmodified condition remains in the strict
  programs.
* Five direct C2 polls on the first retry image matched 289,719 clocks.
  DATA0, its valid repeat, DATA1, its valid repeat and fresh DATA0
  all got ACK at 18 clocks. Only the three new reports got Ethernet.
  The incorrect no-ACK and extra-frame predictions failed at clocks
  98,674 and 98,883. Recheck the replacement condition and all
  malformed retried packets after the independent assembler passes.
* Rank an earlier Ethernet grant above further template work. Assert
  the grant request just after committing a fresh report in SM2. SM0
  now has time to check the duplicate marker itself and skip its
  Ethernet wait on a valid retry. Cost one slot on the ACK page, no
  more SRAM. Budget 19 clocks for ACK on a fresh packet and 18 on a
  repeat. This puts the first lookups in contention with program page
  loads, and tightens the queue deadline by nearly 200 clocks. Reject
  any unplanned sample, cadence change or underflow. Keep the first
  retry program available for comparison.
* The C2 staged board image sizes are 1,710 bytes for single, 3,075
  for request and 3,815 for SOF. The single and request images passed
  a byte-for-byte command check, a clock trace of setup and a live
  packet after loading. Across both cases the two RTL versions agreed
  with six model instances, 28,851 clocks each simulator.
* The SOF board image also matched both RTL simulators. Three models
  and 65,102 clocks included its live delivery. Paused the longer SPI
  model test for the first early-grant check, one active job at a time.
  The two assemblers agreed on 27 programs, including the replacement
  condition, the 31-slot retry setup, the 32-slot PID classifier, the
  28-slot ACK page and the three new guard words.
* Include the new page policy in verification. Prefix the exact same
  retry stimulus with a write and readback of the fair selector. Compare
  all the other clock records to the reset policy and hash them separately.
  Record a run-length trace from the cycle model for the viewer and check
  the expanded samples, handoff and USB/Ethernet events during RTL replay.
* All 289,720 clocks in the first early-grant trace matched C2,
  including a clean post-run watchdog read. Both deliberately wrong
  traces failed. The harness then demanded the serial profile's
  0x30 direction mask in the extra-frame diagnostic. The bad forecast
  is during ACK, so it must enable both pairs (0x3c). Correct that
  assertion and repeat. The interrupted board model was resumed.
* All ten board-loader tests passed. Twenty model instances matched
  426,480 clocks on each RTL. The timing model over a 6 MHz SPI bus
  accounted for 299,267 clocks including image creation. Unix
  MicroPython matched every SPI byte and wait for the three images.
  Damaged files, wrong ID, active chip, non-idle lines and a missing
  second comparator all failed before store setup. These are software
  and digital checks. No hardware was connected.
* The early-grant replay passed including both negative controls.
  Five polls, 289,720 C2 clocks, SHA256
  `ee26ea4ad95028346c13800e8c2f6c48ba7d299276ea184f55147a608a245584`.
  Both pairs drove on [48561,48624), [144653,144718) and
  [240565,240630) relative to setup return. ACK began 19 clocks
  after J for each new packet and 18 for the two repeats. The test
  caught a missing ACK at 98,674 and a second Ethernet frame at
  98,687. No watchdog flag.
* Extend the board image to include the early-grant profile as
  `recover`, and check for stale pad inversion, synchronization and
  optional compatibility modes before any writes. Budget another
  66 register writes. Test all four images and include a complete
  fresh, repeat, fresh transaction sequence after a serial upload.
* At 289,722 clocks with fair priority the only difference was the
  two-clock prefix. The full trace SHA256 was
  `fef3510099e7d173e441d967c2e940f810dab640809e96504c657a9c93910cba`
  with the same remaining bytes and all three overlap intervals.
  The two controls failed at 98,676 and 98,689.
* After the main checks, rank source clock tolerance above more packet
  templates. The existing ±2,000 ppm sample grid misses the full-speed
  function limit of ±2,500 ppm in USB 2.0 §7.1.11. In the external
  request profile, partition a full sample clock by every edge that can
  move between adjacent samples. Try every resulting digital pattern
  on a short and a heavily stuffed eight-byte report. Distinguish a
  missing transfer from an incorrect ACK or packet. No more gates.
* The viewer trace spans 148,268 samples, SOF 2,047 through one.
  Both pairs drove during [48561,48624) and [144565,144627). The
  duplicate DATA0 received its ACK at 96,605. Each fresh packet had
  16 lookups while a page was loading. The smallest lookup leads
  were four and five clocks. The smallest linked-queue lead stayed
  308 clocks. Moving the grant earlier absorbed encoder backpressure,
  leaving 1,474 and 1,475 waits on the full queue. Neither transmitter
  waited and no watchdog fired.
* VCD review found the generic helper combines inputs from before a
  clock with the outputs after that clock. Use a copy with output,
  enable and PC arrays aligned to the same instant as each input.
  Reopen the resulting VCD and pcap files, compare the absolute times
  and re-decode the packets as a separate check.
* After the shorter package tests, rank a run of the identical Pico
  image as the next package check. Real SPI mode 0 transactions via
  host pins, one register per select, one SCK period per eight chip
  clocks for reads and writes. No filter change, burst rewrite or
  extra initialization. Costs about 265,000 setup clocks plus one
  framed report on the wires. Compare every loader read and check the
  packet and statuses after arming.
* The run-length trace passed 150,340 replayed clocks per RTL,
  including setup and the last read. The 148,268 service samples
  hash to `5757785068ccae0561601d8b6fd188e28b331b315599d2bb36f864bae94995b5`
  using the inspected input, direction and output bytes in that order.
* The first two-chip USB coupling failed a wire assertion. Both RTL
  simulations had reproduced both models through all 493,246 clocks.
  The direct receiver test counted record offsets. A record supplies
  inputs before a rising edge and observes outputs after that edge.
  When connected directly, the receiving instance samples a new
  output on the *next* edge. Its expected gaps from IN end to reply
  K should therefore be 18 clocks for NAK and 20 for DATA. Preserve
  the programs, connection, input bytes and ACK loss. Recheck after
  correcting the time reference.
* The Pico SPI divider is even (RP2040 datasheet §4.4.3.6.1). For a
  125 MHz peripheral clock its closest choice below the 6 MHz target
  is 125 MHz divided by 22. The literal package fixture uses an
  exact divide-by-eight from its 20,834 ps clock, or 5.999808 MHz.
* The no-loss coupling control failed the same high-level check
  after matching both RTLs for 493,246 clocks. Keep both traces
  distinct from the successful proof once corrected.
* After the core checks, rank a self-contained Pico bench for the
  one-shot program over a passive logic capture. On a nominal 120 MHz
  Pico, one state machine checks the 32-bit IN pattern and both pins
  throughout the three EOP bits. A preloaded FIFO holds a bounded
  reply. Two more state machines sample the pairs for DMA, with the
  same first K as trigger. Cost three machines and two DMA channels on
  the external board, about 3 KiB of buffers, a protected 3.3 V logic
  connection and no additional ASIC resources. Demand a deliberately
  wrong USB CRC gets neither ACK nor Ethernet. Keep any claim to
  assembly, emulation and trace decoding until hardware is tried.
* The three-chip link passed five tests on 21 models and each RTL,
  211,303 clocks per simulator. Three independently chosen payloads
  changed both USB recordings and TD+ with the same setup digest.
  NAK, the wrong toggle and disconnection prevented delivery. The
  SOF run delivered eight FF bytes with frame number 2,047. The
  only report-specific host operations were the nine source writes.
  In the two-chip cases above, both failures were indeed at the raw
  USB level comparison. Added exact clock and level diagnostics and
  a required sticky rejection flag for the returned waveform.
* The serial retry replacement passed 289,719 C2 clocks and both
  controls. The extended overlapping retry run failed at clock
  913,760. C2 drove J where the predictor required K for the final
  SYNC bit of SOF number 16, immediately after a silent poll. Reproduce
  with `retry_check.py "$REPLAY_SIM" --overlap --damage` on
  `f41549d` using the C2 simulator above. The 2,071 setup records had
  SHA256 `b25ca54ec57bdf1f917b742214d275547dfaaa50809c205357c6a6951d0dda73`.
  The 1,489,719-record attempted trace including setup had SHA256
  `14e31d008a337a5a9518f24fca2be489bdf2af3a370bf7f1fd5089851e4a585b`.
* Check the queue after a single missing response. In this case no
  SE0 arrives, so no run-complete interrupt 2. No header arrives,
  so the classifier raises 6 and clears 5. Once 3 has been consumed,
  all lower six flags may be low. SM1 could then queue the next SOF
  and two legal headers before the cleanup drops two provisional
  words. Rank a one-word substitution on page 8 of the retry profiles.
  Include flag 6 in the park test. No additional clock or page.
  Compare the setup difference, the queue depth, the next SOF,
  the long damage run, the controls and the original viewer recording.
* The separate source-clock screen passed its two endpoint phases
  at ±2,000 ppm. At each of −2,500 and +2,500 ppm one of the two
  extreme phase bins of the FF packet produced silence. All other
  cases passed, 99,984 replayed C2 clocks in total. The complete
  phase grid and any new profile follow the rearming repair.
* The minimized failure read 0x00010000 at FLEVEL on clock 54,327
  instead of 0x00030000. The next SYNC diverged at 97,760. Both
  assemblers accepted the wider park test. The 54,328-clock probe
  then read the expected count of three. Silence followed by a fresh
  FF report passed 102,327 clocks. Only setup records 193 and 829
  changed, from OUT X,6 to OUT X,7. New setup SHA256
  `cf8e3974ae3a52fdd74c929e99b95829841f27956627ea7870adfcfc1900399a`.
  The old and new long-run records after setup both hash to
  `891e1903ab29a60231bf40230960b0b224ef2e16d4a2eac8a66a67e6e9d1c79d`.
  Added `rearm.py` to make this negative control reproducible in
  either scheduling mode using the same source as the repaired run.

## Next after the regression checks

1. **Keep a successful sampling phase.** At ±2,500 ppm relative to
   an exact 48 MHz clock, a long stuffed reply can drift by two
   sampled clocks. On a miss, try the next IN one sample earlier
   or later. Keep the phase on an accepted packet, including an
   acknowledged duplicate. Move the expected PID to a spare bit in
   the saved shift register. Sample both SE0 bits and J at the same
   offset as data. Cost up to 32 slots per page, still 576 store
   words and no new hardware. Expect ACK at 19 or 20 clocks on a
   fresh response and 18 or 19 on a duplicate before accounting
   for source drift. Allow one additional poll on a miss. Keep this
   image opt-in. Require timed malformed and long replies, first and
   last phase bins, duplicate handling and recovery in both directions.
2. **Alternate phases every frame.** A second receive page for a
   second sampling delay costs 32 more words. This can undo a working
   choice even after a successful packet. Use it only if holding
   phase cannot fit the scheduler.
3. **Wait for another PID transition.** Reacquisition in the middle
   of the header could silently skip an inserted K symbol. Discard
   this approach unless that wait can be tightly bounded.

## Retest after the seven-flag park

* The five-poll overlap sequence passed its previous 289,720 clocks
  and both controls. Repaired trace SHA256
  `7d8c2a788e1306905350f45bae31bdaa0cf2158ab63582aa1d8663ba50d79420`.
  Both raw directions and observed intervals were unchanged.
* The model and the two RTLs agreed again through all 150,340 clocks
  of the viewer test. The exported JSON compared byte for byte with
  the previous file, SHA256
  `d382dc8a8176ae99f813cdb1ab52b86d366ba6bb8700c87a60b5d94469b8603b`.
  The unpacked input, enable and output samples still hash to
  `5757785068ccae0561601d8b6fd188e28b331b315599d2bb36f864bae94995b5`.
* The repaired overlap sequence passed 30 polls and 1,489,719 C2
  clocks. This includes one true silence and 24 other negative cases.
  Two repeats were ACKed only. Three fresh packets produced Ethernet,
  the last with both outputs enabled on [1440565,1440630) after setup.
  Deliberately removing an ACK disagreed at replay clock 98,674 and
  adding a frame on a repeat disagreed at 98,687. Full record SHA256
  `12b9953d18eacd70e3058fe2efe7fb32511804bc54e1b720ce3564a0f8630d4a`.
* The rotating-priority C2 run passed 289,722 clocks, including two
  extra setup accesses, SHA256
  `2559e558c8817247001080a37eef09e6c17b94ed02b6dcbf23dc8768712fb018`.
  The 287,649 service clocks exactly matched the ordinary five polls.
* The repaired serial retry passed 289,719 C2 clocks. Both kinds of
  ACK start 18 clocks after J. There are no simultaneous enables.
  Removing a repeated ACK disagreed at 98,674 and requiring a second
  frame disagreed at 98,883. Trace SHA256
  `382db20902a81e9d7906e0f8154ddd4179376aa50e5c15ac65902b1bc3921b50`.
* Preparing the separate Pico digital peer while the coupled checks
  run. Both assemblers agreed on 28 transmit and two sampling words.
  One sampling image serves both observers. The SDK generates the
  MicroPython program directly from the same file. Check all three
  EOP symbols, timeout handling, high-impedance release, the USB CRC
  control and the complete observed Ethernet frame before publishing
  this fixture. No board results yet.
* The corrected two-chip lost-ACK case passed inspection of both
  Ethernet outputs and all five USB slots. The USB pair hashed to
  `ec0c77733eaf723c738ec86eebf891cff634c602d8be441cc68f8cc6a2032373`.
  At the end of the last 4,608-clock observation window the next
  page was still loading. Both RTLs agreed with the model, including
  that read of PAGE_LOAD = 2, through 493,248 combined chip clocks.
  The test expected zero. Recheck using a 2,048-clock final guard
  interval with both output enables off, idle J and no SPI, and
  require the next SOF plus both legal headers in addition to no
  page transfer pending. No change to program words.
* The parallel no-loss case had the same premature PAGE_LOAD = 2
  after 493,248 combined chip clocks. Both runs together replayed
  986,496 clocks with no RTL discrepancy. Without loss the USB pair
  through that observation window hashed to
  `f092275bd1a96cef0ce770ebce038333c72be83b115c8bbdb2c8ec2bb02053fd`.
  Preserve those windows to check that the added guard time changes
  none of their input, output or enable samples.
* The guard interval passed on both runs. All 244,268 original
  shared clocks, both receive edge recordings, output enables and
  reflected levels compared byte for byte. Each simulator matched
  994,694 model clocks across four instances. In each run there were
  246,316 clocks without any host register access. In both cases the
  peripheral reported a rejected reflected frame (IRQ 0x80) and the
  expected idle queue. The host had three queued words, no IRQ and no
  pending page. Both devices used identical setup hashes across runs.
  With the first ACK lost the third poll returned the same DATA0.
  With no loss the third returned NAK. Neither emitted a third frame.
* The repaired recover board image occupies 4,145 bytes. File SHA256
  `f1fe10a411070deea9cf69982dd73640bdd5f85737dedb3c60f8accbf2f112f3`.
  This digest covers the complete file including its embedded checksum.
  The literal SPI test follows the shorter compiled pin tests.
* `rearm.py` accepted all three C2 traces per scheduling mode.
  In each mode the old and new FLEVEL probes were each 54,328
  clocks, followed by a 102,327-clock silence and FF response.
  Both negative controls caught the old width at clock 97,760.
  Both substitutions were limited to setup records 193 and 829.
  The new two-poll replay SHA256s were
  `3815b05fc9046227ce6522cce1a90645813151b610c57974ac559a2f17c0645f`
  with overlap and
  `63d81c12829a9e335569ffe2df34e9766a3992feeef3661105c14e8122e1ac22`
  with serial retry.
* The C2 compiled package reproduced all five candidate-A pin
  digests for the one-shot and external-trigger sequences, including
  a corrupt CRC. The next test stopped after cold start. The installed
  cocotb bridge names threads using `__qualname__`, absent from the
  bound setup object. No SOF program ran. Change the common SPI loader
  to bridge an ordinary function that invokes the requested setup.
  Recheck all three modules through the same helper, then exercise
  the timer and literal image separately.
* The named bridge passed all three C2 package tests. Including
  reset, SPI and final status the runs used 48,704, 96,286 and
  254,038 clocks, or 399,028 in all. The first two reproduced all
  five candidate-A pin hashes. The third checked 148,608 service
  clocks. SOF K occurred at 47,658, 95,658 and 143,658. IN K followed
  by 323 clocks each time. ACK gaps were 19, 18 and 19 clocks. Both
  pairs were enabled on [48557,48620) and [144561,144623). The late
  repeated DATA0 received only ACK. Service SHA256
  `604236ca11e9010dfad83fb4047db7cb90e6e25be95f70285f949d54db7073c9`.
  This is compiled two-state package RTL using the behavioral array.

## Two receive phases

* Before enabling the optional profile, four board images and nine
  register traces compared byte for byte with the original programs.
  The arithmetic bound held for all 112 possible slots at each integer
  frequency offset from −2,500 through +2,500 ppm, 560,112 checks.
  For a faster source the start of slot i falls from 4i−2 through 4i.
  Clock 4i+1 lies within that slot. For a slower source the interval
  is 4i through 4i+2, making 4i+2 a valid sample. This assumes an
  exact receiver clock, uniform transmitter rate and no jitter.
* First placement failed assembly. Both the counter and CRC pages
  were already full. Moving two words onto page 10 asked for 34
  instructions. No RTL result from that image.
* First choice for fitting the CRC loop is to reverse the bit order
  of Y when testing whether any of its top 20 bits remain. This
  replaces a shift and a read by one read. Also retain the previous
  ISR contents while constructing the five feedback bits. The prior
  MOV into ISR already reset the count, and the next shift discards
  the lower 27 bits. Savings are two slots and either one or two
  clocks per CRC bit. Recheck all 2,048 frame numbers if this fits.
  A slower fallback is another 32-word program page.

### C2 package recheck

The named runs of report, repeat and recover passed for 48,704,
96,286 and 254,038 clocks. The earlier combined run and its failed
recover invocation remain recorded. The long run added 393,014 clocks
of timer operation including setup and 319,598 for board image upload
and service. The 296,192 timer service clocks produced digest
`db3c24eeb73f02c07d7421d64cc292b696ff666a7c416880d4cd837720984914`.
The 53,000 service clocks after board upload produced
`8fae56c62e6c655aab9fd952010b669f027b823c0e150e5ea73448bee0b33812`.

The 4,145-byte image SHA-256 was
`f1fe10a411070deea9cf69982dd73640bdd5f85737dedb3c60f8accbf2f112f3`.
Its 833 SPI transactions gave digest
`1bf5f3e9c11b86503fd066a5b1840f2796cff57d312950fbdf4e23b919fab694`
over 265,902 setup clocks. SOF and IN started their first K at 47,651
and 47,974 after arming. The response gap was 19 clocks. ACK and
Ethernet drive coincided from clock 48,550 up to but excluding
48,613. The SPI rate comes from eight system clocks of 20,834 ps.
No board or physical memory was used.
