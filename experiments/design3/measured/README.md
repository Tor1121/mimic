# E1, after the Pico W run

The [first file](../pico/measured/2026-12-22/raw.txt) is the complete
`probe.py --interruptions` run from d92ecf66. The [second file](../pico/measured/2026-12-22/pico-2026-12-22-extra.txt)
adds restart, delay, instruction interactions and feedback. Both came
from an RP2040 at 125 MHz, ID 20002927. The files retain their original
line endings. The table below distinguishes the predictions that guided
the circuit from the evidence now available.

| Observation | C2 or D2 prediction | Measured | E1 choice |
| --- | --- | --- | --- |
| SM0_INSTR release relative to IRQ_FORCE | C2 +1 clock, D2 0 | +1 in 16/16 | Keep C2 timing |
| `mov`, `hold-mov`, `live-mov` | C2 2, 2, 0x30002 | 1, 1, 0x30003 | Qualify the post-operation MOV PINS value before rotating it |
| Side-set and direction interactions | C2 predicts independent side-set | 20/20 agree | Keep both planes independent |
| Nonzero low bits of PUSH or PULL | C2 skips, except explicit PEEK | FIFO transfers on all 31 indices tested, `indexed` 0x10, data 0x33 | Accept ordinary transfers unless the per-machine TX_PEEK extension is on |
| Blocked EXEC child | C2 only reports a host force | 12 additional EXEC_STALLED indications in the interaction tests | Record a child stall only after an attempted issue |
| INSTR while an override is pending | C2 reads slot, D2 reads program | Program at PC in all 11 interruption reads | Return the word at PC |
| Paused delay and IRQ WAIT | C2 loses both on a force | Both resume in the tests | Use a shared instruction slot and keep a separate delay and pending IRQ number |
| Forced EXEC while disabled | C2 queues the child | The child wrote 9 before re-enable | Pass the force permission to the child |
| Input feedback | Legacy 1/3 clocks, bit 4 gives 2/4 | 12/72 differ from 1/3, 0/72 from 2/4 | Keep bit 4 |
| SM_RESTART with EN high | No issue lost | Odd parity of lost issues in a two-word loop | Keep as a measured difference until latency is resolved |

## Selecting the behaviour

```sh
python3 -B experiments/design3/stage.py --variant e1 /tmp/e1
```

Configure before loading the machines. Use `measured=True` for bit 6,
`v0=True` for bit 7. E1 reads bit 5 as zero. Both new controls start off.

```python
host.pio_compat(outputs=True, mov=True, ignore_delay=True, input_stage=True,
                measured=True, v0=True)
```

With V0 clear, MOV PINDIRS keeps its original meaning even when a
corresponding MOV PINS would be suppressed. V0 independently inhibits
that later opcode and WAIT JMPPIN. It reproduces the three tested reserved
words. Broader behaviour of reserved encodings is unspecified.

A force replaces a pending EXEC word. An IRQ WAIT in measured mode
advances the ordinary PC on issue and saves its resolved flag number.
Further normal ticks poll it, including one tick to observe its release.
The forced instruction and any child of that force can run while this
poll or a delay is pending. E1 preserves the remaining count. A second
IRQ WAIT can overwrite the saved flag. These are explicit implementation
choices. The captures alone do not determine every internal transition.

Set the controls while the machines are stopped and before entering
a wait. Turning measured mode on during a legacy IRQ WAIT can reuse
an old saved flag number. A forced EXEC child with its own delay
inherits force permission here and preserves the earlier delay.
The supplied forced children did not distinguish that behaviour.

Here the evidence is digital. No board-level electrical timing, arbitrary
nested waits or exact restart count has been verified.

## Why C2 still runs the same programs

The [core proof](equivalent.py) compares the two complete machines
in the flip-flop storage model. Follow [the C2 proof record](c2-off.json).
The 5,608 shared bits have matching reset values. Compare every output,
all 94 memory command bits, all four instruction selections, and every
next shared bit for arbitrary equal states and inputs. The decoder
comparison can use any four instruction words, even words the actual
selectors could never choose together.

Bits 6 and 7 stay zero from reset provided the host never writes a one
to either at 0x6a. Bit 5 is tied low. Every older option can change live,
including page fairness, the sticky controls and input timing. The 16
added bits inside the machines can start the proof step at arbitrary
values. Equality and the option invariant hold after the edge, hence
for any number of clocks. This argument starts at reset. It makes no
claim that enabling an option, changing the state and then clearing
the option undoes those changes.

Repeat with both zero and one as fills for unspecified logic. Each
run also requires a legal input and two witnesses that the new controls
can actually be selected. The latch implementation has separate tests.

```sh
# From experiments/design3 after staging C2 and E1 in separate directories.
python3 -B measured/equivalent.py c2 /tmp/e1-c2 --separate
cmp /tmp/e1-c2/proof.json measured/c2-off.json
make -C /tmp/e1/verif/replay
make -C /tmp/c2/verif/replay
PYTHONPATH=/tmp/e1/sw python3 -B measured/writes.py \
    /tmp/e1/verif/replay/obj_dir/Vreplay_top \
    /tmp/c2/verif/replay/obj_dir/Vreplay_top | cmp - measured/writes.json
```

The [write tests](writes.py) put a lower-priority writer under MOV,
check a side-set overlap on the issue edge and check the claimed pins
again one clock later. Each mode runs 512 cases spanning 32 selectors,
four MOV transforms, two enable values and two side-set values. Each
case checks levels and directions independently. Another 64 cases
cover every low field with and without the PEEK extension. The
[receipts](writes.json) include two negative controls. Clearing only
the mode write and its readback must break both on-mode traces in C2
and E1. Both cores accept both off-mode traces unchanged.
