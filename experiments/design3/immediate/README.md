# Writing a PIO instruction while the program runs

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
when there is a different word in the shared EXEC latch. These are the
rules in §3.5.7 pp343–344 and Table 385 on p378 of the RP2040 datasheet.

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
or child is a prediction. A genuine board is needed to distinguish those
cases. See [the interruption and relative timing probes](../pico/BOARD.md).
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
        "$lab/immediate/check_edges.py"
)
```

[Tests](check_edges.py) include each opcode, all four slots, divided and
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

The [recorded run](replay.tsv) on the staged D1 source passed all
41 cases, including 43 simulated chips and 11,890 replay clocks.
The [companion Pico checks](../pico) include the six-word example
from §3.5.7 and a separately assembled version of the example.
