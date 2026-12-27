# Which programs match the written PIO rules?

**Programs that use the Pico's own features run by the written PIO rules, on
every clock, for as long as they run, apart from one rule.** That is a proof,
not a test, for fixed programs that the host does not interrupt. Decoding is
proved for all 65,536 instruction words. The rules come from the RP2040
datasheet, our ISA notes and four measurements. The [same proofs ran on the final chip](https://github.com/Tor1121/mimic/actions/runs/51871202830).

**A setting changes that rule.** While `irq wait` waits, a
Pico writes its side-set once and Mimic repeats it. That matters only if
another machine writes the same pin meanwhile. `MEASURED` in
[PIO_COMPAT](registers.md#pio_compat) makes Mimic do as the Pico does. The
first theorem below uses the reset settings. A [second unbounded
comparison](#the-measured-comparison-at-0x40) proves the five timing
rules on the trial chip against a separate written step.

The proof compares Mimic with a written specification. It cannot establish
equivalence to Raspberry Pi's silicon. The table has every condition.

| Named exceptions or conditions | Result within that scope |
| --- | --- |
| **No word exclusions for decoding.** First issue, automatic transfers off, no pending IRQ acknowledgement. | **Proved** for all 65,536 words, every valid side-set layout, pin base and direction, and all four machine numbers. |
| **Word exceptions for portability** are WAIT-JMPPIN, IN-4, IN-STATUS, INDEXED-FIFO, MOV-DIRS, MOV-4, MOV-3, IRQ-7 and SET-DEST. They apply to fetched, forced and EXEC words alike. | **Exhaustive partition** into 41,824 ordinary and 23,712 exceptional words. The tick checker also checks the specified Mimic behaviour of the exceptional words. |
| **Settings outside this proof** are OUT_STICKY, INLINE_OUT_EN and OUT_EN_SEL. **Interface differences** are PRIVATE-IMEM, PAD-MAP, DEBUG-READ, HOSTW, HOSTRX_TOP, HOST-LATENCY and HOST-DELAY. | **Proved at the machine boundary** with those settings clear, equal fetched words and equal logical inputs. A separate core check covers the configuration masks, force selection, memory writes, fetch and pin mapping. |
| **IRQ-WAIT-SIDE** adds exactly the [retry writes below](#when-is-a-program-unaffected). **RESTART-EDGE** and **INJECT-DELAY** are host exceptions. No SM restart or host instruction during the program. **Extensions off** means no WDT, EDGESYNC, CODER, CRC, TXLINK, STATIRQ, PAGES, STREAM-TX, STREAM-RX or TX-PEEK. | **Theorem 1, unbounded.** On each of the four machines, every clock from reset matches the written step apart from those extra writes, given the same inputs and the settings above. Program-generated EXEC, stalls, delay and debug events including TXSTALL-EMPTY are covered. |
| **IRQ-WAIT-SIDE** with two writers, no host intervention. | **Equality fails.** The [level trace](../verif/formal/program/irq-wait-levels.vcd) and [direction trace](../verif/formal/program/irq-wait-dirs.vcd) select opposite next latch values at depth 3. Both require ordinary WAIT to agree. |
| **RESTART-EDGE** on an enabled PULL, **INJECT-DELAY** on a stopped machine with a pending delay. | **Equality fails.** See the [restart trace](../verif/formal/program/restart-edge.vcd) at depth 4 and [delay trace](../verif/formal/program/inject-delay.vcd) at depth 6. Each reaches a different PC. |
| **Shared paths** are IRQ flags, FIFO links, store traffic and page loads, CRC and receiver signals, shared pins and feedback, and host writes. Match the observations listed below and keep the selected machine's incident links idle. | **Theorem 2, unbounded.** In two four-machine cores the selected machine's state, queue actions and pin requests agree. Its exclusive pad bits agree. Each of the four positions was checked. |
| **Store service** starts with a clean sequencer and no further host traffic. The bound includes the machine's own load, counted from assertion of the hold bit. | **At most 200 clocks for machine 0 and 300 for machine 1. No finite bound for 2 or 3.** With unrestricted host traffic there is no general bound even for machine 0. |

## What the first theorem says

Choose any fixed 32-word program and legal settings in the scope above.
Start from reset. Do not issue `SM_RESTART` or write `SMx_INSTR` during
the run, even while paused. The host can still supply TX data, drain RX, change IRQ flags
and enable or pause the machine. A divider restart is allowed. Present
the same logical pins, queue observations and controls to both sides.
Then the following comparison holds for any number of clocks. A program
can generate new instructions from data through MOV or OUT to EXEC.
Those instructions face the same word rules as fetched instructions.

Imagine pausing before a rising clock edge. Write down the current machine
registers, its settings, the instruction in memory, pin and IRQ levels and
what the two queues report. The [reference step](../verif/formal/program/reference.sv)
predicts which writes happen now and what the registers will contain
after the edge. I wrote that step from chapter 3 of the
[RP2040 datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf)
(build `576cee3-clean`) and [the ISA notes](isa.md) **before reading**
`src/mimic_sm.v`. Commit `308ab48` records the first version. I added the
reserved IRQ bit 7 guard when connecting it. The four measurement-based rules
and their evidence are below.

The [comparison](../verif/formal/program/compare.sv) checks X and Y, both
shift registers and counts, PC including wrapping, delay, the instruction
latch while live, force and IRQ-wait state, divider countdown and fractional
carry. It checks the tick and issue decisions, stalls, TX pops, RX pushes
and pushed data, IRQ sets and clears, TXSTALL, RXSTALL and EXEC_STALLED.
It compares masks and values for levels and directions after side-set,
including on a stall. It checks the mask and data of each extra IRQ WAIT
write separately. A masked-off data bit writes nothing. No extension
may request a page, watchdog action, receiver bit or CRC operation.

The [merge check](../verif/formal/program/merge.sv) starts at the core's
write requests. It allows all four writers at once. Highest machine
number wins a pad conflict. An IRQ set wins over a clear. The five groups
of sticky debug bits include RX underflow, TX overflow and the extension's
watchdog bit. A new event wins over a host clear. Output inversion is
checked separately from the stored pad bits. The
[readback check](../verif/formal/program/debug.sv) compares the host read
mux with the underlying storage bits for FDEBUG, IRQ, each PC, EXECCTRL,
the four data registers and the packed machine state.

The environment supplies fresh pins, IRQ flags, FIFO head and levels and
settings every clock. Levels must fit the selected queue depths, including
joined queues. A zero integer divider requires a zero fraction. Pin
counts stay within 32 for OUT and five for SET and side-set. One host
write cannot address both CTRL and INSTR. A word at an unchanged PC stays
put. In particular a stalled instruction cannot be patched underneath
the machine. The proof allows these inputs to vary more freely than a
fixed program requires.

There is one extra case in the induction harness. To exercise the force
latch, it also admits a host word when the machine is disabled, with no
delay, pending word or IRQ wait and with all five timing bits of the
injected word zero. The checker and RTL use the same next-clock slot
here. This does not compare host bus latency with the RP2040. No
uninterrupted program needs this extra case.

### When is a program unaffected?

**At the machine boundary**, the write requests agree exactly if no
evaluated tick meets all three conditions below. This includes instructions
supplied by EXEC.

1. The machine is already waiting for acknowledgement of an `irq wait`.
   The first issue sets the flag and writes side-set on both sides.
2. The machine evaluates another tick of that instruction, including
   the tick that sees the flag clear. Disabled clocks and gaps between
   divider pulses do not count.
3. There is at least one side-set **data** bit and side-set is enabled
   on this word. With optional side-set, subtract the enable bit from
   the configured width and require instruction bit 12 to be one.
   A data value of zero still writes.

On precisely those ticks the reference makes no pin request. Mimic
writes the side-set data to the configured consecutive pins, wrapping
at 32, on the level or direction plane selected by `SIDE_PINDIR`.
The comparison reconstructs those bits individually. It checks that
there are no other writes on either plane. All other outputs and next
state still have to match for equal inputs. The exception does not
apply to `wait 1 irq`, which tests a flag instead of raising it.

**At the pin latches**, the exact test is less restrictive. Start with
equal latches. For each clock and each mapped bit, separately for levels
and directions, take the highest-numbered writer. Remove all extra
IRQ WAIT writes and choose again. With no writer, keep the previous
bit. The latches stay equal if and only if the two choices give the
same value on every such clock. This follows from the priority rule
checked by the merge proof above. An unmapped bit cannot change a pad.

For example, with fixed settings and exclusive use of that bit, the
first write already left the requested value there. A higher-priority
writer can also hide a repeat. Conversely, a competing write **between**
divider pulses can leave a different value for the next repeat to
overwrite, even with no simultaneous writer. If a changed pin feeds
back as an input, subsequent program state can diverge too.

### Why two frames can establish an unbounded result

The [induction run](../verif/formal/program/tick.sh) checks one arbitrary
edge with two choices of starting state.

1. With reset asserted, the next registers must have their reset values.
2. Otherwise the solver can pick **any** current registers satisfying a
   short list of facts called an invariant. Both counts are at most 32.
   If a word is forced, it is pending with a zero timing field. A pending
   word has no old delay in this domain. An IRQ retry
   is a waiting IRQ instruction without delay. No encoded half-bit is due.
   The next registers must agree. Every action must match the written
   step plus the precise extra writes above.

Both choices must establish the invariant for the next edge. That makes
the second choice available again after any number of clocks. The solver
checks the assumptions for consistency. The two frames are the ends of
one arbitrary transition. A run starting only at reset and stopping after
two frames would give a bounded result.

### What the exceptions mean

The [format audit](../verif/formal/program/word_formats.py) constructs
ordinary words from allowed operands, then independently tags every word
with every exception that applies. The complement equals the constructed
set exactly. The [separate decoder](../verif/formal/program/decode.sv)
lays out six widths by hand and places side bits one pin at a time.
The [combinational check](../verif/formal/program/decode.sh) leaves the
word symbolic, along with all 6 × 2 × 2 × 32 choices of width, optional
enable, direction mode and base, even optional enable with width zero.
It checks operand routing, counts, transformations, branch, pin and IRQ
selection, register enables, FIFO and EXEC requests, stalls, delay and
side-set. The full step adds automatic transfers, retries and later clocks.

| Name | Rule checked |
| --- | --- |
| WAIT-JMPPIN | WAIT source 3 uses the jump pin plus a two-bit offset. |
| IN-4, IN-STATUS | IN source 4 is zero. Source 5 selects the queue comparison. |
| INDEXED-FIFO | Nonzero PUSH or PULL index has no main action with peek off. |
| MOV-DIRS, MOV-4, MOV-3 | Destination 3 writes directions. Source 4 is zero. Operation 3 leaves data unchanged. [The device measurement](../verif/silicon/pio_reserved-2026-12-13.txt) inverted and reversed it. Tags can overlap. |
| IRQ-7, SET-DEST | IRQ bit 7 or SET destination 3, 5, 6 or 7 suppresses the main action. Side-set and delay remain. IRQ and WAIT IRQ ignore index bit 3. Bit 4 adds the machine number to the low two bits modulo four, including the later prev/next aliases. |
| OUT_STICKY, INLINE_OUT_EN, OUT_EN_SEL | The [boundary check](../verif/formal/program/boundary.sv) checks each optional bit is zero in the legacy profile and checks the entire implemented write mask. There is no promise of persistent writes or inline output enables. |
| PRIVATE-IMEM | Each machine fetches from its own 32 words. A sequenced write changes exactly the addressed words selected by the broadcast mask. |
| PAD-MAP | Pins 0–7 are bidirectional, 8–15 paired inputs and outputs, 16–23 IRQ flags, 24–27 CRC status, match and line activity, 28–31 zero on read with the second comparator disabled. Equal inputs mean the same logical vector after this mapping. |
| DEBUG-READ, HOSTW, HOSTRX_TOP | Direct register reads and host word width or byte selection are local interfaces. The comparison starts with whole words. The core comparison includes private register read data and the boundary check verifies the width controls. |
| HOST-LATENCY, HOST-DELAY | Mimic schedules a host word on the next system clock even when disabled and keeps the forced word’s delay. The datasheet describes immediate issue with the forced word's delay ignored. EXEC producers lose their delay. The supplied EXEC word has its own delay. |
| WDT, EDGESYNC, CODER, CRC | No stall vector, edge realignment, line coding or checksum intervention. |
| TXLINK, STATIRQ, PAGES, STREAM-TX, STREAM-RX, TX-PEEK | No linked queues, alternate STATUS, page replacement, streaming bus transfers or peek. The checker gives the machine ordinary queue inputs and sets the extension controls to zero. |

This establishes completeness **against the written checker**. The only
permitted difference on an allowed transition is IRQ-WAIT-SIDE, even
when several special fields occur together. The proof does not establish an
exhaustive list of undocumented silicon behaviour or the effects of
turning on each extension. See [the documented differences](isa.md#differences-from-the-rp2040).

## What the traces taught us

### IRQ-WAIT-SIDE with the host idle

The reported Pico W measurement comes from the `levels-irqwait-*`
and `dirs-irqwait-*` rows of
[D3Y on exp/design3](https://github.com/Tor1121/mimic/tree/exp/design3/experiments/design3/pico/measured).
The [probe code](https://github.com/Tor1121/mimic/blob/819d9f57330e07ce12fd9b573995c92d93f05468/experiments/design3/pico/measured/followup.py#L18-L58)
defines the programs. The earlier checker repeated side-set for all
stalls. The measurement distinguishes two instructions.

| SM1 instruction | SM0 writes low while SM1 waits | Mimic |
| --- | --- | --- |
| `irq wait 4 side 1` (`0xd824`) | Low wins on the Pico W. SM1 wrote once. | High wins again. |
| `wait 1 irq 4 side 1` (`0x38c4`) | High wins on the Pico W. SM1 repeats. | High wins again. |

The [short covers](../verif/formal/program/irq_side.sv) start from reset.
On step 1 SM1 writes one and SM0 executes a NOP. On step 2 SM0 writes
zero. In each waveform compare `irq_wait.spec_next` with
`irq_wait.rtl_next`, then the same two signals under `ordinary_wait`.
They show the next latch values selected from the two requests.
As a control, suppressing the repeated writes in a temporary RTL copy
made both depth-3 covers unreachable.

The [Python setup](../verif/formal/program/irq_side.py) and
[full-core simulation](../verif/formal/program/irq_replay.sv) also replay
the longer `auto` cases. SM0 writes low on tick 5 and releases SM1 on
tick 6. The host is idle after launch. After release the reference
latch stays low for IRQ WAIT. Both Mimic implementations keep it high.
For WAIT all three keep it high. This holds for levels and directions.
The checker models the release poll as part of the wait. Latch readings
alone do not establish the internal PC timing or every intervening clock.

### Host timing and debug flags

The two timing runs used a Pico W with RP2040, `CHIP_ID 20002927`, at
125 MHz on 2026-12-22. The linked printouts are unedited. Both probes
returned 0 and 1 for their respective controls. The probe results are
comparisons of addresses. The PC numbers in the traces are offsets in
short example programs.

* **TXSTALL-EMPTY, settled by measurement.** The project's owner manually
  ran the [three programs](../verif/silicon/pio_txstall.py) on December
  22, 2026. The script is reconstructed from the run description. The
  [supplied printout](../verif/silicon/pio_txstall-2026-12-22.txt) shows
  zero after clearing and after the no-pull and data-ready controls.
  An empty nonblocking PULL set the bit. This rule comes from the
  measurement. Table 370 omits that case. The [first trace](../verif/formal/program/first.vcd)
  and [separate debug trace](../verif/formal/program/txstall.vcd) preserve
  the earlier prediction of zero. On `0x9fc0` both replays advance to PC
  1, copy X into OSR, reset its count, load delay 31, set bit 24 and
  neither stall nor pop. The bit stays in the main comparison.
* **RESTART-EDGE.** The [restart probe](../verif/silicon/pio_restart_edge.py)
  runs two identical two-word loops in lockstep. The [printout](../verif/silicon/pio_restart_edge-2026-12-22.txt)
  reports different PCs after restarting SM0 alone and after restarting
  SM1 alone. This establishes a change of relative phase. The checker
  models this by skipping the instruction on the restart edge. In the
  [PULL NOBLOCK trace](../verif/formal/program/restart-edge.vcd) the
  checker stays at PC 1. Mimic executes the PULL, wraps to PC 0 and
  applies the selective restart. The [earlier two-frame trace](../verif/formal/program/restart.vcd)
  and [bus replay](../verif/formal/program/restart.py) use PULL BLOCK with
  data ready. Mimic pops a word and the checker predicts no pop. The
  hardware probe measured phase only, so the FIFO prediction is an
  inference. The [first search](../verif/formal/program/restart-reserved.vcd)
  used a reserved encoding.
* **INJECT-DELAY.** The [delay probe](../verif/silicon/pio_inject_delay.py)
  stops after NOP [31], forces a NOP while disabled, then gives one
  more pulse. The [printout](../verif/silicon/pio_inject_delay-2026-12-22.txt)
  says the PC stayed put. The checker preserves the old delay through
  both loading and executing the host word. The datasheet's section
  3.5.7 ignores the forced word's own delay. In the
  [new trace](../verif/formal/program/inject-delay.vcd) the checker
  spends the pulse counting from 31 to 30 at PC 1. Mimic discards the
  delay and wraps to PC 0. The probe establishes that a delay remained
  on this pulse. It did not read the internal count. The
  [earlier trace](../verif/formal/program/delay.vcd) shows a different
  collision, a host write as SET requests a delay.

The [host comparisons](../verif/formal/program/host.sv) follow the
reference's own PC, delay and latch after divergence. They compress idle
clocks between pulses. The [Python and Verilog replay](../verif/formal/program/host.py)
checks Mimic on the same short programs. The two host counterexamples are outside
the induction assumptions. The IRQ WAIT difference stays inside the
induction check.

Other real RP2040 runs include the [six cases](../verif/silicon/pio_corner_cases.py),
[stalled IN](../verif/silicon/pio_in_stall.py), [300 programs](../verif/silicon/random/)
and [reserved encodings](../verif/silicon/pio_reserved-2026-12-13.txt).
See the [run notes](verification.md).

## Two copies of the chip

The [isolation check](../verif/formal/program/isolate.py) builds the
[flattened four-machine core](../verif/formal/program/core.ys) with the
clocked configuration model, `LATCH=0`. Each flip-flop supplies a current
bit and a next bit. The two copies share the selected machine's current
bits. The other three machines have independent program memories,
registers, configuration, enables and queue contents. Their links to
one another may operate.

For each position the check compares all 1,162 private next bits,
including both queues, program memory, configuration, enable and debug
bits. It also compares private register reads, pushes and pops, data and
level and direction requests. Both copies have the same constant reset
values. Equality for one arbitrary edge preserves equality indefinitely
provided the shared inputs continue to agree.

* Match sampled inputs, pad state and feedback, synchronizers, shared
  settings, IRQ flags, host bus accesses and the current write sequencer.
  Keep other writers off any physical bits claimed as exclusive. The
  merge check then gives the same value or the same held bit on each.
* Match the outputs of the shared store, CRC unit and receiver, including
  holds, page enables, memory writes, bus transactions and returned bits.
  These units are cut at their interfaces. Keep incoming and outgoing
  FIFO transfers involving the selected machine idle.
* Shared next state can differ. For example, another machine can set an
  IRQ or change a pad that feeds back. That can change the selected
  machine's next input. This theorem gives no isolation through such a path.

### Why a page request can wait forever

With the host idle after setup, a busy store loads 32 words and injects
a jump. Each word uses the write sequencer for three clocks. A stream
write at the host pointer may require one extra read before the first
fetch. The [first attempted invariant](../verif/formal/program/store-refill.vcd)
incorrectly assumed that read-ahead was always idle. The
[progress check](../verif/formal/program/store.sv) allows it and uses
arbitrary memory data. A service takes at most 100 clocks.

The [proof](../verif/formal/program/store.ys) starts with the sequencer
and store consistent, no waiting host write and no duplicated request
for the active machine. Each request holds its machine until release.
The lowest pending number wins. For machine 0 count the current service
and at most one more. For machine 1 allow one extra service by machine 0.
Machine 0 cannot ask again while held. When it is released the arbiter
has already picked the next waiter.
The check assigns a remaining budget to each and proves that it strictly
decreases every held clock. The two largest budgets have one-frame
witnesses in the abstract starting states. These are upper bounds, with
no claim that a program reaches the full budgets.

With PAGE_ORDER clear, for machines 2 and 3 the [bus setup](../verif/formal/program/starvation.sv)
puts SET PINS, 0 at address zero and on page zero. All four request it.
Machines 0 and 1 keep requesting it again. The [cycle check](../verif/formal/program/starvation.py)
finds identical register values 198 clocks apart while 2 and 3 remain
pending. The store array has no writes and inputs are constant. A
deterministic circuit must repeat that cycle forever. The simulation
observes 640 clocks after setup. The repeated state supplies the argument
for infinite waiting. With continuous host use, even a ready page word
can be denied the bus on every clock.

## Repeat the checks

From the repository root, with Python 3.10 or newer and the tools in the
[hour-limited workflow](../.github/workflows/every-program.yaml) on the
path, run the original suite or give the [runner](../verif/formal/program/run.sh)
just the parts you want.

```sh
sh verif/formal/program/run.sh
sh verif/formal/program/run.sh covers sm0 sm1 sm2 sm3
sh verif/formal/program/run.sh core faults
```

The [bounded runs](../verif/formal/every.sby) include reset in their depths.
All nine instructions completed at step 1 in the depth-4 cover run, with
actual transfers for PUSH and PULL. The first-instruction check uses
depth 3 and the isolated debug check uses depth 2. The restart and delay
covers require the exact differences at steps 3 and 5 (depths 4 and 6).
The level and direction covers each require the IRQ WAIT difference
and the WAIT control at step 2 (depth 3). A successful cover finds an
example. The instruction covers assume
allowed queue levels and do not show how a host set up the queues.

At zero, all 32 tick faults and all 30 wiring faults produced counterexamples.
The [fault results](../verif/formal/program/faults.txt) list the individual
outcomes. The [tick mutations](../verif/formal/program/tick_faults.py)
use a temporary source copy and depth 3 from reset. Thirty-one have injection
disabled. Fault 29 uses the stopped-machine NOP case above. None can
trigger either host exception. Fault 32 inverts the extra side-set
value only on an IRQ WAIT retry with flag 4 high. Detecting it checks
that the comparison still tests the repeated data. The two-copy mutations
bridge a neighbour's X bit into one of ten register inputs in both copies.
They challenge the one-edge induction property. A fault must produce a
satisfying counterexample. Tool errors and time limits do not count.

## What remains unchecked

The probes sample specific programs and clock alignments. They do not
characterize every restart, forced word or interrupted delay. There is no proof
of the silicon, physical latch or pad timing, external host protocol,
correctness of enabled extensions, isolation through shared resources,
or end-to-end FIFO storage correctness against an independent queue model.
The tick comparison checks queue requests and data at the machine interface.

## The MEASURED comparison at 0x40

### What is proved

**SM0, SM1, SM2 and SM3 match the [MEASURED step](../verif/formal/program/measured_step.sv)
on every system clock from reset, without a depth limit**, with only
[MEASURED](registers.md#pio_compat) set at the trial chip's machine
interface. Commit `474d35d` records the first four timing rules and
`bc005c2` adds the OUT refill rule before comparison with the trial RTL.
The [comparison](../verif/formal/program/compare.sv) checks the state
and actions of Theorem 1, including both pin masks and every written bit.
**There is no allowance for extra IRQ WAIT writes.** The original proof
at zero still passes on all four machines. We also checked zero with the
core's compatibility logic present and every option off. Both zero runs
connect `pads_now` to `pins[15:0]` and use the original written step.

* **IRQ WAIT** raises the resolved flag, applies side-set once and retires
  on first issue. A fetched word advances or wraps the PC. The machine
  remembers the flag index and samples that flag every system clock,
  including between ticks and while disabled. A low sample ends the
  wait. A tick that begins in the wait makes no pin request and spends
  no delay, even if it samples low. Autopull can refill on that tick.
  If the flag was already sampled low between ticks, the next enabled
  tick counts down the delay or, when it is zero, issues immediately.
  Ordinary WAIT still repeats side-set.
* **MOV EXEC and OUT EXEC** queue a child on successful issue. In a
  program, the parent spends its delay before the child runs. During
  countdown the child stays latched. Its own delay applies after it
  succeeds. A stalled OUT has yet to supply a child.
* **Fractional divider.** On a divider pulse, add the fraction and save
  its overflow in `div_late`. The previous pulse's overflow lengthens the
  period starting now. A divider restart clears the saved carry. At 1.5
  the first pulses are at clocks 0, 1, 2, 4, 5 and 7.
* **Pin selection.** JMP PIN and WAIT GPIO use `pads_now` for physical
  pads. IN, MOV from pins and WAIT PIN use `pins` through IN_BASE.
  The two inputs are independent on every clock. The proof checks which
  sample each instruction uses even when the two disagree. Virtual pins
  16–31 have only one input, the upper half of `pins`.
* **OUT refill.** With autopull on, start below the pull threshold and
  count the bits shifted by a successful OUT. Compare the total **capped
  at 32** with the threshold. If the next TX word is available, an exact
  hit takes it immediately. Going strictly past leaves the shifted OSR in
  place for this tick. With the same settings and data still available,
  the next tick can refill. A following OUT stalls on that tick and
  retries. A following NOP proceeds. A threshold of 32 can only be hit,
  never passed. With MEASURED off, both a hit and an overshoot take the
  word immediately. The comparison checks the TX request, OSR data and
  count, stall and PC on each clock.
* **Forcing** a word into a stopped machine with no pending word or IRQ
  wait is included, even during a delay and with arbitrary timing bits.
  The word runs in the next system-clock slot, bypasses the divider and
  preserves the interrupted delay. Its own delay is ignored. MOV and OUT
  to EXEC pass forced execution to their children. The check also covers
  ordinary program-generated EXEC and its stalls.
* **Readback** for `SM_INSTR` at the machine's `cur_instr` port is the
  word fetched at PC, even when the decoder selects a different latched
  word. The decoder word is checked separately. `EXEC_STALLED` reports
  a forced slot or a pending child that has tried to execute and blocked.

The [induction](../verif/formal/program/tick.sh) checks reset and one
arbitrary transition, including the saved flag index, `div_late` and the
blocked-child bit. A forced or blocked word must be pending. A pending
program child may still owe delay. **A blocked, non-forced child has
zero delay** because it already tried to issue. An IRQ wait has no
pending word. Reset establishes these facts and the step proves them
again, together with the count and coder bounds. There is no assumption
that a child never blocks.

### What the Pico W measured

The [first 2,048 pairs](../verif/silicon/machines.md) revealed the MOV EXEC
delay and the fractional startup pattern. Their [samples](../verif/silicon/machines-2026-12-26.txt)
left two divider rules possible. The [second 2,048 pairs](../verif/silicon/second.md)
tested both rules with and without OUT EXEC delay. Against the
[readings](../verif/silicon/second-2026-12-26.txt), late carry with
delay gave [361 differences](../verif/silicon/second-summary-2026-12-26.txt),
compared with 939 ignoring OUT delay and 1,870 or 1,946 using a strict
threshold. All 361 involved waits for GPIO3.

The [input-age probe](../verif/silicon/pio_input_age.py) raised GPIO6
at clocks 5, 6 and 11. In [all three cases](../verif/silicon/pio_input_age-2026-12-26.txt)
JMP PIN saw high three clocks later. IN and MOV saw it four clocks later.
The marker after WAIT GPIO rose one clock before the marker after WAIT PIN.

The [public I2C discrepancy](../verif/silicon/public/README.md#the-case-that-differs)
led to [800 programs](../verif/silicon/pio_refill.py) run twice on the
Pico W. The [readings](../verif/silicon/pio_refill-2026-12-26.txt) give
the PC after each tick, the remaining TX level and final X, Y and OSR.
The probe varied the threshold (8, 16, 24 or 32), shift direction and
length, destination (X or NULL) and next instruction (OUT Y, OUT EXEC,
NOP or PULL). The original immediate refill prediction missed 264 cases.
Deferring only past the threshold missed 40 until the count was capped
at 32. That last correction came **after** the readings. The resulting
rule agrees with all 800 cases and the [4,200 pairs](../verif/silicon/pairs/README.md).

The [IRQ probe](../verif/silicon/pio_irq_release.py) recorded [127 rows at
125 MHz](../verif/silicon/pio_irq_release-2026-12-25.txt). The two
release tests used IRQ 4. The internal sampling rule above is inferred
from the PC and pin timings.

* **A, stopped.** With delay `d` of 0, 1, 2 or 7 and 0, 1 or 3 extra
  ticks held high, the PC was already 1. After clearing the flag while
  stopped, it took `d + 1` single ticks to reach PC 2. The ordinary
  `WAIT 0 IRQ 4` control was at PC 0 and took `d + 2`.
* **D, running.** One machine cleared the flag and marked that event
  on pin 7. A second executed SET on pin 6 after the wait. A third
  sampled both pins every clock. At divider 3 with zero delay, a clear
  marker at sample 5 gave SET at 7, a full tick ahead of the ordinary
  WAIT control at 10. Moving the marker to sample 6 gave SET at 10.
  The sweep covered dividers 1 and 3, delays 0, 1 and 7 and seven clear
  offsets. At divider 1 the zero-delay marker at 5 gave SET at 7.
* **B, interrupted delay.** After 0, 1, 4 or 8 ticks of the delay in
  `NOP [9]`, reaching PC 2 took 10, 9, 6 or 2 more ticks respectively.
  Forcing one NOP, one `NOP [5]` or three NOPs gave exactly the same
  counts as the control without a force.
* **C, autopull.** After `OUT NULL, 32` and entry into IRQ WAIT, TX
  level was 0 before a write, 1 afterwards, then 0 after each of two
  single ticks. Autopull took the word on the first waiting tick.
  The ordinary WAIT and delay controls gave the same levels.

In the [earlier capture][measured-raw], D3X 021 shows flag 4 set
without EXEC_STALLED. Rows 023, 025 and 027 show PC 1 with the flag
still set. In the [D3Y comparison][measured-d3y], `retire` has zero
mismatches and `hold` has eight. Rows 012 and 024 show a competing low
write surviving on levels and directions. D3X 002, 005, 008, 030 and
044 show the memory word on readback. Rows 029 and 043 show blocked
children, and 033 and 047 show children of forced instructions executing
while stopped.

### What is still assumed

The proof compares two written designs. It stops at the machine inputs.
In the core, bit 4 (`INPUT_STAGE`) supplies the extra clock on the
IN_BASE path. Bit 6 alone leaves the samples tied there. The independent
inputs exercise both equal and unequal values without assuming a pipeline
relationship. The proof does not establish the pad latency or the core's
sampling circuit. WAIT JMPPIN uses the direct sample by local convention.
The RP2040 lacks that instruction.

The records do not establish the effect of every mid-period divider
change, nested EXEC sequence or forced EXEC timing. The release measurements
do not settle every divider phase, fractional divider, flag index or rapid
reassertion. Extending B and C to other instructions, delay counts, FIFO
settings and simultaneous events is a prediction. So are the precise
intermediate busy clocks. The refill probe infers timing from the visible
results. It does not observe an internal pop wire or cover every threshold,
destination or interruption. TX data and availability are machine inputs.
The proof makes no promise that a missing word arrives by the next tick.

Theorem 1's machine boundary, equal inputs, configuration limits and
no-restart rule still apply. The host may inject only as described above.
The proof excludes replacement of a pending word, forcing during IRQ wait,
the host read mux, bus latency and changes of compatibility mode.

**INDEXED-FIFO.** [D3E 110–141][measured-raw] and the [probe][measured-fifo]
show the same unconditional nonblocking PUSH and PULL transfers at all
32 indices. The step ignores the low five bits for those forms. Applying
that rule to other queue levels, timing fields and word sources is an
extrapolation. **Indexed blocking PUSH and PULL, PUSH IFFULL and PULL
IFEMPTY** are excluded when the index is nonzero. This applies on issue
to fetched, forced and EXEC words. The other local word rules of Theorem 1
remain in force. Bit 6 alone does not select every Pico option.

### What failed before this proof

The [stationary readings][measured-limits] left the next issue time open.
The first MEASURED step assumed release always cost a tick. A and D disproved
that assumption. Commit `2b83342` changed the reference before comparison
with main (`0b691dd`). All four machines failed on main.

The [shortest enabled trace](../verif/formal/program/release-main.vcd)
on SM0 has divider 3. Frame 0 resets. Frame 1 issues `0xc024` (IRQ WAIT 4),
raises bit 4 and advances to PC 1. Frame 2 presents IRQ 4 low with two
clocks left on the divider. At frame 3 the reference has released the
wait and main still holds it. The machine boundary supplies IRQ levels
independently of the set request. With the divider and program left
symbolic, the reset search passed frames 0–2 and found an
[equally short stopped case](../verif/formal/program/release-stopped.vcd)
with IRQ 2. Both failures disappear with the trial fix (`ade5675`) and
the same reference. To repeat the reset search on main's chip, run
`MACHINES=0 sh verif/formal/program/tick.sh measured-reset` at `f16de28`.

The [original step](../verif/formal/program/reference.sv) follows the
stall description in RP2040 §3.2.4. It [holds the PC](../verif/formal/program/measured-irq.vcd)
on the raising tick, unlike the Pico readings. It also [skips indexed
transfers](../verif/formal/program/measured-push.vcd). The [first-tick
replays](../verif/formal/program/measured.py) preserve that earlier comparison.

The first MEASURED reference (`680777f`) had a bug. Induction found it,
then a reset search found the [shortest trace](../verif/formal/program/measured-idle.vcd).
Step 0 resets SM2. Step 1 issues `0xd03f` with zero delay. At step 2
the machine is waiting without a divider pulse. The reference let a
temporary delay of one used to suppress issue become the real delay.
At step 3 the machine still has zero. The reference alone failed
[this test](../verif/formal/program/measured_idle.ys).
[RP2040 §3.5.5, Clock Dividers](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf)
says the machine is “completely idle on cycles where clock enable is low”.
Commit `5666ce9` limits the substitution to actual polls. The reference-only
test passed before the comparison was run again.

### Repeat the MEASURED checks

```sh
sh verif/formal/program/run.sh measured
sh verif/formal/program/run.sh sm0 sm1 sm2 sm3
python3 verif/formal/program/refill.py --traces /tmp/refill
```

**All 16 covers reached on each machine** by step 5 from reset.
The saved SM0 traces below retain the relevant signals. The full VCDs
are generated under `verif/formal/` as `measured-cover-<machine>-<number>.vcd`.

| Timing rule | Cover witnesses | Planted RTL faults caught |
| --- | --- | --- |
| IRQ WAIT | IRQ 4 falls between ticks [while enabled](../verif/formal/program/timing/irq-enabled.vcd) or [while stopped](../verif/formal/program/timing/irq-stopped.vcd). SET drives pin 6 on the next tick. | 42–44 sample only on ticks, only when enabled or at the wrong index. |
| EXEC delay | [MOV](../verif/formal/program/timing/mov-exec.vcd) and [OUT](../verif/formal/program/timing/out-exec.vcd) queue SET X, 1, spend a tick, then issue it. | 45 discards the delay, tested with each parent. |
| Fractional carry | [Divider 1.5](../verif/formal/program/timing/carry.vcd) gives three pulses, a gap, then a pulse. | 46–47 use the carry immediately or lose it. |
| Input age | Pad 6 is high only in the newer sample. [JMP PIN](../verif/formal/program/timing/jmp-pin.vcd) takes the branch and [WAIT GPIO](../verif/formal/program/timing/wait-gpio.vcd) completes. [WAIT PIN](../verif/formal/program/timing/wait-pin.vcd) stalls. [IN](../verif/formal/program/timing/in.vcd) and [MOV](../verif/formal/program/timing/mov-pins.vcd) read a low bit. | 48–50 select the other sample for each of these five instructions. |

Six further covers reach level and direction side-set followed by high
polls, a wait with delay, countdown after release, a force during delay
and a blocked child with different readback and decoder words.

**Removing one reference rule at a time also failed**, with unmodified
SM0 and the same assertions. The [runner](../verif/formal/program/tick.sh)
requires a counterexample for each control. Depth includes reset.

| Omitted rule | First difference |
| --- | --- |
| [EXEC delay](../verif/formal/program/timing/without-exec-0.vcd) | At depth 3 after `0xa180`, the reference predicts delay 0 and the machine holds 1. |
| [Late carry](../verif/formal/program/timing/without-carry-0.vcd) | At depth 4 after two pulses at 1.5, the reference predicts divider count 1 and the machine holds 0. |
| [Separate samples](../verif/formal/program/timing/without-split-0.vcd) | At depth 3 after `JMP PIN 2` with pad 0 high only on `pads_now`, the reference predicts PC 1 and the machine reaches 2. |

The [fault run](../verif/formal/program/tick_faults.py) caught **49 of
50** distinct mutations on SM0, including every timing fault above.
Of the 32 original faults, 30 were caught at depth 3. Fault 20 affects
the stalled phase update on a poll and was caught at depth 4.
**Only fault 32 escaped.** It flips retry data when the write mask is
zero. Fault 35 actually repeats the write and was caught. See the
[individual results](../verif/formal/program/measured-faults.txt).

### OUT refill traces and faults

The [refill runner](../verif/formal/program/refill.py) saves four SM0
witnesses from reset. Each starts with a NOP that loads `0x12345678`.
The next word is `0xdeadbeef`. Shifting right, the first successful
`OUT Y, 4` from this word puts 15 in Y. The requested observations
select examples only. The induction and fault checks use no such constraints.

| Trace | Threshold | What happens |
| --- | --- | --- |
| [Exact](../verif/formal/program/refill/exact.vcd) | 8 | OUT X, 8 pops the second word. OUT Y, 4 proceeds on the next tick. |
| [Past, then OUT](../verif/formal/program/refill/past-out.vcd) | 8 | OUT X, 9 leaves count 9. OUT Y, 4 pops while stalled at PC 2, then succeeds at the same PC. |
| [Past, then NOP](../verif/formal/program/refill/past-nop.vcd) | 8 | OUT X, 9 leaves count 9. NOP pops and advances the PC. OUT Y, 4 proceeds. |
| [Saturation](../verif/formal/program/refill/cap-32.vcd) | 32 | After OUT X, 7, OUT NULL, 32 brings the count to 32 and refills on that tick. OUT Y, 4 proceeds. |

**Both incorrect references fail with the unmodified trial chip.** At SAT step 3,
[omitting the rule](../verif/formal/program/refill/without-rule.vcd)
predicts a pop on OUT X, 9 when the machine makes none.
[Deferring at or past](../verif/formal/program/refill/at-or-past.vcd)
predicts no pop on OUT X, 8 when the machine takes the word. Compare
`pop` with `tx_pop` in the traces. Only the reference parameter changes
for each control.

The [generator](../verif/mutation/mutate.py) produced seven edits to
`out_past` (lines 705–706) and six to the changed line of `refill` (708).
The runner also planted all five edits to the unchanged first line of
`refill` (707). Each ran alone in a temporary RTL copy. **Every edit failed
the MEASURED comparison on all four machines within four steps including
reset.** That gives 72 counterexamples. The
[results by line and column](../verif/formal/program/refill/results.txt)
identify each edit and the check that caught it. No refill fault remains
open. The earlier retry-data fault 32 is separate.

### Rechecking the trial RTL

The full [program suite](../verif/formal/program/run.sh) passed again,
including isolation, as did the machine, watchdog, FIFO and pin-plan
proofs. The [deadline runner](../verif/formal/programs/run.py) passed
for I²C, 1-Wire, SPI, USB and CAN, including the expected counterexamples.
The separate [USB checks](../verif/formal/programs/usb.py) passed at
low and full speed, with both late replies detected. These checks retain
their own settings and bounds.

The [equivalence checks](../verif/mutation/e2double/prove.py) passed.
For the 14 historical [machine edits](../verif/mutation/unnoticed/step.py),
the lines had moved since `f1e4157`. Matching the unchanged source lines
for each edit and its control gave 14 equivalent steps and 14 detected
controls. A separate comparison against `2b64ced` found equal outputs
and next state from arbitrary shared state on all four machines with
all options off. Selecting MEASURED distinguished the two versions on
every machine.

In an offline replay with the [core bridge](../verif/silicon/third_check.py)
at `0x50` (MEASURED and INPUT_STAGE), both runs of the 800 refill cases
and 4,200 pair cases reproduced the saved readings. The model and Verilated
core agreed on the bridge's observations for 350,404 and 1,829,329 clocks
respectively. The unbounded machine proof above uses `0x40`.

The [E1 issue runner](../verif/formal/e1/properties.py) stops before the
solver because its SHA-256 identifies the preceding machine file. A
temporary copy pinned to the trial digest passed on all four machines.
All eight witness conditions were reached on each machine.
All ten planted faults were detected. The checked-in runner still
requires its original file. Run these commands from the repository root.

```sh
work=$(mktemp -d)
cp verif/formal/e1/observations.vh "$work/"
old=acf9b457ba5dad642648c73821a2674418a1887b6db660bf3710955d393ae138
trial=d89874925f002d313450ca0d5086f05317ec57017e1ee9248a0194c5c588fc7f
sed "s/$old/$trial/" verif/formal/e1/properties.py > "$work/properties.py"
python3 "$work/properties.py" . "$work/results"
```

[measured-raw]: https://github.com/Tor1121/mimic/blob/881dd3ad9399d93e8ec04030a3b3f2be54c75a4b/experiments/design3/pico/measured/2026-12-22/raw.txt
[measured-d3y]: https://github.com/Tor1121/mimic/blob/881dd3ad9399d93e8ec04030a3b3f2be54c75a4b/experiments/design3/merge/irqwait/comparison.tsv
[measured-limits]: https://github.com/Tor1121/mimic/blob/881dd3ad9399d93e8ec04030a3b3f2be54c75a4b/experiments/design3/interruption/README.md#what-the-evidence-leaves-open
[measured-fifo]: https://github.com/Tor1121/mimic/blob/881dd3ad9399d93e8ec04030a3b3f2be54c75a4b/experiments/design3/pico/check_edges.py#L68-L84
