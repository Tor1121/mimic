# Writing a PIO instruction while the program runs

**The direct-issue prediction failed on hardware.** In all 16
[Pico W trials](../pico/measured/2026-12-22/raw.txt), SM0_INSTR
released the counter one clock after IRQ_FORCE. Main and C2 have this
timing. All four [branch discriminators](../pico/measured/2026-12-22/pico-2026-12-22-extra.txt)
also selected C2 over D2. [E1](../measured) starts from C2. The D1
and D2 predictions below stay available for comparison.

Trial D1 adds PIO_COMPAT bit 5 to [C2](../README.md). Select it before
using `host.sm_exec`. For a program using only this setting, use
`host.pio_compat(outputs=False, immediate=True)`. This is a separate
test build. [The patch](../variants/immediate.patch) includes the model
and debugger. No change to the original tests.

On the INSTR write edge the selected machine executes the host word in
place of its normal instruction. Even a disabled machine with a large
divider responds that clock. The word's delay is ignored. A taken
branch changes PC. Otherwise the next ordinary fetch still sees the same
PC. Reading INSTR returns instruction memory at the current PC, including
when there is a different word in the shared EXEC latch. The experiment
was motivated by §3.5.7 pp343–344 and Table 385 on p378 of the RP2040
datasheet. The measured offset above supersedes the timing interpretation.

| On the write edge | Pending work |
| --- | --- |
| Successful ordinary word, such as NOP | Leave any interrupted program delay, second IRQ phase or EXEC child in place |
| Successful explicit branch | Cancel interrupted work and install the target |
| New OUT EXEC or MOV EXEC | Replace a pending child. The child runs on a subsequent ordinary tick |
| Stalled word | Replace the shared instruction latch with the host word. Report stalled and retry at the system clock even when disabled |
| NOP over a stalled host word, or SM restart | Clear the forced stall |
| Active page hold | Retain the previous two-edge mechanism. A store-generated ending JMP is never a direct host word |

The first, third and fourth rows include predictions for interactions
the manual leaves implicit. A jump also abandoning an interrupted delay
or child was a prediction. A forced NOP in the board captures replaced
a blocked EXEC child. See [the interruption and relative timing probes](../pico/BOARD.md).
The watchdog and automatic page jumps are extensions. A new wait receives
its own watchdog budget. A successful NOP over a program wait retains
the old budget. A direct word never receives an extra divider tick.
With the option off, the original queued host word runs one clock after
the write and its delay applies unless bit 2 is enabled.

Bit 31 of DBG_STATE identifies this readback mode. The debugger can
still inspect PC and the current memory word. A pending child cannot be
read through INSTR with bit 5 set. Single stepping rejects that case
before a write. Clear the mode on a stopped machine first.

## Reproduce

Use the repository tools from the experiment checkout and fresh paths.

```sh
lab="$PWD/experiments/design3"
work=$(mktemp -d)
python3 -B "$lab/stage.py" --variant d1 "$work/d1"
python3 -B "$lab/prove_off.py" --variant d1
make -C "$work/d1" lint
make -C "$work/d1/verif/replay"
(
    cd "$work/d1/sw"
    PYTHONPATH=../verif/replay:. python3 -B -m pytest -q -p recorder \
        "$lab/immediate/check_issue.py"
)
```

[Tests](check_issue.py) include each opcode, all four slots, divided and
paused execution, a forced replacement and reset, IRQ phase, EXEC
collisions, the debugger, delayed branches, nonblocking FIFOs, side-set,
a write as a page finishes, both page policies and deterministic random
stress. All state changes go through the public bus.

For a relative cost comparison use the same PDK and tool versions as
the [layout](../layout/build.sh). This maps the machine with the
Manchester receiver and two clock gates. It leaves out instruction
memory, host decoder, arbitrary net loads, wiring, clock skew and pad
arbitration. Use routed numbers for a final decision.

```sh
python3 -B experiments/design2/candidate_a/stage.py "$work/a"
python3 -B "$lab/stage.py" --variant c2 "$work/c2"
python3 -B "$lab/immediate/map.py" "$work/map" "$work/a" "$work/c2" "$work/d1"
for v in a c2 d1; do
    for c in slow typ fast; do
        (cd "$work/map/$v" && CORNER="$c" sta -no_splash -exit ../timing.tcl >"$c.log")
    done
done
```

The [recorded run](replay.tsv) on both staged D1 and D2 passed all
41 cases, including 43 simulated chips and 11,890 replay clocks.
The per-case logs are byte-identical. A [separate stress test](issue_lockstep.py)
checks each state transition, including 131 instructions injected over
a forced instruction, 96 over a pending child and 69 during a delay.
[D1 versus A](d1-off.txt) passed the options-off induction on all
5,418 shared bits for both undefined-value fills.
The [companion Pico checks](../pico) include the six-word example
from §3.5.7 and a separately assembled version of the example.

## Comparing decoders

D2 expresses selection as three mutually exclusive enables. The new
watchdog next value has its own decode. It shares the budget register
with ordinary execution. [The four comparative maps](maps.json)
cover the same machine, inputs and clock. The register and pin columns
are worst slow-corner setup. Hold is the minimum at the fast corner.

| Trial | Cells | FF | Area µm² | Registers ns | Pins ns | Hold ns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Starting machine | 4,450 | 227 | 55,613.1744 | +10.283519 | +9.913232 | +0.039932 |
| C2 | 4,567 | 262 | 58,209.1650 | +9.714163 | +9.738339 | +0.039985 |
| D1 | 4,607 | 262 | 58,871.9880 | +8.888658 | +9.178787 | +0.040009 |
| D2 | 4,604 | 262 | 59,215.7790 | +9.374369 | +10.024519 | +0.040008 |

With D2, injection can only change the watchdog on the same conditions
as D1. To check this, [compare](equal.py) all four machine identities
and the disabled build. Compare the selected instruction for every
state and input, and compare every consumer with an arbitrary common
word. This includes the two clock gate enables and their data. A
deliberately overlapping selector has to fail. Use the staged tree
and matching source identities above.

```sh
python3 -B "$lab/stage.py" --variant d2 "$work/d2"
python3 -B "$lab/immediate/equal.py" "$work/d1" "$work/d2" "$work/same" --separate
python3 -B "$lab/prove_off.py" --variant d2 --separate
python3 -B "$lab/immediate/map.py" "$work/second" "$work/d2"
for c in slow typ fast; do
    (cd "$work/second/d2" && CORNER="$c" sta -no_splash -exit ../timing.tcl >"$c.log")
done
python3 -B "$lab/immediate/compare.py" "$work/map/a" "$work/map/c2" \
    "$work/map/d1" "$work/second/d2"
```

The [D1 proof](d1-off.txt) and [D2 proof](d2-off.txt) both passed for
the zero and one assignments to unspecified outputs. The induction
pairs 5,418 old bits and fixes 35 new option and mode bits at reset.
It leaves the other 156 new bits unrestricted. Each run requires a
witness that a host can enable the new mode. The proof constrains
the host to leave the new features off when comparing old programs.
The memories here use the flip-flop configuration. The physical latch
contract and gate-level checks are separate.
