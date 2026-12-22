# Which faults in the two-feature chip would we notice?

Plant **one edit in a fresh copy**, then run an unchanged check against
it. A catch needs a failing assertion. A failure to build is a separate
result. A time limit, missing report, broken tool or incomplete proof
gets no credit.

Start at the root of a clone with history. Use the same simulator,
synthesis, proof and Python tools as the lockstep and formal jobs.
Set `PDK_CELLS` and `PDK_SRAM` to the Verilog directories of the
standard cells and SRAM in the layout kit. The commands below write
temporary copies outside the checkout.

```sh
d=experiments/design2/faults
out=$(mktemp -d)
python3 "$d/test_inventory.py"
python3 "$d/test_verdicts.py"
python3 "$d/inventory.py"
python3 "$d/campaign.py" "$out/all"
```

To repeat selected rows, append their numbers to the last command.
For example, `python3 "$d/campaign.py" "$out/pair" 2 158` also runs
the unedited controls needed by those two rows.

## What was planted

[The candidate](../combined/reader3.json) includes both the second pin
comparison and the 48 MHz receiver. The scripts rebuild the same Git
tree from the staged patches if needed. Its `src` is
`9ee3be291a15e3c1265f8ba729b41dde86263eca`.
The base for the fault count is `c4a2562` on main. Its mutation tools
and earlier 72 verdicts are byte-identical to those in the tested tree.

[The inventory](inventory.py) takes every edit offered by the original
hardware fault generator whose replacement touches an added or changed
line in the Verilog. It includes expressions spanning lines, reformatting
and the two addresses in the generated header. There is no random sample.
The test counts the lines again using patch context and checks the
contents of each planted file. The layout settings and scripts are
outside the hardware fault generator.

| File | Added or replaced lines | Edits |
| --- | ---: | ---: |
| mimic_core.v | 38 | 56 |
| mimic_mrx.v | 97 | 103 |
| mimic_regs.vh | 3 | 2 |
| Total | 138 | 161 |

## What counts

[The runner](campaign.py) first compiles the top level and checks the
synthesized processes. It chooses relevant tests by site. For a setup
signal the flop implementation reads it. For a go signal the latch
implementation reads it. For a change inside the receiver it starts
with a property for that rate. An edit can stop at the first witness.

Every selected check must pass on the clean source first. A formal
catch needs an assertion location, a failing verdict and a nonempty
counterexample trace. A simulation catch needs the named test and an
assertion failure in its results. The script saves the changed file's
SHA-256, the checks that passed before the first failure and the failure
itself. A row marked `review` still needs a witness or a proof.
The controls include the tests that ship **with** the two features.
The count therefore includes detections by those tests.

**What I did not check.** The inventory covers individual hardware
edits. It does not model two simultaneous faults, radiation, analog
pin behaviour, bad wiring or the software changing with the hardware.

## On the first edge out of reset

```sh
python3 "$d/bus.py" "$out/bus" reset 2 4 9 10 11 42 56 160 161
```

[The reset check](reset.sv) reads `PINS` on the core host bus at reset
release, then tests a one-bit match, a miss, a match and another reset.
The documented empty mask gives zero on virtual pin 30. Edit 2 gives a
one up to the first rising edge. The test samples in time to see it in
both storage modes. A stuck-low output also fails.

The driver runs clean first. It records only a fatal assertion from
the selected bench as a witness. Case 161 illustrates the limit of the
reset check. Reading zero from a register at reset cannot distinguish
it from an unused address which also reads zero.

## Change clock modes with each enable combination

```sh
python3 "$d/bus.py" "$out/bus" clock $(seq 40 50) 56 160 161
```

[The mode check](clock.sv) writes distinct words through fixed addresses.
It checks `0x67` and `0x69` independently of the generated header.
For `CODER_CTRL` it tries `0`, `0x20`, `0x400` and `0x420`.
Only the last combination enables Manchester reception and blocks
a write to `MRX_CLOCK`. The test also checks an even word ending in
binary 10, exact 2 and an odd word. Only exact 2 selects tracking.
The 14 planted edits above each fail a specific readback in both
storage modes. An edit with several witnesses still counts once.

## Did the moved edit acquire a new effect?

```sh
python3 "$d/repeated.py" "$out/historical"
```

At the old core line 401, replacing AND with OR could repeat a write to
the address the sequencer was still holding. The earlier proof works
with any global register bit. [This extra comparison](repeated.py)
plants the same fault at line 400 and keeps the real decoding logic,
sequencer and all 16 global configuration words, including the new
second match. It cuts the request, address and data free of the host
and store. It compares every word plus setup, go, address and data at
the sequencer output. The extra global setup pulse itself can differ.

All these registers start at zero. A repeated write presents the same
address and data. A new address arrives with setup asserted. Latches
use go, which the edit leaves alone. Induction took two steps for
flops and one for latches at clock boundaries. As separate controls
the script reverses the second match address test on setup and on go.
Each change must break the comparison in its respective storage mode.

## Look at another standing check

```sh
python3 "$d/test_uncertain.py"
python3 "$d/campaign.py" "$out/irq" 53 --task test_isa_encodings.irq_index_aliases.flop
```

A state-machine clear and a host clear should each work on their own.
In edit 53 both are required at once. The flag collision test sets a
flag at the same time as the clear, and setting wins either way.
The instruction test runs a waiting machine without a competing set.
It sees the uncleared bit on cycle 12. It passed first on the clean
chip. A failed induction step with no failing base case is inconclusive.
In that case the runner can try the next test.

## Can two receivers ever disagree?

```sh
python3 "$d/test_trace.py"
python3 "$d/receiver.py" "$out/miter" 57 99 108 122 159 --cover
```

[The comparison](receiver.v) runs two copies of the Verilog receiver
with 48 MHz support enabled, starting in reset. Both see the same
inputs. Either sample stream can change arbitrarily. The consumer
may take a bit at any time. A clock-setting write can occur on any
rising edge with reception off. As in the core only the word 2 selects
tracking. The other words use bit zero.

At **every half clock**, compare the frame flag, valid, data bit
(even while invalid) and receiver state. Compare the three upper phase
bits while tracking outside idle. When tracking is off the decoder
ignores them. When it starts a new preamble it replaces them before
using them. The check never assumes they agree during idle.

The [driver](receiver.py) demands an unbounded induction proof. The
two identical copies must pass. Inverting the second sampler in one
copy must produce a trace from reset. A separate reachability run must
see the frame flag, valid and data all high in every mode. A failure of
induction alone can come from unreachable starting states and gives no
witness.

One result is less obvious than it looks. Edit 122 lets an edge at
age 13 count as a midpoint in mode 1. The comparison passes. If no
midpoint arrives by age 12, the receiver goes idle. If a midpoint
arrives at 12, the count starts again at 1. The receiver never uses
13 to choose a midpoint. The existing age check also asserts the
upper bound at both samples.

## A gap in the preamble must break the sequence

```sh
python3 "$d/preamble.py" "$out/bus" 91 92
```

[The program and model](preamble.py) put one instruction on machine
zero, `mov pins, pins`, wrapping to itself. Its input base is 27 and
its output base is 12 with a width of one bit. With tracking enabled,
virtual input 27 says that a frame is arriving. Each clock the program
copies that bit to pad 12, visible on output 4. The
[whole-chip test](preamble.sv) connects only to external pins.
It sets up the program through SPI, then compares the output on each
clock against the model. The following counts start at zero within
each wave. Every wave runs again starting half a clock later.

| Input on pad 6 | First phase, output high | Second phase, output high |
| --- | --- | --- |
| Broken preamble | Never | Never |
| 60 bytes plus four FCS bytes | Clocks 355 through 2,818 | Clocks 356 through 2,819 |
| Short start marker and three data bits | Clocks 36 through 56 | Clocks 36 through 56 |

The broken preamble changes at half clocks 0, 9, 19, 28, **48**, 57,
67, 72, 76 and 81. There is a 20-sample gap between 28 and 48. After
that gap there are too few alternating bits to start a frame. The
full-frame case uses the independent sender with a 1,000 ns initial
gap and an FCS calculated from the data. The short case isolates just
the start and end conditions. The test measures frame recognition.
It makes no claim about the contents of a packet read from memory.

The first draft of the SPI generator assumed every write had 40 bits.
Loading a 16-bit instruction uses 24 bits including the command. The
generator now takes each transfer's length from the host driver.

## When induction stops short

```sh
python3 "$d/longer.py" "$out/bounded" 68 70 72 76 77 78 79 80 87 91 92 102 104 105 111
python3 "$d/longer.py" "$out/bounded48" --task mrx48 123 125 128
python3 "$d/longer.py" "$out/bounded40" --task mrx 136 146 147
```

[The deeper search](longer.py) starts from reset and follows the
standing assertions for up to 128 half steps. The original proofs try
10 steps for `mrx` or 12 for `mrx48` and `mrx_track`. A failure of
the induction step can start in an unreachable state. It is a reason
to look further. It says nothing on its own about the chip.

This search uses bounded model checking with a different solver. It
keeps the design, the assumptions and the assertions from the prove
task. Each clean run has to pass first. For a failure we require the
planted receiver in the solver's input, a failing assertion, a step
number and a trace from reset. The 21 witnesses are extra evidence.
We never give the standing tests credit for a result that needed
different settings. A pass at this depth cannot prove equality.

## Which edge ends the frame?

```sh
python3 "$d/skew.py" "$out/bus" 146 147 150 151
```

[The 40 MHz test](skew_pins.py) leaves the rate register alone.
It uses the same one-instruction program as the broken preamble test.
Start with edges at half clocks 0, 8, 16, 24, 32, 40, 48, 52, 56
and 64. Hold the first edge fixed. Move the rest **two samples later**
to put the next midpoint at phase 2, or **one sample earlier** to put
it at phase 7. The receiver should give back one sample in each case.
The external symptom of a missed correction can be as small as one
clock on the frame signal.

The test checks the model against fixed output intervals before
starting the SPI transfers. Each wave carries a start marker and one
bit. It must finish with a single end indication. It runs again shifted
by half a clock. Each pair below gives the first and last clock when
output 4 is high, counting from zero.

| Movement after first edge | First phase | Second phase |
| --- | --- | --- |
| None | 30 through 39 | 31 through 39 |
| Two samples later | 31 through 39 | 32 through 40 |
| One sample earlier | 30 through 38 | 30 through 39 |

[The runner](skew.py) checks the receiver path in each compiled image.
The edited and clean chips see identical SPI writes and input edges.
A failure of the model, compilation, setup or simulator does not
count as a change on output 4.

## A source file can simulate and still fail synthesis

```sh
export PDK_LIB="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
python3 "$d/reset_build.py" "$out/reset-check"
```

[The synthesis check](reset_build.py) reads the two implementation
defines and the SRAM library name from the candidate configuration.
It reads both nominal cell libraries, elaborates the complete chip
and converts the processes to logic. The clean control must pass.
Edit 41 must fail on the asynchronous reset of `mrx_clock`.

On the falling edge of reset, the edited block tries to decide what
to store from a bus transaction. The asynchronous reset needs a
constant. A simulator can run this circuit and the new clock test
can distinguish it. In the table it counts only as a build failure.

## Would the receiver's output actually change?

```sh
python3 "$d/test_outputs.py"
python3 "$d/outputs.py" "$out/outputs.json"
python3 "$d/outputs.py" "$out/edge-other.json" --extra
```

[The pin driver](outputs.py) generates a single stream of rising and
falling samples. Each trace starts in reset with a fixed rate. First it
steps the model's two samples in each clock. The [simulation](outputs.sv)
connects one clean receiver and 103 edited copies to the same single
wire. The rising sample passes through two registers. Each copy has
its own falling-edge sampler. The clean receiver must agree with the
model, even for the data bit when valid is zero.

For edited copies the observer sees only the frame flag, the valid
flag and the data bit **when valid**. It cannot see a counter change
or an unused bit. An unknown output fails the run. Up to each copy's
first difference a reader consumes the same bits on the same clocks.
Each difference is a witness for one edit. No result depends on a
second fault happening at the same time.

The first run always takes a valid bit on the next clock. It tries
a 64-byte packet, a short marker with four data bits, individual
early or late edges, a displaced group of edges and a gap. Both
starting phases run in all applicable clock modes. The second run
adds three cases, again in both phases.

| Case | Half clocks with a transition | Why this input |
| --- | --- | --- |
| Reader waiting | 0, 8, 16, 24, 32, 40, 48, 52, 56, 64 | Leave one bit for the reader in mode 0. |
| Phase 19 | 0, 8, 18, 27, 36, 51, 55, 59, 64 | Reach phase 19 with no midpoint yet in mode 2. |
| Phase 5 | 0, 10, 18, 27, 39, 44, 54, 58, 64 | Accept a late edge exactly one sample from zero in mode 2. |

The last two are deliberately damaged preambles. I searched for a
short sequence where the two decisions differ, then tried continuations
with at least four samples between edges. The step at phase 19 is
outside the initial acceptance window. At phase 5 the receiver should
slow its counter by one fifth of a sample. Getting either decision
wrong lets a false start through. The listed samples drive the actual
Verilog. A search in the model alone earns no credit.

The first run exposed 95 changes. The second exposed three more.
The five quiet rows must match the list of complete induction proofs
exactly. This extra comparison does not increase the detection count.

## Do the earlier proofs survive both features together?

Use the same output directory as for the extra register check above.

```sh
python3 "$d/test_historical.py"
python3 "$d/historical.py" "$out/historical"
```

[The runner](historical.py) uses a fresh copy of the combined chip.
It first runs the four original scripts with no edits to the checks.
The fourth script needs the SRAM functional model. Skipping that part
does not count as a pass. Finally it repeats the receiver comparison
and negative control with the 48 MHz logic present in both copies.

| Unchanged script in `verif/mutation` | Passing jobs | Control |
| --- | ---: | --- |
| `window/prove.py` | 19 | A changed page comparison must give a counterexample. |
| `unnoticed/prove.py` | 9 | — |
| `unnoticed/review.py` | 10 | — |
| `unnoticed/step.py` | 30 | Each comparison must also detect a second, deliberately wrong version. |

Count **sites**, not jobs. Of the 72 earlier edits, 60 have a proof
run named after that exact edit. For the other 12, one property covers
several edits. Checks of register loading cover three, machine properties
cover six and store properties cover three. Some jobs establish a
premise for another job, such as a condition at SPI reset. The audit
requires all the jobs, matches the result to the job name and checks
the controls before accepting the 72 rows. The original store control
is a known visible difference. It is outside the 72.

## Can edit 2 escape to the package pins?

The direct host read sees a difference. [This extra proof](release.py)
asks a second question. Can anything in the complete chip use the wrong
value before it clears?

```sh
python3 "$d/test_release.py"
python3 "$d/release.py" "$out/release"
```

1. Elaborate the unedited and edited chips separately, including the SPI
   interface. Check they are structurally identical apart from the one
   reset value on the second match bit.
2. Start each storage element at its reset value. Leave both stages of
   the reset synchronizer free and shared between copies. This includes
   the interval after internal reset rises and before the next rising
   edge. External inputs, clock gate outputs, the memory's data output
   and unspecified logic inputs are also free and shared.
3. Cut the circuit at each storage element. Compare **every** input
   of the flip-flops, latches, clock gates and SRAM. Compare the 24
   package output and enable bits as well. Check that every data
   latch stays closed and the next match bit is zero.
4. Check that the comparison fails if output enable 0 exposes the bit,
   and again if the match register keeps its old value. Each control
   changes the same connection in both copies.

The match register uses the ungated rising clock. All the other state
begins equal, receives equal inputs, and the one differing bit becomes
equal on that edge. From then on both copies have the same state and
the same update rules until another reset. This reasoning assumes the
same initial memory and clock gate state on both sides. No memory
contents are specified. The proof covers digital behaviour at reset,
with no analogue model of reset release or time between gates.

## Which of the shorter test failures are already covered?

```sh
python3 "$d/traffic.py" "$out/traffic" 40 2
python3 "$d/drift.py" "$out/drift" 146 147 150 151
```

[Random traffic](traffic.py) runs the existing reset and random
lockstep tests starting at seed 1, with 20 seeds and 5,000 random
cycles per seed. The total includes the test's setup and transfers.
The first failure on an edit ends its run. Both clean runs must finish.

[The full-size frame](drift.py) is the unchanged chip pin test. It
sends 1,518 bytes including the frame check sequence (FCS). It uses
the original four-clock mode with jitter and a rate offset. SPI is
idle during the frame. A catch requires the packet comparison itself
to fail. A short frame, a wrong byte or a bad FCS is observable. A
missing tool or a test that never finishes earns nothing.

## Check the counts

The [results](results.md) come from the [per-edit evidence](evidence.json).
From the root of a full clone, run the first two commands to check the
recorded data and tables without running the tools that prove or simulate
the chip. The third command additionally reads the completed jobs above.

```sh
python3 "$d/report.py"
python3 -m unittest discover -s "$d"
python3 "$d/report.py" --collect "$out"
```

Use `--collect "$out" --write` only to regenerate the evidence and page.
A different solver order can give a different first failed assertion.
The report ties each edit to the actual changed file, checks that the
scheduled tests ran through their first failure, requires a clean run of
each standing check and checks that the edited copy really failed that
check. For a short proof without a conclusion it requires the separate
deeper run. Neither the failure to finish induction nor the deeper run
earns credit in the original count.

## Can any old program tell the difference?

This is a separate check on the unedited pair. It does not earn any
mutation catches. With the same environment as for `release.py`, run

```sh
python3 "$d/options_off.py" "$out/off"
```

Start with both chips reset. Give them the same pins, memory contents
and clock gate state. The program must leave the two new registers
alone. On the final core bus exclude writes to `0x67` and `0x69`,
including a repeated write from the store. Reads of either are allowed.

[The check](options_off.py) pairs every existing storage bit by name,
type, position and reset value. For **every** shared state it asks if
the two circuits produce equal pad outputs, pad enables and read data.
It compares every input of every paired state element, including the
clock, enable and reset pins. It also compares all inputs to the SRAM
and the clock gates, with arbitrary shared outputs from those cells.

One invariant needs a history of one write. The address saved for a
store transfer starts at zero and must stay different from `0x67`.
The solver checks that it stays so, and that the 38 new bits stay at
zero. A new latch must stay closed. A new flip-flop must receive a zero.
Equal old state and these invariants therefore hold on the next step.

Run both storage choices with undefined logic filled first with zero
and then with one. For each run require a legal state and two examples
where the comparison fails. Each example accepts a write of one to just
one of the new addresses with reset released. These controls exercise
the core bus directly. They do not need an SPI message to reach that
state. The four solver logs go in `$out/off`.
