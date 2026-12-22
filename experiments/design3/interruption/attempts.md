# Interruption observations

## 19:41–19:44 UTC. Ranked before building

The raw interruption section contains 62 observations. Recomputing
the old predictions gave 31 C2 mismatches and 18 D2 mismatches. In
the independent branch control the 30 MOV and OUT rows have 12 and
16 mismatches respectively. The old two timing probes are absent
from this checkout. Explicit copies used in the earlier capture test
match both SHA-256 digests pinned in `../pico/timing_pair.py`.

1. Treat a retiring instruction separately from a word still waiting
   to run. Build a small interpreter for exactly the opcodes in the
   probes. Drive it with the original register traffic. A host word
   replaces a shared forced/EXEC slot. IRQ WAIT and instruction
   delays are post-issue state and survive an intervening NOP.
   Check the full 62-row transcript without reading its answers in
   the predictor. Hold out the 30 additional branch observations.
2. Reconstruct both short timing probes. Vary the number of skipped
   restart issues, the IRQ release poll and the survival of the wait
   phase. Reject competing explanations only when the observations
   actually distinguish them. In particular, the existing paused
   probe clears IRQ4 before re-enabling and never tests a second
   tick with the original flag high after the NOP.
3. Build a separate no-wire test to resolve the remaining choices.
   Try controlled multi-length PC loops and an independent X counter.
   Timestamp the stopped PC, instruction readback and IRQ flag around
   a single slow tick at a time. Check an independent marker on the
   other machine. Rehearse on the interpreter and reject tampered
   serial transcripts. Keep all new output labelled as predictions
   until a real measurement is available.

These checks target observations and implementation choices. They
require no chip changes or edits to any existing test.

## 19:45 UTC. First independent execution

The interpreter consumed the real instruction words, offsets and
machine traffic from the unchanged `cases` and `branches` stimulus
functions. All 62 interruption observations matched in 5,296 model
clocks. The same rule then matched the separate 30 branch observations
in 3,352 model clocks. The counts include a three-clock gap after
each write and 64-clock pauses, not measured MicroPython timings.

Next compare with the two older timing controls at several spacings.
Rank a counter-model that charges one tick of the old delay for a
forced word. The existing comparison against an eight-tick delay
might not distinguish that from exact preservation. Include a real
countdown probe in the follow-up if these alternatives tie.

## 19:47 UTC. Rejection and ambiguity

The same interpreter reproduced all seven older timing rows. Three
additional spacings (one, seven and 29 clocks between register writes,
with pauses of 48, 91 and 257) gave the same 99 results. Flipping each
of eight individual choices changed at least one row. Among 32 policies
varying IRQ phase retention, the extra release poll, whether a force
consumes one delay tick and zero to three missing restart issues,
16 match all 99. All odd restart losses from 1 to 31 fit at three
spacing pairs. The test distinguishes the parity alone.

Use a follow-up with a free-running PULL NOBLOCK wrap of two, 29,
31 and 32 words, an X decrement per issue and mirrored restart masks.
The clocked controls will include IRQ SET without waiting, NOP while
IRQ4 remains high and a five-tick delay with a counted pulse marker.
The controls target a possible failure mode of each interpretation.

## 19:49 UTC. First follow-up rehearsal

The MicroPython cross-compiler accepted `followup.py`. A direct call
to the probe body on the interpreter produced 68 rows in 9,526 clocks.
The provisional choice of one skipped issue yields a delta of 1 on
all four loops and in X. Three spaced restarts give 3 except in the
two-word loop, which still reports 1. The extra high-flag tick left
the stopped PC at 1. The first tick after clear also held PC at 1
under the separate-poll assumption. The five-tick delay required six
pulses to reach PC 2 with or without a forced NOP or NOP[31].

Next run the literal board entry point against guarded synthetic
memory. Check rejection of mistimed pulses, unavailable hardware,
malformed transcripts and bad counters. Exercise the unresolved
alternative rules. No new physical observations yet.

## 19:52 UTC. Board entry point and review

The literal board entry point agreed on 68 values and used 39 checked
pulses. The host reader rejected ten malformed inputs and identified
three altered results. Thirteen unsafe preconditions prevented writes.
Missing, surplus and overlong pulses aborted with cleanup. Running
the remaining policy choices through the follow-up distinguished
losses of 0, 1, 3, 5, 17, 31 and 33 and the unresolved IRQ and delay
alternatives. These are simulated observations.

## 19:54 UTC. Safety review before handoff

Review found two weak guards. The first counter check established
progress but no lower bound. The initial cleanup returned the machines
to idle but left scratch values behind, applied default settings and
did not test an interruption inside the enable interval. First bound
the observation windows and require substantial progress. Then
preserve the readable configuration, clear scratch and IRQ state,
and inject exceptions while active and while the interrupt mask is
held. Keep all pin-changing instructions and side-set out of scope.
Overwritten write-only instruction memory must remain a documented
destructive side effect on an otherwise unused block.

## 19:57 UTC. Revised safety checks

The revised standalone script compiled to 4,236 bytes with the
MicroPython cross-compiler. The literal entry point reproduced 68
synthetic results and 39 pulses in the private rehearsal. Fourteen
unsafe preconditions refused before any writes. The six runtime
guards rejected a missing or surplus marker, overlong pulse, short
window, possible counter wrap and insufficient decrements. Three
injected interruptions exercised a running pair, a masked pulse and
an asserted IRQ. In every abort the test verified interrupts restored,
machines disabled, IRQ clear, no output or OE change, scratch and
instruction words cleared and readable settings restored. The
interpreter was started with nonzero PCs, dividers, scratch, mapping
and debug bits for this test.

The test also checked every issued instruction against a short list
with no pin or direction destinations and verified side-set disabled.
The D3J decoder detected all three changed observations and rejected
ten malformed records. All seven synthetic restart lags remained
distinguishable. The run took 4.38 user CPU seconds, 81 seconds wall
under concurrent builds. No board readings have been added.

## 19:59 UTC. Baseline repeat

After adding readable configuration support for the board rehearsal,
the full original comparison reproduced `results.json` byte for byte
in 6.05 user CPU seconds. The standalone script is ASCII with SHA-256
`a9f651284f99bfd6336b1f2d8c858bad317994637f14e97a0193bb9e403725fb`.
Its source is 8,746 bytes. No GPIO access is performed except reading
the function selects in the admission check.

## 20:00 UTC. Ranked extension before running

First bound the inference across the full policy family. Include
all ten binary switches with losses of zero through three, for
4,096 combinations. Fork only at a first unread policy field,
restart the current experiment with that value fixed and stop at
the first disagreement. Count every full assignment below each
leaf explicitly. Require no overlaps or omissions. Cross-check all
successful leaves concretely plus both endpoints of each rejection
class. This is expected to take several CPU seconds with no chip
changes. It tests interacting explanations that one-at-a-time changes
could miss. The new check must leave the board script unchanged.

Separately, the competing-writer timing in the optional D3Y design
was reviewed. SM0 with NOP[4] starting on tick 0 first writes low
on tick 5 and changes the flag on tick 6. SM1 sees the new flag on
tick 7. A pulse only on release could give different readings during
and after competition, so those readings need separate labels. D3J
has no side-set or pin-changing instructions.

## 20:02 UTC. Interacting rules

The complete 4,096-policy check passed in 5.61 user CPU seconds.
It assigned every combination exactly once over 132 leaves. Eight
first-disagreement labels cover the rejected policies. The successful
set is exactly a Cartesian product of seven required true switches,
three free binary switches and one or three missing issues. Fully
concrete runs rechecked all sixteen successes and two endpoints of
every first-disagreement class.

Next feed the separate D3Y `irq_side` stimulus to the interpreter.
Check all 24 values at three spacings for each timing model, and
check each tick through release in autonomous mode. In addition to
a held instruction and a retired instruction, try retirement with a
reassertion at release only and retirement with repeated side-set.
These alternative states separate the PC observation from the output
observation. The baseline D3J files stay unchanged.

## 20:03 UTC. IRQ side-set timing audit

[The timing model](phase.py) used the actual
[D3Y stimulus](../pico/measured/followup.py) with the two-machine
interpreter, adding one optional side bit, direction clear and
IRQ CLEAR 4. It compared all 24 IRQ samples with both independent
closed-form predictions at three pairs of write gaps and pauses.
It also checked the two PCs, flags and both pad banks through the
entire autonomous release. Runtime was 1.39 user CPU seconds.
Every model assumes a common clock at divider one. No new hardware
data was available.

| IRQ WAIT model | SM1 PC on ticks 0 through 7 | Bit on those ticks | Rows different from retire |
|---|---|---|---:|
| Hold the instruction | 44444445 | 11111111 | 8 |
| Retire once | 55555555 | 11111000 | 0 |
| Retire but reassert | 55555555 | 11111111 | 6 |
| Retire and pulse on release only | 55555555 | 11111001 | 4 |

The bit is level 0 or OE 0 according to the tested plane. Both new
checks can be reproduced from this directory. The first compares
the older measurements. The second rehearses a separate future test.

```sh
python3 -BS family.py > /tmp/d3-family.json
cmp family.json /tmp/d3-family.json
python3 -BS phase.py > /tmp/d3-phase.json
cmp phase.json /tmp/d3-phase.json
```
