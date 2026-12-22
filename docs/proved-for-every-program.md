# Which programs match the written PIO rules?

| Result | Exceptions and scope of that result |
| --- | --- |
| **Tick equivalence fails on the first instruction.** `0x9fc0` completes and sets TXSTALL. | **No named exception applies to this word or setup.** The word, settings and interface exceptions in this table are insufficient. The extra flag is the counterexample and stays in the comparison. |
| **Decoder comparison proved** for all 65,536 words, all valid side-set settings and all four machine numbers. | No word excluded. This checks decoding at first issue with automatic transfers and extensions off. The tick claim covers the 41,824 ordinary words and excludes the 23,712 with exceptional fields, including when supplied through EXEC. |
| **Input and wait decoding** includes the following fields. | `WAIT-JMPPIN` selects the jump pin plus a two-bit offset. `IN-4` supplies zero. `IN-STATUS` selects the FIFO comparison. All three use reserved RP2040 fields. |
| **MOV decoding** includes three reserved fields that can overlap. | `MOV-DIRS` selects pin directions. `MOV-4` supplies zero. `MOV-3` leaves its source unchanged where the [measured device](../verif/silicon/pio_reserved-2026-12-13.txt) inverted and reversed it. |
| **Other encodings** remain in the decoder check. | `INDEXED-FIFO` means PUSH or PULL with a nonzero index, including indexed FIFO moves and disabled PEEK. `IRQ-7` means IRQ with bit 7 set. `SET-DEST` names SET destinations 3, 5, 6 and 7. They have no main action. Delay and side-set still apply. |
| **Settings** for the tick claim require all three bits or fields clear. | `OUT_STICKY`, `INLINE_OUT_EN` and `OUT_EN_SEL` have no implementation. No persistent output or inline enable behaviour is claimed. |
| **Fetch and pins** use the machine boundary. | `PRIVATE-IMEM` excludes differences from separate program memories and broadcast loads. `PAD-MAP` excludes physical mapping and feedback. Pins 0–7 are bidirectional, 8–15 are input/output pairs, 16–23 read flags, 24–27 read special signals, and 28–31 read zero. |
| **Host behaviour** differs from the written PIO rules. | `HOST-LATENCY` queues a force for the next clock. `HOST-DELAY` keeps its delay. `DEBUG-READ` exposes internal registers. `HOSTW` and `HOSTRX_TOP` change the width or part of a word transferred. |
| **Extensions** are off for the comparison. | `WDT` redirects after stalls. `EDGESYNC` retimes the divider. `CODER` changes line coding and stuffing. `CRC` uses shared checksum hardware. `TXLINK` connects queues. `STATIRQ` changes STATUS. `PAGES` and `STREAM_TX/RX` replace instructions or move words. `TX_PEEK` reads without removing a word. |
| **Two-copy isolation** was not reached. | Shared IRQ flags, FIFO links, store traffic and page loads, the CRC unit, shared pins and feedback, and host writes affecting the machine would need to be excluded or matched. |

**Claim tested.** Take any program whose executed instructions avoid
the word exceptions above, with legal settings outside the listed
exceptions and the same machine inputs. Starting from reset, on every
reachable clock the machine must perform the actions and register changes
predicted by the [written step](../verif/formal/program/reference.sv).
This includes both actual stalls and the debug events visible to the host.
Finding a failure inside this domain disproves the claim that the list
is complete. No assertion was relaxed to remove that case.

The rules come from the [RP2040 datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf),
build `576cee3-clean`, chapter 3, and [Mimic's ISA notes](isa.md).
This is a comparison with a written specification. It cannot establish
what Raspberry Pi's silicon does with TXSTALL. I read the causes listed
in section 3.7, table 370, as exhaustive. They are a **blocking** PULL on
an empty transmit queue and an OUT with automatic pull enabled.
Neither happens here. Section 3.4.7 explains what PULL does instead.

## The shortest trace

Put the word `0x9fc0` at address 0. Leave the transmit queue (TX FIFO)
empty and enable machine 0 with reset settings and no extensions.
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

The [empty-queue branch](../src/mimic_sm.v#L515-L521) raises the signal
before it decides whether to wait. The [core](../src/mimic_core.v#L477)
keeps the bit set until cleared. The [model](../sw/mimic/model.py#L874)
does the same. An [existing test](../sw/tests/test_defined_behaviour.py#L112-L124)
even expects that bit for a nonblocking pull. [ISA rule 4](isa.md#defined-behaviour)
specifies the copy from X but does not list this extra flag. That is why
the tests can pass while the comparison fails.

## How the decoding check works

The [word audit](../verif/formal/program/encodings.py) builds all nine
instruction formats from their allowed operands. Separately it applies
the named word exceptions to each of the 65,536 bit patterns. The sets
match exactly after removing the exceptional words. This establishes
completeness **only for the field classification**. IRQ index bit 3 is
ignored for both IRQ and WAIT IRQ, including the later `prev` and `next`
aliases. Bit 4 adds the machine number modulo four to the two low bits.
These aliases reach local flags and remain in the comparison.

The [separate decode reference](../verif/formal/program/decode.sv)
uses an explicit six-row layout for the delay and side-set bits. It
predicts side-set writes one pin at a time. A solver checks whether *any*
word or setting gives a different answer. The [script](../verif/formal/program/decode.sh)
checks all four machine numbers. Each has 65,536 words × 6 widths
(0–5) × 2 optional-enable choices × 2 direction choices × 32 pin bases.
That includes count zero with the optional switch set. No word is filtered
out. This is a combinational proof, with no clock depth.

The comparison covers opcode, argument and subfields, count, source,
MOV transformation, jump decision, pin and IRQ selection, destination
requests, EXEC selection, FIFO requests, stalls, delay and side-set
mask and value. It also checks the step reference's fields, source and
resulting delay. The question is what an instruction requests when first
issued. Automatic FIFO transfers and extensions are off, IRQ wait has
no earlier acknowledgement pending, and both empty and full queue inputs
can vary. The check starts at the selected instruction. It does not check
fetch, later retries, register updates or sticky flags such as TXSTALL.

## What was checked on clock edges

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
python3 verif/formal/program/encodings.py
sh verif/formal/program/decode.sh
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
The [run notes](verification.md) describe the measurements. They do not settle this TXSTALL question.

## What remains unchecked

The tick proof stopped at the counterexample. There is no general result for
arbitrary reachable states, divider phases, retries, forced or EXEC
instructions, or simultaneous host updates. The checker compares a machine's
IRQ requests and pin write masks and data. The core combines them with
other writers. That combination was outside this check.

The [ISA differences](isa.md#differences-from-the-rp2040) and
[extension settings](registers.md#smx_extctrl) are catalogued beside
the results above. There is no completed set of checks isolating each
behavioural exception. I did not run the two-copy comparison or either
campaign of 30 planted faults. A page load can hold a
machine and replace its program. The
[100-clock example](registers.md#the-store) has no contention.
Whether a finite delay bound exists under contention remains open here.
