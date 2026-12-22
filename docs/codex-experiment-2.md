# A second design experiment at 48 MHz

**[Candidate A](#candidate-a-results) cleared all five checks on
the pinned design.** Use the [staging commands](../experiments/design2/candidate_a/README.md)
to build it. The branch and tag keep the control at the top level.
The [newer core job on main](#what-did-the-later-checks-on-main-find)
needs a separate verification step.

The single-feature trials add **one feature to the same chip** at
commit `e8f5b9d`. I measured the cost of each change alone, then
routed the combination separately. The reference chip stays frozen.

The [first notebook](codex-experiment.md) explains the routing repair and
the short hold margins. The limits studied here come from the
[program survey](../experiments/design2/README.md#scope). The [build
instructions](../experiments/design2/README.md) describe how to try one
change and inspect its Verilog, model and tests.

## What passed at 48 MHz

**Two changes cleared the original timing margins together.** Two machines
can recognize different masked addresses on the same clock. The
chip can also receive a 10 Mbit/s Ethernet frame at the clock rate
used for digital full-speed USB. Both settings are off after reset.
The other hardware trials remain outside the candidate.

**Choose 47% with the extra hold pass.** This gives +0.974731 ns
slow setup and +0.330563 ns fast hold. All three
[finished layouts](#measured-cost-of-the-extra-hold-margin) clear
+0.50 ns setup and +0.30 ns hold. The weakest gives +0.762844 ns
and +0.302820 ns, both at 48%. These are local builds. Follow
[the two passes](../experiments/design2/reserve/README.md#routing-the-two-feature-candidate-with-the-same-hold-target)
to reproduce them.

The [ordinary combined build](#the-same-two-features-at-three-densities) gives
at least **+0.836076 ns setup** and **+0.179285 ns hold** at 48 MHz.
All three layouts passed the physical and routed pin checks.
The original minimum was +0.15 ns fast hold. None of those first
routes meets the new hold target. The [second pass](#more-hold-margin-on-the-two-feature-chip)
builds on the [extra margin from the frozen chip](#more-hold-margin-on-the-frozen-chip).

The [fault campaign](#can-a-mistake-in-either-new-feature-escape-the-checks)
now accounts for every single edit offered on changed hardware lines.
The [startup check](#the-first-ethernet-sample-after-reset) traced an
unknown receive bit to an open simulator input.

The [software replay](#does-the-pinned-candidate-still-run-all-the-programs)
at `e25d5a3` gave **2,943 passes**, 32 expected failures and no skips
with the candidate patch applied. Both circuits matched the same
108,685,732 clocks of the original tests. The candidate matched
another 728,744 clocks in the new tests. Both circuits also
matched [all 733 held-out cases](#the-three-held-out-rounds-on-one-recording)
at `c4a2562`. Their source and test files are unchanged.

The separate board staging commit `33cdce2` has the same hardware.
GDS run `50691903293`, attempt 2, reproduced the ordinary 40% route.
Its software replay matched all 109,331,452 clocks in 7,238 chip
instances. There were 2,922 passes, 32 expected failures and **one
failure**. The unchanged test of the build of record requires the
frozen source tree. That check still blocks a fully green result
when the new source is checked in.

**What I did not check.** That GDS run used the earlier hold setting.
The default build and the chip on `main` are unchanged. I did not
test a physical board or pad timing.

### Which change helps my program?

Only the first two rows are in the combined candidate. The other
four are **not adopted**. For those four rows, the last column shows
how a program can do part of the job without the new hardware.

| Hardware trial | New registers | What a program can do |
| --- | --- | --- |
| [Second address match](#a-second-address-comparison) | `PIN_MATCH_B` at `0x67` | Answer either of two masked addresses on the same clock |
| [Ethernet at 48 MHz](#receiving-10base-t-at-the-usb-clock-rate) | `MRX_CLOCK` at `0x69` | [Switch protocols](#can-the-clock-keep-running-when-the-protocol-changes) without resetting the chip or changing its clock |
| [Second CRC](#two-live-crcs) | `CRC_ROUTE` and `CRC_AUX` at `0x63–0x64` | With no extra CRC hardware, [check two Modbus requests](#two-complete-modbus-receivers-using-the-original-chip) using three machines |
| [Fifth machine](#a-fifth-machine) | `FIFTH` at `0x68` and machine registers at `0x70–0x7F` | With one machine, [send 15 serial messages](#how-many-uarts-fit-on-one-machine) at a shared rate and start time |
| [Twice the storage](#two-frame-buffers) | `STORE_BANK` at `0x66` | In the original space, [send and receive a full frame at once](#two-full-frames-at-once-in-the-existing-store) if the reply is ready in advance |
| [Eight short receives](#eight-narrow-receives) | `PACK_RX` at `0x65` | With the original queues, [exchange 20 bytes each way over SPI](#one-spi-target-can-exchange-20-bytes-each-way) in one burst |

**What I did not check.** These programs use the machines in
different ways. I did not run all six examples at the same time.

## Reading the results

A clock at 48 MHz lasts 20.833333 ns. Positive setup slack means the data
arrives in time for the next clock. Positive hold slack means the old data
stays valid long enough after the current clock. Both have to pass. A
single change smaller than 0.5 ns gives little evidence of a speed gain.
A negative margin still fails.

The placement columns give the requested density and the density OpenROAD
used at the start. It can raise a request that is too low. The cell count
and area exclude the memory macro. Wire is the length after detailed
routing. Setup is at 1.08 V and 125 °C, hold at 1.32 V and −40 °C.
The PDK supplies the SRAM's fast timing model at −55 °C. Both
memory sizes use that model in the −40 °C check.
The grid column counts power-grid errors after the stripes have been
connected to the memory. The last two columns give the largest estimated
voltage drops on power and ground at 1.20 V and 25 °C. The flow uses its
default supply locations. Board wiring and activity on a particular bus
can change the voltage drop.

The capacitance column counts loads above the maximum allowed by
the library. The [extra check for loads below the minimum](#do-the-extra-load-checks-flag-any-connected-signals)
shows the counts for unused outputs and the unused enable input.

## Frozen chip

The smallest margin is **29.1 ps of hold**. All three routes meet timing.
The memory is one 1,024 × 16 SRAM of 79,673.7 µm².

| Request | Start | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Grid | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [40%](../experiments/design2/results/base-40.json) | 46% | 41,224 | 602,818 | 2,993,470 | +0.8336 | +0.1771 | 0 | 0.297 | 0.154 |
| [47%](../experiments/design2/results/base-47.json) | 47% | 41,260 | 603,275 | 3,016,117 | +0.6223 | +0.0363 | 0 | 0.259 | 0.214 |
| [48%](../experiments/design2/results/base-48.json) | 48% | 41,325 | 600,770 | 3,020,752 | +0.6381 | +0.0291 | 0 | 0.270 | 0.205 |

I checked the archived builds against every file in the frozen source
directory. I restored the inputs to the IR step by SHA-256 and reran that
step on all three routes. The 40% result reproduced the original report.
Both nets are connected on each route. The independent geometry check
found 22 supply stripes on the columns of the SRAM on every route.
All three have zero routing errors, antenna violations, critical
disconnected pins and violations
of slew, capacitance or fanout. The unused enable input is still open.

The [original complete build](codex-experiment.md) at 40% passed
precheck and LVS. Magic marked 115,239 boxes inside the SRAM and zero
outside. The memory exception requires a separate check of the actual
supply shapes. It does not excuse an error elsewhere.

**What I did not check.** I reused the existing placements and routes for
the control. I did not repeat their synthesis or run new silicon tests.

## More hold margin on the frozen chip

**All three routes now give at least +0.311 ns of fast hold and
+0.613 ns of slow setup at 48 MHz.** The hold target was +0.300 ns.
The largest cost was 0.79% more cell area and 0.16% more wire. The
largest setup loss was 0.0083 ns, too small to infer a speed change.
The final rows are the first two under [the first routing
trial](#what-changed-after-routing) and the last one under
[the fanout repair](#split-the-overloaded-signal).

The quoted +0.177 ns belongs to the 40% request. The other two start much closer
to zero. The comparison uses `main` at `9c0d8b7`. Its `src` tree
`63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb` matches the frozen chip
above. The clock, the register map and all files under `src/` stay
the same. This trial includes none of the new features.

### Selecting paths below 0.330 ns

A short path can change its data too soon after a clock edge.
I added a [layout step](../experiments/design2/reserve/README.md)
that puts a delay in front of the inputs at risk. The first layout
uses the normal 0.30 ns placement and 0.25 ns global routing hold
settings. The new step reads the delays after routing that placement.
It selects paths below 0.330 ns to leave room for changes in wire
length. It also reads the slow setup report to protect the longer paths.

| Request | Start | Pins below 0.300 ns | Selected pins | Branches | Delay cells and buffers placed |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 46% | 52 | 126 | 95 | 95 |
| 47% | 47% | 187 | 246 | 153 | 175 |
| 48% | 48% | 524 | 618 | 249 | 306 |

Each report covered 2,000 endpoints. Several loads on one signal can
share a delay. The shortest paths need two cells in series. At 48%,
two pins with little setup time left share one small buffer. I checked
the hashes of the seven layout inputs for each restart against its own
timing run. The first launch stopped before placement because the run
directory was absent. Creating it fixed that. The placement check then
passed at all three densities.

### What changed after routing

**Two placements reached +0.300 ns. The 48% request missed it
at two reset inputs and had one fanout violation.** All three
still meet the clock. This first rule fails the stricter hold target.

| Request | Start | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Grid | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [40%](../experiments/design2/reserve/results/guard330-40.json) | 46% | 41,319 | 604,206 | 2,995,214 | +0.833399 | +0.311212 | 0 | 0.297 | 0.154 |
| [47%](../experiments/design2/reserve/results/guard330-47.json) | 47% | 41,435 | 605,948 | 3,018,329 | +0.613985 | +0.317381 | 0 | 0.259 | 0.214 |
| [48%](../experiments/design2/reserve/results/guard330-48.json) | 48% | 41,638 | 605,483 | 3,025,505 | +0.632321 | +0.261868 | 0 | 0.268 | 0.204 |

Each change below is relative to the frozen route at the same density.
The setup differences are too small to call a change of speed.

| Request | Change in cells | Change in area (µm²) | Change in wire (µm) | Change in setup (ns) | Change in hold (ns) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | +95 | +1,388 | +1,744 | -0.000179 | +0.134077 |
| 47% | +175 | +2,673 | +2,212 | -0.008319 | +0.281044 |
| 48% | +313 | +4,713 | +4,753 | -0.005755 | +0.232786 |

I compared every original logic cell and the memory before and after
placement of the delays. Their types, positions and orientations
matched in all three cases. Tracing the connections through the new
cells led back to the original signal at every pin. I also ran the
[grid check again](../experiments/design2/reserve/README.md#checking-the-finished-grid-from-scratch)
on each final database with the old counts cleared. Both rails
connected, the reports were empty and all 22 supply stripes lined up.

At 48% the worst reset input started at +0.347979 ns. When some
loads began sharing a delay, an upstream buffer went from seven
loads to four. The other branches got faster. This input finished
at +0.261868 ns. Another went from +0.339951 to +0.296378 ns.
Neither was in the original selection.

The router found four antenna violations and cleared them by adding
seven diodes. Four went on the same signal. Its driver already had
six loads and the limit was eight. All three timing corners report
that one fanout failure. The diodes count in the 313 extra cells.
No route had any remaining antenna, routing, slew or capacitance
violations or any critical open pin. The unused enable stays open.

I also counted how many inputs each threshold would select in the
original fast reports. These are counts only. I routed the 0.330 ns
column above.

| Request | 0.300 ns | 0.320 ns | 0.330 ns | 0.340 ns | 0.350 ns | 0.360 ns | 0.380 ns | 0.400 ns |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 52 | 99 | 126 | 168 | 226 | 272 | 382 | 508 |
| 47% | 187 | 227 | 246 | 285 | 316 | 368 | 447 | 541 |
| 48% | 524 | 585 | 618 | 658 | 713 | 756 | 846 | 952 |

**What I did not check.** These measurements go through extraction,
timing and supply analysis. I did not take the failing 48% route
through GDS. The power estimates use the flow's default supply
locations. I did not measure a board.

### Give reset branches more room

**Hold passed at all three densities. One fanout error still rules
out this version.** The [next rule](../experiments/design2/reserve/choose.py)
allows for reset paths speeding up by as much as 0.100 ns. It selects
reset pins below 0.400 ns and uses longer delays for some of them.
The other pins still use 0.330 ns.

At 40% and 47% the full list of pins and delays stayed byte for byte
the same. So did the seven inputs, the configuration and the routing
script. Their costs and results are the two rows above. I did not
route those identical jobs again. At 48% three more reset pins got a
delay. Eleven moved to a longer one. That made 621 pins on 251 branches.

| Request | Start | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Grid | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [48%](../experiments/design2/reserve/results/reset400-48.json) | 48% | 41,640 | 605,516 | 3,025,564 | +0.632442 | +0.308418 | 0 | 0.268 | 0.204 |

| Request | Change in cells | Change in area (µm²) | Change in wire (µm) | Change in setup (ns) | Change in hold (ns) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 48% | +315 | +4,746 | +4,812 | -0.005635 | +0.279337 |

The shortest path now ends on a data input. All 41,224 original
placements matched. The grid and stripe checks passed. The same
four diodes still brought one driver's load count to ten.

**What I did not check.** I stopped this 48% version after timing,
IR drop and the independent grid check. It has no GDS or pin test
result. No electrical limit was relaxed.

### Split the overloaded signal

**The 48% route now passes the hold target and the fanout check.**
Only this placement needed a retry. The first two placements still
use the same routing results.

The [retry](../experiments/design2/reserve/retry.py) reads the reports
at all three corners. It checks that extra diodes explain the failure,
then returns to the original placement. It puts the four most distant
loads behind one small buffer. That leaves room for four diodes on
either branch. A first dry run misread the placement status as a
coordinate. I fixed the reader before routing.

| Request | Start | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Grid | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [48%](../experiments/design2/reserve/results/split-48.json) | 48% | 41,636 | 605,498 | 3,025,521 | +0.634982 | +0.317873 | 0 | 0.268 | 0.204 |

| Request | Change in cells | Change in area (µm²) | Change in wire (µm) | Change in setup (ns) | Change in hold (ns) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 48% | +311 | +4,728 | +4,769 | -0.003094 | +0.288791 |

The driver now feeds two loads and the buffer. The buffer feeds the
other four loads. The router needed no diode on either branch and
added two elsewhere. I checked that all 41,224 original cells stayed
in place. The 625 selected pins share 252 branches. Of these, 57
need two delay cells in series. The final route has zero timing,
slew, capacitance, fanout, antenna and routing violations. Both supplies
passed a fresh connectivity check and all 22 stripes reach the SRAM.

**What I did not check.** I did not apply the split to placements
with no fanout error, or retry the two discarded routes through GDS.

### Final cost on the frozen chip

**The higher hold margin passed the complete build at all three
densities.** The changes below compare each repair with its own
original route. The area excludes the unchanged memory. The other
tables above include every retry and the supply estimates.

| Request | Setup (ns) | Hold (ns) | Setup change (ns) | Extra area (µm²) | Extra wire (µm) | Boxes inside SRAM |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | +0.833399 | +0.311212 | -0.000179 | +1,388 | +1,744 | 115,239 |
| 47% | +0.613985 | +0.317381 | -0.008319 | +2,673 | +2,212 | 115,243 |
| 48% | +0.634982 | +0.317873 | -0.003094 | +4,728 | +4,769 | 115,232 |

For each GDS build I restored the 14 outputs of the supply analysis
by hash. The layout, constraints, netlist and all timing numbers
matched when the flow resumed. Each placement passed all ten prechecks,
layout versus schematic, both equivalence checks, the check of 2,931
latches and the same 58 routed pin tests. A separate test caught a
planted logic error in each netlist.

The last column counts the known layout markers inside the memory.
There were zero outside it and zero overlaps. I checked all 22 stripes
on the memory and reran the connectivity check on the final database.
The unused enable is still open. The timing audit found 14, 11
and 23 unused clock outputs respectively. No other driver
was missing wire delay.

**What I did not check.** I did not rebuild the first placement or
combine this extra hold step with new hardware. The default layout
has not changed. The voltage drops are estimates, and the pin tests
do not include package or board delays.

## What the programs see

Every model agreed with the Pico emulator (rp2040js 1.4.4) on 10,000
random cases, 3,400 cases from the official examples and 3,000 from the
other collection. Each trial compared 2,303,768 instructions in all.
All 63 extra assembler tests passed for each trial. This comparison
covers the Pico instructions shared by both systems. The new features
have separate tests against the Verilog.

Linux received the same replies from all five models and the control.
Each returned 5 of 5 pings, another 5 of 5 with IPv6 enabled, 4 of 4
with the host behind SPI and 5 of 5 UDP datagrams.

In the first run, with the machine busy routing, the control and the
CRC trial each answered pings 1, 3 and 5. A reply took longer than the
one second between requests. For the comparison above I used the
test's `--interval` option. Linux waited seven seconds between requests
and 24 seconds for the SPI test. This changes when Linux sends packets.
The chip's programs and clock settings are unchanged.

**What I did not check.** The Pico emulator has no model of these new
registers. The comparison uses the project's existing exclusions and
emulator corrections. The Linux tests use simulated wires. They give
no measure of the chip's throughput.

## What stays the same on the old register map

All five trials passed a [proof](../experiments/design2/prove_legacy.py)
that compares every output and the next value of all 5,380 shared
state bits. After a clock in reset, the host can put any address from
`0x00` to `0x62` on the bus. Pad inputs, write data and the data from
the old 16 bits of memory are free. The fifth machine's divider can
run. It still cannot move an old queue or drive a pin.

| Trial | Extra state bits in the core model | Bits proved to keep their reset values |
| --- | ---: | ---: |
| Two live CRCs | 240 | 7 |
| Eight narrow receives | 4 | 4 |
| Fifth machine | 1,163 | 33 |
| Second comparison | 33 | 33 |
| Two frame buffers | 5 | 5 |

The counts exclude the memory macro. The last trial also has 16,384
extra bits inside the SRAM. The proof checks the commands sent to the
macro and that the upper write mask stays zero.

The first proof for the fifth machine left its five fault flags and
its instruction mask bit free. That allowed the host to read a one
in an old register where it should see zero. I added those six bits
to the list that must start and stay at zero. The proof now checks
both facts. The hardware is unchanged.

As a check on the proof, writing 1 to each trial's new control address
had to break the comparison. All five did, with undefined values
filled with zeros and again with ones. The [instructions](../experiments/design2/README.md#proving-compatibility-on-the-old-register-map)
give the assumptions and the command.

**What I did not check.** This proof covers the flip-flop core. It
does not cover the SPI wrapper, latch timing, the inside of the SRAM,
access to formerly unused addresses above `0x62` or what happens after
a host turns on the new feature.

## Software replay

**All five trials matched the original 99,519,038 clocks.** I recorded
the clocks from the frozen model once and replayed that same input on
each trial's Verilog. The replay checks which pins the chip drives and their levels on
every clock, plus the reply to each host read.

I also ran the software with each trial's own model beside its Verilog.
All 2,457 original cases kept their names, chip counts and clock counts.
There were 2,425 passes and the same 32 expected failures. The
[records](../experiments/design2/software.json) include a digest of the
input streams and the test lists. The new tests all passed.

| Feature | New cases | Simulated chips | Extra clocks |
| --- | ---: | ---: | ---: |
| Two live CRCs | 28 | 28 | 20,361 |
| Eight narrow receives | 12 | 12 | 4,298 |
| Fifth machine | 8 | 8 | 293,495 |
| Second comparison | 5 | 5 | 3,293 |
| Two frame buffers | 7 | 7 | 670,745 |

The control and queue runs each skipped the test of the replay checker
itself. It looks for the simulator at a fixed path. I put a link there
to the same binary and ran that test separately on both. It passed
and contributed no clocks to the counts above.

**What I did not check.** The recorder skips 43 models that the tests
deliberately make different from the chip. The 32 known failures
in the open-drain tests remain.

## Held-out replay

**Zero clock differences on all five trials.** The three rounds
used programs chosen independently of this experiment.
The [records](../experiments/design2/heldout.json) cover 733 cases
and 128,455,369 clocks for each trial. I ran them with each new
model beside its Verilog, then fed all five simulators the same
recording from the frozen model.

| Rounds | Cases | Simulated chips | Clocks | Clock differences |
| --- | ---: | ---: | ---: | ---: |
| First and second | 543 | 693 | 72,834,421 | 0 |
| Third | 190 | 223 | 55,620,948 | 0 |

The system decoder library lacked the infrared decoder. I used
the version pinned for the held-out tests and included all five
slow 40 MHz cases in the first row. The [replay check](../experiments/design2/compare_replay.py)
requires every original case and those five.

**What I did not check.** The six known [decoder failures](held-out-3.md)
remain. The decoder reads a different caliper format in three cases
and stays in four-wire mode for three compact JTAG cases. I did not
connect physical peers.

## Whole-chip tests

**All five trials passed the 58 original tests through the pins.**
Each passed its new pin test as well. Seven more checks on each chip
covered simultaneous traffic, waits and a full Ethernet frame.
The [test counts](../experiments/design2/checks.json) identify the
source tree and the new test for each trial.

The wider store also passed 16 pin tests with the PDK's 32-bit SRAM
model. These include the check that writing one bank leaves the same
address in the other bank alone.

For each trial I ran the FPGA board wrapper in simulation.
All six tests at 24 MHz and all three at 48 MHz passed.
I also checked how well replay detects a fault. With the
watchdog counting by two, 34 of the 35 SPI target tests caught the
error on each trial. All 35 passed on each unmodified trial.

**What I did not check.** These are simulations of the Verilog.
I did not program an FPGA or measure a physical SRAM. The layout
results below give separate checks of routed netlists.

## Registers and clocks

The model and Verilog agreed on every trial with both flip-flops and
the PDK's latch cells. For each choice of storage, the 15 regular
lockstep tests passed, including 109,379 random clocks from 20 seeds.
The 36 checks of pin timing, simultaneous operations, waits and the
host bus passed too. Each trial also passed its own new lockstep test.

All five `make formal` runs returned success. Each log has 46 passing
SymbiYosys tasks and three expected counterexamples. The two boundary
checks ask for guarantees the Manchester receiver and machine control
do not give. The last comparison deliberately plants a fault at line
263 of the store. The checker has to find it.

**What I did not check.** These simulations use the model of each
cell's logic. They do not measure a latch's timing margin or the
voltage on a physical pin.

## Program deadlines and faults

All five trials passed the same 11 proofs and coverage checks on the
shipped I²C, 1-Wire, SPI, USB and CAN programs. For example, the
CAN checks include when a receiver must start and stop driving the
acknowledgement bit. The [program checks](../verif/formal/programs/run.py)
also try 11 changes that should break a deadline or reply. They caught
all 11 on each trial.

The two fault reviews in [verif/mutation/unnoticed](../verif/mutation/unnoticed)
passed all 19 checks on every trial. The five tests of the fault tool
and all 24 layout-tool tests passed on each one too.

**What I did not check.** These are the existing proofs with their
original assumptions. They do not prove every possible program or
cover every fault in the added logic.

## Two live CRCs

**Not adopted.** Both checks work at once in simulation. Both distinct
routes missed 48 MHz. The normal build stopped in the repair step
on all three requests. Even the smaller setup miss was 2.95 ns.

These are **diagnostic** measurements of the first routed layout.
The 40% request rose to 47%. Both requests ran placement, clock
distribution and detailed routing separately. All five routing inputs
matched byte for byte. Both reported the same timing, area, wire length
and violations. The tool had already deleted the 40% temporary route,
so I used the saved 47% database for its power check. I repeated
extraction and IR analysis at each setting. All 17 measured fields
matched each build's own saved report.

| Request | Start | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Grid | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [40%](../experiments/design2/results/crc-40.json) | 47% | 42,446 | 620,234 | 3,222,124 | -3.9884 | -0.0624 | 0 | 0.259 | 0.175 |
| [47%](../experiments/design2/results/crc-47.json) | 47% | 42,446 | 620,234 | 3,222,124 | -3.9884 | -0.0624 | 0 | 0.259 | 0.175 |
| [48%](../experiments/design2/results/crc-48.json) | 48% | 42,471 | 619,955 | 3,190,714 | -2.9473 | -0.1794 | 0 | 0.193 | 0.204 |

At the 40% request the first route used 1,222 more cells, 17,416 µm²
more cell area and 228,654 µm more wire than the finished control.
All three had connected rails and 22 stripes on the SRAM columns.
Each had zero routing, antenna and critical disconnected-pin errors.

The two 47% starts had 110 setup and 12 hold failures. The slowest
path ran from the CRC profile selector to bit 16 of the result.
Seven short paths ended at flip-flops and five at SRAM inputs.
The repair can add delay to a flip-flop data input. It stops at the
first failing input it cannot handle. There were also 15 slew and
two fanout violations.

At 48%, the slowest path ran from the second CRC's profile selector
to bit 25 of the first result. There were 84 setup and 285 hold
failures. Of the latter, 255 ended at flip-flop data inputs, 14 at
the SRAM and 16 at queue clock enables. There were 13 slew violations,
one capacitance violation and one fanout violation.

Both distinct netlists passed the check of 3,129 latches, both
equivalence checks and the new SPI pin test. The equivalence checker
also caught the deliberately corrupted netlist in both cases. Gate
simulation here uses cell logic without wire delays.

The same serial link can check an incoming frame while generating the
check bits of an outgoing one. In [`crc`](../experiments/design2/crc.patch)
(`97ba783`) both machines run the shipped CRC program. They transfer the
bytes of `123456789` and the CRC-16/USB check bytes `C8 B4`. The receiver
accepts the clean frame and rejects each of four single-bit errors.
CRC-16/USB names the calculation here. This is a digital test.

Write a machine mask to `CRC_ROUTE` at `0x63`. A set bit assigns that
machine's control writes on virtual pins 24–26 to the second unit. At
reset the mask is zero. Both units must be idle and no machine may
write the enable pin on that clock. Each unit has its own owner,
accumulator and choice between the two programmed profiles. Programming
a profile changes it for both. The original result pins are 24 and 25,
the new ones 28 and 29. Read the second unit's three controls in
`CRC_ROUTE[18:16]` and its saved result in `CRC_AUX` at `0x64`.

The pin test (`54b8b6f`) loads two different 32-bit words over SPI.
The two outputs start together. The test samples the bits and compares
each remainder with a separate calculation, using seeds 0 and 65,535.
Host cleanup now releases both owners (`acb6965`).

**What I did not check.** With repair stopped there was no final GDS,
precheck, LVS or full routed pin suite. I did not test a USB transceiver
or simultaneous traffic on two physical links.

### Trying to fix the short CRC paths

The [delay trial](../experiments/design2/timing/delay.patch) lets the
repair finish selecting wires. For a short path to the memory it looks
for a delay cell that drives just that one address or data input. It
adds delay at the cell's input. The memory and its pin connections stay
the same. For a late clock on a FIFO word, the repair can delay the
signal that enables a write. It cannot select the clock itself.

I tried the four new tests on the old repair first. All four caught
the missing cases. All 28 layout tests passed with the change. On the
first CRC route the tool found all 12 failing endpoints and seven others
with less than 20 ps to spare. They use 15 wires. At 48% it found all
285 failures and 71 other short paths on 146 wires.

**What I did not check.** These counts test the choice of inputs.
They do not tell us the timing after adding and routing the delays.

### After the first CRC repair

**Hold passed. Setup still missed by 1.36 ns.** I restored the first
route for the 40% request, checked the five input files and repeated
extraction. All 17 measurements matched. The build's own repair code
then chose and changed the wires. I checked the connections of 42,447
cells, including the SRAM, against the input netlist. Of the 23 added
buffers, 15 add delay. The repair also changed 20 drive strengths.

| [40% request, 47% start](../experiments/design2/failed/crc-pins-40.json) | Before | After |
| --- | ---: | ---: |
| Cells | 42,446 | 42,469 |
| Area (µm²) | 620,234 | 620,666 |
| Wire (µm) | 3,222,124 | 3,216,967 |
| Slow setup (ns) | −3.9884 | −1.3589 |
| Fast hold (ns) | −0.0624 | +0.0278 |
| Setup failures | 110 | 69 |
| Hold failures | 12 | 0 |
| Slew, capacitance and fanout violations | 15, 0, 2 | 0, 0, 0 |
| Power-grid errors | 0 | 0 |
| Power and ground drop (mV) | 0.259, 0.175 | 0.259, 0.175 |

All 22 supply stripes still connect. Both routes had zero routing
errors, antenna violations and critical open pins. The register map
did not change.

**What I did not check.** This is a diagnostic reroute. I did not
run this repair through GDS or test the other placement with it.

### Long wires on small gates

Three gates took 1.86, 1.86 and 1.29 ns on the new slowest path. None
has a stronger version in the cell library. Two were missing from
the original list of longest paths. Changing which gates drive the
wires changed which path was slowest.

The [drive trial](../experiments/design2/timing/drive.patch) asks the
timing tool for the slow paths again after choosing stronger cells. If
setup still fails, it looks for gates whose outputs take at least
0.95 ns to change and have no larger cell in the library. It puts a
buffer near the gate so that the buffer drives most of the wire. It
gets the names and positions from the current build. The first trial
picked five more wires, including the outputs of all three slow gates.

All 31 tests of the layout tools passed. I preserved the sizing tool's
call signature after a test caught an incompatible change to it.

**Setup still failed.** The [new diagnostic route](../experiments/design2/failed/crc-drive-40.json)
started from the same files as the first repair. Changes to the drive
strengths and the 15 delays were the same. The five extra buffers
cost 73 µm². The 0.28 ns setup change is too small to claim a gain.

| 40% request, 47% start | First repair | With five more buffers |
| --- | ---: | ---: |
| Cells | 42,469 | 42,474 |
| Area (µm²) | 620,666 | 620,739 |
| Wire (µm) | 3,216,967 | 3,214,958 |
| Slow setup (ns) | −1.3589 | −1.0765 |
| Fast hold (ns) | +0.0278 | +0.0277 |
| Setup failures | 69 | 60 |
| Hold failures | 0 | 0 |
| Power-grid errors | 0 | 0 |
| Power and ground drop (mV) | 0.259, 0.175 | 0.259, 0.174 |

The grid still has 22 stripes on the memory. The second repair also
passed the routing, antenna, critical pin and electrical checks. The
registers stayed the same. Of the 60 failing setup paths, 58 start at
the same selector. Extra buffers cannot remove the chain of gates
that works out how many bits of the register must start at one.

**What I did not check.** I stopped this repair after timing and power
analysis of one placement. I did not try it on the other placement or
run GDS checks on it.

### Checking the CRC on its first clock

The [revised CRC](../experiments/design2/revision/crcseed.patch) checks
all 32 bits at once. A program can still choose a profile and start
the unit with the same instruction. It can read the result or send a
bit on the very next clock. The register map stays the same.

For a start value of all ones, the first one is at the lowest set bit
of the polynomial. To check whether the expected result has this form,
start with a zero just below bit 0. Each bit of the result should equal
the previous bit of the result OR the current bit of the polynomial.
Both inputs are already available at each position. For the send bit
alone, it suffices to know whether the polynomial has any set bit.
The shift register still needs the full starting value. Five steps now
spread the ones by 1, 2, 4, 8 and 16 positions.

The new test tries widths 1 through 32 with the other unit using a
custom seed. The model passed before I changed the RTL. Both storage
versions passed the concurrent CRC lockstep test. A separate
[proof](../experiments/design2/prove_seed.py) compares the two versions
of the unit with every input and initial state free. All outputs and
the next values of all 236 state bits agree with both choices of fill.
The standing CRC proof and cover also passed.

The revised unit (`3029af9`) passed all 60 CRC tests in replay
(24,649 clocks). The proof for old programs passed for both choices
of fill. I stopped the first attempt at that proof to make room for
the router. The second attempt used the result above. Either CRC can
replace the other in the same circuit, so the proof of the surrounding
core can use the simpler one. It checked all 5,380 shared state bits.

The full proof run then stopped. I had named the top bit `high`, so
the fault test could no longer replace bit 31 by bit 30 in the
feedback calculation. I put that bit back in `now[31]` and kept
the separate calculation for it. The unchanged test caught the
wrong bit at step 5. A [new check](../experiments/design2/test_fault_sites.py)
makes sure every trial has exactly one place for each of the twelve
edits. It failed on the first version and passed after the fix.

**What I did not check.** The proof uses flip-flops. The single large
proof did not finish. Neither comparison establishes a speed gain
after routing.

## Eight narrow receives

The SPI target takes eight bytes before the host reads one. On the same
transfer the original queue stalls after four. [`queue`](../experiments/design2/queue.patch)
(`1ebb44a`) keeps all four 32-bit TX slots. The cost is giving up half
of each received word and controlling the writes to each half separately.

Write the four-machine mask to `PACK_RX` at `0x65`, with all other bits
zero. Changing a bit clears **both** queues of that machine. With neither
queue joined, a set bit gives eight 16-bit RX slots. A right shift saves
the upper half and a left shift saves the lower half. Reading repeats
the saved half twice. Joined queues keep their usual widths and depths.
Reset selects ordinary queues.

The new proof compares an eight-slot queue with a shift register.
It leaves pushes, pops, flushes, TX traffic and the choice of half free.
One proof with a variable bit index ran for over 400 CPU seconds without
finishing. Proving each of the 16 bit positions separately finished.
Both full-queue and drain witnesses were reached.

The pin test (`8a8ab2f`) clocks in eight serial bytes with all four
transmit slots full, then reads them over SPI. Clearing a script after
using the host helper restores word queues (`300a4a2`).

### The first repair stopped on a pin name

The first 40% build could not finish. The timing report drops the
leading backslash used in Verilog to write an instance name with square
brackets. The repair tool read a clock gate's input as a second wire.
It asked OpenROAD to split 20 wires. Only 19 existed.

On the [first route](../experiments/design2/failed/queue-40.json),
starting at 46%, the 41,770 cells took 607,708 µm² and the wires
3,064,474 µm. Slow setup was −1.8247 ns and fast hold +0.0647 ns.
There were nine setup failures, 44 slew violations, three capacitance
violations and two fanout violations. The grid had zero errors. The
22 stripes touched the memory columns. The estimated drops were
0.311 mV on power and 0.252 mV on ground. These are diagnostic figures
before repair.

The queue patch now ignores the leading escape when it looks up a pin.
The new test failed on the original lookup. All 25 layout tests passed
after the fix. On the actual reports, all 58 entries across the three
corners now resolve to 19 wires. The gate input and its driver select
the same wire. The model and hardware are unchanged.

**What I did not check.** The new proof fixes the receive format. The
lockstep test exercises changes of format. No extra full-width slots
were added.

### Matching pins with square brackets

The delay trial hit a second problem on the 40% CRC route. Extraction
reproduced all 17 timing, design and violation measurements above. The
repair selected 23 wires, including 15 for delay, and 20 changes to
drive strength. It then stopped when OpenROAD tried to identify a
latch on the second wire. The tool read a list of names and escaped
the brackets in one name twice.

[The fix](../experiments/design2/timing/pins.patch) looks each name up
once. It checks that the returned pin has the same name and passes
the pin itself to OpenROAD. All 65 loads on the selected CRC wires
resolved this way. The queue also has an indexed gate among its 19
corrected wire choices. I included the fix in that trial too.

The new test failed before the change. All 29 layout tests passed on
the CRC version and all 26 passed on the queue version after it.

**What I did not check.** Identifying the pins says nothing about the
new wire lengths, the hold margin or the result of a full build.

## A fifth machine

Five instances of the shipped UART transmitter start on the same clock
and send five different messages. [`fifth`](../experiments/design2/fifth.patch)
(`94d768c`) adds a complete machine, 32 resident instructions and its
own pair of queues. The tests drive it both by direct bus access and
through the SPI host.

Write exactly 1 to `FIFTH` at `0x68` to expose machine 4 until reset.
It starts stopped. Bit 0 reads back the selection and bits 11–8 and
15–12 give the TX and RX levels. Its registers at `0x70–0x7F` use the
usual offsets. `CTRL` bits 12, 13 and 14 enable it, restart it and
restart its divider. `IMEM_PTR` bit 12 selects its instruction memory.
`DBG_CFGINFO` then reports five machines. Each group in `FSTAT` gains
a fifth bit. `FDEBUG` bits 4, 12, 20, 5 and 6 report RX stall, RX
underflow, TX overflow, TX stall and watchdog respectively.

The fifth machine can take a link from machine 3 and wins a simultaneous
pad write. Relative IRQ numbers still wrap modulo four. The store,
interrupt summary and short SPI status retain their four-machine
interfaces. Use full-width host words for machine 4. Only machine 0 has
the Manchester receiver.

The pin test (`6d2a274`) decodes five UART signals on the same clocks.
The first host driver cleared another machine's fault flags when
initializing one machine. The old write mask included bits that used to
be spare. The driver now writes just the intended flags after the fifth
machine has been enabled (`5a2bb96`).

### How much horizontal wire is left

**Not adopted.** The [three placement runs](../experiments/design2/failed/fifth-placement.json)
all started at 56%. Each request (40%, 47%, 48%) was below the
minimum that could contain the cells. All five input files for the
repair step matched byte for byte, including the placement database.
This gave us one placement to route.

Before detailed routing there were 49,971 cells taking 727,478 µm²,
plus 79,673.7 µm² of memory. The grid had zero errors after extending
the stripes. Both supplies connected. Metal3 carries the horizontal
wires. After reserving its usual safety margin and accounting
for blockages, the global router needed 244,222 places on that layer
and had 243,591. The shortages at individual locations added up to 23,052
because spare space elsewhere on the chip cannot help a crowded spot.

The first detailed route went from 93,361 violations to 1,187 after
29 rounds of repair. The computer hit its memory limit during round
30. That tells us the cost of the attempt. It leaves open how far
the remaining rounds could have taken it.

**What I did not check.** This attempt stopped before extracted timing,
final wire length, voltage drop or GDS checks. The UART demonstration
does not show that two complete USB or CAN programs can share the
remaining resources.

## A second address comparison

Two copies of the address decoder can each recognize a different
strobed address on one bus. They can also watch two buses. The
[program survey](../experiments/design2/README.md#scope) lists multiple
independent comparators as needing hardware. [`match`](../experiments/design2/match.patch)
(`7fb936d`) duplicates the masked comparison and its one-clock result.

The new `PIN_MATCH_B` at `0x67` takes desired pad levels in bits 15–0
and a mask in bits 31–16. Write it through the usual sequencer. Read
the result on virtual input 30. Reset leaves the mask empty and the
result zero. The original comparison on pin 26 is independent.

The pin test (`01e9a84`) presents all 16 addresses with both strobe
levels and checks both output enables and answers. Clearing a script
also clears the second comparison after using the host helper
(`c88cc49`).

### The cost of the second comparison alone

**Not adopted on its own.** All three routes meet the clock, but the
first has only 119 ps of setup margin and the last only 24 ps of hold
margin. Compared with the frozen chip at each request, the extra
comparison costs 149 to 275 cells and 534 to 3,832 µm². Wire length
increases by 167,360 to 197,531 µm. The SRAM stays the same.

| Request | Start | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Grid | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [40%](../experiments/design2/results/match-40.json) | 46% | 41,499 | 604,854 | 3,191,001 | +0.1187 | +0.1924 | 0 | 0.203 | 0.216 |
| [47%](../experiments/design2/results/match-47.json) | 47% | 41,474 | 603,809 | 3,196,173 | +0.7867 | +0.1722 | 0 | 0.252 | 0.202 |
| [48%](../experiments/design2/results/match-48.json) | 48% | 41,474 | 604,602 | 3,188,112 | +1.1245 | +0.0240 | 0 | 0.226 | 0.200 |

Each placement passed all ten prechecks, layout versus schematic,
equivalence with both choices of fill, and the check of 2,963 latches.
Changing the netlist on purpose broke equivalence on each route.
All 58 original pin tests and the extra two-address test passed on
each routed netlist. The only unconnected pin was the unused enable.
All three had zero wire, antenna, slew, load or fanout violations.
Both supplies connected and 22 stripes landed on the SRAM columns
in each case.

The 40% and 48% builds ran out of memory during routing. I resumed
from saved files at the final and first routing passes respectively.
The 47% build ran through voltage drop first and resumed at GDS output.
The linked records give the file hashes used for each restart.

At 48%, Magic also ran out of memory. The next step read its empty
report as zero errors. I repeated that check and its report reader on
the same GDS and layout database. I checked both input hashes, the
settings and the command. The finished check marked 115,228 boxes
inside the SRAM. At 40% and 47% it marked 115,230 and 115,231 there.
All three reports had zero boxes outside it. The
[comparison script](../experiments/design2/scorecard.py) rejects an
empty report and checks the timing margins before rounding.

**What I did not check.** I did not repeat all three builds from
scratch after the restarts. These are equality tests. The trial does
not provide arbitrary logic on the pins or capture pulses between clocks.

## Two frame buffers

Two maximum Ethernet frames fit at once. The test receives a 1,518-byte
frame, rearms the shipped receiver and reads the first 32 words over
SPI while a second frame arrives. It recovers both frames and checks
both CRC verdicts. The receiver still needs the whole chip clocked
at 40 MHz for this demonstration.

[`store`](../experiments/design2/store.patch) (`6aed61d`) replaces the
1,024 × 16 memory with one 1,024 × 32 memory. Each row holds one word
from each bank. The macro grows from 236.80 to 416.64 µm wide at the
same height of 336.46 µm. It still has one port. Reads and writes from
different users take turns. The supply map comes from the new LEF
and GDS. The three checks that open the gaps in the Metal4 obstruction
now find 32 gaps instead of 16.

Write `STORE_BANK` at `0x66` with bits 0–3 selecting the host, TX,
RX including look-ups, and program pages respectively. Leave the higher
bits zero. A busy engine keeps its selection. Read back the register to
see which bits changed. Give the host one clock to refill after a
change. Addresses still wrap at 1,024. Reset selects bank zero for all
four users and preserves both banks.

Some proofs plant faults at fixed lines and columns. The first edit
moved the sites in the store. I moved the new bank selection logic
out of their way (`96acdfc`). The same eleven edits still select the
same operations or bit patterns, including the deliberately wrong
comparison on line 263. The two tied-off data and write mask inputs
are now 32 bits wide. The seven new software tests had identical
replay counts before and after this correction (670,745 clocks).

Both extra fault reviews passed, including the seven proofs about the
memory's test inputs. The unchanged scripts open a fixed filename for
the 16-bit wrapper. A [temporary link](../experiments/design2/README.md#mutation-proofs)
gave them the PDK's 32-bit wrapper under that name. I checked the two
paths byte for byte.

**What I did not check.** The receiver has time to rearm between frames.
This does not establish reception at the minimum gap or continuous
capture above the host's read rate.

### The first route with twice the storage

**Not adopted.** The [three requests](../experiments/design2/failed/store-placement.json)
of 40%, 47% and 48% all started at 49%. The five inputs to routing
repair matched byte for byte. That left a single placement to route.
It has 41,354 cells covering 604,141 µm² and a 140,183 µm² memory.
The grid check found zero errors and both supplies connected.

After 60 rounds the detailed router still reported 2,233 violations,
down from 59,992. Metal4 alone had 2,081 shorts and 28 spacing errors.
The other shorts were on Metal2 (36) and Metal3 (88). This first route
used 3,099,909 µm of wire and 363,838 vias. It failed the antenna check
on 17 pins of 17 nets. The tool inserted 17 diodes and started routing
again. The computer ran out of memory during that step.

**What I did not check.** The wire count is from before antenna repair.
There is no final layout, extracted setup or hold slack, voltage drop
or GDS check for this attempt.

## Keeping signals off the memory

Two designs sent signals into the blocked area of the memory. The global
router draws boxes called guides to tell the detailed router where to
put each wire. A guide can cross an obstacle when there is no easy way
around it. On the wider memory 31 signals had guides more than one grid
step inside the outline. With five machines there were 22. The second
comparison at 47% had none.

In round 43 of the first memory route, 2,163 of the 2,207 violations
were Metal4 shorts. With five machines 1,007 of the last 1,187 were
Metal4 shorts. The guide counts alone cannot tell us where the shorts
are.

The [new routing step](../experiments/design2/timing/edge.patch)
directs these signals along the top and right edges of the memory.
It leaves the pins and power stripes alone. It spreads the bends over
several rows and columns so they do not all need the same track.

| [Dry run](../experiments/design2/timing/guides.json) | Signals changed | Old boxes replaced | New boxes |
| --- | ---: | ---: | ---: |
| Wider memory | 31 | 802 | 249 |
| Fifth machine | 22 | 442 | 194 |
| Second comparison at 47% | 0 | 0 | 0 |

Running the step twice changed nothing on the second pass. Before and
after it, OpenROAD wrote byte-identical DEF files for each design.
Those files contain the placement and existing wires. The changed
guides live in the routing database. Both larger designs passed all 31
tests of the layout tools. The model and registers stay the same.

**What I did not check.** This test stops at the guides. It does not
show that the wires fit, that the shorts disappear or that timing
passes after the change.

## Receiving 10BASE-T at the USB clock rate

The [receiver trial](../experiments/design2/extension/rxfast.patch)
reads a 10 Mbit/s digital signal with the board clock at 48 MHz.
The shipped Ethernet receive program stays the same. With the board
at that rate, the old receiver misses a 60-byte frame. The first new
setting gets the bytes and a good CRC. A second setting also reads the
frame when the sender moves individual edges too far for the first.

an idea seen in another public entry in this competition

### Choosing a window

The old receiver expects eight samples per bit at 40 MHz. At 48 MHz
it gets 9.6 on average. The receiver has to tell the transition in
the middle of every bit from an extra one between equal bits. Write
`MRX_CLOCK` at `0x69` with the receiver **off**. A write while it is
on has no effect. Set the board clock separately.

| Value | Board clock | What the receiver does |
| ---: | ---: | --- |
| 0 | 40 MHz | Uses the original window. This is the reset setting. |
| 1 | 48 MHz | Counts half clocks from the last midpoint. Accepts the next edge at samples 7 through 12. |
| 2 | 48 MHz | Follows the sender's clock. Use `host.manchester_rx_clock(48, follow=True)`. |

Write **exactly 2** for tracking. All other words select the original
40 MHz or the fixed 48 MHz window according to bit 0. An earlier
version (`ada12b1`) read only the bottom two bits. The first receiver's
lockstep test wrote `0xFFFFFFFE` to return to 40 MHz and got tracking
instead. The model and the Verilog both made this mistake. Comparing
one with the other could not catch it. The separate readback check
did. The new register tests failed on both buses before the fix.
With the change, the original test and the tracking test each passed
in lockstep with flip-flops and with latches.

### Why follow the clock

In the first version (`0d66573`), every midpoint starts the count
again. An early midpoint followed by a late boundary can make that
boundary look like the next midpoint. The first 22 tests passed with
Verilog replay, including 50 combinations of clock offset and sample
phase. A whole-chip test read the frame back through SPI. Those tests
used up to 4 ns of random jitter. They missed a weakness.

The [extra test](../experiments/design2/extension/rxfast.patch) uses
a 128-byte frame including its checksum. It changes the sample phase
and random seed 100 times at each jitter limit. The sender is 100
parts per million fast or slow. The two model decoders see the same
digital edges. A pass requires every bit and both frame boundaries.

| Maximum movement of each edge | Frames read by setting 1 | Frames read by setting 2 |
| ---: | ---: | ---: |
| 3.5 ns | 100 | 100 |
| 6 ns | 100 | 100 |
| 8 ns | 26 | 100 |
| 12.5 ns | 0 | 100 |

The second setting counts a bit as 48 units. Each sample advances
the count by five. An early or late midpoint can move the predicted
centre by just one unit, about 2.08 ns. This keeps a single misplaced
edge from moving the whole window. The first six alternating bits
have a wider window because there are no edges between them.

Both the 1,517-byte and the 1,518-byte test frames with 12.5 ns of
jitter failed with setting 1. Both came through intact with setting 2.
Before the selector fix, all 26 new cases passed with replay across
59 simulated chips and 545,442 clocks. Both new pin tests passed too.
None of those cases wrote the word the lockstep test used.
The selector and the longer counter together need five extra bits
compared with the frozen chip. The first version needed one.

**What I did not check.** This is digital reception only. Use
`pulse_log2=None`. The original transmit program and its link
pulses still need 40 MHz. A common clock rate
alone does not give Ethernet and full-speed USB enough machines,
buffers or CRC units to run together. I did not test simultaneous
operation, a transceiver, a cable or the pads. The jitter sweep cannot
establish a bound for all possible signals.

## Answering an Ethernet frame at 48 MHz

**The receiver can now answer a ping at the same clock rate.** An
[optional sending program](../experiments/design2/ethernet48/README.md)
adds no gates to the receiver trial and needs no extra register.
It uses machine 3 and 260 of the 263 store words left over after
reserving space for a full received frame. Machine 0 runs the original
store receiver with `MRX_CLOCK` set to 2.

Five bits take exactly 24 clocks. The sender alternates two-clock
and three-clock intervals in a fixed pattern so every half-bit
boundary is within 0.4 clock of its ideal time. The host works
harder. It computes the checksum and writes two 16-bit words for
every byte. Replies fit up to 117 bytes before the checksum.
The original sending program still needs its original clock.

The [eight tests](../experiments/design2/ethernet48/checks.json)
matched Verilog for 1,427,137 clocks. They covered every body length
from 60 through 117 bytes, shorter bodies padded to 60, a link pulse
after 16 ms, ARP and ping through both host interfaces, and sending
117 bytes during reception of 1,514 bytes. The peer rejected a
midpoint one clock late and a reversed bit with a stale checksum.
Both assemblers gave the same 21 instructions.

A separate whole-chip test sent 117 bytes through the output pair,
connected pad 4 to pad 6 in simulation and read back the same bytes
and a good checksum through SPI.

**What I did not check.** The tests count clocks on a digital interface.
I did not check the electrical timing of the pair, the board, an
actual network connection or simultaneous use with USB. The host
must still rearm the receiver before another frame can be kept.

## Keeping a burst of Ethernet frames

**One machine can keep 30 short frames while the host is busy.**
The same [21 instructions](../experiments/design2/burst/README.md)
work on the frozen chip at 40 MHz and on the receiver trial at 48 MHz.
This separate receive program needs no new register or logic
on either chip. It has the same cell, wire, grid and timing figures
as its receiver.

an idea seen in another public entry in this competition

The host reserves enough memory for the longest expected burst.
Each frame gets a final word with a bit count and a CRC flag. Once
the program has taken the requested number of frames, the host reads
backwards from the end pointer. Each count tells it where the previous
frame ends. A frame too large for its reservation gets a special count
and takes no space from the next one.

The [six tests](../experiments/design2/burst/checks.json) agreed with
Verilog for 397,242 clocks at 40 MHz and 449,883 clocks at 48 MHz.
The sender put 96 bit times between the end of one checksum and the
start of the next preamble. No host access occurred between frames.
The first 30 frames of 64 bytes each took 1,020 words. A 31st did
not overwrite them. All four spare words kept their original values.
Other tests covered two frames of 1,018 bytes each, a 1,518-byte
frame, odd lengths, bad checksums, truncation and cancelling mid-frame.
The SPI pin test read two valid frames with a bad one between them.

**What I did not check.** The length includes the four checksum bytes.
The program stops after the requested count. There is no continuous
capture, simultaneous sending or promise of two 1,518-byte buffers.
The pin test uses digital simulation with no pad or cable delays.

## Sizing gates on more than one path

**The first receiver route missed setup by 0.1032 ns.** The automatic
repair had improved slow setup from −2.3665 ns and fast hold from
−0.0560 to +0.0679 ns. It changed the size of 23 gates and split
three wires, two of them to delay short paths. All electrical checks
passed. The starting placement was 46% for a request of 40%.

The original worst path went from the CRC profile selector to result
bit 28. After repair the nine late paths all started at bit zero of
the first machine's program counter. Eight ended at the watchdog and
one at an output pin. A different path can take the lead when wiring
changes.

The [extra pass](../experiments/design2/timing/margin.patch) checks
up to 192 paths with less than 1 ns to spare. It can try the next
path when no larger gate would help the first. The tool reverses a
change that would make the worst slack more than 0.2 ps worse, even
if it helps the path being examined. It chooses at most 32 extra
changes. No name from the first run goes into the build.

Two new tests with competing paths failed before this change. All 26
layout tests passed on the receiver and all 28 on the queue with its
pin fix. The new pass lives in the layout scripts, so the `src/` tree
is unchanged. The complete staged tree identifies which script ran.

**What I did not check.** Gate selection uses the old wires. The new
placement and wires can change both setup and hold. A small positive
estimate alone cannot qualify this change.

### Checking the extra gate sizes on the same receiver

**The second route cleared all nine setup failures.** The added sizes
cost 76 µm². The two routes started from the same 46% placement.
A 0.24 ns change is small enough that I would not count on it repeating.

| 40% request | [First repair](../experiments/design2/failed/rxfast-40.json) | [Extra sizing](../experiments/design2/failed/rxmargin-preview-40.json) |
| --- | ---: | ---: |
| Gates resized | 23 | 38 |
| Cells | 41,553 | 41,553 |
| Area (µm²) | 606,944 | 607,020 |
| Wire (µm) | 3,214,051 | 3,213,621 |
| Setup (ns) | −0.1032 | +0.1365 |
| Hold (ns) | +0.0679 | +0.0681 |
| Grid errors | 0 | 0 |
| Power drop (mV) | 0.284 | 0.284 |
| Ground drop (mV) | 0.230 | 0.230 |

I restored the ten files from before the filler cells were added.
All 17 measurements matched after repeating the extraction. I ran
the new selection on those reports and routed the changes again.
Both routes had zero wire, antenna, slew, load or fanout violations.
The 22 supply stripes on the memory columns were in place.

**What I did not check.** These results go through timing and voltage
drop only. I stopped Magic on the failing route to free memory.
The next step reported zero errors even though the check had been
interrupted. I excluded that result and all later checks. The reroute
was a test on saved inputs. It cannot qualify the complete build.

### Trying the repair on the eight-slot queue

**One path still misses setup.** It starts at bit 7 of the SRAM output
and ends at a bit of the transmit queue level. The new lookup found
19 wires. The extra sizing pass and the original repair together
changed 20 gates. No wire needed a hold delay.

| 40% request, 46% start | [Before repair](../experiments/design2/failed/queue-40.json) | [After repair](../experiments/design2/failed/queuemargin-preview-40.json) |
| --- | ---: | ---: |
| Cells | 41,770 | 41,789 |
| Area (µm²) | 607,708 | 608,085 |
| Wire (µm) | 3,064,474 | 3,047,482 |
| Setup (ns) | −1.8247 | −0.6607 |
| Hold (ns) | +0.0647 | +0.0642 |
| Late paths | 9 | 1 |
| Slew, load and fanout violations | 44, 3, 2 | 0, 0, 0 |
| Grid errors | 0 | 0 |
| Power drop (mV) | 0.311 | 0.311 |
| Ground drop (mV) | 0.252 | 0.253 |

All 17 values in the first timing report repeated when I restored
the router's files. One reroute ran out of memory while two other
layouts were active. I repeated it with the same ten inputs and
command. The final wires had no routing or antenna errors. Both
supplies connected and 22 stripes landed on the memory columns.

**What I did not check.** This test uses the saved first route.
I stopped at voltage drop and did not run the GDS checks.

### Shortening the trip through an inverter

**One inverter sends a signal past its destination and back.**
On the late queue path the first buffer sits near the memory,
the next near the middle of the chip. The inverter between them
sits near the far end.

The [placement change](../experiments/design2/timing/bend.patch)
looks for an inverter with a single buffer on each side among the
gates already chosen for resizing. It finds the nearest position
inside the rectangle between those buffers. A path through any point
inside that rectangle can be as short as going straight from one
buffer to the other along horizontal and vertical tracks. The script
leaves the inverter in place if it would move less than 400 µm.

Both geometry tests failed before the change. All 30 layout tests
passed with it. On the actual placement the legalizer moved just
[one of 41,790 components](../experiments/design2/timing/bend.json).
The distance between the buffers by way of the inverter fell from
1,816.26 µm to 648.30 µm. Both versions of the netlist and the timing
constraints were byte for byte identical. No register changed.

**The last late path passed after rerouting. The queue still misses
both required margins.** The two runs started with the same route.
They used the same 19 buffers and 20 changes in gate size. The total
wire length fell by 460 µm at the same cell area.

| 40% request, 46% start | [Before the move](../experiments/design2/failed/queuemargin-preview-40.json) | [After the move](../experiments/design2/failed/queuebend-preview-40.json) |
| --- | ---: | ---: |
| Cells | 41,789 | 41,789 |
| Area (µm²) | 608,085 | 608,085 |
| Wire (µm) | 3,047,482 | 3,047,022 |
| Setup (ns) | −0.6607 | +0.0895 |
| Hold (ns) | +0.0642 | +0.0634 |
| Grid errors | 0 | 0 |
| Power drop (mV) | 0.311 | 0.311 |
| Ground drop (mV) | 0.253 | 0.253 |

Both supplies connected. The same 22 stripes landed on the memory.
There were no routing, antenna, slew, load or fanout violations.

**What I did not check.** This was a reroute from the saved first
route through voltage drop. I did not run precheck, LVS or pin tests
on this reroute. One placement cannot establish the size of the gain
on another placement.

## Did the revised circuits change an old program?

**Both revisions reproduced every one of the 227,974,407 old clocks.**
I used the original chip's recorded inputs and expected outputs first.
This test still finds a change if the model and Verilog make the same
mistake. The second run checked each revision against its own model.

| Revision | Existing software clocks | Additional cases | Additional clocks | Total software clocks | Held-out clocks |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Two CRCs with a shorter start path](../experiments/design2/revision/checks.json) | 99,519,038 | 60 | 24,649 | 99,543,687 | 128,455,369 |
| [Ethernet clock tracking](../experiments/design2/extension/checks.json) | 99,519,038 | 28 | 570,380 | 100,089,418 | 128,455,369 |

Each circuit passed the 58 original whole-chip tests, the seven extra
pin tests, both storage versions of lockstep, all nine board wrapper
simulations and the Pico comparison. The new pin tests covered two
simultaneous CRCs and both receiver settings. The existing proofs gave
46 passes and the three expected counterexamples on each revision.
Each also passed all 19 fault proofs. The 11 program checks passed and
all 11 negative controls failed as expected.

**What I did not check.** The 43 models whose state a test changes
directly remain outside replay. The 32 expected failures are unchanged.
The controller, board and pin checks use simulation. These counts say
nothing about a combination of the two revisions or the timing of
a particular route.

## Receiving a frame while answering two addresses

**The three programs ran together on the digital chip pins.** One
machine put an Ethernet frame in the store. Two other machines replied
to different addresses on the same bus while the frame was arriving.
The SPI host recovered all 73 payload bytes and a good CRC verdict.
These two changes use separate registers, `PIN_MATCH_B` at `0x67` and
`MRX_CLOCK` at `0x69`. Combining them costs no further register.

The [combined tests](../experiments/design2/combined/simultaneous.patch)
started with the model. They exercised a 1,518-byte frame with a good
CRC and a 65-byte frame with a bad one. Both cases presented every
two-bit address with the strobe high and low. A separate test compared
the model and Verilog every clock with flip-flops and again with latches.

I started this combination at `4805072` to include the newer software
and tests on the main branch. Its hardware is byte for byte the same
as `e8f5b9d`. The [recipe](../experiments/design2/combine.py) applies
only the two features and their physical repairs in a separate checkout.
The staged source ID is in the [trial record](../experiments/design2/combined/trial.json).

### Making room for both timing margins

A check for negative slack misses short paths with little time to spare.
For example, the first route of the 48% comparator build had 41 data
or enable inputs with less than 150 ps of hold slack. None had a hold
violation. The [new repair](../experiments/design2/combined/reserve.patch)
checks the extracted paths even on a passing route. It tries a delay
on supported inputs below 185 ps. The extra 35 ps allows for movement
when the wires change. On a memory enable it can delay the input to
the last delay cell if that cell drives just the enable. It leaves
the memory and its clock alone.

I also turned on the timing pass after global routing. This gives
the resizer a chance to fix paths that take a detour around the memory.
This pass asks for 1.2 ns setup and 0.25 ns hold using estimated wires.
The acceptance test still uses the delays measured after detailed
routing. Both new layout tests failed before the change. All 35 then
passed.

**What I did not check.** These pin tests use digital signals. They
do not measure a board or run Ethernet and USB at the same time.
Timing is still pending. The full regression is recorded below.

### Do the two features together leave the old programs alone?

**The combined flip-flop design preserves the old state on every
clock in the original address range.** The [proof](../experiments/design2/prove_combined.py)
compares the next values of 5,380 state bits, the pad signals, the
host response and the memory interface. It checks that all 38 new
bits stay at their reset values while both bus addresses in the proof
are at most `0x62`. This includes the address saved for a delayed write.

The same circuit went through the proof twice, once with each new
address as a negative control. A write of 1 to `0x67` or `0x69` breaks
the relation as expected. The proof and both controls passed with
undefined bits filled first with zeros and then with ones.

All 35 focused software tests agreed with the combined Verilog on
728,744 clocks. Six whole-chip tests passed through the package pins
in simulation. They covered the simultaneous reply, the two address
matches, both 48 MHz receive modes, sending a frame back through the
receiver, and storing a burst without host service.

**What I did not check.** The proof assumes the original register
range. It gives no guarantee for old software that wrote reserved
addresses. It uses flip-flops. The two storage models have separate
clock-by-clock simulation tests.

### Keeping the fault proofs on the same lines

**The first combination broke an existing proof before it could run.**
The proof on the newer base plants a fault at a particular line and
column. It then tries a second edit that must break the circuit. Moving
seven of those lines in the core and one in the receiver made the first
lookup fail. Passing the older proofs did not catch this.

I stopped the first combined build before detailed routing. The
[revised source](../experiments/design2/combined/locations.patch)
keeps the original lines in place. The core has the same logic in
the same order. The receiver now calculates the 40 MHz midpoint first.
Either of the two 48 MHz modes replaces that value when selected.
A [new test](../experiments/design2/test_proof_sites.py) compares
all 30 original fault sites and the 30 control lines with the frozen
source. It also checks that the first combination would miss eight.

A [one-clock proof](../experiments/design2/prove_alignment.py) gave the
same outputs and next state for the two receivers from any equal state.
It passed with and without 48 MHz support. Reversing the edge decision
in a copy failed both comparisons. Synthesis still produced a different
circuit, so I started the physical checks again on the revised files.
The register map is unchanged.

**What I did not check.** The one-clock proof compares the receiver
alone. No result from the stopped combination counts towards adoption.

### What if both address comparators are in use?

**Both comparisons use their own masks, even on a clock when
a program changes a setting.** A [proof of one clock](../experiments/design2/prove_controls.py)
leaves the register values, inputs and saved writes free. It checks
both comparison results against the selected bits of the sampled pins,
including the case of an empty mask. It also checks which setting takes
a write, what the host reads, and which virtual pins the machines see.

The receiver must ignore a clock setting while it is on. When it is
off, only an exact write of 2 may select tracking. The proof checks
all 32 bits of the word. The tool found an example with both matches
true, one with only the first true, a rejected selection of tracking
by writing `0xFFFFFFFE`, and a write ignored by a busy receiver.

I gave the second comparison the first one's mask in a copy. I also
brought back the old two-bit clock selection bug in a separate copy.
Both broke the proof. All checks ran twice, filling undefined bits
first with zeros and then with ones.

**What I did not check.** These are one-clock facts for the flip-flop
core. They do not say which states a complete program can reach or
whether the host can supply a particular sequence of writes over SPI.

### Why the combined build needs another routing trial

**The first combined placement still had 175 wiring errors after
37 rounds.** Of those, 170 were shorts on Metal4. The earlier trials
with the larger memory and fifth machine had also struggled with shorts
on that layer. I checked the instructions the global router had given
the detailed router.

I found eight signals with guides well inside the memory in the 40%
build and 23 at 47%. The [guide step](../experiments/design2/guided.py)
from the two larger designs can move those guides around the edge
of the memory. The [dry runs](../experiments/design2/combined/guides.json)
replaced 101 guide boxes with 60 at 40%, and 432 with 205 at 47%.
On a second pass neither needed any changes. The layout files listing
the placed cells and existing wires were byte identical before and
after each dry run.

Only the routing procedure changed. The build reads the guides from
its own placement. The RTL, programs, tests of the chip and register
map are the same. All 37 layout tests passed.

**What I did not check.** The dry runs cannot tell us whether these
particular guides caused the shorts. Moving the guides can change the
clock delays as well as the signal delays. Each placement still needs
a complete build.

### Which signals actually shorted?

**Three of the eight signals accounted for all 39 shorts.** I
compared the signals in the 40% placement with the
[first route before antenna repair](../experiments/design2/failed/combined-pre-antenna-40.json).
OpenROAD marked 37 shorts entirely within the memory outline. One
crossed its top edge and one was just above it. Ten were on Metal3
and 29 on Metal4. Four spacing errors on Metal2 were away from the
memory and involved the clock. Routing around the memory alone may
leave those errors.

The router started with 52,456 violations. After the initial pass
and 60 rounds it had 43. It used 3,139,341 µm of wire and 357,973
vias. Its antenna check failed on 50 pins of 50 nets. These counts
include the later rounds in which the router revisits a small area.
The first version of the [reader](../experiments/design2/first_route.py)
rejected the names of those rounds. It now recognizes both names and
still rejects a missing round.

I kept the 40% build running for a comparison. I stopped the
earlier 47% build during its first detailed route and the earlier
48% build before its clock tree. Both need the same guide step as
the 40% trial. Staggering the replacements keeps the router from
running out of memory.

**What I did not check.** The counts describe the wires before
antenna repair. This measurement has no extracted slack, voltage
drop or final geometry check.

### The combined chip against the full suite

**All 733 held-out cases replayed without a clock difference.**
The same 727 passed and the same six [decoder failures](held-out-3.md)
remained. The model and Verilog agreed on 128,455,369 clocks.
When I sent the exact same inputs recorded on
the frozen chip to the combined Verilog, all those clocks agreed too.
The [test record](../experiments/design2/combined/checks.json) gives
the counts and the hashes of the inputs and the simulator.

| Run | Cases | Simulations | Clocks | Differences |
| --- | ---: | ---: | ---: | ---: |
| Software already on `4805072` | 2,863 | 7,157 | 108,396,480 | 0 |
| New software tests | 35 | 68 | 728,744 | 0 |
| Software together | 2,898 | 7,225 | 109,125,224 | 0 |
| Held-out rounds 1 and 2 | 543 | 693 | 72,834,421 | 0 |
| Held-out round 3 | 190 | 223 | 55,620,948 | 0 |

Of the software cases, 2,866 passed and the same 32 as on the
control failed as expected. None was skipped. As in the other trials,
the replay tool leaves out models a test deliberately changes. There
were 43 in each run. The suite includes all 123 cases using the pinned
decoders. I ran the seven wire tests again in that environment, along
with the DMX tutorial. They agreed over 61,476 clocks. The two DMX
waveform files were identical.

I also replayed the original inputs from `e8f5b9d` (99,519,038
software clocks) and from `4805072` (108,396,480 software clocks)
on the same combined Verilog. Neither had a difference. These runs
overlap. Adding their counts would count the same work twice.

| Check | Result on the combination |
| --- | --- |
| Each storage choice | 15 original lockstep tests, 36 extra and four new passed, including 109,379 random clocks |
| Whole chip in RTL | 58 original pin tests, seven more and six new passed |
| Original formal checks | 46 passed and three expected counterexamples appeared |
| Program deadlines | 11 proofs and covers passed, all 11 broken cases failed |
| Fault checks | 19 proofs passed, 30 more passed with all 30 control faults detected |
| Watchdog counting by two | All 35 SPI target tests passed before the change and 34 caught it |
| Pico | 16,400 cases, 2,303,768 instructions, no differences, 70 extra assembler tests passed |
| FPGA wrapper simulation | Six tests at 24 MHz and three at 48 MHz passed |
| VGA | 4,656,692 replay clocks agreed, two identical pictures and 11,924,015 output samples checked |
| Linux | Five ordinary pings, five with IPv6 enabled, four behind SPI and five UDP datagrams returned |

The build with new routing guides has exactly the same model, hardware
logic, test programs and proofs. Only the routing step and its new
layout tests differ. I compared the files and ran the layout tests
again. The version with the guide step passed 37, the earlier one 35.

**What I did not check.** These whole-chip counts are for RTL.
Each routed netlist needs its own checks. The unchanged test of the
build of record still checks the frozen chip. The FPGA and video
checks used simulation. I did not test a board or the electrical
behaviour of a USB or Ethernet connection.

### Did taking the signals around the SRAM work?

**The 40% route went from 43 wiring errors to zero.** Both
[the original](../experiments/design2/failed/combined-pre-antenna-40.json)
and [the rerun](../experiments/design2/combined/first-40.json) start
from the same placement. The layout database, DEF, clock constraints
and both netlists match byte for byte. The build changed the guides
on the eight signals identified earlier.

| Before antenna repair | Original guides | Around the SRAM |
| --- | ---: | ---: |
| Rounds after the first pass | 60 | 18 |
| Shorts | 39 | 0 |
| Spacing errors | 4 | 0 |
| Wire (µm) | 3,139,341 | 3,139,845 |
| Vias | 357,973 | 357,826 |
| Pins with antenna violations | 50 | 41 |

It cost 504 µm of wire and saved 147 vias. I also tried shortening
the clock guide where it ran below both its destinations. That would
save 1,519.2 µm of guide at 40% and 676.8 µm at 47%. I left the clock
guide unchanged because the router cleared the spacing errors on its
own. The length of a guide is only an estimate of the wire it needs.

**What I did not check.** I did not route the shorter clock guide.
These counts come before the flow adds diodes to protect the gates
during fabrication. They give no timing or voltage drop result.

### Why the repair stopped at 47%

**The build could not find the wire driving address bit 7.** The signal
took 0.719 ns to change state at the memory pin. Its limit was 0.595 ns.
The timing report called the pin `A_ADDR[7]`. The netlist gave ten
wires in a single list, starting with bit 9. Looking for a wire named
after the pin stopped the build before it could add a buffer.

| 47% request, before timing repair | Cells | Cell area (µm²) | Wire (µm) | Slow setup (ns) | Fast hold (ns) | Slew | Capacitance | Fanout |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Stopped build](../experiments/design2/combined/memory-pin.json) | 42,894 | 623,845 | 3,158,374 | −0.005922 | +0.159944 | 11 | 6 | 1 |

The repair now counts from the right of the list and uses the input
pin's location. It checks every bit after adding the buffer. The
macro, register map and clock stay the same. Repeating extraction on
the saved route gave the same 17 measurements. Only the wire for bit
7 changed in the repair list. The tool placed the buffer. All 41
layout tests passed, including four new ones. Swapping two address
wires makes the comparison fail as intended.

**What I did not check.** This table stops before the buffer. It gives
no repaired slack, voltage drop or complete build result.

### Why the router stopped at 48%

**The router could not connect two nearby branches.** It stopped with
`DRT-0218` before running the first timing check. The guide at that
point was the same before and after the SRAM detour. It asked for a
horizontal step on Metal2, where the tracks run vertically.

The new rule looks for a one-step horizontal guide on Metal2 with
a pin in each column, at most one grid row away. It puts the step on
Metal3 and joins the layers at each end, keeping any vias already
there. It leaves the pin guides and supply wires alone. It uses no
list of wires from another run.

| [Saved placement](../experiments/design2/combined/near-pins.json) | Signals around SRAM | Short links moved | Changes on a second pass | Placement file changed |
| --- | ---: | ---: | ---: | --- |
| 40% | 8 | 0 | 0 | No |
| 47% | 23 | 0 | 0 | No |
| 48% | 14 | 2 | 0 | No |

All 43 layout tests passed. The two new tests trace paths from both
pins to the trunk and check that more distant pins do not trigger the
change. The RTL and register map are unchanged. The repair runs in the
build. Its code is outside `src/`, so the scorecard checks the whole
staged tree.

**What I did not check.** These tests examine guides. They do not show
that a wire fits, clears the layout rules or meets either timing margin.

### Repeating the 47% repair on the same wires

**Both margins passed on this diagnostic route.** I started from the
saved wires before adding filler cells, ran extraction again and let
the build choose its buffers and gate sizes. All 17 measurements
before the repair matched the original build. The connection check
then compared every original cell, including each bit of both memory
input buses.

| [47% request](../experiments/design2/failed/mapped-preview-47.json) | Cells | Area (µm²) | Wire (µm) | Slow setup (ns) | Fast hold (ns) | Grid errors | VPWR (mV) | VGND (mV) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Before repair | 42,894 | 623,845 | 3,158,374 | −0.005922 | +0.159944 | 0 | — | — |
| After repair | 42,906 | 624,063 | 3,146,900 | +0.973198 | +0.188119 | 0 | 0.196 | 0.207 |

The whole repair added ten buffers and two delay cells and enlarged
12 existing cells. It cost 218 µm². The new route used 11,474 µm less
wire. Timing, slew, capacitance, fanout, routing and antenna checks had
zero violations. Both supplies connected, with 22 stripes over the
memory's supply columns. Voltage drops are estimates for the block.

**What I did not check.** I did not run this diagnostic through GDS,
equivalence, pin tests or precheck. It has the memory pin fix alone.
The three complete builds must include the short link fix as well.

### Did any trial break the new tests of programs running together?

**All eight designs agreed with the frozen chip on 197,881 more
clocks each.** Main added ten tests in `test_together.py`. Read
them with `git show 528f20e:sw/tests/test_together.py`. That commit
changed no hardware, model or driver.
I ran each test with the frozen model and Verilog and replayed those
same inputs on all eight Verilog designs. I then ran the tests with
each design's own model beside its Verilog. All 80 runs passed.

| What the new cases exercised | Cases | Clocks per design |
| --- | ---: | ---: |
| Two or four outputs, including UART, SPI, DMX and PS/2 together | 4 | 105,665 |
| CAN and UART together | 1 | 6,998 |
| Switching program pages during a USB reply | 2 | 30,082 |
| Switching program pages during CAN traffic | 3 | 55,136 |

The [record](../experiments/design2/combined/concurrent.json) ties
each result to the exact simulator used earlier. It covers the five
original trials, the revised CRC, the 48 MHz receiver and the combined
chip. The tests are unchanged. They exercise existing programs with
the added hardware left in its original mode.

**What I did not check.** These ten tests use digital signals.
They do not test the pads or tell us whether a layout meets timing.

### Why 16 drivers had no wire delay

**None of the 16 drives a wire to another cell.** At the 40% request,
each timing corner listed the unused `ena` input and 15 extra clock
load outputs. The clock tree uses the inputs of these buffers and
inverters to balance the load on its branches. Their outputs are open.

The [check](../experiments/design2/corners.py) reads the full list
before the flow filters it. It checks each driver against the final
netlist. Connecting an output in a test copy made that check fail.
The timed netlist matched the one used for the 64 routed pin tests.
All six worst slacks agreed between the individual reports, the
timing step and the final metrics file.

**What I did not check.** This checks what the extraction covered.
It does not measure delays on a packaged chip or on the board.

### First complete build of the two features together

**One placement passed every check. This version is not adopted.**
The 40% request passed at 48 MHz. The 47% build stopped at the memory
input and the 48% build stopped at the short link described above.
All three used the same [routing code](../experiments/design2/guided.py).
The two fixes came later. The 47% diagnostic cannot fill in the
missing row.

| 40% request | Cells | Area (µm²) | Wire (µm) | Slow setup (ns) | Fast hold (ns) | Grid errors | VPWR (mV) | VGND (mV) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Frozen](../experiments/design2/results/base-40.json) | 41,224 | 602,818 | 2,993,470 | +0.833579 | +0.177135 | 0 | 0.297 | 0.154 |
| [Two comparisons and 48 MHz reception](../experiments/design2/combined/guide-results.json) | 42,345 | 615,063 | 3,121,115 | +0.836076 | +0.190503 | 0 | 0.209 | 0.193 |

The combination cost 1,121 cells, 12,245 µm² of cell area and
127,645 µm of wire. The SRAM stayed at 79,673.7 µm². The differences
in timing from the frozen chip are too small to call an improvement.

Placement started at 46%. The first route had −0.811378 ns setup
and +0.129900 ns hold. The automatic repair changed 29 nets and
enlarged 30 cells. It cleared two setup failures, 13 slew violations,
seven capacitance violations and one fanout violation.

| After repair | Worst setup (ns) | Worst hold (ns) |
| --- | ---: | ---: |
| Slow | +0.836076 | +0.990349 |
| Typical | +5.113025 | +0.483817 |
| Fast | +5.650304 | +0.190503 |

The router and antenna checks were clear. The layout matched the
schematic. All 115,236 Magic markers were inside the SRAM, with none
outside and no overlap entries. All 22 supply stripes lined up.
Both rails connected. All ten prechecks passed, including the
foundry rule check. Both equivalence runs passed. A separate run caught
a planted fault. The latch check found the expected 2,963 latches. All 64 routed pin tests passed.

**What I did not check.** Only the 40% placement got through GDS.
The supply drops are estimates. The pin tests are digital simulations.
This is a local build with no board measurements.

### Can the same routing fixes help the separate trials?

The [new command](../experiments/design2/README.md#trying-the-same-routing-repair-on-one-feature)
lets us try the repair from the combined chip on one feature at a time.
The revised CRC has a guide over the memory and a short connection
between adjacent columns of pins. The original routing code had trouble
with both kinds of connection on the combined chip.

I checked that the [five versions](../experiments/design2/timing/individual.json)
keep their original logic and settings. The only files changed in
`src/` are the repair plugin and its routing script. The new code
reads each design's own placement. All 43 tests of the layout tools
passed on each version. The queue has one more test for pin names.
That passed too.

**What I did not check.** These are tests of the routing tools.
They give no timing, area or supply result for the changed routes.

### Which first routes can we reuse?

**Only the receiver kept the same guides.** I ran the new routing
step twice on each of the five earlier 40% placements. A guide tells
the router where to look for a path. Moving a guide can change the
wires even if every cell stays in place.

| Trial | Signals diverted around memory | Old boxes | New boxes | Short links moved |
| --- | ---: | ---: | ---: | ---: |
| `crcroute` | 1 | 8 | 11 | 1 |
| `queueroute` | 2 | 14 | 14 | 0 |
| `storeroute` | 31 | 802 | 249 | 0 |
| `fifthroute` | 22 | 442 | 194 | 2 |
| `rxroute` | 0 | 0 | 0 | 0 |

I compared the [files before and after each change](../experiments/design2/timing/first_guides.json).
The DEF files stayed identical. They contain the cells and existing
wires. The routing database also contains the guides. It changed on
four designs, even on the queue with 14 boxes before and after.
The second pass changed no database. For the receiver even the first
pass produced the original database byte for byte.

**What I did not check.** This comparison stops before detailed
routing. It gives no new timing or power figure. It says nothing
about a different placement of the receiver.

### Does taking the long way round the larger memory help?

**At round 13 the 2,424 shorts on Metal4 were gone.** There were
still 36 errors, all on Metal2. I compared the first sixteen rounds
of detailed routing on the 49% placement. The input database, DEF,
constraints and both netlists matched by hash. The new route diverted
31 signals. The router used seed 42 in both runs. Round 0 is its
first attempt to fit the wires.

| Round | All errors before | After | Metal4 shorts before | After | All Metal2 errors before | After |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 59,992 | 55,661 | 2,951 | 291 | 41,583 | 41,209 |
| 3 | 4,959 | 2,573 | 2,888 | 50 | 1,865 | 2,280 |
| 4 | 2,945 | 420 | 2,780 | 7 | 119 | 349 |
| 13 | 2,451 | 36 | 2,424 | 0 | 12 | 36 |
| 15 | 2,421 | 11 | 2,396 | 0 | 12 | 11 |

The [comparison](../experiments/design2/route_layers.py) reads
[each layer](../experiments/design2/timing/store-layers.json)
separately. It checks that their counts add up to the reported total.
My first reader treated the router's own preparation times as rounds
of routing. The count check caught it. The reader now starts at the
first numbered round. At round 15 the remaining eleven errors were
all wires too close together on Metal2.

**What I did not check.** This compares the first wires before
antenna repair. It does not establish a clean final route, a clock
speed or a voltage drop for the larger memory.

### Did the larger store route without a short?

**Yes.** Round 53 removed the last four errors on Metal2. The
[router's final count](../experiments/design2/timing/wires-storeroute-40.json)
was zero. I also checked that the file of individual routing errors
was empty. Of rounds 0 through 53, the router skipped 22, 28, 29
and 36. I counted only the 50 rounds it ran.

| Before antenna repair at 49% | Original guides | Revised guides |
| --- | ---: | ---: |
| Routing errors | 2,233 | 0 |
| Wire (µm) | 3,099,909 | 3,103,162 |
| Connections between layers | 363,838 | 364,662 |
| Pins failing the antenna check | 17 | 16 |

Going round the memory used 3,253 µm more wire and 824 more
connections between layers. The next check found 16 wires that
could collect too much charge during fabrication. The flow added
16 diodes and started routing again. This is a new set of wires
even though the program and registers stay the same.

**What I did not check.** These figures stop before the diodes.
They do not give the final wire length, setup, hold, supply drop
or precheck result.

### Can the receiver recover and fill the store at 48 MHz?

**The chip rejected a damaged frame and read the next 1,518 bytes
correctly.** I changed one bit of a 64-byte frame, leaving its original
checksum in place. The [test](../experiments/design2/combined/long_frame.py)
checked all the bytes and the bad verdict, asked the receiver to listen
again, then checked every byte and the good verdict on the long frame.
The host stayed silent during each frame. It used SPI for both reads.

The first sender ran 100 parts per million slow, the second 100 fast.
Both moved individual transitions randomly by up to 12.5 ns. The model
and Verilog agreed for 366,363 clocks. My first test connected the
sender to pad 9 and listened on pad 6. It saw no frame. I connected
both ends to pad 6 and repeated it. The [whole-chip test](../experiments/design2/combined/long_pins.py)
then passed through the actual Verilog pins, as did the existing
40 MHz test. The test bench scales the digital signals to 4.8 and
four clocks per bit respectively.

**What I did not check.** These results use RTL. Two fixed sequences
of edge times do not cover all possible jitter. I did not test a
transceiver or the electrical behaviour of the pads.

### Checking every original clock after the concurrency tests arrived

**All eight circuits gave the same answers for 108,594,361 clocks.**
I recorded the frozen chip's inputs and expected answers on revision
`528f20e`. I ran exactly that recording through each of the seven
individual circuits and the chip with both address comparison and
48 MHz reception. The [record](../experiments/design2/combined/recent.json)
identifies the input stream and each compiled Verilog simulation.

I also ran the Python suite twice, each time replaying it on the
corresponding Verilog. Compared with `4805072`, ten tests exercise
concurrent programs and 18 more checks cover three new pages.

| Design | Passed | Expected failures | Skipped | Chips simulated | Clocks compared |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frozen | 2,859 | 32 | 0 | 7,167 | 108,594,361 |
| Both features, including 35 new tests | 2,894 | 32 | 0 | 7,235 | 109,323,105 |

The same 32 open-drain cases failed as expected. As before, the recorder
left out 43 models that the tests deliberately changed. Their tests ran.

**What I did not check.** The common input recording leaves each new
feature off. It checks compatibility. The 35 additional tests cover the
two features together and separately. This replay measures no wire delay.

### Can one chip record eight addresses while receiving an Ethernet frame?

**It can in simulation.** The host leaves the bus alone while machine 0
receives a 128-byte Ethernet frame. Machines 1 and 2 reply to different
addresses. Machine 3 records every request, even those that go
unanswered. The ordinary queue stalls on request five. With the eight
halfword slots selected it records all eight, in order. The other
machines still reply correctly and every frame byte reads back.

The [test](../experiments/design2/README.md#logging-addresses-while-receiving-a-frame)
runs with and without packing, over SPI and over the register bus. It
sets bit 3 of `PACK_RX` at `0x65`. The other two controls keep their
addresses `0x67` and `0x69`. No extra register is needed. All 51 focused
tests passed in the model first, then again with 977,494 clocks replayed
on the Verilog. All five feature tests passed in lockstep with both
flip-flops and latches. All 44 layout script tests passed.

**What I did not check.** This is a third feature on the combined
chip. None of the timing or power figures for the two features apply to it.
I have not established that the three fit together at 48 MHz.

### Does adding the queue change a frame in flight?

**It cannot while packing stays off.** The [proof](../experiments/design2/prove_packing.py)
compares the chip with two features against the same chip with the
queue option added. Both start with matching reset values. All 5,418
bits of shared state may take any matching values, including a frame
part way through reception. The four new bits start at zero.

On each clock without an effective write to turn packing on, all shared
bits still agree at the next edge. So do the output pins, the host
response and every memory command. The four new bits stay zero. This
includes reads of `0x65` and writes with invalid high bits. Writing
1 to `0x65` after reset breaks the comparison as expected. Both choices
for undefined bits passed.

**What I did not check.** This is a proof for the flip-flop core.
It says nothing about the timing of the routed queues or their behaviour
after a program turns packing on.

### Can the clock keep running when the protocol changes?

**Yes. The same chip switched from full-speed USB to Ethernet and
back at 48 MHz without another reset.** This is a digital result.
The [test](../experiments/design2/README.md#switching-protocols-on-one-clock)
uses the same SPI host and the same clock throughout. A USB host asks
for eight bytes at address 11. The device returns the bytes with a CRC
and answers NAK on the next request. The script clears the machines
and checks that the chip has released the pins.

Pad 6 changes from USB D+ to the Ethernet receive input. A separate
sender delivers a 65-byte frame with clock error and jitter. Every byte
and the checksum verdict come back over SPI. The script clears the chip
again and a USB host repeats the reads at address 42, with different
data. The USB replies start within 2 to 7.5 bit times.

The [model case](../experiments/design2/combined/reuse_clock.py)
and Verilog agreed over 249,582 clocks. The
[whole-chip RTL case](../experiments/design2/combined/reuse_clock_pins.py)
passed through the pins using a continuous 20,834 ps simulated clock.
The two tests use different SPI rates. The register map stays the same.

**What I did not check.** The programs take turns. The USB device
uses all four machines. This test checks neither simultaneous operation
nor the electrical behaviour of the pads. Each bus would need suitable
external circuitry and isolation when changing roles.

### How much edge timing error can the receiver handle?

**The tracking decoder tolerates up to 7.27 ns early or late on
each edge. At 7.28 ns one waveform flips a bit.** This is a bound
on the digital samples at 48 MHz with `MRX_CLOCK = 2`. It assumes
quiet low before the frame, a full preamble and delimiter, and
three high bit times followed by quiet low at the end. The sender
can run from 9.999 to 10.001 Mbit/s. Each edge can move independently
from its ideal time. An edge on a sample may give either value.

The [check](../experiments/design2/combined/edge_bounds.py) compared
the model with the Verilog decoder for all 18,432 valid combinations
of state and input. It then followed every starting phase. After
each edge it kept the range of times the ideal edge could have had.
It widened the range whenever two paths reached the same state.
At the middle of a bit there are 42 states to check. Either next bit
gives the correct output and stays in that set. The check also tries
ending the frame from every state. This covers every payload length
in the decoder.

Here is the failure. Start the sender 508.702 ns after a sample at
9.999 Mbit/s. Advance the edges in the first 69 bits by 7.28 ns,
then delay the rest by 7.28 ns. The decoder takes the transition
between two zeros for the middle of a one. The first byte changes
from `0x02` to `0x22`. At 7.27 ns it comes through intact.

The [SPI replay](../experiments/design2/combined/edge_cases.py)
and [RTL pin test](../experiments/design2/combined/edge_pins.py)
use a 10 Mbit/s sender starting 509.375 ns after a sample. With
7.5 ns of displacement either way the boundary arrives seven samples
after the last midpoint. The same bit flips and the checksum flags
it. Frames with 7.25 ns of displacement pass before and after it.
The model and Verilog agreed over 84,476 clocks.

**What I did not check.** The proof stops at the decoder output.
The pin tests cover particular frames. They give no guarantee for
the store, a stalled reader, metastability, the pads or a cable.

### What happens at the pins when the host stops reading?

**The extra four slots preserve the last four requests.** The
[pin test](../experiments/design2/combined/log_pins.py) drives the
same 128-byte frame and eight requests twice. The host waits for the
end of the frame before reading anything. The SPI reads show four
entries and a stall with the ordinary queue, then eight entries in
order and no stall with packing on. Both runs gave the right address
replies, all 128 bytes and a good checksum. Clearing the chip left
all four control registers at zero.

The [three-feature circuit](../experiments/design2/combined/packing-checks.json)
matched all 108,594,361 clocks from the same 7,167 original chip
instances used in the eight-circuit comparison. Each storage version
passed 15 lockstep tests, 36 further checks of pins, collisions,
waits and bus accesses, and five feature tests. For each of the
16 data bits the proof compared the packed queue with an independent
eight-entry queue. Both cover statements were reached.

**What I did not check.** The pins here are RTL. The replay used
the inputs from the frozen model. These checks do not establish
timing, voltage drop or behaviour on a board.

### Can more of the software tests run through the pins?

**The whole chip reproduced 67 intervals of pin activity from 50 test
files.** Loading the programs over SPI and running them took 3,178,560
clocks in the [pin check](../experiments/design2/pin_replay/README.md).
The comparison covers 605,456 of those clocks. It checks the 15 data
outputs that reach the pins and all eight output enables. SPI uses the
other output. It caught a wrong output for one clock and a wrong enable
for one clock in two separate checks.

I wanted to take a wider set of programs through gates with delays.
Going through SPI lets us reuse the same inputs on a routed chip.

an idea seen in another public entry in this competition

I started with the first time a test enabled a machine and stopped
at the next register access or the end of the recording. I looked for
a short setup and at least three changes in output or direction.
I picked 68 examples across the test files, including separate cases
for different buses in the same file. The
[manifest](../experiments/design2/pin_replay/manifest.json) identifies
the 67 that drove a pin. The other case sent a CRC on bit 5 with the
output disabled. Several examples use the same
protocol.

The first try matched 54 intervals. The model tests can write a
register in one clock. Loading it over SPI takes longer, and a machine's
clock divider keeps running even while the machine is off. A wait before
the last SPI command restored the phase in ten cases. One of those also
needed four data lines for the FIFO write. In three other cases the
program had to take back the SPI input pins. I checked that the line
levels could never send a command during the handover.

I ran all 67 original software tests on the two-feature design with
the tests from `9c0d8b7`. The model and Verilog agreed on 271 simulated
chips over 2,257,900 clocks. The pin recordings from those runs gave
the same inputs and expected outputs as the frozen chip. The whole-chip
RTL passed all 67. In a second simulator the first 15 intervals agreed,
then my reader treated the last newline as an extra record. I added
an explicit end marker. The four cases with shared inputs or four
data lines passed in both simulators.

**What I did not check.** This comparison covers the recorded intervals
after enable. It omits SPI readback, the loading clocks and the rest
of each test after its next host access. The simulated clock is
20,834 ps. Programs written for other clocks keep their cycle counts
and change their signalling rate. These figures are for RTL.

### The same two features at three densities

**All three builds passed.** Each uses the second address comparator
and the 48 MHz Ethernet receiver. The weakest setup is at the 40%
request, the weakest hold at 48%. The 40% request leaves more hold
margin and uses less cell area than either alternative.

| Request | Start | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Grid | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [40%](../experiments/design2/results/routed-40.json) | 46% | 42,345 | 615,063 | 3,121,115 | +0.8361 | +0.1905 | 0 | 0.209 | 0.193 |
| [47%](../experiments/design2/results/routed-47.json) | 47% | 42,906 | 624,063 | 3,146,900 | +0.9732 | +0.1881 | 0 | 0.196 | 0.207 |
| [48%](../experiments/design2/results/routed-48.json) | 48% | 42,600 | 618,906 | 3,111,089 | +0.8656 | +0.1793 | 0 | 0.304 | 0.308 |

| Request | Extra cells | Extra area (µm²) | Extra wire (µm) | Setup before repair (ns) | Hold before repair (ns) | Nets changed | Larger gates | Pins delayed |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 1,121 | 12,245 | 127,645 | −0.811378 | +0.129900 | 29 | 30 | 16 |
| 47% | 1,646 | 20,788 | 130,783 | −0.005922 | +0.159944 | 12 | 12 | 3 |
| 48% | 1,275 | 18,136 | 90,337 | −0.468054 | +0.032611 | 45 | 26 | 50 |

The extra costs compare the finished route with the frozen chip at
the same request. The SRAM is unchanged. Cell area rose by 2.03% to
3.45% and wire length by 2.99% to 4.34%. No timing difference from
the frozen chip is large enough to claim a speed gain.

To repeat the trial, run `python3 experiments/design2/routed.py ../bus`
in a full checkout and follow the [layout instructions](../experiments/design2/README.md#layout).
The staged source tree for `src/` is
`9ee3be291a15e3c1265f8ba729b41dde86263eca`. The program uses
`PIN_MATCH_B` at `0x67` and `MRX_CLOCK` at `0x69`. The routing
repair needs no register.

I compared the three placements with the previous attempt. Only
the routing script, two layout tools and two new layout test files
differ. I checked all ten inputs by hash and ran the full repair
from `Project.RepairRouting` on each placement. The script read
each placement's own paths and guides. At 40% the finished netlist
and DEF file matched the earlier build byte for byte. At
48% the router added one more antenna diode during repair.

| Request | Slew, capacitance and fanout violations before repair | Unused clock outputs | Layout markers inside SRAM | Outside SRAM |
| ---: | --- | ---: | ---: | ---: |
| 40% | 13, 7, 1 | 15 | 115,236 | 0 |
| 47% | 11, 6, 1 | 13 | 115,235 | 0 |
| 48% | 10, 10, 3 | 17 | 115,234 | 0 |

After repair there were zero timing, slew, maximum capacitance, fanout,
routing and antenna violations. The unused clock outputs have
no load. No other driver lacked a wire delay. Only the unused
enable input remains open. Both supply rails connected. All 22
stripes met the SRAM and there were zero overlaps.

The layout matched the schematic on each build. All ten prechecks
passed, including the separate rule check in KLayout. Each routed
netlist matched the one used for timing. Each passed both equivalence
checks, the latch check on 2,963 latches and 64 pin tests. Separate
runs detected a planted fault on each of the three netlists.

**What I did not check.** I reused placement, including the first
clock tree. The flow uses the usual memory exception for markers
inside the SRAM. The KLayout rule check ran in precheck. The
optional in-flow KLayout checks were off. These pin tests use
digital gates without annotated delays. I did not measure a chip.

### Four more checks on each routed netlist

**The same four pin tests passed on all three placements.** I ran
these separately from the 64 above. One sends a maximum-length frame
using the original 40 MHz program. The other three check the 48 MHz
receiver on a full frame after a damaged one, the switch between
digital full-speed USB and Ethernet without reset, and the response
to a sudden shift in edge times. The last test expects a bad checksum
outside the receiver's guaranteed range and checks recovery.

I matched the [netlist hashes and test names](../experiments/design2/combined/frame-results.json)
to the three timing reports. Each test ended at the same clock as in
RTL. The three new cases also passed model replay over 366,363,
249,582 and 84,476 clocks respectively.

**What I did not check.** These tests do not include gate or wire
delays. Switching protocols does not test simultaneous operation.

### Routing the revised CRC with the new repair

**The first attempt stopped before timing.** At the 40% density request,
the computer ran out of working memory while another build was
checking voltage drop. The detailed router stopped after 1 hour,
49 minutes and 55 seconds of build time. I kept the [ten input
hashes](../experiments/design2/failed/crcroute-interrupted-40.json)
for a repeat with the same placement, configuration and routing code.

The last report was 30% of the way through optimization round 3.
It showed 20,411 violations while the router was still moving wires.
That count cannot tell us how many would remain at the end.

**What I did not check.** This attempt gives no final area, wire
length, slack, grid, voltage drop or GDS result. The earlier timing
numbers for the original CRC do not describe this circuit.

### Which files would change on the chip?

**Six files in `src/` differ from the frozen chip.** The
[review command](../experiments/design2/README.md#read-just-the-combined-change)
reconstructs one patch containing both features and the routing
repair. In the candidate, the model, register definitions, driver,
proofs and tests travel with that patch. It changes no existing test.

| File in `src/` | Added lines | Removed lines | Purpose |
| --- | ---: | ---: | --- |
| `mimic_core.v` | 38 | 36 | Connect both features and decode the new registers |
| `mimic_mrx.v` | 97 | 37 | Choose where to sample a 10 Mbit/s signal at 48 MHz |
| `mimic_regs.vh` | 3 | 0 | Name the two registers and the virtual pin |
| `config.json` | 3 | 0 | Turn on timing repair after global routing |
| `librelane_plugin_mimic_repair.py` | 16 | 3 | Select the repair steps |
| `mimic_repair.tcl` | 89 | 5 | Place the changes and update the wiring |

The diff has 40 files in all. I checked that it produces the same
`src/` tree as the three complete layouts. Applied to `adcfebc`, it
produces the full tree used in the latest software comparison.
The standalone experiments, measurements and notebook stay separate.

**What I did not check.** I did not apply the patch to a branch for
tapeout or run a remote layout. Adopting the design would require
a new build of record.

### Did the follow-up programs still work?

**All 135 tests passed on the frozen chip and on the two-feature
chip.** These are second attempts at eight problems. They are
separate from the three blind rounds. Each run matched the original
replay table in `verif/heldout/second` at `9c0d8b7` byte for byte.

| Program directory | Tests | Simulations | Clocks |
| --- | ---: | ---: | ---: |
| `aud` | 16 | 23 | 138,138 |
| `caliper` | 10 | 13 | 622,710 |
| `cjtag` | 4 | 7 | 19,293 |
| `ir_irmp` | 51 | 81 | 6,196,618 |
| `lfast` | 15 | 15 | 180,129 |
| `lpc` | 12 | 12 | 63,585 |
| `seven_segment` | 9 | 9 | 46,428 |
| `z80` | 18 | 18 | 46,200 |
| Total | 135 | 178 | 7,313,101 |

I saved the control inputs, ran those same inputs through the
combined Verilog and found zero differences. The [record](../experiments/design2/combined/followups.json)
includes the input and binary hashes. A [test](../experiments/design2/test_followups.py)
rebuilds the counts from the original table and checks the program
tree. The five unit tests for the fault tool passed on both checkouts
as well.

**What I did not check.** These are digital simulations. Running
the same cases again does not increase the number of independent
examples. I did not take these follow-up programs through gates
with delays.

### What changes when the wires take time?

**All 67 pin intervals passed at both timing corners.** I also
checked a change of protocol on all three layouts at both corners.
The clock ran continuously. The host read eight bytes from the
digital full-speed USB device, acknowledged them and got a NAK
when it tried again.
It then started the Ethernet receiver and two address responders
over SPI. The host tried all eight combinations of address and
select five times while the receiver took in a 65-byte frame.
There was no reset between protocols.

The [long exchange](../experiments/design2/delays/README.md) matched
RTL on 350,840 rising and falling edges, starting at reset release.
I checked 20,280 SPI sampling instants. The same 1,662 individual
output changes occurred in the same 1,591 clocks. No bit changed
twice in one clock. A test with an extra 10 ps pulse failed the
comparison even though the output looked right at both sample times.

| Request | Corner | Cell paths | Wire delays | Latest change (ns) | Largest skew (ns) | Shortest time MISO was stable before a read (ns) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 40% | Fast | 94,516 | 97,358 | 2.875 | 0.357 | 35.002 |
| 40% | Slow | 94,516 | 97,358 | 5.682 | 0.992 | 33.630 |
| 47% | Fast | 95,090 | 97,919 | 2.165 | 0.354 | 35.412 |
| 47% | Slow | 95,090 | 97,919 | 4.616 | 0.605 | 34.092 |
| 48% | Fast | 94,775 | 97,613 | 2.137 | 0.241 | 35.375 |
| 48% | Slow | 94,775 | 97,613 | 4.790 | 0.574 | 34.006 |

The latest change is measured from the rising clock edge. Skew is
the time between the first and last output changes in the same
clock. MISO is the reply wire to the host. It changed to or from
an unknown value twice in each run, including RTL. It was known at
every SPI sample. The model and ordinary Verilog replay also agreed
on this workload over 178,553 clocks. That test allows a fixed time
for USB. The pin test moves on when the live USB peer finishes.

For the [67 shorter tests](#can-more-of-the-software-tests-run-through-the-pins)
I used slow at 40% and fast at 48%. I checked the same 605,456
clocks out of 3,178,560 in each run. Both used the original input
recording. The [results](../experiments/design2/delays/results.json)
match each netlist to its timing file. All 16 memory output bits
appear in the wire log. The extra memory path in the simulation
starts on a test clock tied low.

**What I did not check.** The simulator applies unconditional cell
paths and nominal extracted wire delays. It ignores 54,793 conditional
paths and 5,574 timing-check blocks. The adapter uses one extreme
delay for the memory output vector and drops one unsupported memory
timing-check block. Static timing is still needed. I used a period
of 20,834 ps for equal half cycles. There is no pad or cable model.

### How fast could the receiver fill a queue?

**The receiver can deliver ten bits every 47 clocks.** Planning for
the nominal ten bits in 48 clocks can underestimate the traffic.
In any C clocks, the number of successful bit reads is at most
`(10 × C + 101) / 47`, rounded down. This includes any bit left
waiting when the interval starts.

I searched the model first. The [search](../experiments/design2/arrivals/README.md)
closed over 6,303 states that determine the time of a read.
The first formal run rejected the two clock edges. I enabled the
solver's two-edge check. An attempt to expose an internal signal
on the parameterized receiver failed, but the proof using the
ordinary ports finished without it.

The [proof](../experiments/design2/arrivals/results.json) covers
arbitrary input samples, including noise. The solver found three
reads in four clocks. Changing the divisor to 48 failed on the
same step. I checked both the short burst and a repeating sequence
of ten reads in the Verilog. With the second sequence the receiver
returns to exactly the same state after 47 clocks.

**What I did not check.** The receiver stays on in tracking mode
from reset. The examples permit arbitrary digital inputs and read
times. I did not require the inputs to describe a valid frame or
the reads to come from a particular program.

### Can the shipped receiver really make only three writes in 16 clocks?

**Yes, even if the receive queue fills.** The
[program proof](../experiments/design2/arrivals/stream/README.md)
uses machine 0 and one command to listen. I left every incoming bit,
its arrival time and the queue full signal free. It takes 16 bits to
make each ordinary push. The program can also push the partial word
and the checksum verdict. The solver reached three pushes in one
window at instruction addresses 14, 17 and 19.

The program takes at most 12,145 bits. This includes one extra bit
to detect an oversized frame. The cap is 761 pushes. Changing the
push threshold to eight bits broke the bound. I first expected a
full queue could make the watchdog repeat a push. The watchdog counts
a wait for data. A blocked push simply waits. I stopped that search
and a slower proof once induction had covered all queue stalls.

The first induction attempt started with a count of 61 bits before
the two-bit read. That state is unreachable. A second attempt started
with the wrong value of X during setup. I added assertions about the
partial word and each step that builds the bit limit. The solver proved
these too.

**What I did not check.** The proof counts transfers. It does not
check that the bits came from a legal frame or that a program
that the host changes while running would obey the same limits.

### How long can a memory transfer wait?

**The memory can keep up with those pushes.** At most three of
the eight receive slots fill when the host reads status no more
than once per four clocks. The [controller proof](../experiments/design2/arrivals/stream/results.json)
uses both streams. The input can be any sequence meeting the two
limits above. The transmitter can stop taking data at any time.

| Host traffic | Most receive slots used | Clocks to take the head word | Clocks to deliver a transmit word |
| --- | ---: | ---: | ---: |
| Idle | 2 | 3 | 5 |
| At most one status read in four clocks | 3 | 5 | 6 |

Both times include the transfer clock. The transmit queue needs
space throughout the wait. The solver reached each limit on the
frozen and combined chips. Reading status every clock failed the
check on both.

I started with an eight-clock transmit limit. An early induction
step allowed a leftover write in lookup mode. I added a check that
this mode stays off. With the host idle, six clocks also passed
but I found no wait that long. The five-clock check passed with
a witness. Two clocks to take a receive word failed at step 8.
With reads, a first attempt at seven transmit clocks allowed a
backlog in the induction step. The final check proves the tighter
limits together and checks the order of the memory addresses.

**What I did not check.** This is one pair of streams with no page
change, lookup or host access to memory. The tests count queue
entries and check addresses. They do not say it is safe to reuse
a memory location before the other stream has finished with it.

### Can a read for the host replace a waiting transmit word?

**The transmitter keeps its own word.** Loading the end of the
memory leaves the host pointer at address zero. When the receiver
writes there, the controller reads the address again so the host
has an up-to-date copy. If the transmit queue was full, the earlier
reply for the transmitter can still be waiting.

I [proved the data and address checks](../experiments/design2/arrivals/stream/README.md#which-word-reaches-each-destination)
on both versions of the controller interface. The proof covers all
16 bits of every word, every loading length from 36 to 763 words,
arbitrary stalls and arbitrary gaps between the host writes. It
keeps the earlier test of the service time separate. A status read
on every clock can stop progress.

The first induction allowed a state with a pending random write when
that mode was off. I added assertions to prove the mode stays off
and to track the two pending words. Both proofs then passed by
induction. The solver reached all five examples, including a receive
write and a different transmit word delivered in the same clock.
Choosing the wrong half of a receive word broke the check at step 44.
Expecting the new reply for the host in place of the transmit word
broke it at step 46. I required an actual intervening read in the
second test because an arbitrary change on an idle port would have
been enough to fail my first version.

**What I did not check.** The controller sees an arbitrary value
on the memory's output. The proof checks where that value goes.
It does not prove the memory contents, queue contents, host timing
or the safety of overwriting an address.

### Does the latest software use the same clocks?

**The chip with both changes matched every clock of the frozen
software tests.** I repeated the full software suite for the three new
groups of examples and page checks. These include the register log
of a serial port, making a waveform and setting up the lighting bus.
I tested each revision with its own pages and without changing its
programs or tests.

| Revision | Chip | Passed | Expected failures | Skipped | Chips simulated | Clocks compared |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [`1178ea6`](../experiments/design2/combined/reader.json) | Frozen | 2,863 | 32 | 0 | 7,168 | 108,600,402 |
| [`1178ea6`](../experiments/design2/combined/reader.json) | Both features | 2,898 | 32 | 0 | 7,236 | 109,329,146 |
| [`9c0d8b7`](../experiments/design2/combined/reader2.json) | Frozen | 2,871 | 32 | 0 | 7,170 | 108,602,708 |
| [`9c0d8b7`](../experiments/design2/combined/reader2.json) | Both features | 2,906 | 32 | 0 | 7,238 | 109,331,452 |
| [`adcfebc`](../experiments/design2/combined/reader3.json) | Frozen | 2,882 | 32 | 0 | 7,170 | 108,602,708 |
| [`adcfebc`](../experiments/design2/combined/reader3.json) | Both features | 2,917 | 32 | 0 | 7,238 | 109,331,452 |

The last group adds eleven checks of how the pages explain the
choice of 48 MHz. Those checks use no chip clocks. All 292 focused
tests passed on both chips. The eight trials matched the same 8,347
clocks of the focused recording.

The runs above use the model and Verilog of the same chip. The two
changes add 35 tests. I also kept the frozen chip's input and answer
recordings and replayed them on the new Verilog. All 108,602,708
clocks of the latest recording agreed. All eight variants matched
the new examples. The 32 expected open-drain failures stayed the same.
As before, 43 deliberately altered models ran in Python only.

At `1178ea6` the terminal closed before saving one exit status.
I checked the frozen run's final summary of 2,740 passes and 32
expected failures against all 2,772 test identifiers and 104,740,371
clocks. I ran the 123 device cases separately. All five other suites
returned successful exit codes.

**What I did not check.** I did not repeat all the earlier physical
builds for these page and test changes. The hardware sources are
identical. The common recording leaves the new controls off.

### What happens to the Ethernet timing allowance after routing?

**Input 6 still allows ±6.02 ns in the digital model.** The
earlier ±7.27 ns result assumes equally spaced samples. The rising
and falling edges use different paths through the chip. I checked
both paths on the three combined layouts at all three cell corners.

The table gives the remaining allowance in picoseconds. The first
three columns of results are for input 6 as in the ping test. The
last gives the smallest value over all 16 inputs and all three
corners at that density. Inputs 8 to 10 also carry the SPI signals.

| Request | Fast (ps) | Typical (ps) | Slow (ps) | Least across all inputs (ps) |
| ---: | ---: | ---: | ---: | ---: |
| 40% | 6,583 | 6,366 | 6,023 | 5,801 |
| 47% | 6,725 | 6,538 | 6,293 | 6,198 |
| 48% | 6,811 | 6,686 | 6,453 | 6,181 |

[OpenSTA](../experiments/design2/sampling/README.md) read the
final netlists, constraints and extracted wires. Reloading the
exported constraints reproduced each setup and hold slack within
1 ps. I checked the setup and hold limits for each edge of the
clock on every input. That makes 576 timing paths.

For example, the widest interval for input 6 was at 40% in
the slow corner. The limits from the two samples run from -1,226 to
1,268 ps relative to their respective clock edges. A constant delay
only shifts the phase of the frame. Allowing the sample to move
either way from the center costs 1,247 ps. Subtracting that from
7,270 ps leaves 6,023 ps.

A [second calculation](../experiments/design2/sampling/alternate.py)
kept separate intervals for rising and falling samples. It checked
both starting edges, every phase of the preamble, every possible
payload and the end pulse. It confirmed the [allowances](../experiments/design2/sampling/results.json)
for all 144 combinations. The least was 5,801 ps. The original
failure at 7.28 ns still applies to the ideal sampling model.

**What I did not check.** I assumed a 50% duty cycle and that each
sample settles to one value in time for the next register. Either
value is allowed near the edge. This check cannot predict how long
metastability lasts. It excludes pads, package, board and cable.

### What if one half of the clock lasts longer?

**The combined chip still cleared the required margins when the
clock was high for 45%, 50% or 55% of each period.** The receiver
samples on both edges of a 48 MHz clock. At 45% the second sample
comes about 1.042 ns early. At 55% it comes that much later.
The tightest pulse still had 8.848 ns to spare.

| Request | Time high | Setup (ns) | Hold (ns) | Pulse margin (ns) | Input 6 (ps) | Least of 16 inputs (ps) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 45% | +0.836044 | +0.190503 | +8.8475 | 5,502 | 5,280 |
| 40% | 50% | +0.836044 | +0.190503 | +9.8892 | 6,023 | 5,801 |
| 40% | 55% | +0.836044 | +0.190503 | +9.1440 | 6,462 | 6,321 |
| 47% | 45% | +0.973166 | +0.188119 | +8.8588 | 5,772 | 5,677 |
| 47% | 50% | +0.973166 | +0.188119 | +9.9005 | 6,293 | 6,198 |
| 47% | 55% | +0.973166 | +0.188119 | +9.0300 | 6,152 | 6,152 |
| 48% | 45% | +0.865564 | +0.179285 | +8.8557 | 5,932 | 5,660 |
| 48% | 50% | +0.865564 | +0.179285 | +9.8974 | 6,453 | 6,181 |
| 48% | 55% | +0.865564 | +0.179285 | +9.0386 | 6,168 | 6,168 |

I used the same final wires and libraries in all
[27 timing runs](../experiments/design2/sampling/shapes.json).
Each row gives the least margin across the three corners.
The exported constraints give the period to four decimal places.
That accounts for the small difference from the original setup
figures. At 50% all slacks repeated within 1 ps.

The last two columns show how far a line transition may move either
way in the digital Ethernet check. I repeated the [proof](../experiments/design2/sampling/bounds.py)
for each input. Allowing both the earliest and latest samples from
all three clock shapes in the same calculation left at least
5,404 ps on input 6 and 5,280 ps across all inputs.

**What I did not check.** These are three fixed clock shapes. The
input result assumes the same limits on line rate and the receiver
start as the earlier proof. It gives no guarantee for a clock that
changes shape while a frame is arriving.

### Do the extra load checks flag any connected signals?

**No.** The normal build checks for too much capacitance. I also
asked for loads below the 0.001 pF minimum. In order of increasing
placement request, this produced 16, 14 and 18 flags on the combined
chip. All three clock shapes and corners gave the same counts.
The original and higher-hold layouts both had 15, 12 and 24 flags at
50% high time. This added eighteen control runs.

The [netlist check](../experiments/design2/sampling/loadcheck.py)
identified the external driver assigned to the unused enable input
and the open outputs of cells that balance the clock tree. Their
inputs load the clock. Their outputs drive nothing. All reported loads
were exactly zero. A connected gate or an unexpected driver fails
the check. The separate queries for minimum period and clock gating
gave no paths to measure.

**What I did not check.** I did not change a driver or its load.
There is no measurement of a board clock, metastability or pad
timing here.

### From 117 to 1,514 bytes at 48 MHz

**The frozen chip can send a full Ethernet frame at 48 MHz.**
The two-feature chip can receive one and answer it at that same
clock rate. The [new program](../experiments/design2/paced48/README.md)
takes 1,514 bytes before the checksum. It uses the existing line
coder and stores bits instead of the level of the wire at every clock.

At 10 Mbit/s each bit needs 4.8 clocks. The transmitter needs a
tick for each half bit. Five ticks in twelve clocks give the right
rate. Machine 1 changes flag 7 every twelve clocks. Machine 3 sees
each change on input 23 and restarts its divider. Its ticks fall on
clocks 0, 2, 5, 7 and 10 in each group of twelve. This keeps the error
within 0.4 clocks, or about 8.33 ns. Stopping the marks during a
packet made the output drift and the independent reader rejected it.

The extra cost is a machine, an interrupt flag and a checksum on
the host. Machine 1 uses two instructions and machine 3 uses 19,
including an idle link pulse. Two assemblers agreed on all 21 words,
both wrap points for each program and the pulse entry at 12.
No register, cell, wire or clock setting changes. The physical
figures for the frozen and combined chips still apply.

When machine 0 is listening, 761 of the 1,024 words belong to the
receiver. That leaves 263 words for transmission, enough for 514
bytes plus the eight-byte preamble and delimiter and four-byte
checksum. The host can send a short frame while a maximum frame
comes in. For a long reply it must first read the request. It can
listen again when the reply ends.

| [Replay](../experiments/design2/paced48/results.json) | Tests | Simulations | Clocks | Differences |
| --- | ---: | ---: | ---: | ---: |
| Frozen, send only | 15 | 15 | 1,083,045 | 0 |
| Combined, including receive and reply | 17 | 17 | 1,460,826 | 0 |
| Combined, start phases and link pulse | 2 | 72 | 273,348 | 0 |
| Combined, lengths 0 through 1,514 | 1,515 | 1,515 | 47,813,818 | 0 |

I started in the model. The receiver got a full-size ping while
the sender sent 514 bytes. I checked that asking for 515 bytes
failed without damaging the received frame. A separate test sent
514 bytes through SPI and looped the signal back to the input.
The link pulse test first used 216 ticks. In all 48 cases the
command came after the pulse. At 240 ticks the commands fell on
both sides of it. The separate launch test tried all 24 start phases.

**What I did not check.** The sweep uses one payload per length.
Frames shorter than 60 bytes are padded. I did not test a physical
network, two simultaneous maximum frames or a second packet arriving
while the transmitter owns the receive buffer.

### Will the half bits drift apart?

**The time of every write is correct for any data and any start
clock.** I checked [both machines](../experiments/design2/paced48/formal/pace_check.v)
together. I used their real instructions and configuration on the
frozen chip and on the combined chip. The proof covers one packet
of 1 to 65,536 bits. It requires the direction change within 48
clocks of the command. It checks every half bit, the pulse at the
end and the return to idle with an empty shifter.

I first tried to prove this by searching for an invariant automatically.
The first run hit a memory limit and the second timed out. Four
induction attempts left open states the sender never reaches. The
counter could be running after a completed packet, a delay could be
active at the wrong instruction, or the reference queue could have
a different header or unused bits. I added checks for reachable
states and compared just the remaining payload bits. Those checks
are themselves proved.

The first proof had a word ready even after the payload ended. The
[final proof](../experiments/design2/paced48/proof.json) supplies
exactly enough words. Induction passed with depth 54. The solver
reached idle after a complete last word at step 127 and after a
partial one at step 132. Turning off edge synchronization broke the
check at step 27. Turning off Manchester coding broke it at step 28.

**What I did not check.** The proof makes each word available on
demand and turns off the idle link pulse. It checks the sender's
output requests. It omits the SRAM, the final pin selection and
the external line circuit.

### Can the memory keep up?

**The transmitter gets a word within 16 clocks when its queue has
space.** The sender takes at least 76 clocks to put each complete
16-bit data word on the line. The [controller proof](../experiments/design2/paced48/formal/service.v)
allows the receiver to start with eight words waiting and accept
three more in any sixteen clocks. The host can take any two of four
clocks for ordinary status reads. The bound includes the delivery
clock and needs continuously available space.

My first model of the queue had four slots. It gave a bound of 12
clocks. The driver joins the two queues for eight receive slots, so
I repeated the proof for eight. I also checked the memory addresses.
Induction first left open the address of a stalled stream. Proving
the limit on words left even during a stall fixed that gap.

The [final runs](../experiments/design2/paced48/service.json) reached
the full 16 clocks on both chips. The memory controller took ten
receive words and the host took three reads during that interval.
The transmit stream had 263 words left. A test that offered a receive
word every clock broke the bound at step 19. Requesting one extra
transmit word while receiving put the start address at 760, the last
word reserved for the receiver. That failed at step 4.

**What I did not check.** This proof starts the streams without
page changes, table lookups or other store accesses. It checks
the addresses and the time of a transfer. It does not prove the
data in memory, the stated traffic limits or a continuous transfer
from the SRAM to the pins.

### Will a real network stack accept the first reply?

**Linux got the first ping back, with all 1,472 payload bytes.**
The [test](../experiments/design2/paced48/linux_link.py) runs a
private virtual network. The kernel first asks which Ethernet
address to use. The host arms the receiver again before sending
the short address reply. The simulated line then puts the first
full-size echo request 9,600 ns after the end pulse of that reply.

The host uses SPI at eight chip clocks per bit. It reads the
request, checks the frame and writes the reply. Both packets have
1,514 bytes before the Ethernet checksum. The kernel required a
single reply to its one request. The model passed first. The
[replay](../experiments/design2/paced48/link.json) agreed with
the combined Verilog on all 719,000 clocks.

**What I did not check.** The model clock pauses while waiting
for Linux. The kernel talks to the model. The Verilog receives the
same sampled inputs afterwards. This does not measure throughput,
response time on a board or packets arriving during a long reply.

### Can the routed chip return a full ping through its pins?

**All three layouts returned all 1,472 payload bytes.** The
[pin test](../experiments/design2/paced48/pace_pins.py) puts a
1,514-byte request on one input at a frequency offset of −100 ppm
with up to 6 ns of jitter. The host reads the request through SPI
and writes the reply the same way. A separate receiver reads both
output pins and checks the frame, the reversed addresses and the
checksums. It also checks which wires the chip drives.

The RTL and all three [gate runs](../experiments/design2/paced48/pins.json)
finished at the same simulated time, 14.183355103 ms. That includes
configuration, data transfers and fixed waits. This brings the
number of routed pin tests on each layout from 68 to 69.

**What I did not check.** I used gate logic without delay annotation
for this ping. I did not measure network latency or connect to
a physical Ethernet line.

### Could one frame overwrite another?

**The sender has at least 18,608 clocks to spare at every shared
address if both directions start together.** That is about 388 µs
at 48 MHz. The result applies to one transfer in each direction,
with link pulses off. The host can read status at most once in
four clocks. The host must leave other registers and the memory
alone during transfer.

The [new checks](../experiments/design2/schedule/README.md) first
look at the bit count. The sender takes it within three clocks
while parked. With twelve idle clocks after setting up the streams,
at least two more words are in the transmit queue at launch.
The queue stays supplied even with a request every seven clocks.
A read of either program counter costs the controller the same
bus slot as a read of interrupt status. Reading memory data changes
the next state and fails that comparison.

I timed the reads of the sender for all lengths from 1 to 65,536 bits.
The first data word leaves the queue 8 to 31 clocks after the start
write. The second follows 82 clocks later. Later gaps are 76 or 77
clocks. The solver found examples of all five limits. Turning off
automatic pulls broke the first check at step 5. Allowing a read every
clock broke the queue reserve at step 24. Requiring a gap of at least
77 clocks broke the sender check at step 330.

The widest overlap covers addresses 261 through 760. At address
760 the sender must have fetched its word by clock 38,459. Even the
fastest input allowed by the receiver proof cannot reach that
address before clock 57,067. Two integer solvers and a separate
loop over all 125,250 combinations of length and shared address
gave the same minimum difference.

My first proofs allowed unreachable starting states in the induction
step. For example, the sender could be waiting for its first word
after three words had already gone. I added assertions tying the
counts to the program counter. A shorter proof first counted a bit
twice on its second half. It failed at step 29. Correcting the tick
count fixed that proof too. The published check uses the simpler
88-step induction. One trial could not see the divider because
the proof tool rebuilt the machine with its parameters. Setting the
machine number before exposing the counter fixed it.

The first search for examples had found four of the five limits
by step 211. After the proof passed, I stopped that search in favor
of two specific launch times. The new search reached all five limits
by step 330. The proof keeps all launch times and data free.

**What I did not check.** The proof combines separate circuit bounds.
It does not prove the entire host and chip together. The margin
does not apply to a receiver armed early, a second packet or another
user of the store. The result gives no electrical guarantee.

### How many UARTs fit on one machine?

**One machine sent 15 different messages at the same time.** This
covers the five-transmitter demonstration with three machines to
spare. It does not replace a fifth machine for independent programs.
The [sender](../experiments/design2/parallel/README.md) takes 14
instructions and the joined transmit queue. It adds no registers,
cells or wires and the layout stays the same.

All lines start a byte together. The host lays out the data by bit
position. The program writes a row of up to 15 bits at once. Output
11 stays with the SPI host. The machine waits until it has all the
data for one byte on every line. If the host pauses after writing
only three of the four words, every line stays high.

The queue alone holds two bytes per line. Using the entire store
takes this to 128 bytes each. At that length all 1,920 bytes arrived
at four chip clocks per bit. I also sent both sets of messages from
the fifth-machine tests at 16 clocks per bit. Another run used
one machine for five lines and the three other machines for one
line each at three different rates.

The [19 tests](../experiments/design2/parallel/results.json) passed
in the model and matched the Verilog for 259,081 clocks on each
chip. Two assemblers agreed on the program.

The first induction attempt allowed a Manchester transition left over
from an earlier program. I added an assertion proving that the
machine never requests one. A search that started with an empty
queue could not show two characters without waiting in 97 clocks.
Filling the queue took too long. I made its initial level free from
zero through eight. Induction still passed. The solver reached a
start after waiting at step 10 and the last data bit of a second
consecutive character at step 78. Reducing the required queue level
by one failed at step 5. Shifting eight bits in place of 16 failed at
step 14. Both chips gave the same results.

[The pin test](../experiments/design2/parallel/lanes_pins.py)
checked five outputs and then 15, including a read of the chip ID
over SPI during the second burst. The RTL and the three routed
netlists all finished at 917,008.510 ns.

**What I did not check.** These are digital results. I did not put
delays on the gate tests, measure switching noise with 15 outputs,
or connect an external UART. The proof takes the data words as
given. It does not include the host or the memory controller.

### Two complete Modbus receivers using the original chip

**The frozen chip checked two Modbus requests at the same time
and kept the bytes of both.** The [second checker](../experiments/design2/line_crc/README.md)
is a program. It works on the combined chip too. It costs 31
instructions on machine 1 and nine on machine 2. Machine 0 uses the
original receiver and the hardware CRC. Machine 3 stays free.
There is no change to the register map, cell count, wires or timing.

The new program keeps the 16-bit remainder in the output shift
register. If the next bit changes the checksum, it must invert
bits 0, 13 and 15 after shifting right. It copies the word in five
groups, changing the polarity between groups. That fits in 32 ticks
per data bit. A second program takes the same samples and keeps the
bytes. The host reads the bytes and the verdicts. It does no
checksum calculation.

I checked all 131,072 combinations of a remainder and an input bit.
Two assemblers agreed on all 40 instructions, wrap positions and
public labels. My first version had used a reserved name for a
label. Changing it let the second assembler read the program.

The 11 [software tests](../experiments/design2/line_crc/results.json)
passed in the model and matched the Verilog of each chip on
2,012,035 clocks. They include every single-bit error in either
eight-byte request, 256-byte frames, timing differences between the
two senders and a queue overrun. The driver stops on an overrun
because it may have lost the link between a frame and its checksum.

The [proof](../experiments/design2/line_crc/formal/two.v) checks
the two new programs with every input sample free and room for
every push. The first attempt at induction allowed a one in a
part of the byte that no sample had filled. Proving those bits
were zero made induction pass. A separate comparison covers
fractional dividers and all 16 input choices.

Removing a tick before the byte sample failed at step 54.
Dropping one inversion failed at step 72. The search for examples
hit a memory limit one step short of the last result. With more
space it reached a byte at step 281, a nonzero remainder at 1,338
and a zero remainder at 1,658. Both versions of the chip gave the
same results.

The [pin test](../experiments/design2/line_crc/dual_pins.py)
used an SPI host and two transmitters with bit times of 8,773.021
and 8,596.153 ns. Each pair of requests overlapped. Both passed,
then only the second, then only the first, then neither. Both
passed again after the errors. The RTL and each of the three
routed netlists finished at 6,514,213.865 ns.

**What I did not check.** The pin tests used no gate delays. I did
not test transceivers, parity or every kind of serial error. This
uses machines for the second checksum and is specific to this
polynomial. The proof assumes the host drains the queues in time.

### Can the same hold rule help the combined chip?

**Two pins stop it at 48%.** They share a driver. A delay on that
wire would help hold, but it would also use some of the time left
for setup. The rule stops at any pin with less than 0.275 ns of hold
and less than 1.200 ns of setup. Both of these pins are below both
limits.

| Request | Pins below 0.300 ns hold | Pins selected at 0.330 ns | Hold and setup at the stopping pins (ns) |
| ---: | ---: | ---: | --- |
| 40% | 86 | 133 | None |
| 47% | 54 | 87 | None |
| 48% | 229 | Stopped | +0.231743 and +1.119704, +0.263249 and +1.096657 |

I checked the [same six extracted reports](../experiments/design2/reserve/overlap.json)
with the reset threshold set first to 0.330 ns and then to 0.400 ns.
The answers were the same. Each report covers 2,000 different
endpoints. The larger reset threshold needs a reset path above it
to show that the report goes far enough. The first synthetic test
left that path out and the selector rejected the input. Adding it
let the test check both stopping pins.

My first report went into the directory for completed layouts.
Three checks tried to read it as another build. I moved the
comparison out of that directory and kept all build checks intact.

**What I did not check.** This was a test of the selection rule.
I did not change the combined layout or measure a new timing,
area, wire or power result. Only the frozen design has demonstrated
at least +0.300 ns of hold at all three densities.

### One SPI target can exchange 20 bytes each way

**A controller sent and received 20 bytes without waiting for the
host.** The shipped SPI target puts each byte in a word, so each
queue holds four bytes. The [burst target](../experiments/design2/spi_exchange/README.md)
packs four bytes per word. Four words in a queue and one in a
shift register make 20 bytes. It uses 27 instructions on one
machine. It changes no register, cell, wire or timing path.

The cost is that the host has to arm it before each exchange and
prepare the entire reply. It works down to a single bit. It can
also report an empty selection. A 161st bit is an error.

The first version loaded the next word by instruction. With a
12-clock pause before bit 32 and eight clocks per half bit, bit 33
appeared two clocks late. With nine clocks per half bit the worst
case arrived just on the edge. Ten gave two clocks to spare.

Automatic refill gave three clocks at the word boundary with eight
clocks per half bit. Then [a test](../experiments/design2/spi_exchange/edges.py)
found the second version could miss an extra bit with seven clocks
per half bit. A pause of 13 or 37 clocks made the watchdog return
too late. Moving one jump fixed that case. Both failures still
reproduce on the earlier programs.

At 48 MHz the final program allows **3 MHz SPI** in the digital
model. The [pause search](../experiments/design2/spi_exchange/formal/sweep.py)
checked 6,276 states at the ends of high and low intervals and
6,595 ways to stop. It allows arbitrarily long pauses. With eight
clocks per half bit there is one clock to spare after the two input
synchronizers. Seven can use it all. Allow 12 clocks after
selecting and 32 after releasing select.

On each chip the [machine check](../experiments/design2/spi_exchange/formal/burst.v)
matched a step of the search for arbitrary data and failed when
I reversed the outgoing bit order or disabled refill. The first two
programs passed 14 tests in 613,939 and 608,931 clocks respectively
before the edge tests exposed their limits. The final program and
[the edge tests](../experiments/design2/spi_exchange/results.json)
gave 25 passes and 1,445,075 matching clocks on each chip.

The [pin test](../experiments/design2/spi_exchange/burst_pins.py)
used a separate SPI port to arm and read the chip. It tried 160,
155, 161 and 160 bits in that order. It checked each valid reply
bit a clock early and again at the edge. The RTL and all three
routed netlists finished at 1,651,245.755 ns.

**What I did not check.** There were no gate delays on the pin
tests. I did not measure the pad timing or try a bus shared with
another target. The proof starts with a loaded machine. It does
not prove the host software or the synchronizers.

### Four lines while the host is away

**All four machines checked a separate Modbus line and saved eight
results each.** The [monitor](../experiments/design2/monitor/README.md)
runs the 31-instruction checker on every machine. Each line can use
its own baud rate. There is no cost in cells, wires, timing or
registers. The hardware CRC unit and the store are both idle.

The [six tests](../experiments/design2/monitor/results.json) ran
first on the model, then with the Verilog of both designs. Each
replay matched on 339,720 clocks. The tests include four different
bit lengths, four simultaneous 256-byte frames, eight results per
line before the first read, and an error on the ninth unchecked
frame. Each result matches a separate calculation.

[At the pins](../experiments/design2/monitor/pins.json), four
senders used different phases and slightly different rates from
the programmed ones. The host read 32 results and then left a
queue full to check the overrun warning. The RTL and each routed
netlist finished at 3,395,864.081 ns.

**What I did not check.** These checks used no gate delays. I did
not measure input timing on a board or try a second polynomial.
The four-line monitor discards the data. It cannot tell the host
which byte was bad.

### Did the router report a result for every round?

**No.** On the revised CRC it explicitly skipped rounds 22, 28,
29 and 36. The first version of [the reader](../experiments/design2/first_route.py)
rejected any gap in the numbering. The new test showed that this
also rejected a complete log.

The reader now requires a start and one result in order, or an
explicit skip. It records both series of round numbers when there
are skips. It never puts a zero in for a missing result. The first
46 rounds numbered 0 through 45 contained 42 measurements and
four skips. The last of those measurements still showed five errors.
All eight tests passed, including checks for a missing round, a
duplicate skip and a count that comes after a skip.

**What I did not check.** These are intermediate routing counts.
They give no timing, wire length or power result.

### How many bus requests fit without the extra queue hardware?

**One machine kept 80 addresses with the ordinary four-word queues,
or 144 with both queues used for input.** This covers the eight
requests in the packed-queue demonstration on the two-feature
chip. Each request here needs only two bits. A program needing a
separate word or a flag after every request would still benefit
from a deeper queue.

[The recorder](../experiments/design2/addresses/README.md)
uses ten instructions and no store space. It packs 16 requests
into each word. Four or eight words fit in the queue. Another
16 requests fit in the input shift register. The next request
sets a loss indication without overwriting data. The host stops
the recorder to read it. There are no new registers, cells or wires.

On the frozen and combined chips, [15 tests](../experiments/design2/addresses/results.json)
passed on the model and matched the Verilog for 676,760 clocks on
each. I tried every length up to one past each limit, every machine
and a full transmit queue. Both assemblers agreed. The address must
be stable for two clocks while the strobe is low. The strobe needs
at least six clocks high between requests. Cutting either interval
by one changed the first address after a full word.

[The proof](../experiments/design2/addresses/formal/capture.v)
counts requests and checks each bit saved by the machine. Induction
passed with arbitrary pauses and data. Taking three bits instead of
two failed at step 5. Testing for three words instead of four failed
at step 512. I stopped an earlier search for the latter error at
step 80 after a fixed-rate input had exposed it. Only that fault
and the examples use the fixed input timing. The examples reached
overrun after 80 and 144 records at steps 644 and 1,156.

I also tried [12 cases](../experiments/design2/addresses/record_bus.py)
while two more machines answered requests and one received an
Ethernet frame at 48 MHz. The first replay used input 9, one of the
host SPI lines on the whole chip. The pin test caught the error
when I tried to drive that bit on the eight-bit port. I moved the
test input to pad 6, repeated the model run and matched the Verilog
on all 577,294 clocks again.

[Through the pins](../experiments/design2/addresses/capture_pins.py)
the SPI host armed the four machines and then waited. The test sent
80, 144 and 145 requests in three runs. At 145 the logger kept
the first 144 and indicated that it had lost data. Both address
responders and the frame receiver kept working. The RTL and all
three routed netlists finished at 7,561,830.721 ns.

**What I did not check.** These pin tests have no gate delays. I did
not test the address bus on a board. The proof starts at the machine
inputs and checks each push. It omits the input synchronizers, the
physical queue contents and the host software.

### Two full frames at once in the existing store

**The chip sent one 1,514-byte reply while receiving a different
1,514-byte request.** This is a special case. The host has to
prepare the reply before arming the receiver. The [driver](../experiments/design2/paired/README.md)
starts both programs in one write. It uses the same machines, flags
and registers as the earlier sender and tracking receiver. It adds
no cells or wires. Both full frames cannot stay in memory together.

The [test](../experiments/design2/paired/check_pair.py) checks every
read and write. At maximum length there are 500 addresses shared
between the frames. The smallest gap was 20,442 clocks with direct
commands and 20,631 through SPI. Both occurred at address 261.
I first counted any read of a word. That included reads by the host
while loading the store and made the margin look larger. The first
test also missed the early overwrite. Counting only reads by the
outgoing stream fixed that check. Starting the receiver 24,000
clocks early let it overwrite outgoing data. The separate reader
rejected the resulting frame.

The ten cases passed in the model. The combined Verilog agreed on all
1,080,935 clocks in nine simulations. One test rejected bad arguments
before the first clock. The checks include 514 and 515 bytes, a
partial final word, and two bad incoming checksums.

The [phase sweep](../experiments/design2/paired/paired_phases.py)
tried all 24 possible launch times relative to the sender's internal
marks. It varied the phase of the incoming frame too, moving its
edges by up to 5 ns at clock offsets of ±100 ppm. The smallest gap
remained 20,442 clocks. A separate frame arrived after transmission
had finished. These 25 simulations matched on all 1,735,899 clocks.

[The pin test](../experiments/design2/paired/pair_pins.py) loaded
the reply over SPI. Output lasted 58,617 clocks. The chip was still
sending at an incoming transition 1,221,031.602 ns into the request.
The RTL and the three routed netlists all finished at 12,948,586.425
ns. Both frames passed their checksums and matched byte for byte.

**What I did not check.** No gate delays were applied. I did not
test a physical link or prove safety for an earlier start, a stopped
transmitter or two back-to-back arrivals. The host cannot wait
for the incoming data before deciding what to send in this exchange.

## Plan to January 2 · ranked before the next builds

**The first question is whether we can trust the receiver from reset.**
Then measure the same candidate with more hold margin at all three
densities and plant faults in its changed hardware. Keep the board image
fixed. These three checks take priority over the demonstrations below.

I ranked the demonstrations by what a reader could see at the pins.
Sharing a clock is useful. Sharing one chip while two deadlines overlap
would be a stronger result. Each row is a proposal. The costs are
budgets to test. Program trials would add no gates.

| Rank | What to try | What a judge could see that the current demonstration does not show | Change | Cost or reason to stop |
| ---: | --- | --- | --- | --- |
| 1 | Receive Ethernet during a full-speed USB exchange | The host gets a timely digital USB reply while a 10 Mbit/s frame is still arriving. Check both payloads on the routed gates. Today we switch protocols between transactions. | Programs first | Four machines, one line coder setting and one CRC unit. Count the machines and check whether the two receivers can share the decoder. Stop short of a simultaneous-device claim if either side needs a pause. |
| 2 | Reply without a host transaction | A request selects a reply in memory while chip select stays high. Change the request and require the right bytes and checksum. Distinguish a fixed template from a general ping responder. | Programs | Store words for replies, a receiver, a sender and timing marks. A template only covers requests it can distinguish. |
| 3 | Two addressed devices behind one set of pins | Two addresses return different live readings. Try an address between them, then change one match while leaving the other service alone. | Programs using the two comparators | Two match registers and shared bus drivers. Reject overlapping replies. |
| 4 | Learn a rate and report a fault on the next bus | Measure an unknown bit time on one line, use it to read a second line and mark the first bad bit with a pulse while the host sleeps. | Programs | Counters, pin samples and queue space. Bound the training pattern, ambiguity and speed error. |
| 5 | A recorder that explains a missed deadline | A trigger on one bus freezes a short history on a second bus. The reader can order the two events from a shared clock even if the host reads them much later. | Programs | Split the store and budget writes. Test a wrap, a tie and a lost sample. |
| 6 | Bit-error tester with a controlled bad symbol | Inject one selected error on an isolated digital peer link and count it at the far end. Show the first error position and recovery alongside a clean control. | Programs | A source, a checker, a fault output and a repeatable reference stream. Keep all faults inside the simulation. |
| 7 | Extra queue room from the existing store | Let a busy input borrow unused memory and return it without disturbing another input. Compare a burst that overflows the present queue. | Programs first, then optional hardware | Memory traffic and arbitration. Try hardware only if it changes the limit reached with packing and the existing stream engine. |
| 8 | A second CRC using saved state | Check interleaved frames with distinct residues without duplicating a full width update circuit. | Optional hardware | A second context and scheduling logic. A shared updater cannot serve two requests on the same edge without buffering. Count any missed bit as a failure. |

Before each implementation, write the test that would distinguish success
from a plausible wrong answer. Keep a failed test and its limit in this
record. Any hardware proposal must be opt-in and preserve the original
clock-by-clock behaviour when disabled. Require clean checks on all three
placements at 48 MHz with at least +0.50 ns slow setup and +0.30 ns fast
hold. Compare area and wire with the same placement before the change.

**What I did not check.** These are plans. No performance, fit, timing
or hardware result is inferred from this ranking.

### A stronger test for rank 1

**Can a bad packet on one bus move a reply on the other by even
one clock?** Add this question to the first demonstration. Keep
the three earlier checks first. This needs programs and tests,
with no change to the circuit.

an idea seen in another public entry in this competition

Give each bus its own reference run. Keep the programs, start
times and pin assignments fixed. Leave the other peer silent.
Run both peers, then damage a packet on just one bus at a time.
Compare the good bus with its reference. Check drive enables and
the time of each reply edge as well as the bytes. Check the
stored Ethernet frame and its verdict. Mark the interval when
the reply and incoming frame actually overlap.

Budget four machines, the shared decoder and CRC unit, and at
least five input traces per phase. Name any restrictions on
packets, phases and simultaneous use of shared resources. A late
reply with the right bytes must fail. Try a one-clock shift in
the trace to check that the test would notice.

**What I did not check.** This is a test plan. I have not shown
that either program can keep its deadline beside the other or
that errors are independent.

## The first Ethernet sample after reset

**The board simulation left an input open.** Header `GPIO[10]` feeds
`uio_in[0]`. It was Z before rising edge 1. The receiver selects
pad 0 at reset. Even with reception off, the sampler still runs.
Reset holds the sample registers at zero. Once reset ends, the
first sample of the open pin puts an X into the circuit.

The board peer starts driving the Ethernet wire on pad 6 low at
rise 107. I had placed that change too early. The board test waits
ten rising edges after releasing reset and then measures a clock
period before it connects the peer. The separate short gate test
drives pad 6 low from the start. An open pad 0 still causes the
error there.

These times count rising edges from one with a 10,417 ps half clock.
The [test](../experiments/design2/startup/README.md) repeats the first
four observations on the routed netlist from GDS run `50691903293`,
attempt 2, commit `33cdce2`. Its SHA-256 starts with `edc025a03d15`,
the same as the 40% local route. The board script and a separate
replay of its first 349 requests give the later observations.

| Edge | Time (ns) | Observation |
| --- | ---: | --- |
| Rise 1 | 10.417 | `u_core.u_mrx.line` is X. The sample registers still read 0. |
| Fall after rise 98 | 2,041.732 | Internal reset released on rise 98. `n0` captures X on the falling edge. |
| Rise 99 | 2,052.149 | `n1` becomes X. Its Q is called `b[10]` in the netlist. |
| Rise 100 | 2,072.983 | `prev` and `seen` become X. |
| Rise 107 | 2,218.821 | The board peer drives pad 6 low. |
| Rise 187,999 | 3,916,760.749 | The first X on MISO appears in the reply to `PINS`. |
| Rise 554,304 | 11,548,359.119 | Transfer 294 sets `CODER_CTRL` to `0x5a0`. `mrx_frame` becomes X. |
| Rise 643,003 | 13,396,314.085 | Transfer 346 writes `STREAM_RX`. The store's `rx_run` becomes 1. |
| Rise 645,035 | 13,438,648.773 | Transfer 347 sets flag 5 to ask for a frame. The store's `rx_run` becomes X. |

Transfer 348 still read `MRX_CLOCK = 2`. On transfer 349 the active
bit of `STREAM_RX` was X. The board test treated an unknown MISO bit
as zero. The script stopped at its check for an active store.

The controlled reruns changed only the simulated pin drivers. One
added weak lows on header positions 10–15, 17 and 20–24. The other
added one weak high on position 10, leaving the rest as before. The
first 349 SPI requests and their times were identical in all three
runs. Both controls read `0x82f90000` as expected. Leaving only pad 0
open reproduced the bad frame indication. Driving only that pad either
way prevented it. The original 40 MHz mode showed the same dependence
on the old pad.

Both controls went on to finish the board script. Each answered
one ARP request and five pings. All 20 console events in each run
matched the Verilog reference, with a largest timestamp difference
of 0.00 ns. Both gate simulations ended at 63,336,218.82 ns. These
controls isolate the cause. The next test drives **every** pin.

**Both fully driven gate runs passed.** Each ran for 56,422 rising
edges with pad 0 held either low or high. Every output, all 2,571
flip-flops and all 2,963 latches had known values at both half clocks.
The test caught an X deliberately forced into `seen` on rise 150.
It checked a full 64-byte reception, 34 consecutive store writes, the
CRC verdict and SPI readback. The SRAM has no reset. Every word read
by the test, including read-ahead, had already been written. No change
to the circuit, register map, area, wires or timing was needed.

A separate [proof](../experiments/design2/startup/handoff.v) allowed
the old pad to change on every sample. After switching to an idle low
wire for 13 clocks, all three clock settings agreed with a receiver
started on that wire for any later input. The proof passed by induction.
It reached a frame carrying a one in all three modes. Shortening the
quiet interval to one clock failed the internal state comparison.
This does not show a wrong frame at that shorter interval. Replaying
the board commands with the old pad low, high and changing gave the
same replies and no model differences in 9,168,480 clocks.

**What I did not check.** This is a digital test without annotated
gate delays. It checks after each edge has settled. It gives no
guarantee for an electrically floating pin, a read of unwritten SRAM,
an arbitrary handover interval or a physical board.

### Which SPI bit was unknown first?

**The first affected read was the pin vector, long before the
failed check.** The [first 349 requests](../experiments/design2/startup/README.md#repeat-the-start-of-the-board-script)
contain 12,824 SPI clocks. The table gives masks. A 1 in the mask
means that bit was X. Status comes first on the wire. The four data
bytes then arrive least significant byte first.

| Transfer | Read | Unknown status bits | Unknown data bits | Effect on the program |
| ---: | --- | ---: | ---: | --- |
| 94 | `PINS` | `0x00` | `0x0000f8bf` | The program tests only pad 6. That bit is known and low. |
| 348 | `MRX_CLOCK` | `0x01` | `0x00000000` | The RX0 queue indication is unknown. The value 2 still gets through. |
| 349 | `STREAM_RX` | `0x01` | `0x800003ff` | The run bit and ten address bits are unknown. Treating X as zero gives `0x02f90000`. The program stops. |

The [gate replay](../experiments/design2/startup/board_prefix.sv)
measured MISO going unknown on rise 187,999. The first bad sample
came at 3,917,218.821 ns, after rise 188,020. This was bit 9 of
transfer 94, counting from 1. It reads pad 7. Driving only pad 0
high still leaves pad 7 open. That control changes the first mask
to `0x0000f8be` and clears the errors on transfers 348 and 349.
Driving all spare inputs low removes all three errors.

My first shortened replay started a clock too soon. The monitor
rejected the first request. I had allowed the ten startup clocks
but missed the extra edge where the board test measures its clock.
The corrected replay checks every time and every reply bit, even
bits the program discards. The three traces match the original
board simulations. A fourth run drove pad 0 high and every other
spare pin low from time zero. It completed without an unknown on
any pin or any of the 5,534 stored bits after the monitor started.

All four cases gave the same replies and times on each of the
three ordinary routes and all three with more hold margin. The
[saved checksums](../experiments/design2/startup/board-runs.tsv)
cover all 349 requests on each route in each case.

**What I did not check.** This replay ends at the first check for
an active receiver. It uses zero-delay cells. The later pings are
from the original board simulations. I did not change the board
branch or test a physical header.

## More hold margin on the two-feature chip

**The original selector stopped at 48%.** Its two difficult data
inputs share a signal. A long delay could consume their remaining
setup time. I tried the middle delay in a narrow range instead.
In the frozen chip's extracted reports a delay 2 driving two loads
took 0.118 to 0.169 ns in the fast corner and 0.315 to 0.567 ns in
the slow corner. These are cell delays. The cost also depends on
the new wire and the load removed from the old driver.

The [revised rule](../experiments/design2/reserve/README.md#routing-the-two-feature-candidate-with-the-same-hold-target)
keeps the previous 0.330 ns threshold for data and 0.400 ns for reset.
It tries delay 2 on data pins with 0.225 to below 0.275 ns of hold
and 1.080 to below 1.200 ns of setup. That leaves at least 0.580 ns
to spend on the change before setup reaches the 0.500 ns limit.

| Requested density | Pins below 0.300 ns | Selected | Delay 1 | Delay 2 | Delay 3 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 86 | 133 | 63 | 40 | 30 |
| 47% | 54 | 87 | 45 | 32 | 10 |
| 48% | 229 | 340 | 154 | 133 | 53 |

[These counts](../experiments/design2/reserve/paired.json) are pins,
before sharing a cell among loads. The first two selections match
the original rule exactly. Neither the SRAM nor the register map
changes. The new stop limits, reset exclusion and old behaviour
passed 15 selector and staging tests.

**What I did not check.** These are choices from the first route.
The counts alone cannot establish the new margins or their cost.

### Measured cost of the extra hold margin

**All three routes cleared the timing limits and passed the
physical checks.** At 40% hold rose by 0.131354 ns at a cost of
111 cells, 1,666 µm² and 1,857 µm of wire. At 47% hold rose by 0.142444 ns
at a cost of 51 cells, 753 µm² and 659 µm of wire. At 48%
hold rose by 0.123534 ns at a cost of 156 cells, 2,308 µm²
and 2,871 µm of wire. Hold clears the target there by just
2.820 ps. All three setup changes are smaller than 0.5 ns.
I would treat setup as unchanged.

I first rebuilt each ordinary route from its ten placement inputs.
All 26 fields in the measurement record and the results at all
three corners matched. The seven views supplied to the delay step
matched the original route byte for byte. The selector used that
route's own timing reports. The memory did not move or change.

| Request | Cells | Area (µm²) | Wire (µm) | Slow setup (ns) | Fast hold (ns) | VPWR (mV) | VGND (mV) | Netlist SHA-256 prefix |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 40% | 42,456 | 616,729 | 3,122,972 | +0.835970 | +0.321857 | 0.209446 | 0.192775 | `6812a5f9936d` |
| 47% | 42,957 | 624,816 | 3,147,559 | +0.974731 | +0.330563 | 0.196099 | 0.206815 | `b07c69514ff2` |
| 48% | 42,756 | 621,214 | 3,113,960 | +0.762844 | +0.302820 | 0.304370 | 0.308233 | `308bde23768a` |

Subtract the ordinary combined build at the same placement.

| Request | Cells | Area (µm²) | Wire (µm) | Slow setup (ns) | Fast hold (ns) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | +111 | +1,666 | +1,857 | -0.000107 | +0.131354 |
| 47% | +51 | +753 | +659 | +0.001533 | +0.142444 |
| 48% | +156 | +2,308 | +2,871 | -0.102753 | +0.123534 |

These are the results of `OpenROAD.STAPostPNR` and the grid and
voltage drop steps. Routing, antenna, slew, capacitance, fanout,
timing and grid violation counts were zero. The one disconnected
input is the unused enable, as on the first route.

The first 47% run stopped during the final design rule check when
the session was interrupted. The saved netlist passed the latch
check and both comparisons with RTL. Replacing one NAND gate with a NOR
caused a difference at bit 3 of machine 0's next program counter. The
interruption also stopped pin test 37 of 64 and the software replay
after 2,025 cases. I restarted both suites at the beginning. A partial
run never counts as a pass. All seven layout inputs and 47 source
files still matched their original hashes.

The [second run at 47%](../experiments/design2/reserve/repeat-47.json)
started with the same seven views. Both runs went from 295 routing
violations to 255, 251, 28 and finally zero. The two extracted
netlists matched byte for byte. All 19 recorded values, including
the two voltage drops, were equal. The complete state files had
different checksums. Only the first file's checksum and the recorded
fields survived, so I cannot tell what else changed.

**What I did not check.** This comparison ends at voltage drop.
It cannot count as two finished GDS builds.

### How can a failed rule check look clean?

**I rejected the second 47% layout.** The flow returned zero. So did
its final design rule count. The report had zero bytes and the log
stopped after loading the rules, before the completion line. The
machine recorded a memory kill while another layout was running.
A zero in both counts had passed the comparison on its own. With
this kit the unchanged SRAM always gives findings within its outline.

I added a [check for a completed run](../experiments/design2/reserve/README.md#did-the-rule-checker-finish).
It rejected that actual report. It also reread all three ordinary
builds. At 40%, 47% and 48% the reports held 115,236, 115,235 and
115,234 boxes respectively. Every box was inside the unchanged
memory. None was on the layer used for the power stripes. The final
placement files matched their earlier checksums. Three new tests
exercise incomplete, empty and inconsistent records.

The third run at 47% used the same seven views. It gave the same
netlist, routing counts and 19 measurements again. This time I had
both complete voltage drop state files for runs two and three.
[Comparing every field](../experiments/design2/reserve/repeat.py)
found only nine differences among 244 measurements. All nine are
the time the computer spent on parts of routing. The [record](../experiments/design2/reserve/repeat-47.json)
gives both times in seconds. An altered voltage drop would fail
this comparison.

The first 48% attempt stopped when the session ended during the rule
check. It had already saved the netlist and timing. At the same time,
the 47% pin run stopped in test 64 of 64. I kept the incomplete logs,
checked the source files and route inputs again and restarted the
pin suite at test one. I also repeated both comparisons on the 48%
netlist. They passed. Replacing one NAND gate with a NOR
caused a difference at bit 30 of machine 1's next output shift
register value.

### How much does the complete candidate cost against the original chip?

**At the chosen 47% request the whole change costs 21,541 µm²
and 131,442 µm of wire.** That is 3.57% more cell area and 4.36%
more wire. These numbers include both features and the hold pass.
The [smaller costs above](#measured-cost-of-the-extra-hold-margin)
are for the hold pass alone. Each row subtracts the original chip
at that same placement request. The links give the original runs.

| Original chip | Cells added | Area added (µm²) | Extra wire (µm) | Change in slow setup (ns) | Change in fast hold (ns) |
| --- | ---: | ---: | ---: | ---: | ---: |
| [40% request](../experiments/design2/results/base-40.json) | +1,232 | +13,911 | +129,502 | +0.002391 | +0.144722 |
| [47% request](../experiments/design2/results/base-47.json) | +1,697 | +21,541 | +131,442 | +0.352427 | +0.294226 |
| [48% request](../experiments/design2/results/base-48.json) | +1,431 | +20,444 | +93,208 | +0.124768 | +0.273738 |

**What I did not check.** The setup differences are within the
0.5 ns allowance. The conclusion is that all three new layouts
pass the 48 MHz limits. I have no evidence here of a faster clock.

### Which routes finished all the checks?

**All three finished.** On the 40% request, the placer started at
46%. Of 133 selected pins, 123 were data and ten were gate inputs.
Sharing delays among loads took 47 short, 34 middle and 30 long
cells. Routing violations fell from 594 to 360, 328, 28 and zero.
I stopped the first comparison with RTL while loading the cell
descriptions to avoid running out of memory. I started it again
from the beginning. Both fill values passed. A deliberate change
to the logic of machine 0 made the comparison fail.

**The third 47% run finished.** The rule checker found 115,235
boxes inside the unchanged SRAM. We checked the location of
every box and found none outside. The overlap report was empty.
The layout matched the schematic. All 22 supply stripes crossed
the right columns. An independent grid check on the final database
found both rails connected. Comparing RTL to the gates passed with
each fill value. All 64 routed pin tests passed in one run.

The first column links to each route's data. The [decision
check](../experiments/design2/reserve/decision.py) verifies each row.
Start is the density used by the placer. The next two columns count
the original cell positions checked and the loads selected for
extra delay. Inside and outside refer to the memory outline.

| Request | Start | Positions | Pins | Inside | Outside | Overlaps | Latches | Prechecks | Pin tests |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [40%](../experiments/design2/reserve/combined/joined-40.json) | 46% | 42,232 | 133 | 115,236 | 0 | 0 | 2,963 | 10 | 64 |
| [47%](../experiments/design2/reserve/combined/joined-47.json) | 47% | 42,806 | 87 | 115,235 | 0 | 0 | 2,963 | 10 | 64 |
| [48%](../experiments/design2/reserve/combined/joined-48.json) | 48% | 42,491 | 340 | 115,234 | 0 | 0 | 2,963 | 10 | 64 |

The [48% repeat](../experiments/design2/reserve/repeat-48.json)
matched all 19 earlier values and the routed netlist. Both routes
reported 903, 470, 460, 4, 0, 18 and finally 0 routing violations.
The first zero came too soon to call a pass. The finished run
also passed the checks in the table. My first separate grid
check at 48% never launched. Its temporary directory name had
an underscore where the runner accepts only letters and digits.
I used a new directory and the same final database and constraints.
Both supplies passed with no earlier measurements loaded.

The [table check](../experiments/design2/test_extra_hold.py)
recomputes the costs against the same placement. It also compares
the interrupted runs with the finished one. Changing a pin count,
the placement checksum, the ground connection or a wire length
made the check fail.

**What I did not check.** I have not tested the extra pass in a
server build. The normal build ends before this pass. The rule
count above excludes no boxes. Only boxes inside the unchanged
memory are accepted.

### How many paths came close to the limit?

**At 47%, none of the 2,000 reported endpoints had less than
0.330 ns left for hold.** The shortest path before the change
ended at `_49404_/D`. Hold there went from +0.188119 ns to
+0.439896 ns. The shortest path now ends at `_49399_/D`.
That pin received no new delay. Its hold went from +0.334250 ns
to +0.330563 ns. The slowest path still ends at `_50108_/D`.

The [count](../experiments/design2/reserve/README.md#which-pins-set-the-margin)
uses a strict less-than comparison on the printed slacks. The two
hold columns at 310 and 330 ps show how many endpoints are within
10 and 30 ps of the target or below it. The next column counts
how many of the latter are on the selected list. The final pair
count endpoints with less than 1 ns setup slack.

| Request | Hold <300 ps before | After | After <310 ps | After <330 ps | Of those, selected | Setup <1 ns before | After |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [40%](../experiments/design2/reserve/paths-40.json) | 86 | 0 | 0 | 3 | 0 | 2 | 2 |
| [47%](../experiments/design2/reserve/paths-47.json) | 54 | 0 | 0 | 0 | 0 | 2 | 2 |
| [48%](../experiments/design2/reserve/paths-48.json) | 229 | 0 | 5 | 22 | 3 | 2 | 4 |

At 40% the worst hold pin `_51000_/D` went from +0.190503 to
+0.430013 ns. The new worst pin `_50390_/D` went from +0.332192
to +0.321857 ns without extra delay. The same setup pin
`_50076_/D` still sets the limit.

The 48% route took two risks with setup. These two pins needed
delay for hold and had less than 1.2 ns of setup slack. The
middle delay kept both checks above the limits. The first pin
below now sets the setup limit for this layout. All values are ns.

| Data pin | Hold before | Hold after | Setup before | Setup after |
| --- | ---: | ---: | ---: | ---: |
| `_50076_/D` | +0.263249 | +0.390555 | +1.096657 | +0.762844 |
| `_50108_/D` | +0.231743 | +0.359151 | +1.119704 | +0.785972 |

The closest five hold endpoints are within 10 ps of the limit at
48%. Of the 22 within 30 ps, only three were on the delay list.

**What I did not check.** These are the 2,000 paths in each
corner report. A pin can move out of the list. Two paths to
the same pin can start at different registers. The count says
nothing about the distribution across fabricated chips.

### Why did a delay leave less hold time at the memory?

**The faster edge cost more hold time than the delay added.**
On the 48% layout the closest hold check is now at memory address
bit 6. The same register launches the rising address bit in both
reports. Its value reaches the input later, but the voltage changes
more sharply there. The memory model requires the address to stay
stable longer after the clock edge when the input changes this fast.

| Fast corner (ps) | Ordinary route | Extra hold | Change |
| --- | ---: | ---: | ---: |
| Address transition time | 198.089 | 55.233 | -142.856 |
| Address arrival | 2,252.293 | 2,350.740 | +98.447 |
| Memory clock arrival | 1,483.115 | 1,489.407 | +6.292 |
| Clock uncertainty | 250.000 | 250.000 | +0.000 |
| Hold time from memory model | 189.190 | 308.513 | +119.323 |
| Earliest allowed address change | 1,922.305 | 2,047.920 | +125.615 |
| Hold slack | 329.988 | 302.820 | -27.168 |

Subtract the earliest allowed change from the actual arrival.
The 98.447 ps later arrival covers only part of the 125.615 ps
increase in the requirement. The [calculation](../experiments/design2/reserve/README.md#check-the-memory-hold-time)
uses the clock and address transition times to interpolate between
four entries in the fast SRAM library. Both values agreed with the
[reports](../experiments/design2/reserve/address-48.json) to within
0.001 ps at the printed precision.

**What I did not check.** This explains one extracted path. I did
not measure a chip or change the memory. The fast clock corner
uses −40 °C for the logic and the available −55 °C SRAM model.

## Can a mistake in either new feature escape the checks?

**Two planted faults needed new tests.** Of 161 edits, one did not
build, 154 failed standing checks and the two new catches bring the
total to 156. Four cannot change behaviour. All four have machine
proofs and none rely on reading code. No timeout earned credit.
The [results](../experiments/design2/faults/results.md) give a
witness or a verdict for each site and a separate line for each
of the 72 earlier proofs. All 72 still hold.

| Scope | Planted | Do not build | Standing catches | New catches | Proved harmless | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Two-feature diff | 161 | 1 | 154 | 2 | 4 | 0 |

The new bus test reads virtual pin 30 before the first active clock
can hide a reset error. The pin test catches a false Ethernet frame
on a damaged preamble. Only the latter reaches a package pin.

The [inventory and
runner](../experiments/design2/faults/README.md) compare the same
two-feature source used for layout to main at `c4a2562`. The hardware
fault tool offers 56 edits to the core and 103 to the receiver. I also
included the two register addresses in the header. The list includes
lines that changed only in spacing.

All 14 initial checks and six further standing checks passed without
an edit. A catch needs an actual
failing assertion on a separately planted copy. A test of the runner
rejects time limits, missing traces, skipped tests and tool errors.
The 72 earlier harmless edits form a separate list. All 72 still have
an exact match for their text and operation. The global setup signal
moved from line 401 to 400 of the core.

**What I did not check.** These are single edits on the changed
hardware lines. No faults were planted in the layout scripts. I did
not rerun every edit on the unchanged lines.

### The first clock can hide a reset fault

**Edit 2 sets virtual pin 30 high at reset.** The empty mask should
give zero. The first rising edge calculates the right answer and hides
the mistake. The pin, two-address and configuration sampling tests
passed on this edit with both storage types.

[The new check](../experiments/design2/faults/reset.sv) reads `PINS`
through the core host port before that edge and again after it. It
also checks a match, a miss and another reset in the middle of a match.
The clean chip passed twice. Both the flop and latch versions of the
edit returned 1 instead of 0 at release.

**What I did not check.** This distinguishes the change on the core
bus. A complete external SPI read takes longer than the error lasts.
The reset check alone also missed a moved `MRX_CLOCK` address. Both
the real register and the unused address read zero after reset.

### When may a program change the receive clock setting?

**Both enable bits must be set to block a write.** Edit 40 used
either bit. The [new host test](../experiments/design2/faults/clock.sv)
sets only the pair enable, writes `0xfffffffe` and reads back the old
value 2 on that edit. It should read 0. The test also tries the other
three combinations and reads both new addresses after writing them.
It caught both moved addresses. It passed without an edit and detected
14 of 14 selected faults in each storage mode.

**What I did not check.** These are core bus reads and writes. The
test does not change the frequency of the physical clock or measure
clock drift.

### One older fault moved next to the new logic

**The repeated-write edit is still harmless.** Replacing AND by OR
in the core at `400:35` can repeat a load, but the sequencer is
still holding the same word. It presents new data only with a new
setup. The old comparison covers an arbitrary bit. I also planted the
edit in [a comparison of all 16 actual global configuration
words](../experiments/design2/faults/repeated.py), including the new
address. Both storage types passed induction. Inverting the second
address decode for setup broke the flop comparison. Inverting it for
go broke the latch comparison.

**What I did not check.** This extra proof allows arbitrary write
requests and checks values at clock boundaries from the reset state.
It does not measure the electrical timing of a latch.

### Why check a line with only a spacing change?

**The first two checks missed edit 53.** I included the interrupt
update because it sits on a changed line. Replacing OR with AND makes
a machine clear and a host clear wait for each other. A simultaneous
set in the collision test hides this. A [second run with the unchanged
instruction test](../experiments/design2/faults/README.md#look-at-another-standing-check)
found a real mismatch at clock 12. The model cleared the interrupt.
The edited Verilog left it at 1.

**What I did not check.** This is a single instruction witness with
flops. The issue is in the planted edit. This test passed on the
unedited candidate.

### What can a receiver fault change?

**Four edits leave every receiver output unchanged.** I compared
the clean and edited receivers [on both clock edges](../experiments/design2/faults/receiver.v)
with arbitrary samples, requests and legal clock changes. For edits
99 and 108 the phase threshold moves from 24 to 25. At phase 24 the
decoder already discards the edge. Edits 57 and 159 affect unused
upper phase bits which the receiver replaces before it needs them.
Induction passed on all four edits. The standing tracking test can
still see edit 57 by looking directly at those internal bits. It
counts once as detected.

The identical pair passed. Inverting the second sample result failed
the comparison. With the same assumptions the two clean copies both
reached a valid one inside a frame at half steps 59, 61 and 77 in
modes 0, 1 and 2 respectively. These are reachability witnesses.

**What I did not check.** This proof starts at the two digital sample
streams. It leaves the analog input and pad synchronizer outside the
comparison. The witness lengths do not measure a packet's latency.

### How to decide between the three layouts

**Use full precision before rounding the numbers on this page.**
[The decision check](../experiments/design2/reserve/decision.py)
requires one complete build at each of 40%, 47% and 48%. It compares
each result with its own ordinary route, checks the grid and both
nets, checks the placement and the three timing corners, and requires
the same list of pin tests. If every layout clears both margins, take
the one with the greatest fast hold, breaking a tie by slow setup.
All three original layouts passed the physical checks in this test
and all three fell below the new hold threshold. The tests also
reject a missing density, a duplicate, a partial build and slacks
just below the limits.

**Choose the 47% request.** Running the check on all three
[complete records](../experiments/design2/reserve/combined)
picks it for both hold and setup. It also needed the fewest
extra cells. The 40% route still has the smallest total area and
the 48% route the shortest wire.

**What I did not check.** This compares these three placements
only. A different placement or a change to the timing libraries
would need fresh measurements.

### One instruction catches a false frame

**A missing midpoint must break a short preamble.** Edit 91 kept
counting across a gap of 20 half clocks. It joined two short pieces
and announced a frame. Both existing receiver simulations finished
without noticing it. The tracking proof did not close. That alone
gave no verdict.

I used [one instruction](../experiments/design2/faults/README.md#a-gap-in-the-preamble-must-break-the-sequence)
to copy the frame indication to output 4 every clock. The
[pin test](../experiments/design2/faults/preamble.sv) loads it by SPI
and sends the damaged preamble, a complete 64-byte frame and a short
start and end sequence. Each starts at both half-clock offsets. The
clean chip matched all 6,088 model clocks with flops and again with
latches. Edit 91 raised the output at clock 40 of the damaged wave.
It should stay low. Edit 92 held the output high at clock 2,819
of the complete frame when it should go low. The standing lockstep
test also caught 92. Each edit produced the same pin failure with
both storage types.

**What I did not check.** These are digital pin tests of frame
recognition in the Verilog. They do not check the physical link or
compare the data inside the frame.

### Can a midpoint arrive one sample later?

**A fifth edit leaves the three outputs unchanged.** Edit 122 in
mode 1 accepts an age up to 13 instead of 12. A midpoint at 12
restarts the counter at 1. No midpoint at 12 takes the receiver
back to idle. So 13 cannot decide a midpoint. The existing age
assertion passed. The [two-receiver comparison](../experiments/design2/faults/receiver.v)
also passed by induction, including mode changes with reception off.
Inverting the second sample in the control still failed the check.

**What I did not check.** This proves equality to the clean digital
receiver. It does not measure how much variation a cable introduces.

### What the short proofs left open

**All 21 incomplete proofs led to reachable failures on planted
chips.** I kept the assertions unchanged and [searched forward
from reset](../experiments/design2/faults/README.md#when-induction-stops-short).
This used a different solver with a limit of 128 half steps. The clean
receiver passed first in every mode.

| Receiver | Incomplete proofs | Short depth | First failures in the longer search |
| --- | ---: | ---: | --- |
| Original 40 MHz | 3 | 10 | Step 13 |
| 48 MHz with a fixed window | 3 | 12 | Step 15 |
| 48 MHz with tracking | 15 | 12 | Steps 13 through 73 |

For example, the short tracking proof left edit 91 undecided. The
longer search found a wrong end of preamble at step 27. The pin
test saw the false frame on a different waveform. These are two
ways to see one change. Only the pin test earns a new catch.

**What I did not check.** I did not assume a failure of induction
was reachable or use a bounded pass as an equivalence proof. The
extra solver runs do not count as failures of the standing jobs.

### The last clock of a frame matters too

**A missed timing correction can cost one clock at the output.**
Two edits to the 40 MHz logic, 146 and 147, made the receiver
advance normally when a late midpoint should hold the phase.
The existing short lockstep case with 3.5 ns jitter did not notice.
The [new pin test](../experiments/design2/faults/README.md#which-edge-ends-the-frame)
sends a short marker, one data bit and silence. Each of three edge
patterns starts at both sampling phases. The original receiver
matched all 384 clocks in each storage mode.

| Edit | Movement after the first edge | Phase | First wrong clock | Output 4, expected then observed |
| ---: | --- | ---: | ---: | --- |
| 146 | Two samples later | 1 | 40 | 1 then 0 |
| 147 | Two samples later | 1 | 40 | 1 then 0 |
| 150 | One sample earlier | 0 | 39 | 0 then 1 |
| 151 | One sample earlier | 1 | 39 | 1 then 0 |

All four failures repeated with both flops and latches. The existing
phase assertions also caught 150 and 151. No write selected a new
clock mode. These lines are in the list because the surrounding
decoder changed.

**What I did not check.** This test isolates the timing correction
in the digital receiver. The very short sequence is not a complete
Ethernet packet. It cannot establish a cable jitter limit.

### Does changing the placement affect the startup result?

**All twelve driven runs passed.** Each of the six layouts saw
a complete 64-byte packet with pad 0 low and again with it high.
The test checked 5,534 stored bits and all outputs after both edges
of each clock. The floating-pad control reproduced the same first
bad sample. The monitor caught the injected X on every route.
The top three rows are the ordinary routes. The bottom three
include the extra delay cells.

| Requested density | Routed Verilog SHA-256 prefix | Rises with pad 0 low | Rises with pad 0 high | First X in n0 when open | Injected X caught |
| ---: | --- | ---: | ---: | --- | --- |
| 40% | [`edc025a03d15`](../experiments/design2/results/routed-40.json) | 56,422 | 56,422 | Fall after 98 | Rise 150 |
| 47% | [`f6e591fd5e14`](../experiments/design2/results/routed-47.json) | 56,422 | 56,422 | Fall after 98 | Rise 150 |
| 48% | [`e29f9891e3e6`](../experiments/design2/results/routed-48.json) | 56,422 | 56,422 | Fall after 98 | Rise 150 |
| 40% | [`6812a5f9936d`](../experiments/design2/reserve/combined/joined-40.json) | 56,422 | 56,422 | Fall after 98 | Rise 150 |
| 47% | [`b07c69514ff2`](../experiments/design2/reserve/combined/joined-47.json) | 56,422 | 56,422 | Fall after 98 | Rise 150 |
| 48% | [`308bde23768a`](../experiments/design2/reserve/combined/joined-48.json) | 56,422 | 56,422 | Fall after 98 | Rise 150 |

The [transcript check](../experiments/design2/startup/README.md#compare-different-routes)
matched the full netlist hashes. The 72 printed edge observations
per route were identical, with SHA-256 prefix `50b947c517a4`. A
wrong netlist, a changed reset edge, two low runs, a wrong injection
time, an unknown frame bit and an extra fatal error each failed this
check on all six logs.

There is a separate warning in the equivalence proof. The proof
cuts the circuit at the stored bits and SRAM. That lets the
solver try arbitrary input values. On the routed side, the 5,525
bits it calls undriven are 18 inputs, 16 memory data bits, 2,963
latches and 2,528 flip-flop values. On the RTL side, 17 inputs,
16 memory bits, 2,963 latches and 2,543 flip-flop values give
5,539. Those numbers describe the inputs to the proof. The
independent pin simulation keeps the circuit connected.

My first 47% compilation ran out of memory under a 540,000 kB limit
I had set. It supplied no simulation result. I lifted the process
limit and reran the same source and test.

My first table linked the density just like the timing table.
The notebook test found two apparent timing rows for each route.
I linked the netlist hash instead. A [separate test](../experiments/design2/test_startup.py)
checks these rows against the complete saved transcripts.

**What I did not check.** These six runs use zero-delay gates.
This test says nothing about the voltage on a physically open pin.

### Why one edit does not build

**Edit 41 removes the inversion of reset on the receiver clock
setting.** The edited block tries to load a value from the bus on
the falling edge of reset. Synthesis rejects a nonconstant
asynchronous reset. The simulator can still run that Verilog and
the register read fails. I count this edit once as a build failure.

The first synthesis check used the array and flops. I [repeated the
check with the configured latches and SRAM](../experiments/design2/faults/reset_build.py).
The clean chip gave zero problems. The edit gave the same diagnostic
on `mrx_clock`. My first attempt to read the SRAM simulation model
stopped at a timing check in that model, even without an edit. That
run gave no verdict. I used the nominal SRAM library named in the
configuration for the synthesis check.

**What I did not check.** I stopped after the synthesis front end.
I did not place or route a faulty chip.

### Which changes would a reader of the Ethernet bits see?

**Of 103 edits in the receiver, 98 changed an output.** The five
others match the five equality proofs, including edit 57 which a
standing check of internal state detects. These observations are an
extra check on the counts. No row earns a second catch.

I first tried the paired proof on all 103 edits. Alongside the five
proofs it gave 74 traces. Of those, 72 reached an internal difference
first. Another 24 attempts gave no decision. A change on a counter
alone does not tell us what the reader sees.

The [output test](../experiments/design2/faults/README.md#would-the-receivers-output-actually-change)
compares just the frame flag, the valid flag and the data bit while
valid. It drives one wire. In 38,136 clocks per copy it exposed 95
edits. I repeated that run and got the same file byte for byte.
Another 432 clocks per copy exposed the last three below. The first
clock of each waveform is zero.

| Edit | Input | Clock | Clean | Edited |
| ---: | --- | ---: | --- | --- |
| 58 | Reader leaves one bit pending | 34 | Bit valid | No valid bit |
| 72 | Broken preamble reaching phase 19 | 33 | Idle | Frame starts |
| 105 | Broken preamble reaching phase 5 | 33 | Idle | Frame starts |

**What I did not check.** These are receiver outputs before the
machine reads them. An extra frame indication can be only one clock
wide. The test does not require it to persist to the end of a packet.

### Do the 72 earlier proofs still hold?

**Yes, all 72.** I reran the four
[original proof scripts](../experiments/design2/faults/README.md#do-the-earlier-proofs-survive-both-features-together)
on the combined source, including the functional SRAM model.
There were 19, 9, 10 and 30 passing jobs. A job can cover more
than one site or establish a condition for another proof. The audit
matched 60 edits by exact job name and 12 by the shared property.
Every changed file matched the expected hash for that edit.

The deliberate store error failed as expected. All 30 comparisons
detected their own bad controls. The extra receiver comparison
with 48 MHz support present passed and detected its control too.
Only one old site moved, from core line 401 to 400. The extra
comparison covering all 16 global words passed on both storage types.

**What I did not check.** These proofs keep their original assumptions,
including disabled SRAM self-test. I did not rerun the entire first
campaign or combine two planted faults.

### How much of the reset error reaches a pin?

**The core read detects edit 2. The package pins cannot see it after
a proper reset.** I compared the two complete digital circuits at
reset release with arbitrary shared pin inputs. The register that
starts high by mistake has an ungated clock and takes zero on the
first rising edge. The other storage starts equal and has equal
inputs. In both runs the 24 output and enable bits agreed.

| Storage | Inputs to storage, gates and memory compared | Equality | Expose bit on OE0 | Keep the wrong bit |
| --- | ---: | --- | --- | --- |
| Flops | 12,030 | Proved | Detected | Detected |
| Latches | 12,110 | Proved | Detected | Detected |

The [comparison](../experiments/design2/faults/README.md#can-edit-2-escape-to-the-package-pins)
also proves all 2,963 data latches closed at release. It checks the
next value even on unused paths. This is extra evidence about the
scope of the error. The fault still counts once as caught.

**What I did not check.** This assumes the same memory and clock
gate state on both sides. I did not model metastability or a reset
pulse too short for the cells.

### What did the longer standing tests catch?

**Three edits that looked like gaps in the first pass already had a
test.** I ran the [unchanged long tests](../experiments/design2/faults/README.md#which-of-the-shorter-test-failures-are-already-covered)
on clean copies first, then on one fault at a time. None of these
three catches counts towards the extra coverage from the new tests.

| Standing check | Edit | Result |
| --- | ---: | --- |
| Random lockstep | 40 | State mismatch at seed 1, cycle 481 with flops. |
| Random lockstep | 2 | All 109,379 clocks agreed in each storage mode, as on the clean chip. |
| Full-size packet | 146 and 147 | Each returned 30 bytes and a bad FCS instead of 1,518 bytes with a good FCS. |
| Full-size packet | 150 | Correct packet. The existing phase assertion and the new short pin test both caught this edit. |
| Full-size packet | 151 | Zero bytes and a bad FCS. The existing phase assertion had already caught it. |

**What I did not check.** I stopped the random run on edit 40 after
its first failure. The full-size packet test used flops and the
original four-clock mode. I did not try it with every planted edit.

### Can a reader check the tables in a fresh clone?

**Yes.** I copied just the history of the experiment and main into
an empty repository. I checked that the candidate tree was absent.
The [report command](../experiments/design2/faults/README.md#check-the-counts)
rebuilt it, recovered the same 161 edits and verified the earlier
72 sites. The review patch had SHA-256 prefix `261a74ac54a8`. All
31 fault checks and 194 experiment checks passed. The documentation
suite separately passed all 219 cases.

My first existence check asked for the type of the missing object
and printed a fatal Git message before successfully rebuilding it.
I changed the order. The reader now tests for the exact object first,
then checks its type and source. A second empty clone passed all the
same checks without that message.

**What I did not check.** The fresh clones checked the saved evidence
and the source. I did not repeat the entire fault campaign or layout
from each clone. Both need the history of main as well as this branch.

## A second unknown, after the last SPI sample

**The other X came from an unwritten SRAM word.** The earlier
[change of bus](../experiments/design2/delays/README.md) test drove
every pin. Its last Ethernet read returned the right CRC flag, then
MISO went unknown for five chip clocks. The host had already sampled
the last bit. This was separate from the open pad on the board.

The [probe](../experiments/design2/startup/path.sv) follows the original
65-byte frame from the memory to the pin. Rising edges start at one.
The capture had 571 SPI transfers and 20,280 rising SPI clocks. MISO
was known at each of them. Transfer 481 read `STORE_DATA` at address
`0x1c`. The last sample was at 3,024,518.865 ns.

| Rising edge | What happened |
| ---: | --- |
| 144,929 | The host reads word 33, the CRC verdict `0x4000`. The pointer advances. |
| 144,930 | The store reads word 34 in case the host asks for another word. Only words 0 through 33 have been written. |
| 144,931 | The store saves the unwritten value in `ahead_q`. |
| 145,177 | `load_read` loads the low half of `rword` with that value. |
| 145,179 | `rd_q[3]` drives X on MISO. Chip select is still low. |
| 145,184 | The pin carries known status again. |

In RTL the X started at 3,024,648.869 ns and ended at 3,024,753.039 ns.
With the ordinary 48% layout's slow delays both times moved later by
2.662 ns. The interval stayed on the same five clocks. The extra
observation left the original RTL pin trace byte for byte unchanged.

### Write one word that the host will never ask for

**The [guarded program](../experiments/design2/startup/README.md#read-the-crc-flag-as-well)
writes zero just beyond the CRC verdict.** A push clears the input
shift register. One more push after releasing the CRC unit sends
that zero. The host checks that the extra word has reached the store
before stopping the stream. It reads the same frame and verdict.

| Cost | Ordinary receiver | Guarded receiver |
| --- | ---: | ---: |
| Instructions on machine 0 | 21 | 22 |
| Store words reserved | 761 | 762 |
| Largest frame including checksum (bytes) | 1,518 | 1,518 |
| Additional stream checks on a successful poll | 0 | 1 |

At the test's 5 MHz SPI clock the extra instruction costs 5.2 µs
once when loading the program. The extra status read takes 8.4 µs.
The receiver can wait for space if the queue is full. No logic,
register, memory macro, area or wiring changed. The shipped program
and all existing tests are untouched.

The SRAM has no reset input. Both the frozen chip at 40 MHz and the
candidate at 48 MHz showed the same unwritten read in RTL with the
memory macro model. A Python list that starts full of zeros and
the simple RTL array both hide this problem. A first attempt to
count reads expected word 0 once. The stream also refreshes the
cached word when it first writes address 0. The test now checks
both reads. Instrumenting the Python memory alone gave zero replayed
clocks. I ran each case again with the standard memory for replay.

Five observed cases passed on the candidate. The same five cases
with standard memory matched Verilog over 340,435 clocks. Two at
40 MHz also matched the original design over 116,019 clocks. These
are separate totals. Cases covered an odd and even byte count, bad
CRC, truncation, overrun, rearming and a maximum frame. A separate
host check tried all 12,146 possible counts from zero through the
first excess bit. At each count it stopped one write short, checked
that polling left the stream alone and then allowed the final write.

The [short pin test](../experiments/design2/startup/readback.sv)
starts directly with Ethernet. Its clock numbers differ from the
longer trace above. The three middle columns give the first affected
edge in the original program. The last two columns count all rising edges
in each successful run. The cold start is explained below. All gate
runs use 48 MHz. The percentages are placement requests.

| Chip and clock | Unwritten read | Stored X | First MISO X | Guarded run | Cold start and read |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frozen RTL, 40 MHz | 47,131 | 47,132 | 47,380 | 47,933 | 55,229 |
| Candidate RTL, 48 MHz | 57,359 | 57,360 | 57,659 | 58,323 | 66,668 |
| Original 40%, [`edc025a03d15`](../experiments/design2/results/routed-40.json) | 57,359 | 57,360 | 57,659 | 58,323 | 66,668 |
| Original 47%, [`f6e591fd5e14`](../experiments/design2/results/routed-47.json) | 57,359 | 57,360 | 57,659 | 58,323 | 66,668 |
| Original 48%, [`e29f9891e3e6`](../experiments/design2/results/routed-48.json) | 57,359 | 57,360 | 57,659 | 58,323 | 66,668 |
| Extra hold 40%, [`6812a5f9936d`](../experiments/design2/reserve/combined/joined-40.json) | 57,359 | 57,360 | 57,659 | 58,323 | 66,668 |
| Extra hold 47%, [`b07c69514ff2`](../experiments/design2/reserve/combined/joined-47.json) | 57,359 | 57,360 | 57,659 | 58,323 | 66,668 |
| Extra hold 48%, [`308bde23768a`](../experiments/design2/reserve/combined/joined-48.json) | 57,359 | 57,360 | 57,659 | 58,323 | 66,668 |

All inputs were driven from the first clock. Both versions read
the complete 65-byte frame and its good verdict through SPI.
The original wrote 34 words and the guarded program wrote 35.
There were 36 memory reads including two fetches of word zero.
The RTL check followed 60 bits from the read-ahead register to
MISO. The gate test checked every output, 2,571 flip-flops and
2,963 latches after each rising and falling edge. Only the separate
control accepted an X. The 47% test used the extracted netlist
`b07c69514ff2`. Its full hash matched the finished build.

**What I did not check.** This is an opt-in program. Other programs
can still read unwritten SRAM. I did not clear the whole memory,
change the board image or measure a physical pin.

### Keep the original packet reader by clearing the store at power-on

**Only use this option when all stored data may be lost.** The
[alternative](../experiments/design2/startup/README.md#cold-start-with-an-empty-store)
fills all 1,024 words with zeros before any ordinary program runs.
It borrows machine 0 and one instruction slot, then gives them back.
There is no extra word or status read per packet. No hardware changes.

The host cannot safely start this job by writing the store pointer.
That would read an unwritten word. Instead, the machine pushes zeros.
Two streams of 512 writes each cover the entire store. A stream of
1,024 would end where it began, meaning zero words. The only read
during initialization follows the first write to word zero.

The first version accepted a status wire stuck low as a completed
stream. With a permanently busy status it timed out with the machine
still running. Both controls now fail safely. The first stop address
must be 512, the next must be zero and cleanup runs even on failure.
The four observed runs began with every memory bit set. Four matching
runs with ordinary memory and the two error cases agreed with Verilog
over 147,031 clocks. One SPI run supplied no idle clocks between polls.

In the pin test the 18 startup transfers at 5 MHz took 144.8 µs,
including the chip-select gaps. Two waits of 1,024 chip clocks added
42.668 µs at the simulated 48 MHz. The cost was **187.468 µs once**.
The host then ran the unmodified store receiver, which fetched word
34 after the CRC flag. This time the word was known. RTL ran 66,668
rising edges in total, including reset, setup and the entire read.

The cold start passed for 66,668 rising edges on each original
route and all three with extra hold. Every input was driven
and all outputs and 5,534 stored bits were checked twice a clock.
Each run checked 1,024 consecutive writes of zero, one refresh of
word zero, then the 34 original frame writes and 36 reads. No memory
value was forced. The [transcripts](../experiments/design2/startup/readback.txt)
give both tests for all six layouts. The original 40% netlist
matches build `50691903293`. At 48% the first attempt stopped after
the control. I reran both cases and used only the complete log.

The [check](../experiments/design2/test_store_receipts.py) matched
all six pairs of transcripts to the routing records and notebook.
It rejected 36 deliberate errors, including a missing write, a wrong
time and a netlist from a different route.

**What I did not check.** A warm reset retains data which this option
would erase. I did not run it on a board or measure the host's own
processing time. The cost above applies to the SPI trace used here.

## The same recording for both circuits

**A run of the old software must expose a difference on either
chip.** I added a [way to check both](../experiments/design2/README.md#give-both-chips-a-single-recording)
without changing the tests or the recorder. It takes 16 bytes per
clock. After recording one model, it prevents further writes and
gives the same bytes to the two simulators in turn.

The [review command](../experiments/design2/README.md#read-just-the-combined-change)
with `--current` reconstructs the trial on `c4a2562`. Its 40-file
patch is byte for byte the same as on `adcfebc`. Its SHA-256 starts
with `261a74ac54a8`. Two new tests check the patch, the two source
trees, the old tests and the shipped example directory. Both passed.
Giving the command the wrong patch checksum made it fail.

The [control](../experiments/design2/combined/identify.py) wrote zero
at address `0x69`. Both chips read zero. Writing two sets the receive
clock option on the candidate. Asking both chips to return zero then
failed on the candidate alone. Asking both to return two failed on
the frozen chip alone. Both errors came on clock 1, the first read
after the write. Four launcher tests passed. They include short input,
a false success message and two file names pointing to the same chip.

One batch skipped the recorder's own self-test. I had pointed the
recorder at the verified binaries outside the two scratch checkouts.
The self-test clears the environment setting and looks in the
`obj_dir` directory that `make -C verif/replay` creates. The long candidate run skipped it too. I stopped that run
after 1,799 passes, one skip and 32 expected failures. I put links to
the same binaries at the expected locations in both temporary trees.
All six replay checks then passed in each tree. The affected batch
passed all 70 tests when repeated. I restarted the full candidate
suite from the beginning.

A later session interruption stopped the new candidate run after
517 cases and the two-chip replay in a USB batch. I divided the
candidate tests into 16 groups too. Only a complete group with the
expected test names, chips and clock counts can be reused. I kept
the interrupted logs separate.

The page check also caught a reference to the generated directory as
if it came with the source. I named the build command that creates it.

**Both circuits agreed on all 108,602,708 clocks of the original
suite.** The [candidate run](../experiments/design2/combined/current-replay.json)
used the same 147 test files plus five more. The two page test files added
since `adcfebc` brought 20 new checks and no new chip clocks.
Both runs finished all 16 groups. Each had 32 expected failures
and zero skips. The recorder left out the same 43 deliberately
modified models in each run. My first count looked for all 43
in one group. The individual counts were 33, 1, 7 and 2.

| Run | Passed | Cases with clocks | Chip instances | Clocks | Differences |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original model, both circuits | 2,902 | 2,231 | 7,170 | 108,602,708 | 0 |
| Candidate model and circuit | 2,937 | 2,253 | 7,238 | 109,331,452 | 0 |

The [file list](../experiments/design2/combined/replay-files.tsv)
accounts for all 35 extra tests, 68 extra chips and 728,744 extra
clocks. The old SPI target tests alone used 727 chips. The full-speed
USB file used 972. Swapping clock counts between two cases lost no
clocks in total and still failed the comparison.

**What I did not check.** The replay observes pin levels, enables
and reads in RTL. The build-of-record test reads the committed
`src/` tree. Here the patch is applied to the index and working
files, with `HEAD` still at `c4a2562`. The green result does not
clear the [separate failure](#what-passed-at-48-mhz) on a commit
that records the candidate hardware.

### The three held-out rounds on one recording

**Both circuits agreed with the candidate model over 128,455,369
clocks.** The programs and tests in all 39 groups were unchanged. I sent
each [recording to both simulators](../experiments/design2/README.md#give-both-chips-the-held-out-rounds).
The six [expected failures](held-out-3.md) are still present.
Their clocks matched too. No model was excluded in these runs.

| Rounds | Groups | Passed | Expected failures | Chips | Clocks | Differences |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 and 2 | 16 | 543 | 0 | 693 | 72,834,421 | 0 |
| 3 | 23 | 184 | 6 | 223 | 55,620,948 | 0 |

I repeated the [other checks](../experiments/design2/combined/current-checks.json)
on the same candidate at `c4a2562`. All 71 RTL pin tests passed,
including 58 from `make chip`, seven additional existing tests
and six for the candidate. Both storage choices passed the same
55 lockstep tests each, including 109,379 random clocks apiece.
Lint passed. The usual formal run gave 46 passes and three
expected counterexamples. Both receiver proofs and both covers
passed.

The first program proof run ran out of memory at USB. I had limited
each process to 960,000 KiB while a physical check was running.
I restarted the full suite after that check with the limit removed.
All 11 proofs and covers passed. All 11 deliberate errors failed
at the required bounds. No proof or test changed.

### How much of the Pico programs did the comparison cover?

**The model matched all 2,303,768 instructions compared.** The
[usual comparison](../experiments/design2/README.md#pico-compatibility)
stops at the first known difference. That happened in 4,911 cases.
The other columns say how many cases reached the instruction
limit, ran out of input or stalled without progress.

| Source | Cases | Instructions compared | Known difference | Limit | Starved | Deadlock |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Random | 10,000 | 1,194,029 | 4,101 | 5,659 | 79 | 161 |
| Official examples | 3,400 | 609,513 | 274 | 2,840 | 184 | 102 |
| Other examples | 3,000 | 500,226 | 536 | 2,443 | 20 | 1 |

The existing harness applied its two corrections for 32-bit OUT
and the width of an EXEC instruction 12,965 and 28,970 times
respectively. The 70 additional assembler tests passed.

**What I did not check.** The Pico comparison covers shared
instructions only. It cannot establish agreement beyond a known
difference or check the candidate registers. The paired replay
tests digital behaviour. It cannot establish pad timing.

## Can delays in a cold start expose the SRAM?

**The first read always follows a write to the same address.**
[Two proofs](../experiments/design2/startup/README.md#can-a-pause-spoil-the-cold-start)
passed on both the frozen source and the candidate. The first followed
the instruction used by the driver through machine 0 and its real queue.
It proved that the program stays at PC 0, drives no pins and makes
only zeros available. The queue can fill and then resume. That example
was reachable at step 7.

The second proof gave the store any gaps between words and between
host commands. The SRAM output could have any value except on the
clock it returned a requested word. The proof checked all capture
registers for reads and followed every write. The only read is the
refresh of word zero after it was written. A successful finish requires
all 1,024 writes of zero in order. With a word always available, the
solver reached the end at step 1,034. These steps omit the SPI traffic.

My first induction failed because I tracked the stream position only
when the host selected its register. During a long pause the proof lost
track of the position. I checked the actual address and stop registers
on every clock. Induction then passed. Corrupting a queue word failed
at step 3. Writing the store pointer first failed at step 3 too.
Allowing a bad SRAM response failed at step 7. All three checks
require a trace from reset.

**What I did not check.** The two proofs assume the driver has loaded
the instruction and configuration correctly and has exclusive use
of the store. They prove safe access through pauses, with no promise
of completion if the host or machine stops. No hardware changed.

## The second CRC after the router finished

**The revised CRC passed setup at one placement. Hold was only
+0.173602 ns, so it stays out.** This separate trial had already
started when the combined chip's hold study began. The candidate
with two address comparisons and 48 MHz reception still has one CRC.

I repeated the [interrupted route](#routing-the-revised-crc-with-the-new-repair)
with the same ten inputs and the same 20.833333 ns clock. The
[placement](../experiments/design2/timing/first_guides.json) and
registers were unchanged. The routing rule moved one short connection,
replacing eight guide boxes with eleven. The run from this point
through voltage drop took 40 hours, 23 minutes and 16 seconds.

| Route | Rounds measured | Skipped | Routing errors | Antenna nets | Wire (µm) | Vias |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 52 | 9 | 4 | 21 | 3,257,111 | 379,085 |
| 2 | 47 | 14 | 6 | 0 | 3,257,087 | 379,325 |
| 3 | 41 | 6 | 0 | 0 | 3,239,176 | 379,688 |

On the [first route](../experiments/design2/timing/wires-crcroute-40.json)
the last two shorts and two spacing errors were on the second metal
layer. The clock branch and a cell's output used the same track over
a via. The cell's input used the next track. The conflict was far
from the memory. Adding 21 diodes cleared the antenna errors but left
six routing errors. The intermediate timing check reported −0.949514 ns
setup and +0.128565 ns hold. The slowest path ran from the CRC start
control to result bit 14. After the repair step, the last two routing
errors disappeared in round 46 of the third route.

[Final post-route timing and rail checks](../experiments/design2/timing/crcroute-40.json)
at the 40% request follow. The tool started placement at 48%.

| Request | Start | Cells | Area (µm²) | Wire (µm) | Slow setup (ns) | Fast hold (ns) | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 48% | 42,724 | 627,924 | 3,239,176 | +1.660450 | +0.173602 | 0.310005 | 0.237780 |

Against the [frozen chip](../experiments/design2/results/base-40.json)
at the same request this costs 1,500 cells, 25,106 µm² and 245,706 µm
of wire. Setup gained 0.826871 ns on this one layout. Hold changed by
−0.003533 ns, too small to distinguish. The grid had zero violations,
both rails connected and 22 stripes on the SRAM columns. No open,
routing, antenna, setup, hold, slew, capacitance or fanout errors
remained. Only the unused enable and 20 unloaded clock outputs lacked
wire delays. Of 2,000 reported fast paths, 379 had less than 0.30 ns
left. The extra hold rule would select 513 pins. This is a count
from the report.

**What I did not check.** I stopped this trial at voltage drop. I
did not insert the extra delays, run GDS and pin checks on this
route or measure the other two densities with this repair. One
passing setup result cannot qualify the second CRC.

## Keep the last CRC result in the machine

**One changed instruction avoids reading an unwritten word.** The
[saved verdict](../experiments/design2/startup/README.md#keep-the-verdict-without-another-instruction)
uses 21 instructions and 761 words, the same as the ordinary receiver.
It works without clearing the store. The packet still fits in 1,518
bytes including the frame check sequence. Chip area, timing, wires
and the register map are unchanged.

My first try read the live CRC instead of the last stored word. The
[reuse test](../experiments/design2/startup/check_last_read.py) showed
why that loses a good frame. Once another calculation starts, the
CRC register reads `0xffffffff` instead of `0xc704dd7b`. This happens
at both clock rates.

The new instruction at address 18 saves the verdict in bit zero of
machine 0's output shift register. The usual push then writes zero at
the end of the frame. A new reader asks for the saved bit and stops
reading the store after the last complete byte. The next word that
the chip fetches on its own has already been written, even when the
frame ends part way through a byte.

| Frame including check (bytes) | Ordinary poll | Poll with extra word | Poll with saved bit | Words the new reader asks for | Words written |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 40 | 41 | 39 | 32 | 34 |
| 65 | 40 | 41 | 40 | 33 | 34 |

Each poll count is in SPI transfers. Each transfer saved here takes
8.4 µs at 5 MHz with the gaps in the pin test. The saved bit survives
another CRC calculation. Rearming the receiver or using the output
shift register for something else can overwrite it.

All 20 checks passed on the candidate. Verilog replayed 12 chips for
726,262 clocks. Six models used a memory probe and were excluded
from replay. Two tests checked the code and the host, including
all 12,146 possible bit counts and both verdicts. On the frozen
chip the nine applicable checks passed. Five chips replayed 235,776
clocks. No existing programs or tests changed.

The [machine proof](../experiments/design2/startup/prove_saved.py)
compares the two assembled images from reset. It allows arbitrary
incoming bits, flags and queue stalls. Both images visit the
same addresses on the same clocks, take the same incoming
bits, drive the same CRC controls and push identical data until the
last push. The new zero and saved bit replace the old stored verdict.
The proof reaches a full queue followed by a CRC change at step 29.
Replacing the new instruction with a move of zero breaks the saved
bit assertion at step 26.

The [pin test](../experiments/design2/startup/last_pins.py) sends
good frames of 65 and 64 bytes and a bad one of 65 bytes. It uses
the CRC again before reading the first and last results. RTL at
40 MHz took 82,517 rising edges and 241 SPI transfers. At 48 MHz,
[RTL and all six routes](../experiments/design2/startup/saved.txt)
each took 99,822 edges and 243 transfers.
Every byte and verdict matched. The
[transcript test](../experiments/design2/test_saved_receipts.py)
checks both short pulses, the writes, the extra reads, the SPI
counts and the finish time. Changing the netlist checksum or any
of six observations made it fail. The monitor watches
changes from 1 ns after reset assertion, before the first clock.
Both controls caught a short X 100 ps after rising edge 150, one
on an output and one in a copy of stored state. The ordinary run
had no unknown on any pin or any of the 5,534 gate storage bits.

**What I did not check.** The proof covers an enabled machine with
the driver's settings. It does not model a host forcing instructions
into it. The routed simulation uses functional cells, the SRAM model
and no wire delays. These are separate driver and program trials.
The shipped reader and the board image have not changed.

### Can a pointer from an earlier frame cause another unwritten read?

**Neither new reader can fetch an unwritten word during these
receives.** The pointer may be left in the middle of a later frame.
Writing that address triggers another read. The [store
proof](../experiments/design2/startup/README.md#does-read-ahead-stay-inside-every-frame)
requires even that read to stay within the part already written.
It also follows an arbitrary word from the queue through the write
port to the host. Both the candidate and frozen source passed.

Every arm can choose any of 12,146 lengths and either the extra
word or the saved bit. Queue and host pauses have no time limit.
At step 24 the solver found two different values read from the same
address under the two policies. Reading through the last written
word caused an out-of-range fetch at step 14. Skipping the required
bus gap broke the data comparison at step 12. Both controls start
at reset. The host check independently counted 40 and 40 transfers
on the original reader, 41 and 41 with the extra word and 39 and 40
with the saved bit for 64 and 65 bytes.

**What I did not check.** This proof assumes the right number of
queue words for the reported length, one clock for a memory response
and exclusive use of the store. It does not prove that the queue
or host will make progress.

## Can an old program see either extra circuit?

**Both storage versions passed the [options-off proof](../experiments/design2/faults/README.md#can-any-old-program-tell-the-difference).**
After reset, leave the two new settings alone. The proof excludes writes
to `0x67` and `0x69` on the final bus, including retries. It allows
every read. It compares all 24 output and enable bits and all 32 bits
returned to the host interface, on every step.

The two chips start with the same 5,498 original storage bits. This
includes both reset synchronizer bits. The solver checked every input
to those bits and every input to the SRAM. With latches it also checked
the inputs of 40 clock gates. All 38 added bits stay at zero. The
saved store address starts at zero and cannot become `0x67`.

| Storage | Paired signals including memory and gate outputs | Inputs compared at the state boundary, counting shared pins once per bit | Fill with zero | Fill with one |
| --- | ---: | ---: | --- | --- |
| Flip-flops | 5,514 | 16,588 | Pass | Pass |
| 2,931 original latches, remaining bits in flip-flops | 5,554 | 16,668 | Pass | Pass |

In each case the solver found a state that obeys the rules. It also
found a difference for each of two controls, a write of one to each
new register in turn. The early inspection ran out of memory and I
stopped the first proof to leave room for routing. Neither earned a
pass. All four complete runs used the original source at `c4a2562`
and the candidate source tree `9ee3be2`.

**What I did not check.** The proof gives both chips the same arbitrary
memory and clock gate responses. It compares digital steps. It cannot
show how a physical latch behaves during a clock transition, rule out
every mixture of unknown values or establish timing on silicon.

## Does reset reach the whole layout before the first clock?

**Half a clock is too short to expect every latch to have reset.**
The first simulation with slow delays on the ordinary 48% route
reported an unknown stored bit at 10,416 ps, one picosecond before
the first rising edge. The test had just asserted reset at time
zero. This is much earlier than release at 2,000,000 ps. The
zero-delay check cannot expose this interval.

I [traced the reset wires](../experiments/design2/startup/README.md#how-long-does-it-take-to-assert-reset)
to all 5,534 storage cells on each netlist. On the 48% route reset
takes up to 11,586 ps to reach the last reset input. At 10,416 ps
it is still on the way to 68 instruction latches in words 16 to 23
of machine 1. On all six layouts every late destination
is an instruction latch in machine 1 or 3. The receive program runs
on machine 0.

| Layout | Request | Most cells on a path | Last slow (ps) | Last fast (ps) | Last named receiver bit, slow (ps) | Late at 10,416 ps, slow | Late after rounding cell delays |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 40% | 41 | 12,093 | 4,828 | 3,216 | 82 | 82 |
| Original | 47% | 40 | 12,430 | 4,916 | 3,682 | 399 | 407 |
| Original | 48% | 35 | 11,586 | 4,551 | 3,447 | 68 | 68 |
| Extra hold | 40% | 41 | 12,091 | 4,827 | 3,215 | 82 | 82 |
| Extra hold | 47% | 40 | 12,430 | 4,916 | 3,682 | 399 | 407 |
| Extra hold | 48% | 35 | 11,586 | 4,553 | 3,447 | 68 | 68 |

The last column rounds each cell delay to the nearest 10 ps. The
wires keep their original delays. No fast path was late. The
[records](../experiments/design2/startup/reset-arrivals.json) include
the netlist and timing file checksums. The first parser expected
two delays on every wire. It stopped on a tied memory input with
one value for both directions. The corrected parser accepts either
form and rejects missing or mismatched reset connections.

**What I did not check.** These are sums from the timing files.
Counting late reset inputs cannot tell us the exact time of the
last unknown at Q. The reset assertion paths alone also cannot
establish a safe release time in silicon.

### Does the saved verdict still work with wire delays?

**All twelve runs passed.** I checked all three ordinary layouts
and all three with extra hold margin at the slow and fast corners.
Every frame came back correctly. Every read stayed inside written
memory. All outputs and stored bits stayed known from just before
the first rising edge to the last reply.
The [test](../experiments/design2/startup/README.md#read-three-frames-with-extracted-delays)
holds the clock low for 100 ns after asserting reset. Every input
has a driver from the start. The clock then runs with 10,417 ps
between edges. Reset stays asserted for another 2 µs. At 1 ps
before the first rising edge the test starts watching for unknowns
on any pin or any of the 5,534 stored bits. It watches changes
between edges too.

Each run sends two good frames and a bad one. The Ethernet
sender runs 100 parts per million fast, with up to 5 ns of jitter
in either direction.
The test reads the bytes and verdicts through SPI. It checks
every memory request at the memory's clock input and all 104
replies. It rejects even a speculative read beyond the written
words. The 243 SPI transfers took 8,920 bit samples. The test counted
99,822 rising edges through the end of traffic. Only after this did the test inject
two 100 ps unknowns. Both were detected, at 2,079,802,065 and
2,079,802,265 ps.

The first two counts below are reset inputs still waiting and
unknown Q outputs 10,416 ps after assertion, with the clock held
low. The next three columns give the time each group became known.
The [records](../experiments/design2/startup/timed-receipts.json)
include the command and input file checksums.

| Layout | Request | Corner | Waiting | Unknown Q | Pins (ps) | Reset inputs (ps) | Q (ps) | Cell paths | Wires |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 40% | slow | 82 | 82 | 7,502 | 12,133 | 12,133 | 94,516 | 97,358 |
| Original | 40% | fast | 0 | 0 | 3,071 | 4,815 | 4,815 | 94,516 | 97,358 |
| Original | 47% | slow | 399 | 399 | 7,244 | 12,470 | 12,470 | 95,090 | 97,919 |
| Original | 47% | fast | 0 | 0 | 2,947 | 4,935 | 4,935 | 95,090 | 97,919 |
| Original | 48% | slow | 68 | 68 | 7,110 | 11,614 | 11,614 | 94,775 | 97,613 |
| Original | 48% | fast | 0 | 0 | 3,022 | 4,559 | 4,559 | 94,775 | 97,613 |
| Extra hold | 40% | slow | 82 | 82 | 7,502 | 12,133 | 12,133 | 94,627 | 97,469 |
| Extra hold | 40% | fast | 0 | 0 | 3,071 | 4,815 | 4,815 | 94,627 | 97,469 |
| Extra hold | 47% | slow | 399 | 399 | 7,244 | 12,470 | 12,470 | 95,141 | 97,970 |
| Extra hold | 47% | fast | 0 | 0 | 2,947 | 4,935 | 4,935 | 95,141 | 97,970 |
| Extra hold | 48% | slow | 68 | 68 | 7,111 | 11,614 | 11,614 | 94,929 | 97,769 |
| Extra hold | 48% | fast | 0 | 0 | 3,028 | 4,559 | 4,559 | 94,929 | 97,769 |

On the original 48% layout the first 12 unknown bits matched
the first 12 late reset inputs in the calculation. The latest
observed reset was 4 ps earlier than the rounded slow estimate
and 2 ps earlier than the rounded fast estimate. These are the
measured times on the cell models. The late bits had all settled
before the first clock, well before reset release.

My first compile hit a memory limit. A later interruption lost a
run. With the clock starting immediately the early check caught
the 68 bits described above. With the extra time the simulation
finished but the reader rejected an unrecognized warning in the
combined log. I kept the two output streams separate until exit
and repeated the run. The exact text of the first warning was
lost. Each of the twelve complete logs accounts for every timing
warning. The six audits on the ordinary layouts match those for
the earlier protocol switch. Each run omitted 54,793 conditions
and 5,574 timing-check blocks that the simulator does not support.
The audit checked all unconditional paths and the delays on all
16 memory outputs.

**What I did not check.** The memory output model uses a single
bound for its 16 bits. I did not check all packet phases, the
ignored conditions, electrical behaviour or a minimum safe
reset interval. The 20,834 ps simulation period is rounded to
the simulator's precision.

### Why did the calculation predict eight more late latches?

**The simulator rounded a few cell delays down by 10 ps.** On the
ordinary 47% layout the slow run showed 399 late latches at
10,416 ps. Rounding each cell's decimal delay to the nearest
10 ps predicted 407. I checked all 1,000 possible delays from
0.000 to 0.999 ns in 0.001 ns steps on a test buffer. Converting
to binary before rounding makes four ties round down in this
simulator. They are 0.145, 0.285, 0.565 and 0.575 ns. A 0.285 ns
cell delay accounts for all 293 differences on the slow paths.
On 84 fast paths a 0.145 ns delay has the same effect.

**The first wire also starts low.** At time zero the simulator
already sees the reset level at the first buffer input. I timed
[each reset input twice](../experiments/design2/startup/README.md#compare-two-reset-assertions)
on the ordinary 47% route. I released reset, clocked the synchronizer
and asserted reset again at 200 ns. On this second edge the delay
of the first wire appears at all 5,534 destinations. The table
gives times from each assertion. The third column counts destinations
affected by rounding. The fourth counts late inputs after the
initial assertion.

| Corner | First wire (ps) | Different rounding | Late at 10,416 ps | Last on first assertion (ps) | Last on second assertion (ps) |
| --- | ---: | ---: | ---: | ---: | ---: |
| slow | 4 | 293 | 399 | 12,470 | 12,474 |
| fast | 2 | 84 | 0 | 4,935 | 4,937 |

[All four traces](../experiments/design2/startup/two-resets.json)
matched the calculation at every destination. Across all twelve
packet runs, the same calculation matched the count of late inputs,
the first twelve late indices when present, and the time of the last
reset. The latest stored bit settled 12,470 ps after reset assertion,
well before the first clock in the delayed test.

I stopped two early attempts to avoid running out of memory. A
probe watching a bit of a vector sometimes woke up on another bit's
change. I used a separate wire at each input and checked it with a
deliberate 10 ps pulse. With the clock stopped, the first version
of the new probe could assert reset but could not release it.
Four clocks between assertions allowed both synchronizer stages to
advance. The first assertion gave the same times on the repeat.

**What I did not check.** Only the ordinary 47% layout had a
second timed reset. The 100 ns lead is a test setting. I did not
derive a board reset specification or check other simulators.

## Candidate A first

**Freeze a reproducible chip before trying another change.** The
second address match and the 48 MHz receiver are the only hardware
options in this candidate. The delay pass uses each layout's own
reports. The earlier [ranking](#plan-to-january-2--ranked-before-the-next-builds)
now follows the three checks below. The decision date is January 4.

| Order | What a reader should be able to see | Change | Cost to measure |
| ---: | --- | --- | --- |
| 1 | A driven receive path after reset, the fate of each planted edit and a complete layout at each density | Checks of the combined chip | Delay cells, area, wire and timing against the ordinary route |
| 2 | Two masked addresses on one bus, two independent replies while the host is silent | Programs on both chips | Machines, program words, shortest useful strobe and reply time over the same start times |
| 3 | The same received bytes and verdict at 40 and 48 MHz, including a good frame after a bad one | Programs and tests on both chips | Every whole length from 64 through 1,518 bytes including FCS, plus clock selection and recovery through SPI |

Keep the 0.300 ns fast hold target for the first candidate. A later
trial needs a complete clean build at all three placements with
at least 0.500 ns slow setup and 0.150 ns fast hold. Prefer 0.300 ns
hold. A later feature must earn the cost of giving up any margin.

**What I did not check.** This is the order of work. Nothing in
the table qualifies a new chip or reports a physical board result.

### Did this receiver answer a real cable?

**The archived 48 MHz trial reports 5 replies to 5 pings, then
300 to 300.** It used the tracking window, `MRX_CLOCK = 2`. The
control at 40 MHz reported 5 of 5, then 299 of 300 on the same
wiring. A difference of one packet in separate runs does not tell
us which receiver is more reliable. The host still read the store,
made the reply and supplied its checksum.

The logs came in with `e25d5a3` under
`flow/fpga/de10_standard/witness/`. I checked the two runs in
`2026-12-21-trial-ethernet-fast-clock.txt` against the actual
board source at `33cdce2e`. Its entire `src/` tree matches
the candidate, `9ee3be29`. All 13 file fingerprints printed by
the board match that revision. The ten files shared with the
candidate are byte for byte identical. The other three were
the board scripts. The [receipt](../experiments/design2/candidate_a/cable.json)
and [commands](../experiments/design2/candidate_a/README.md)
let a reader repeat the comparison.

The [staging command](../experiments/design2/candidate_a/stage.py)
also checks that the same 40-file patch applies to `e25d5a3`.
Its new tree is `755596f`. The update since `c4a2562` changes
pages, board records and six additional tests in the witness
file. The hardware, drivers and proofs are unchanged.

**What I did not check.** I did not repeat the run on a board.
The log has aggregate counts for the 300 pings. The keyboard
ran separately. FPGA timing and cable tests cannot establish
the timing or pad behaviour of manufactured silicon.

### December 22 checkpoint at 09:03 UTC

**Two of the three layouts have cleared the larger margin.**
This checkpoint keeps unfinished work available before the handover.
It is not the candidate-A tag. The experiment branch still checks
out the control. [Stage the two changes](../experiments/design2/candidate_a/README.md)
to get the tested chip.

| Placement request | Slow setup at 48 MHz | Fast hold | Cell area (µm²) | Wire (µm) | Checks |
| ---: | ---: | ---: | ---: | ---: | --- |
| 40% | pending | pending | pending | pending | Rebuilding the original route before the delay pass |
| 47% | +0.974731 ns | +0.330563 ns | 624,816 | 3,147,559 | Complete |
| 48% | +0.762844 ns | +0.302820 ns | 621,214 | 3,113,960 | Complete |

The [fault results](#can-a-mistake-in-either-new-feature-escape-the-checks)
account for all 161 edits. One failed to build. Checks caught 154
immediately and two after adding tests. Four have proofs. All 72 old
proofs passed again. No timeout earned a catch.

The first bad sample came from floating `uio_in[0]` on the test
board model. The [driven test](#the-first-ethernet-sample-after-reset)
also runs on the two new routes. A [separate read past the frame](#a-second-unknown-after-the-last-spi-sample)
can expose unwritten storage on main too. The saved verdict program
avoids that read. The [extra reset probe](../experiments/design2/startup/reset_edge.py)
is checking a few picoseconds of difference when reset starts at
simulation time zero.

**The second comparison frees two machines in this example.**
[Two live two-bit readings](../experiments/design2/candidate_a/endpoints.py)
share a seven-bit address bus. Addresses 42, 43, 46 and 47 select the
first. Addresses 84 through 87 select the second. The host programs
the machines and then stays silent. Try all 128 addresses at 24
start phases, with the strobe low for 1, 2, 3, 4, 5 or 8 clocks.
Count the first rising edge that samples the request as edge 1.

| Program | Machines | Words | Second endpoint replies out of 576 | First edge of that reply |
| --- | ---: | ---: | ---: | --- |
| Control, one sampler | 2 | 11 | 480 | 7, 8 or 9 |
| Control, three staggered samplers | 4 | 25 | 576 | 7 |
| Candidate, two hardware comparisons | 2 | 8 | 576 | 5 |

All three gave 576 first-endpoint replies on edge 5. The single
sampler missed 64 one-clock and 32 two-clock requests. These are
results for these programs. The first trial counted the first edge
as zero in the trace reader. I corrected the numbering and reran
both versions. The model and Verilog agreed for 885,770 clocks
on the control and 1,328,547 clocks on the candidate including its
control programs. The separate SPI pin sweep is still running.

**One chip switched modes and recovered without reset.** The
[SPI check](../experiments/design2/candidate_a/check_switch.py)
passed 1,860,984 replay clocks. It read each setting back, tried
two forbidden changes while enabled, then received a damaged frame
and a good frame at each of six settings. Clearing the chip restored
zero. Both the control at 40 MHz and tracking at 48 MHz passed
the short, partial, oversized and bad-FCS cases with recovery.
In the ongoing [length sweep](../experiments/design2/candidate_a/check_lengths.py)
I compared the first 448 lengths, 64 through 511 bytes. All 257,600
bytes including the FCS and all 896 verdicts matched. The full
target is 1,455 lengths.

**What I did not check.** At this checkpoint I have no complete 40%
margin result, complete length comparison, routed endpoint result
or final rerun with the new board logs. The last complete software
replay above was on `c4a2562`. There is no simultaneous USB and
Ethernet result here.

### Can a host change the clock setting in the middle of a frame?

**The receiver kept its setting and returned the right bytes.**
One chip received a damaged 65-byte frame with tracking, the intact
frame with the fixed window and a good 64-byte frame with tracking.
It rejected the first and accepted the other two without a reset.
With decoding off between frames the host could restore zero and
select the next mode. With decoding on it could read the register
but could not change it.

The [two replays](../experiments/design2/candidate_a/README.md#change-the-receiver-setting-during-a-packet)
took 88,496 clocks with SPI during reception and 92,528 clocks
with the same writes before the frames. Both used the saved CRC
bit. My first pin sequence finished the writes before the frame
arrived. It passed at 109,686 clocks but did not test the overlap.
I moved the four transfers into the frame, starting 10 µs after
launch. RTL then passed at 104,848 clocks with 268 transfers,
16 setting reads and no unwritten read. The monitor detected
both short unknowns injected in separate runs on rising edge 150.

**All three layouts with extra hold gave the same replies.**
The [pin results](../experiments/design2/candidate_a/switch.json)
cover all 268 transfers and 104,848 clocks per layout. Each
returned `0 2222 0 1111 0 2222 0` in the 16 reads of
`MRX_CLOCK`. Zero selects the original window, one the fixed
48 MHz window and two the tracking window. The zeros here are
between packets with the decoder off. No unknown reached an
output or any of the 5,534 stored bits in the driven runs.
The separate pin and state injections both tripped the monitor
on each layout.

**What I did not check.** These three frames use the 48 MHz clock
throughout. The check samples one interval during the payload.
It does not try every phase or a clock change during reception.

### Does the previous packet leave a dangerous pointer?

**The original program read beyond the last write.** A new
[monitor on the Verilog memory port](../experiments/design2/candidate_a/watch_reads.sv)
stopped at word 34 of the first 65-byte frame. This reproduces
the hazard even when the simulator fills RAM with zeroes. It checks
the address before relying on the data. Each time the host arms
reception, every word needs a fresh write before any read.

With the [saved verdict](#keep-the-last-crc-result-in-the-machine)
the same check passed a 16-frame trial. At each of 65, 1,518, 64
and 1,517 bytes it tried a damaged frame and the original in each
48 MHz mode. All 6,356 writes and 6,363 reads passed, including
15 automatic refreshes of the word at the old pointer. The model
and Verilog agreed for 506,446 clocks. I stopped the first long
run to correct a width warning on the monitor's file handle. Both
controls gave the same results on the repeat. The existing replay
wrapper leaves the optional filter output unconnected.

**The same reader then passed every length without a chip reset.**
I alternated the shortest and longest lengths left, starting
with 64, 1,518, 65 and 1,517 bytes and ending with 791. At each
size I sent a damaged frame followed by the correct frame in the
fixed 48 MHz window. I switched off, checked that the selection
read zero, repeated the pair with tracking on, and switched off
again. The chip ran at 48 MHz throughout.

| Run | Frames | SRAM writes | SRAM reads | Automatic refreshes | Replay clocks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Four lengths | 16 | 6,356 | 6,363 | 15 | 506,446 |
| All lengths | 5,820 | 2,311,996 | 2,314,178 | 5,094 | 184,120,222 |

The [port record](../experiments/design2/candidate_a/live.json)
includes the read ahead and automatic refreshes in the read count.
The host polled and rearmed the receiver between frames. Every read
was within the part written since the latest arm. Putting each
window's results back in order gave the same 2,301,810 bytes and
2,910 verdicts as the 40 MHz control. The [check](../experiments/design2/test_live_record.py)
rebuilds the complete access and packet records and checks their
hashes.

**What I did not check.** The [continuous run](../experiments/design2/candidate_a/README.md#alternate-long-and-short-packets-on-one-chip)
uses the core bus and two-state replay. It checks addresses even
when the memory model starts full of zeroes. The separate SPI and
four-state gate tests cover a smaller set of lengths. The monitor
adds no hardware to the layouts.

### Do the receivers deliver the same bytes at 40 and 48 MHz?

**Every byte and every verdict matched.** Main at 40 MHz and the
candidate tracking at 48 MHz each returned 2,301,810 bytes including
the frame check sequences (FCS). Each rejected 1,455 damaged packets
and then accepted all 1,455 good copies. No reset separated a damaged
packet from its good copy. The test started a fresh chip for each
length from 64 to 1,518 bytes. The host read and rearmed it between
the two packets.

The [sender](../experiments/design2/candidate_a/lengths.py) changes
one bit per damaged packet, 727 in the payload and 728 in the FCS.
It picks one start time per length from 32 choices. The sender can
run 100 parts per million fast or slow, or on time. It moves each edge
by up to 3.5 ns. Both chips see the same edge times in nanoseconds.
The [comparison](../experiments/design2/candidate_a/compare.py) also
checks each recording against the transmitted bytes and recomputes
the CRC over the whole packet. The digest including the lengths
and flags starts with `3a0386d94a7c` on both chips.

In the [results](../experiments/design2/candidate_a/receiver.json),
`main40` is the original recording replayed on both circuits.
`off40` uses the candidate with the option disabled at 40 MHz.
`fixed48` and `follow48` use settings 1 and 2 at 48 MHz. The clock
column counts a recording once even when both circuits replayed it.

| Check | Mode | Tests | Clocks |
| --- | --- | ---: | ---: |
| Length sweep | `main40` | 1,455 | 77,559,086 |
| Length sweep | `follow48` | 1,455 | 92,464,464 |
| Recovery and controls | `main40` | 4 | 873,752 |
| Recovery and controls | `off40` | 8 | 1,092,362 |
| Recovery and controls | `fixed48` | 8 | 1,156,171 |
| Recovery and controls | `follow48` | 5 | 2,762,959 |

All four modes passed the SPI recovery cases. They rejected a
63-byte runt, 137 bytes plus three bits, a 1,519-byte packet and a
damaged FCS, then accepted 65 good bytes after each. The two rows
of eight include direct bus tests at 64, 65, 1,517 and 1,518 bytes.
The fifth tracking test is the 1,860,984-clock switch and readback
test above. The [log checker](../experiments/design2/test_candidate_lengths.py)
reconstructs the expected digest and checks this table.

**What I did not check.** These are digital samples with one chosen
timing pattern per length. The sweep uses the original reader on the
core bus. It checks what the host receives. The [port monitor](#does-the-previous-packet-leave-a-dangerous-pointer)
checks every memory read separately with the saved-bit reader.
This is not a test of the pads or a bound on cable jitter.

## Can two endpoints share a bus without the host?

**The second comparator lets two machines watch different masked
addresses on every clock and answer either on edge 5.** In this
[example](../experiments/design2/candidate_a/endpoints.py) two
sensors share two data outputs. Each sensor has its own acknowledge
pin. A request for 42, 43, 46 or 47 reads the first. A request for
84 through 87 reads the second. The host sends the setup over SPI
and stays silent for the whole trial.

The [pin test](../experiments/design2/candidate_a/address_pins.sv)
gives all programs 32,768 setup clocks, including idle time. It
tries all 128 addresses at 24 start phases and holds the strobe
low for 1, 2, 3, 4, 5 or 8 clocks. It changes the address on
release. The readings are different and stay stable during the
24-clock slot. Edge 1 samples the request. Each program saw the
same 18,432 requests over 475,159 clocks including setup.

**All three pairs of layouts gave the same results as RTL.**
Each program answered all 576 first-sensor requests on edge 5
and ignored all 17,280 requests for other addresses. The last
five columns count what happened on the 576 second-sensor requests.

| Program | Machines | Words | Setup writes | Edge 5 | Edge 7 | Edge 8 | Edge 9 | Missed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `poll` | 2 | 11 | 39 | 0 | 192 | 160 | 128 | 96 |
| `three` | 4 | 25 | 79 | 0 | 576 | 0 | 0 | 0 |
| `two` | 2 | 8 | 37 | 576 | 0 | 0 | 0 | 0 |

The control's second machine needs three clocks between samples
when it sees no match. This misses 64 one-clock and 32 two-clock
requests. Using the two spare machines to sample on the other
clocks catches all of them. The candidate leaves both machines
free and replies two clocks earlier than that four-machine program.

[The results](../experiments/design2/candidate_a/endpoints.json)
identify the frozen and extra hold layouts for each pair. The
[test](../experiments/design2/test_address_layouts.py) reconstructs
the response on every edge, including the data when selected.
The model replay matched 885,770 clocks on the control and
1,328,547 on the candidate, which also ran both old programs.

**What I did not check.** These are functional gate simulations.
The start times are whole clocks. I did not vary the readings
during a slot, try asynchronous strobe edges or rule out a better
program on the original chip.

## Does the pinned candidate still run all the programs?

**Both circuits matched every original replay clock.** I reran
the full software suite at `e25d5a3`, with and without the
[checked patch](../experiments/design2/candidate_a/identity.json).
Each recording from the original model went to both circuits.
The candidate's own suite included all 35 new cases. Those add
728,744 clocks and 68 chip instances.

| Recording | Files | Passed | Expected failures | Cases with clocks | Chips | Clocks | Differences |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original model, both circuits | 147 | 2,908 | 32 | 2,232 | 7,171 | 108,685,732 | 0 |
| Candidate model and circuit | 152 | 2,943 | 32 | 2,254 | 7,239 | 109,414,476 | 0 |

I ran each suite in 16 batches, with no skipped cases or
unexpected failures. [The comparison](../experiments/design2/candidate_a/suite_delta.py)
required the same test names, model counts and clock counts as
[the previous run](#the-same-recording-for-both-circuits), plus
six new board-log tests. Five read files and one ran an extra chip
for 83,024 clocks. [The record](../experiments/design2/candidate_a/software.json)
also checks the identities of the circuits and the program that
feeds them the same recording.

**What I did not check.** Each run excludes 43 models deliberately
altered by their tests. The unchanged test for the build of record
checks the control at `HEAD:src`. Its result cannot certify the
staged candidate. The three candidate layouts have separate local
checks.

## What did the later checks on main find?

**The new core job at `21c88f7` does not run directly on
the frozen candidate.** This revision arrived after the base
`e25d5a3` was pinned. The hardware on main stayed the same.
Two checks make assumptions about how the Verilog is written.
I ran each against the exact candidate before trying a separate
[copy for the proofs](../experiments/design2/candidate_a/proof_view.py).
No existing test changed.

* The store test lists every variable declared `reg` in a waveform.
  It found a repeat after 198 clocks, then reported an unknown
  register. Five local variables of `u_mrx.sample` have no value
  while tracking is off. They are `advance`, `acquire`, `outside`,
  `early` and `late`. Each gets a value before use in the tracking
  calculation. None is a stored bit of the chip. Giving the five
  variables default zero values changed only those five of 3,456
  variables at each of 640 falling edges. This is separate from the
  [open pad](#the-first-ethernet-sample-after-reset) and the
  [unwritten memory word](#a-second-unknown-after-the-last-spi-sample).
* The isolation check stops building its circuit at the new
  `match_b_q` register. Its list of inputs ends at the original
  comparator. Its assertion also requires bits 28 through 31 of
  the signal named `pins` to be zero. That describes the old
  interface. In the temporary copy I named the original 32-bit
  vector `pins` and the one with the second result `extended_pins`.
  The four machines and register read still use the extended one.

**I checked the new bit on the measured source itself.** All
four machine inputs have the correct 32 connections. An independent
proof checked the entire `PINS` and `PIN_MATCH_B` reads and the next
comparison result for arbitrary register contents. The solver
found both hits and misses. It also gave a counterexample to the
old claim that bit 30 must always read zero. These checks passed
for both storage choices with both fill values. The [proof with
the options off](#can-an-old-program-see-either-extra-circuit)
still applies.

[Comparing the two forms](../experiments/design2/candidate_a/proof-view.json)
found identical top-level ports, instance types, parameters and
wiring after elaboration, including every state input. I compared
17,170 logic instances with flip-flops and 14,287 with latches.
These counts precede technology mapping. The later core job passed
on the temporary copy with eight proofs, 32 expected counterexamples
and the 198-clock repeat. The four instruction checks, all five
short jobs and all 31 deliberate instruction faults ran directly on
the measured source. None of these are part of the 161 hardware
faults counted earlier.

**What I did not check.** I did not route the temporary copy.
No cell, area, wire or timing change is claimed. The receipts,
tag and board comparison all refer to the original hardware.
A future integration must account for both assumptions in that
later job.

### Did the programs added after the freeze still work?

**Yes. Both circuits matched both sets of recordings.** At
`21c88f7` the chip, drivers, examples and Verilog replay engine
on main still matched the pinned base. I applied the same patch
in a separate checkout of that revision. The [additional runs](../experiments/design2/candidate_a/after-freeze.json)
used the two original simulator binaries. Each row counts one
checkout. The other produced the same test names and totals.

| Group | Passes | Chips | Clocks | Differences |
| --- | ---: | ---: | ---: | ---: |
| Two new software files | 79 | 41 | 823,248 | 0 |
| Updated page checks | 285 | 0 | 0 | 0 |
| Paired-board simulation | 149 | 666 | 3,254,087 | 0 |

Two early batches left complete logs but their wrapper scripts
reported a shell error at exit. I had edited a running script.
I repeated both batches with the script fixed and checked each
job's exit status. [The repeat command](../experiments/design2/candidate_a/README.md#check-the-later-software-without-moving-the-base)
runs in fresh directories.

**What I did not check.** I did not add these numbers to the
full suite at `e25d5a3`. The page checks overlap and the board
checks use simulation. I did not run either board myself.

### Can another checkout reproduce these tests?

**Yes.** I fetched only the experiment and main histories into
a new repository. The candidate tree did not exist there. The
[staging command](../experiments/design2/candidate_a/README.md)
recreated both trees in the manifest. The [snapshot check](../experiments/design2/test_candidate_snapshot.py)
compares the hardware, drivers, examples, chip tests, verification
tree, makefile and delay scripts with those from the full digital
run at `c4a2562`. All match. The six extra cases at `e25d5a3`
come from the board log test. The frozen hardware and fault tool
also match those at `21c88f7`.

The first check I wrote treated every file under `verif/` as a
test. It stopped on the five layout scripts that changed. The
new check requires the exact list of modified files. Every other
file in the patch must be an addition. No existing test changed.

I reran lint, 43 layout helper tests, the four feature lockstep
tests with both kinds of storage and all six new whole-chip pin
tests from the new checkout. They passed. Each lockstep and pin
case had the same name and simulated duration as before.

**What I did not check.** This repeat used RTL. It does not add
a new placement or another full suite to the counts above.

## Candidate A results

**Use the 47% request with both options and the extra hold pass.**
The `candidate-A` tag freezes the experiment. Its top-level
`src/` is the control. From a full clone at the tag, use a new
directory for the [measured chip](../experiments/design2/candidate_a/README.md).

```sh
python3 experiments/design2/candidate_a/stage.py ../trial
git -C ../trial write-tree --prefix=src/
```

Expect `9ee3be291a15e3c1265f8ba729b41dde86263eca`. The tag includes
the patch, model, new tests and layout method. The [handover](../experiments/design2/HANDOVER.md)
records the earlier checkpoint. These results replace its list of
open checks from the morning of December 22. Both options start off.

| Question | Answer on the measured chip |
| --- | --- |
| [How much hold margin?](#measured-cost-of-the-extra-hold-margin) | All three local layouts passed. The 47% request gives +0.330563 ns hold and +0.974731 ns setup. The extra pass alone costs 51 cells, 753 µm² and 659 µm of wire there. |
| [Which faults escaped?](#can-a-mistake-in-either-new-feature-escape-the-checks) | Of 161 edits, one failed to build, 154 failed standing checks and two needed new tests. Four were proved harmless. All 72 earlier proofs still hold. |
| [What went unknown?](#the-first-ethernet-sample-after-reset) | An open pad fed the first bad sample. A separate read ran past written memory. [Saving the verdict](#keep-the-last-crc-result-in-the-machine) instead closes that gap with one changed instruction. [Both timing corners](#does-the-saved-verdict-still-work-with-wire-delays) passed on all six routes with all inputs driven. |
| [Does the second comparator matter?](#can-two-endpoints-share-a-bus-without-the-host) | In each set of 18,432 requests it gave every correct reply on edge 5, using two machines. The two-machine control missed 96. A four-machine control answered all of them. |
| [Does the new clock setting work?](#do-the-receivers-deliver-the-same-bytes-at-40-and-48-mhz) | The receivers agreed on 2,301,810 bytes and 2,910 verdicts. [Writes during reception](#can-a-host-change-the-clock-setting-in-the-middle-of-a-frame) had no effect. The [continuous trial](#does-the-previous-packet-leave-a-dangerous-pointer) switched modes over 5,820 frames and 184,120,222 clocks without a chip reset. |

A [fresh checkout](#can-another-checkout-reproduce-these-tests) reproduced the staged chip.
The [full software run](#does-the-pinned-candidate-still-run-all-the-programs)
uses the pinned base `e25d5a3`. The [later checks](#what-did-the-later-checks-on-main-find)
at `21c88f7` are separate. Their core job needs a verification copy
because it counts unused local variables as stored bits and assumes
input 30 is always zero. A separate proof checks the actual input
map on the measured source.

**What I did not check.** The default hosted build still uses the
control. I did not run the two-pass layout there, route the proof
copy, operate the board myself or test the electrical pins.
