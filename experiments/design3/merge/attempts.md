# Four writers, one pad bank

## 15:09 UTC. Ranked before building

1. Check the merge and the registers at every bit, across both C2 and
   D2. Start with the real four-machine core and package. Cut at all
   **32-bit outputs** of each machine, before physical pin extraction.
   Keep all 512 mask and value bits independent and leave every old
   register arbitrary. Compare with an independent per-bit selection
   table, including hold, reset and separate direction writers. Include
   inversion and the package's SPI and IRQ exceptions. No RTL changes.
   Budget a small SAT problem per variant, one job at a time.
2. Require activity from reset, including both winners withdrawing
   during lower writes, changes hidden behind a higher writer,
   a no-writer clock with stale data, all contender sets and independent
   level and direction winners. Damage temporary copies at distinct
   sites and require the same checks to catch each change. Count only
   counterexamples with a solver verdict. Keep source identities and
   deterministic replay instructions.
3. If this works, compare the two configuration storage forms where
   the actual sampled interface permits a separate check. Cover the
   override path and reset timing without assuming a particular SPI
   command sequence. Distinguish this boundary test from proof of
   any actual PIO decoder, waveform timing or electrical behavior.

## 15:10–15:13 UTC. Inspecting the cut

The staged trees matched the two recorded source identities computed
directly from each flat source directory. An initial C2 elaboration
read the leaf interfaces as black boxes, elaborated the package,
core and actual configuration registers, flattened them and passed
the structural check. The export was 15 MB and took 11.05 CPU seconds.
It retained four distinct SM instances with the expected parameters
and complete 32-bit output ports. Keep these cell connections as
the inputs instead of cutting at the shorter, already packed buses.
Trim the export to the observed output cones after disconnecting
the leaf cells. Require the resulting design to pass the structural
check as well.

## 15:14–15:18 UTC. Two initial C2 proofs and the concrete edge checks

The first unmodified C2 FF cone passed the two-frame SAT comparison
with 17 assertion sites, 14,329 variables and 35,355 clauses. The
second elaboration selected the package latch parameter and kept the
behavioral implementation of the same configuration registers.
The separate transparent and closed checks passed at 19 sites.
Neither proof assumes that the masks are aligned, one-hot, or zero
when a machine pauses. There are no assumptions. The only initialized
bit belongs to the checker. Direct wire equalities can simplify to true.

Both cuts then passed the same 43 sampled edges in Icarus before the
formal latch transformation. A separate Python predictor checked both
banks, both inversions, the synchronized reset and the package muxes.
Each of 24 lanes saw all 16 writer sets. Every nonempty set won with
both possible bit values. The first source edits and separate reset
edit were prepared in scratch. The damaged runs are next.

## 15:19–15:21 UTC. Negative replay and reset timing

The first FF tape caught all 15 enabled source edits. Its input digest
was `2b01728ed129c4653652b993d2dffe6b6d5bbda36f91938405877df5dfa9d892`.
One corruption of the MISO override already failed during the core
reset. To make this control more representative, keep MISO low until
the first active clock and configure the host nibble-read bit when
selecting the IRQ. SPI information still enters at the interface cut.

The FF proof passed again, but the first explicit reset witness was
unsatisfiable. I asked for the first synchronizer bit to be set at
the start of the first clock out of reset. A solver frame precedes
its rising edge. The replay samples after the rising edge. Use a
four-frame witness spanning assertion, the two release edges and the
first active clock. Check both synchronizer stages through that sequence.

## 15:21 UTC. Ranked extension

1. Show an executable example for the abstract handoff. Drive the
   four machines through the normal core bus, then leave that bus
   idle. Two ordinary writers change levels and directions at the same
   time that two higher sticky writers issue transparent OUTs. Expect
   the *new* lower writes at that very edge. Target tens of run clocks,
   under 1,000 total clocks and no hardware modifications.
2. Compare independently chosen release times for the two kinds of
   write and include a no-writer clock. Change a data or enable bit
   to verify sensitivity. Reuse both staged replay binaries serially.
   Keep the proof and digital core demonstration distinct.

## 15:21–15:25 UTC. Activity and the uncut chip

All three SAT witnesses now have models. The reset edit produced a
wrong raw bit and a solver counterexample. All 15 gated edits failed
separately, both in SAT and on the revised replay starting from reset,
while selector 0 passed. The revised cut tape digest is
`e51c336fc509796874597413e12cbb618e4feaf823646cd82830828a5e998d63`.
An incidental second search for switch names quoted the filename
wildcard and found no input. I repeated it with shell expansion and
checked the real package parameter and inversion FF/latch drivers.
The unedited and edited C2 cuts had no X or Z constants. Promote that
inspection and the actual reach of the 16 and 8 low bits to runner
checks for both variants.

The SDK assembler and C2 assembler agreed on all 20 words across
the four new programs. Their seven 246-clock positive tapes passed
on C2 and D2. The first negative test on each stopped at SM0. The
correct one-bit change failed on clock 235 with the exact expected
data. My reader had included the word “enables” twice in the expected
diagnostic. The simulator prints it only once. Correct the reader
and use pipefail when saving a copy of the console output.

## 15:26–15:28 UTC. Real machine releases and the final sweep

After fixing the diagnostic reader, all seven positive and all four
negative tapes ran as intended in C2 and D2. The eleven files agreed
byte for byte between variants. The principal tape SHA-256 is
`a506965e1cae58c1a24f0bd932f45d54e98ee7ac5d1b951584203e93929e377b`.
Changing one bit of the TX word for SM0, SM1, SM2 or SM3, one at a
time with expected results frozen, gave the first mismatch at clock
235. The respective levels/enables were `0e/33`, `0f/32`, `96/33`
and `0f/c9`. The unchanged case gave `0f/33`. The two-source sweep
started with the stronger lane and constant checks enabled.

## 15:28 UTC. Ranked package follow-through

1. Check the frozen core tapes independently on each staged Python
   emulator. Demand identical first failures for the four changed
   inputs. This costs a few thousand interpreted clocks per variant.
2. Test the simultaneous release at actual digital package ports via
   SPI on both uncut RTL variants. Use the SPI clock divided by eight
   from the chip clock, including four clocks from the last falling
   edge to deselection. Check each output step at a predetermined
   offset and read back the raw registers and shift counts over SPI.
   Budget about 30,000 clocks per chip and a small Icarus build.
3. On the same pin tape, invert the outputs and enables independently
   after all four machines park. Exercise the IRQ override and a
   quad FIFO read. Corrupt observed records to check the pin and SPI
   observers, including a timing error, and try one changed SPI input
   on the unmodified chip. Allow a second 30,000 clocks per chip for
   that last control. Keep the solver and simulation jobs serialized.
   No additional logic or changes to original tests.

## 15:29–15:32 UTC. Reviewing the instrument before use

The SPI notes require four clocks between select and an edge at this
read speed. An earlier sketch would have raised select just after
the last falling edge. The implemented waveform keeps the four
clocks. The host's FIFO clear briefly disables that machine's TX
FIFO by joining RX. Account for that status bit in the *next* SPI
command. The SPI waveform uses only the observed bus commands,
the wire format and the predeclared expectations. It does not look
inside the package to find a matching handoff.

The first final FF clean result passed on C2. Rank a concise evidence
check after both variants finish. Re-read the actual scripts, solver
verdicts, witness bits, fault detections and wire records into a
small receipt. Include a damaged witness control. This adds only
local file parsing and no further hardware.

## 15:32–15:35 UTC. Witness and capture controls

A progress check asked for the edited solver log before the cut
finished writing. The log appeared on the next check. The reviewer
read the clean FF C2 solver witnesses and observed every required
value. In a temporary copy I changed the first handoff `uio_out`
sample from `0f` to `0e`. The verifier rejected the changed signal.

A parsing edge case emerged while reviewing the observer. A raw
hexadecimal field beginning with `0x` can be an unknown second
nibble from a four-state simulator, yet an integer parser may treat
it as a number prefix. Require explicit hex digits in the package
reader and in the independent replay record review. Test malformed,
truncated and out-of-order pin records as well as wrong bits. Keep
the active proof runner and its file hashes unchanged.

## 15:36 UTC. Generated waveform and record checks

The C2 reader matched the seven positive core records, negative
controls, source ID and local simulator digest. It parsed the
43-edge clean replay with strict digits. Building the SPI inputs
from those bus tapes gives 30,132 clocks. The observer has 792
command status samples, 352 single data samples and eight quad
samples. The negative waveform differs only on MOSI, clocks
22,928–22,935. All five malformed or truncated input-record cases
were rejected. These are checks of the inputs and reader. The
emulator and uncut package still have to run.

## 15:38 UTC. C2 FF results

The complete C2 FF sweep passed. The independent review recovered
all 16 expected first mismatches and none on either clean replay.
The stale level edit first leaked into `raw_out` at the handoff,
sample 5. The two hold edits first dropped the wrong bank on the
empty mask at sample 6. The reset edit gave `0001` instead of
`0000` at sample 0. The three override edits failed on the
dedicated output byte. All source edits have distinct selectors
in the recorded solver traces.

## 15:43–15:49 UTC. Complete C2 proof

The latch cut passed all 19 assertion sites and the three witness
queries. Its clean output records compared byte for byte with the
FF replay. The 15 source edits and reset edit were each detected
in both back ends with the same first mismatches as in the FF run.
The complete C2 runner, including all elaborations, SAT queries and
replays, took 133.64 CPU seconds including child processes. The review
also refused to attribute the C2 cut to the D2 source directory.

## 15:49–15:59 UTC. D2 FF

The D2 FF sweep passed the 17 sites, three activity witnesses and
16 mutation checks. Its clean and edited output records compared
byte for byte with those for C2 FF. The full D2 latch pass follows.

## 16:01–16:10 UTC. Complete D2 proof

The D2 latch proof also passed at 19 sites. The activity queries,
15 gated edits and separate reset mutation behaved as on C2.
The full D2 proof driver took 138.36 CPU seconds, including children.
The twelve Icarus outputs were compared directly, grouping by the
clean, edited and reset-fault tapes. Within each group all four
outputs are identical across both source variants and both storage
models. The C2 emulator matched all seven positive bus tapes and
the four negative first disagreements. The pin run started after
the final solver job finished.

## 16:11–16:20 UTC. Package cost and ranked storage comparison

A status listing was early, while Icarus still had no image to
list. The 4.2 MiB executable then appeared. The first clean pin
run took much longer than my initial estimate. A process I/O
counter was unavailable and a search for notes used one directory
with no Markdown files. I used ordinary process times and the
neighboring package log instead. That log reports 14–20 minutes
per 4,790-clock dual-package case under load. Leave the pending
jobs serial and allow time for the complete checks.

1. Repeat the uncut test with the top's existing `LATCH=1` choice.
   Scope the package switch around a single include of that source,
   leaving all underlying RTL on its behavioral path. No edits to
   the source and no probes into running logic. Budget one more
   60,264-clock pair per variant, serialized after the FF checks.
2. Require both compiled images to identify the intended storage.
   The first search for generated scopes missed a comma in the
   Icarus format. After correcting the search, the C2 FF image
   showed 171 LATCH parameters set to zero, 2,963 generated flops
   and 177 constant bits. Require all those parameters to switch
   and the same 2,963 locations to elaborate as latches, check the
   actual source paths, and reject a relabelled FF image.
3. Compare every output, including MISO between transactions, on
   the legal positive and one-bit negative SPI stimuli. Require
   both storage forms to have precisely the same first bad enable
   at the handoff when the input is changed. Adding the check costs
   simulation time only and makes the storage distinction visible.

## 16:21–16:22 UTC. Reading the elaborated design

The compiled-image checker recovered all 2,963 active locations
and 177 fixed locations under `pins.chip.u_core` on C2. Presenting
that image as a latch image failed on its parameter values. The
independent D2 reader also passed the six solver transcripts,
their VCDs, 43-edge replays, the core tapes and the simulator digest.

## 16:31 UTC. Ranked review of legal SPI inputs

The measured package benchmark elsewhere in this experiment reports
743 CPU seconds for 47,900 aggregate package clocks. Our pending
FF cases may therefore take several hours of wall time serially.

While those cases run, first recover the actual writes independently
from the saved reset, select, MOSI and SCK levels. Check all select
margins, bit cells, host addresses, word values, read widths and
handoff alignment. Second, damage one clock cell, move select early
or substitute the one-bit-changed trace for the clean trace. Each
must fail the legal input check. The review adds only a bounded
linear scan of the 30,132 existing stimulus records.

## 16:32 UTC. SPI reader results

The independent decoder recovered all 99 commands in the on-disk
C2 clean stimulus and in the changed-input waveform generated from
its altered bus tape. A one-clock SCK glitch on record 18 failed at
the bit beginning on 16. Raising select on 23,342 instead of 23,344
failed the alignment check. Decoding the negative input against the
positive command list failed on the changed command.

## 17:24–17:28 UTC. First package result and ranked negative check

The C2 FF package passed all 30,132 clocks. Its clean output SHA-256
is `cde7b547a0dd4aaa35cbdd14cf4cd23e0789b194bb28918f909657313070c9fa`,
hashing `uo_out`, `uio_out`, `uio_oe` in that order as three bytes
per clock. Sample 23,344 was `00 0f 33`. Both inversion edges
and IRQ selection landed on the specified clocks. Before the eight
rising read edges the observed low nibbles were `0 f 9 6 c 3 5 a`.
IRQ reappeared at 29,462. All seven deliberate observation changes
and all five malformed records were caught.

Before the real changed-input result arrives, strengthen its review.
First require all 24 output bits to match up to the handoff. Second,
predict the entire remaining enable trace and decode all returned
data words independently, including both reads of DBG_PADOE. With
SM3 still opaque, raw enables should stay at `c9`, then invert to
`55` on clock 25,997. Other levels must remain unchanged. Reading
the inverted enables back through the raw register would be wrong.
This review adds no simulations or hardware.

## 17:29 UTC. Independent SPI replies

The independent decoder recovered all twelve C2 reads from the
clean pin file, including both shift counts and both raw banks.
The two OE reads occupy command windows 23,684–24,015 and
26,340–26,671, inclusive of the high select gaps. Corrupting a
low data wire at either 29,395 or 29,451 separately caused the
returned-word check to fail. These are the first and last quad
nibbles. The entire negative comparison will check both windows
and every output between them.

## 18:24 UTC. Proof-only checkpoint

The separate reviewer mode reconstructed both proof receipts directly
from the source identities, saved queries, verdicts, VCD assignments
and fixed four-state replays. Each receipt is 1,228 bytes. The
uncut follow-through remains a separate test. The altered C2 input
and all uncut D2 and latch package checks are still pending.

## 18:38 UTC. FF package and independent peer check on C2

The altered FF run also passed. The input differs only at 22,928
through 22,935, where one MOSI bit remains high instead of low.
All 24 output bits agreed through clock 23,343. The first change was
at 23,344, with levels `0f` unchanged and enables `33` versus `c9`.
The two outputs differ over all remaining 6,788 clocks. The only
changed lines are OE and the serial replies for the two raw OE reads.
The independent decoder verified all 99 legal commands on each tape,
including both raw-bank readbacks and the post-inversion values
`e3` versus `55`. The altered SHA-256 is
`84efdabc5ccd38cd38ef6c69f638450353f59946a7e1b13d456170f475e5a3df`.
The pair took 718.83 user and 16.00 system CPU seconds under load
over 147 minutes of elapsed time.

## 18:39 UTC. Storage audit

The compiled FF package contains 171 LATCH=0 parameters with
2,963 stored and 177 constant paths. Rank a repetition of both
commands with the top-level storage switch set to one, checking that
the same paths use latches and the complete input and output tapes
remain identical. Run it serially after both FF variants, subject
to availability during the physical runs.

## 19:47 UTC. D2 clean package

The D2 clean run reproduced the complete C2 output digest and the
same handoff and quad clocks. All seven deliberately changed
observations were caught. The second run with the one-bit change
is in progress. The D2 FF comparison and both latch comparisons
remain unconfirmed until the corresponding files exist.

## 20:04 UTC. Observer audit before the latch repeats

The first comparison allows MISO to differ throughout the two OE
read windows. The independent decoder already checks both payloads.
A stronger check would constrain every MISO clock, including status,
between-bit transitions and the short streaming prefetch after the
last data bit. This costs a host-side comparison and no simulations.

The SPI serializer sees each falling SCK through two input stages.
The speculative MISO update appears two clocks after the external
fall, while deselection needs both clean samples and takes three.
For a select interval starting on clock s, the byte difference is
`3c XOR c9 = f5`. Thus MISO should differ on offsets 66–97,
106–113 and 122–129. A second word starts loading before the host
deselects. It exposes the differing MSB again on offsets 322–326.
That predicts 53 changed MISO clocks per read and 106 overall.
The recorded C2 FF files show these exact runs at starts 23,684
and 26,340. Their first OE difference is `fa` on 23,344 and is
`f5` on every later clock, including after inversion.

## 20:06 UTC. Ranked checks while the long FF run completes

1. Add a separate exact wire reviewer. Reconstruct the expected
   24-bit XOR at every clock from the byte order, register replies,
   filtered select and two-stage speculative MISO timing. Reject a
   one-clock-late MISO change even if all ordinary sampled words
   survive. Reject a short streaming-tail error as a separate control.
   Reuse the captured files and leave the older review intact.
2. For E1 first replay the eleven existing C2 core tapes, then repeat
   with just the measured and version-0 compatibility bits changed.
   Altering an expected input bit must produce the same first failure.
   Re-extract the FF and latch writer-port cones from E1. Match every
   port bit, driver, cell type and parameter, including all feedback
   and reset connections, to the corresponding proven C2 netlist.
   Require a bijection and rejected corrupted graphs. Only if the
   graphs agree can the C2 result transfer structurally.
3. Defer long direct E1 package or fault simulations while the
   integrated demos and C2/D2 storage comparisons are running. The
   two short checks add no hardware, edits to existing scripts or
   changes to the completed proofs.

## 20:07 UTC. Exact MISO-difference clocks

The separate reviewer passed on the C2 FF pair in 1.58 user CPU
seconds. The complete 24-bit difference matched on all 30,132 clocks.
There were 6,788 changed OE samples and exactly 106 changed MISO
samples. Eight corruptions were identified at the exact requested
clock, including shifted MISO responses at 23,750 and 26,406 and
damage to the last speculative output at 24,010 and 26,666. Both
shifted responses preserved every rising-edge data and status sample.

## 20:11 UTC. Ranked E1 handoff variant

The ordinary four-program handoff exercises OUT gates. To distinguish
E1 on visible pins, replace only SM2's second OUT with MOV PINS, ~OSR.
Keep the eight visible outputs, inline selector 8 and initial nine-bit
claim. Choose 19a or 09a as the remaining OSR bits. Both invert to
the same visible 65. They differ only in the hidden post-inversion
selector. The first should expose fresh 0f/33 on E1 with MEASURED,
the second should claim 65/33. C2 and E1 with the option off should
always claim 65/33. Check both bit-7 settings on E1 too.

Rank the unchanged controls first, then the new MOV handoff, then
retaining opposite expectations with just one hidden bit changed.
Predict the first wrong clock at 235 and check the upper shift count
is nine. The parked pair should be 69/3c or 65/3c, so pins 2 and 3
distinguish the modes without a timed capture. This reuses existing
core binaries, requires one program word substitution and no new gates.

## 20:16 UTC. E1 extraction and visible MOV handoff

Both E1 cones extracted. Yosys reported no hierarchy problems and
each cut retained 96 independent auxiliary inputs. Combined host and
Yosys CPU was 27.73 user plus 5.40 system seconds over 434.36 elapsed
seconds. The script's argument parser and imports were tidied after
starting. The extraction and identity operations stayed unchanged.

The new MOV case passed on two C2 RTL tapes and eight E1 tapes in
both the E1 software model and core RTL. Four one-bit edits all
first failed at 235 as predicted. The disabled case also first
failed there on C2. The parked output is 65/3c with MEASURED off
or the source bit low, and 69/3c with MEASURED on and source high.
Both settings of bit 7 gave the same behaviour. The core run took
2.22 user plus 0.79 system CPU seconds over 47.83 elapsed seconds.
See [the programs and command](MOV.md) and [hashes](mov.json).

## 20:20 UTC. Independent transfer completed

Re-cutting the saved C2 and E1 elaborations gave exactly the original
cut files for each. Both normalized writer graphs matched byte for
byte. Complete renaming and reversed cell order passed. Swapping
two mask inputs, inverting reset polarity, bypassing the output
inverter and aliasing a primary input each failed on both storage
choices. FF used 171 primitive cells and the latch cut used 257.
E1 accepted the 28 ordinary tapes and detected all 16 damaged ones
at 235. All four option readbacks passed. The review consumed 7.99
user and 4.79 system CPU seconds over 179.57 elapsed seconds.

The exact MOV command in the instructions also passed in default
text mode, showing eight E1 rows and both baseline C2 rows, and the
extractor's new argument parser displayed the expected usage. The
text-mode run consumed 2.86 user and 0.94 system CPU seconds. Leave
the optional full latch repeats deferred during the D2 FF negative.

## 20:22–20:24 UTC. Watchdog audit and ranked reproducer

Code review found that a retiring IRQ WAIT stores its delay before
the first watchdog poll. The timeout clears phase and redirects
the PC but does not touch that count. A scratch test was ranked in
its own log before running and exercised address 2 as the vector.
The first marker was t33 with IRQ WAIT 4 [31] on E1, t2 with no delay,
t1 on C2, t1 on E1 with the option off, and t1 for ordinary WAIT 1 IRQ 4
[31] on E1. With exact limit five, E1 produced t37. Independent debug
reads located the PC at 2 before t2, WDT set before t3, and phase
clear with 29 delay ticks before t4. A prediction of t2 failed at
the exact first wrong edge. Eight accepting traces and one intended
failure consumed 0.57 user CPU seconds.

Promote that issue to a small independent reproduction. First
keep the autonomous controls and debug tape. Second distinguish
ordinary release by clearing IRQ4 from SM1 on t4. Check both undelayed
and delayed release with no watchdog. Third, use a paused old delay
and a forced WAIT to check whether a timeout can carry a stale count
into a vector by a second route. Test only by replay and retain the
original E1 source and proofs. Watchdog behavior is specific to this
extension, separate from the measured PIO compatibility differences.

## 20:26 UTC. Both routes and normal release

All 15 tapes passed. Five earlier forecasts each failed at the
predicted edge. The paused NOP[31] with a forced WAIT reached
PC 2 while disabled. The vector wrote immediately on C2 after
resume and at t31 with E1 measured behavior. A companion machine
cleared IRQ4 on t4 with the watchdog off. C2 and E1 both wrote on
t6 without delay and t37 with [31]. E1 rejected t5 and t36.
The extended check took 1.76 user and 0.78 system CPU seconds.
The earlier full set of 15 tapes had combined SHA-256
`02e5a80a9639518fd9648563a803228520d1bb18b5cf92f3686e0438b16dd627`.

The register description explicitly grants success if the condition
is met on the last tick. Add two boundary controls to check a
successful release exactly when the timeout comparison becomes due,
including the normal delayed issue. The first stall is t0 for C2
and the first poll at t1 for E1. When the flag clears on t4, compare
exact thresholds six and five respectively. Check FDEBUG remains zero.

## 20:28 UTC. Watchdog boundary accepted

Both last-tick cases accepted the normal marker on t37 with FDEBUG
clear. All 15 earlier binary inputs also matched their previous files
byte for byte. The [17-tape run](watchdog.json) with five early
forecast controls consumed 2.13 user and 1.06 system CPU seconds,
48.72 elapsed seconds. See [the rule, timing, proof boundary and
reproduction](WATCHDOG.md). The original power-of-two threshold is
outside these exact-mode examples.

## 20:31 UTC. Ranked next checks for the measured-mode redirect

1. A new independent native-bus sweep on E2 checks the first visible
   handler issue for all 32 pending delays. Cover autonomous IRQ WAIT
   and a forced WAIT interrupting a paused delay, exact and logarithmic
   watchdogs, early release, release on the due tick, one tick late,
   permanently absent and watchdog disabled. Route success and timeout
   through different marker bits. Compare E1 and the option-off case,
   including deliberate cross-prediction failures. Concatenate cases
   from one reset, with explicit cleanup between programs, for small
   replay overhead. No chip changes in this work. This is the first
   priority because E2 is being evaluated as a correction to E1.
2. Test whether an ordinary IRQ WAIT sees a peer clear one tick before
   issuing its next instruction. The optional no-pin probe compares
   synchronised decrement loops and includes known NOP controls. This
   addresses sampling latency outside the current stationary snapshots
   and the existing optional side-set and stopped-machine probes.

## 20:32 UTC. First concatenated setup

The C2 option-off reference rejected the read before clock 6. The
forced JMP 0 had just entered the execution slot. FORCED and
EXEC_VALID were still set (0x0a002000 versus 0x00002000). Insert one
execution clock before checking the clean state. For the reciprocal
negative controls leave the post-timeout STATE diagnostic idle, so the
first difference is an enable on a real issue, not the earlier debug
read of the retained delay.

The next C2 run stopped on clock 24 with PC 0 instead of 3.
DIV, LIMIT, EXT and the program writes were packed back-to-back.
The configuration sequencer only takes another request on its
third edge. Supply the two idle clocks after each sequenced write.
Keep ordinary controls and readbacks timed as before.

## 20:34 UTC. Sticky bit through a paused timeout

The C2 option-off reference then passed all 89,284 clocks. E1
stopped at clock 53,054 on FDEBUG (0x10000000 instead of zero).
The flag had been set in the disabled interval and remains set
through the retained delay after resume. The observer checked the
old tick against the resume clock. Count the paused flag as already
set throughout the remaining delay. E1's autonomous half had passed.

## 20:35 UTC. E1 reference passes

Corrected E1 matched all 105,860 clocks. Forecasting the E2 handler
edge against E1 first failed at clock 43 for IRQ WAIT and 53 for
paused WAIT. In a late peer-clear case the IRQ read can coincide with
a PC check. Add a final IRQ check for each autonomous case, including
the last late tick, so a missing peer clear cannot pass unnoticed.
Keep the reciprocal E1/E2 failures on the actual enable marker.

## 20:37 UTC. Next supporting check while the E2 binary links

The independent E2 model accepted 80 boundary cases over 5,266 clocks.
The optional no-pin check will use D3K as its label. Reuse the
already guarded D3J setup, fresh-board checks and cleanup with a
different body. Rank a matched pair and known one-tick offset first,
then IRQ WAIT delays 0, 1 and 31, with both assignments of the two
machines. Predict before running the model or either RTL. If a peer
clears IRQ4 on t4 and starts decrementing X on t5, the waiting
machine should finish with X larger by D for immediate release or
D+1 if it spends a tick seeing clear. Include final PCs, FIFO guards,
a lower bound on counter advances and the upper bound against wrap.
Exercise both timing hypotheses, incorrect records and interruption
during the enabled interval on a simulated port. This is supporting
material only. There is no new hardware observation.

## 20:39 UTC. Autonomous probe controls

The final C2 and E1 reference checks passed at 89,988 and 106,564
clocks. The E2 forecast is 96,644 clocks. Native E2 replay is still
pending. In D3K rehearsal both timing forecasts and record controls
passed. The artificial interruption guard then reported the IRQ had
already cleared. Three clocks pass inside the synthetic write after
starting the pair. Two additional test clocks covered t3 and t4, the
peer clear. Inject immediately after the write while IRQ4 is high.
The optional board script itself is unchanged.

## 20:40 UTC. D3K rehearsed without a board

The 6,002-byte ASCII script cross-compiled to 2,843 bytes with the
local MicroPython compiler. Its guarded entry point separated both
synthetic timings and passed 15 adverse cases. These include a forced
interrupt while IRQ4 is high and full cleanup after loss of the peer
clear. Direct uncut C2 and E1 replay both passed 2,014 clocks for
the ten runs. Both rejected the extra decrement forecast at clock
605. These use the same eight program words and count X directly
after exactly 160 enabled ticks. E2 is still pending.

The new recovery driver was initially called redirect.py. The separate
symbolic proof now has that name in the measured directory, so the
native driver is recovery.py here. The prediction logic is unchanged.

## 20:42 UTC. Unrelated flags

The initial clear cases had every IRQ flag low when IRQ4 cleared.
A design that required all IRQs clear could therefore agree with the
whole sweep. Prioritize separating these conditions in the same
programs before E2 is available. Keep IRQ6 high in every nine-attempt
case, verify its value both before launch and after recovery, and
clear all IRQ bits between cases. This adds 1,280 clocks per tape.
All other thresholds and controls stay as before.

Inspection caught a duplicated setup insertion inside the marker
observer before simulation. Remove that insertion and update IRQ
readbacks to retain the unrelated bit throughout. Expand the software
sample to 160 cases to exercise the separate flag too.

## 20:45 UTC. Unrelated flag accepted on both reference cores

C2 accepted 91,268 clocks in the revised option-off tape and E1
accepted 107,844 clocks in the measured tape. The E2 model accepted
160 cases and 11,004 clocks. Its model readbacks include the IRQ6
sentinel. The final E2 native forecast has 97,924 clocks and the
full comparison awaits the compiled binary. This preparatory run
consumed 9.73 user and 0.57 system seconds, 156.85 seconds elapsed.

## 20:54–20:59 UTC. E2 accepted

[The complete regression](RECOVERY.md) passed five native tapes,
479,572 clocks. E2 passed 97,924 measured clocks. The 9,920-clock
reduction from E1 is 20 cases per delayed length, 1 through 31.
All 768 successful launches kept their delay, including the 256
last-tick successes. E2 with the option off passed the same 91,268
clocks as C2 and E1. All four cross-forecasts failed at the expected
enable, clock 43 or 53. The E2 model agreed for 160 endpoint cases.
The [receipt](recovery.json) took 19.66 user and 1.99 system seconds,
232.55 seconds elapsed including all controls and the model.

[The autonomous counter check](PEER.md) matched 2,014 clocks on
each of C2, E1 and E2, with a wrong immediate-issue forecast rejected
at read 605 on each core. The measured E1 and E2 tapes were
byte-identical. Repeating both synthetic alternatives, 15 adverse
cases and all three native checks took 0.95 user and 0.35 system
seconds, 6.50 seconds elapsed. [These results](peer.json) exercise
digital predictions. The optional D3K probe remains unmeasured.

## 20:59 UTC. Independent review of the accepted recovery tapes

Before relying on the 9,920-clock difference, compare the two saved
measured recordings apart from the generator. Decode the actual
instructions and watchdog register fields, compare every register
write, find the first nonzero OE in each launch and reconstruct the
release tick. Check unchanged trials byte for byte. This is a local
read-only review of the previously accepted records, with no new
simulation or input.

The independent readback recovered 704 launches of each type, 640
timeouts including exactly 20 at every delay, 256 successful
last-tick cases and 640 cases holding unrelated IRQ6 high. Filter
to bus writes and the corresponding sequences agree in all 1,408
pairs. All 788 unaffected trials were byte-identical including their
readbacks. Each other trial shortened by exactly D clocks. The
difference sums to 9,920. Local decode took 0.81 user and 0.11
system seconds, 7.49 seconds elapsed.

## 21:05 UTC. Publish the second decoder

Rank a directly repeatable comparison of the saved measured tapes,
without importing the generator or the model. Keep the accepted
native inputs unchanged. Replace the exploratory checks with explicit
errors, recompute lengths and hashes, decode the FDEBUG and unrelated
IRQ sentinels and require negative controls for the command list,
issue clock, destination and flag preservation. Then complete the D2
package comparison and review reset, option and side-set coverage.

## 21:06 UTC. Published reader accepted

The standalone reader reproduced all counts and rejected all four
semantic faults. A second run also checks every unused record-padding
byte is zero before comparing trials byte for byte. It produced the
same counts. The two runs took 0.79 and 1.06 user seconds, 0.11 and
0.32 system seconds, 4.20 and 12.66 elapsed seconds.

## 21:08 UTC. Ranked isolated side-set and WAIT proof

The uncut D2 FF trial stays first. After that, use one low-priority
Yosys process at a time and no layout jobs.

1. Reconstruct side-set directly from raw instructions, reset-free
   arbitrary SM state and configuration. Check all 32 target bits,
   optional enable, clipping, wrap and both output lanes on every
   issue, including stalled attempts and the line coder's second
   half. Check the line coder's two level bits in the overlap
   independently. This closes the previous no-flip precondition.
2. Reconstruct WAIT from raw input pins and IRQ flags. In particular
   use JMP_PIN plus only the two low index bits for source 3 when
   enabled, and verify that V0 suppresses its stall without suppressing
   side-set. Quantify over each SM number and all SM option values.
3. Require witnesses for real consecutive WAIT attempts across a
   transition, optional and clipped cases and a competing side bit
   with opposite data. Mutate real source lines in temporary copies.
   Keep failed and successful solver trials here. This is a one-step
   SM check with witness traces, outside the package proof and the
   separate scheduler and reset obligations.

## 21:16 UTC. D2 FF package complete

The pair took 792.41 user and 19.32 system CPU seconds, 158m59s
elapsed. During the run an optional process-I/O progress query was
unavailable. Completion and the output files remained observable.
The altered input reproduced the C2 output digest and the 23,344
first change. Both D2 captures and their two input files are
byte-identical to the corresponding C2 files. The separate command
reader checked 99 legal SPI commands on each trace, both enable
responses, and the handoff values 0f/33 and 0f/c9. The [wire
review](wire-d2.json) checked all 30,132 clocks, with 6,788 OE and
106 MISO differences. All eight false predictions were caught.
The wire review took 1.98 user and 0.50 system seconds, 18.55 seconds
elapsed. The two uncut behavioral latch repeats remain deferred.

## 21:19 UTC. First side-query result and cost

The D2 FF comparison is complete. The direct E1 SM0 proof imported
1,279 cells and 55,015 variables with no initial-state constraints.
The unrestricted assertion passed. Reading and proving one copy took
roughly 12 CPU seconds under contention. Detailed witnesses cost more
than expected. To reduce repeated elaboration, keep the unedited RTL
proof on all eight instances, retain all witness sequences on SM0
of each variant, and use a separate single E1 SM0 copy for nine
selectable one-branch edits. Prove this extra copy correct with
damage disabled before requiring each single edit to fail. An early
proposed level fault merely ORed a zero main bit into an already high
side bit. Replace it with loss of the high side value on that overlap
before any control run.

## 21:25 UTC. E1 SM0 and all eleven witnesses

The first job passed the unconstrained property. All seven one-frame
witnesses were present, including V0 off and on, wrapped clipping
and an inactive optional field. The four reset sequences gave the
intended paired WAIT attempts, both for disabled forced slots and
for side-set overlapping Manchester. It took 58.90 user and 4.16
system seconds, 535.55 elapsed seconds. Reuse this completed job
after requiring an exact match of generated Verilog and solver
commands plus a fresh verdict and witness review. Run the remaining
jobs one at a time. Fingerprint both hardware and queries because
the parameter numbers live in the latter.

## 21:55 UTC. Review after the environment refresh

The serial side proof finished during the refresh. All eight original
instances and the disabled-fault control passed. Both SM0 instances
produced eleven activity traces each. Each of the nine enabled edits
failed the check. The original session no longer exposes aggregate
CPU time after the pilot. Verify the completed artifacts against
the exact case and proof text. Prioritize the new [IRQ WAIT
observations and program survey](irqwait/attempts.md).

## 22:11 UTC. Receipt verified

Resuming from the completed side jobs regenerated side.json
byte-for-byte. The resume check validates generated hardware, solver
commands, verdicts and witnesses. No proof job needed to run again.
The original D3Y predictions and measured samples are compared
[separately](irqwait/comparison.tsv).
