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

Here the evidence is digital. No board-level electrical timing, arbitrary
nested waits or exact restart count has been verified.
