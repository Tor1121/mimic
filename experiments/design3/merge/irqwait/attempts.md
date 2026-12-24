# IRQ WAIT and a shared pin

## 21:55 UTC. Ranked plan before building

1. Keep the earlier D3Y predictions intact and compare the archived
   24 level and direction readings to all four timing hypotheses.
   Distinguish what the Pico snapshots prove from inferred clock timing.
2. Run the same two unattended programs on main, candidate-A, C2,
   D2 and E1, with measured mode both off and on where available.
   Observe the shared pin on every clock and use an independent
   diagnostic pass to check the two PCs and internal flag. Include
   WAIT 1 IRQ, plain IRQ SET and wrong-prediction controls. Check
   the machine-code words with the SDK assembler. No RTL change.
3. Survey official example sources, repository sources and practical
   generated-program inventories. Start from assembled words to catch
   labels, aliases, optional side bits and raw encodings. Then inspect
   actual pin ownership and simultaneous operation in each candidate.
   Record exclusions and uncertainty instead of treating an incomplete
   inventory as proof of absence.

## 21:57 UTC. Capture compared, full inventory requested

An initial shell inventory used incorrectly escaped parentheses and
did not run. The corrected search found the pinned SDK 2.3.1 example
subtree and the local assembly sources. The SDK assembler produced
a442 e000 c044 0003 d824 0005 for the shared six words. The archived
D3Y first 24 readings agreed with the existing retire-on-issue
prediction. The old phase.json still regenerates unchanged. Next
check the full pinned public archive, including files outside the
locally installed subtree. No checkout or running downloaded code.

## 22:00 UTC. All eight replay configurations match

Both official archives at the requested SDK 2.3.1 revisions were
available as source tarballs. An unbounded mixed-language search
also reported very long generated lines, so the next inventory
will limit each result to file, line and relevant opcode or label.
The first RTL run passed all eight configurations, 87 clocks in
the short driven tape and 3,027 in the control and state checks.
Every corrupted expectation failed at record 60. The baseline
setup wrote zero to the new option register even on old cores.
Remove that write in the baseline, retaining the same three idle
clocks. Then the baseline launches with no access to new controls.

## 22:01–22:04 UTC. Baseline and source review

The rerun without a COMPAT write in the baseline passed in all
eight configurations. The same negative checks failed at the same
clock. Preserve this rerun in demo.json. The full archive search
found two extra .pio files outside the installed examples subtree,
five in the SDK and 130 repository .pio files excluding this
experiment. A recursive filesystem scan includes eight held-out
sources under a directory named runs which a default ignore-based
search skipped. Keep them in scope. The first batch assembly
command assigned PYTHONPATH directly before the shell keyword
time, invoking a missing executable instead. Exporting the variable
separately fixes the invocation.

## 22:06 UTC. Assembly scanner

First SDK assembly batch without fallback covered all 26 complete
example files, all five SDK files, 124 of 130 repository files and
11 local assembler fixtures. Six held-out sources require a version
1 default to accept JMPPIN or MOV PINDIRS. One SDK syntax fixture
uses neighbouring PIO blocks unsupported by the local assembler.
Use the SDK output as primary and request version 1 only after the
corresponding version diagnostic. Verify both assemblers on every
input the local assembler accepts. Add controls for optional side
zero, disabled side, relative addressing, raw word, label,
aliases for plain SET and WAIT 1 IRQ. Also scan literal generated
board images, embedded Python strings and lexical leads in docs.

## 22:07 UTC. First integrated survey

The decoder controls passed. The SDK JSON uses an explicit null
for no side-set. Treat null as zero width and rerun. After the
static inventories, check actual instruction-memory and forced-word
writes in already published program tapes. Count store literal hits
separately since their data can be instructions or packet contents.
This takes a read of the existing captures and no new simulation.

## 22:09 UTC. Version 1 fixture

The next run stopped on two SDK syntax-test outputs wider than
16 bits. The printed instructions are WAIT GPIO 40 and WAIT GPIO
47. Handle only those exact marked values in that specific fixture,
count them separately and fail on any other extension. Both retain
the WAIT opcode. Extend lexical review to embedded host sections
of .pio files and literal binary words.

## 22:10 UTC. Program upload inspection

The 18 digest-checked replay inputs contain 5,378,228 records.
There are no IRQ WAIT words in the 2,016 direct IMEM writes or
340 forced writes. Each of three boot host tapes has one c026 and
15 c024 store writes. Check their actual store addresses, selected
side-set widths, enable control and lane bases at launch. This will
distinguish instructions from incidental payload hits.

## 22:13 UTC. Inventories complete, bounded generator check

The integrated assembly and text review succeeded on the third
run. The SDK and local assembler agreed on all 130 repository sources
and all 26 official example sources. Out of 6,625 repository words
there are 10 IRQ WAITs, two active, both in the same held-out image.
The transmitter tests use separate simulations or sequential reuse
of SM0. The launch and location check passed for all boot store hits.
A matching decimal constant in a timing table is a clock count and
a matching formal SPI cover word is host data. Both are outside
the application image counts.

As a final check, inspect the 300 archived board programs and the
20 default lockstep setups. Count accidental simultaneous mappings
separately from intentional applications. Keep this bounded to
generated setup images without further simulator work. A shared
mapping in arbitrary words alone cannot show both words execute.

## 22:15 UTC. A qualification from generated stress code

The first setup census treated all bus rows as triples. The read
spacers are pairs. Filter them out when extracting the program and
configuration and retain them when replaying. At seed 13 SM3 PC 3
has c035 with mandatory side-set on level 15. Other machines' OUT
windows cover that level. The generated setup contains reserved
words too. This is a real mapping in a stress test, separate from
an application.

First inspect execution with the real host sequence at the default
4,000 cycles. Verify whether any previous seed's retained store
contents can feed that seed. Then use an external passive RTL
observer on main's unchanged lockstep shell to check actual issues,
writer masks and overlaps. Include a positive competition control.
Check the package output mapping directly in the top module.

## 22:21 UTC. Seed history and package interpretation

The first model-only probe started the seed from a zero store. It
found c035 at PC 3 on 78 clocks, of which only 35 wrote level 15.
The host had changed the side controls. This was provisional since
two page swaps and stream traffic read the store in this seed.
Recreate the three words left by the wide-transfer test and run the
model's seed 1 through 12 setup and default host traffic across
resets. The resulting memory has 11 nonzero entries. Supply this
image before reset to the independent observer for seed 13. Its
positive peer conflict uses the same c035 on SM3 while SM0 writes
high at tick 5. The top module maps level 15 to dedicated output 7
after the invert override. The eight bidirectional output enables
do not include bit 15.

## 22:27 UTC. Seed 13 execution checked

The original main RTL and the model agreed on the sampled signals
on every one of the 473 setup and 4,000 traffic clocks, plus 34
setup and 12 traffic clocks in the conflict control. There were
78 evaluations, 35 active level writes including 30 repetitions,
34 optional-disabled cases and nine zero-width cases. At 797 only
SM1 wrote low. No simultaneous level-15 request among the 35.
The intentional control found both writers on exactly tick 5.
The separate compile and observer command used 71.78 user and
3.69 system seconds over 482.47 seconds elapsed under contention.
Its retained memory came from the earlier model pass. The command
in SURVEY.md does both stages in a single run. Keep application
and randomized-test conclusions separate.

## 22:28 UTC. Final receipt audit

A second software reconstruction of all 4,473 observed rows gave
the same SHA-256 as the main RTL observer. Flipping each of nine
fields in turn on cycle 797 changed that digest. On that cycle
SM3 has one optional side field bit, direction selected and no data
bits. The sole level-15 request is low. The invert override turns
the low latch into a high output. The saved comparisons and four
JSON receipts match their generated files. Local links, Python
syntax, the exact six-word source excerpt and counts passed.
