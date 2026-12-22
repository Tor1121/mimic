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
