# Does every program behave the same way?

**No. On the first tick, `pull ifempty noblock [31]` raises
`FDEBUG.TXSTALL` on Mimic even though the machine continues.** Both the
Python model and a simulation of the four-machine Verilog core read back
`0x01000000`. The written rule gives zero.

The comparison is against a written specification. It cannot tell us
what Raspberry Pi's silicon actually does with this flag. See the
[RP2040 datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf),
build `576cee3-clean`, chapter 3, sections 3.4.7 and 3.7 (table 370).
I read the list of causes for TXSTALL as exhaustive. It lists a **blocking**
PULL on an empty transmit queue and an OUT with automatic pull enabled.
Neither happens here.

## The shortest trace

Enable machine 0 with its reset settings and no extensions. Leave its
transmit queue (TX FIFO) empty. Put the word `0x9fc0` at address 0.
Its three options explain the whole tick.

* `ifempty` tests the output shift register (OSR). Its count starts at
  32, so the machine tries to fetch a word.
* `noblock` lets it continue when the queue has no word. It copies X
  (zero here) into the OSR and resets the count. No word leaves the queue.
* `[31]` asks for 31 delay ticks **after** the instruction finishes.
  The delay is separate from a stall, which would retry the instruction.

| After the first tick | Written rule | Python | Verilog |
| --- | --- | --- | --- |
| Next instruction address | 1 | 1 | 1 |
| OSR and its count | 0 and 0 | 0 and 0 | 0 and 0 |
| Delay remaining | 31 | 31 | 31 |
| Stalled or popped a word | Neither | Neither | Neither |
| TXSTALL for machine 0, bit 24 | 0 | 1 | 1 |

The [saved waveform](../verif/formal/program/first.vcd) has two steps.
Step 0 is reset. At step 1 the machine produces `txstall=1` and the
checker produces `tx_stall=0`. This is the first possible instruction.
The waveform ends at the disagreeing signals. The replays also check the
state after the edge, when the core remembers the flag for the host.
Setup writes in the replays happen while the machine is disabled.

The [empty-queue branch](../src/mimic_sm.v#L510-L531) raises the signal
before it decides whether to wait. The [core](../src/mimic_core.v#L477)
keeps the bit set until cleared. The [model](../sw/mimic/model.py#L874)
does the same. An [existing test](../sw/tests/test_defined_behaviour.py#L112-L124)
even expects that bit for a nonblocking pull. [ISA rule 4](isa.md#defined-behaviour)
specifies the copy from X but does not list this extra flag. That is why
the tests can pass while the comparison fails.

## What was checked

I wrote the [reference step](../verif/formal/program/reference.sv) from
chapter 3 and [the ISA notes](isa.md) **before reading** `src/mimic_sm.v`.
Commit `308ab48` records that version. While connecting it I added the
reserved IRQ bit 7 guard from the encoding diagram. This does not affect
PULL. The [comparison](../verif/formal/program/compare.sv) uses the
machine's current registers and external inputs to predict the next state
and the actions it should take on this clock.

| Run | Depth in system clocks, including reset | Result |
| --- | --- | --- |
| Instruction covers | 4 | JMP, WAIT, IN, OUT, PUSH, PULL, MOV, IRQ and SET each completed at step 1. PUSH and PULL transferred a word in their respective examples. |
| First instruction | 2 | Failed at step 1. The solver could choose any 16-bit word. The divider was 1, the queues, IRQ flags and input pins were zero, and there were no host commands. |

A cover finds one example. It says nothing about other inputs. The covers
allow the environment to supply queue levels within their capacities,
pin values and settings. They do not establish that a host has loaded
those values. The failing example uses only reset settings and an ordinary
program load. A single reachable example is enough to refute a claim about
every program. Neither run establishes an unbounded result.

## How to repeat it

From the repository root with the formal tools, Python and a Verilog
simulator on the path, run each command separately.

```sh
python3 verif/formal/program/replay.py
cd verif/formal
sby -f every.sby cover
sby -f every.sby first
```

The replay succeeds when both implementations reproduce the saved
discrepancy. The last command **fails** on the current source. It checks
the assertion directly and may find a different word on another run.
The [hour-limited job](../.github/workflows/every-program.yaml) keeps
this failure visible. Its time limit supplies no evidence. The separate
`sby -f every.sby check` task is an unfinished attempt at induction.
Its environment lets the fetched word, FIFO levels and IRQ inputs change
each clock. A failure there would need a reachability check.

Earlier runs on a real RP2040 include the [six cases](../verif/silicon/pio_corner_cases.py),
[follow-up on stalled IN](../verif/silicon/pio_in_stall.py),
[300 programs](../verif/silicon/random/) and
[reserved words](../verif/silicon/pio_reserved-2026-12-13.txt).
The [run notes](verification.md)
describe the measurements. They do not settle this TXSTALL question.

## What remains unchecked

Proof work stopped at the counterexample. There is no general result for
arbitrary reachable states, divider phases, retries, forced or EXEC
instructions, or simultaneous host updates. The checker compares a machine's
IRQ requests and pin write masks and data. The core combines them with
other writers. That combination was outside this check.

The reference uses Mimic's documented choices for forced instruction
latency and delay, pin direction MOV, WAIT on the jump pin, IN from STATUS,
reserved MOV operations and indexed FIFO words. It assumes sticky outputs
and inline output enable are off. The [differences table](isa.md#differences-from-the-rp2040)
also describes memory, pad mapping, debug access and optional hardware.
There is no completed set of checks isolating each exception.

The two-copy comparison and the two sets of 30 planted faults were not
run. A comparison of private state would have to exclude or match the
shared IRQ flags, FIFO links, store traffic and page loads, CRC unit,
overlapping pin writes and feedback, and host writes affecting the machine.
A page load can hold the machine and replace its program. The
[100-clock example](registers.md#the-store) has no contention.
Whether a finite delay bound exists under contention remains open here.
