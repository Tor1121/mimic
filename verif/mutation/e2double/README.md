# The 13 planted faults no check noticed

On December 25 we planted 240 faults in the version of the chip with the
4 KB memory (`mutate.py`, seed 25). The checks caught 225, 13 went unnoticed
and 2 were not counted. This page says for each of the 13 whether it could
have mattered.

**One could.** With the fault in `src/mimic_mrx.v` the Ethernet receiver takes some noise
for the start of a frame. The chip itself is right, but no test would have
seen that fault. `check.py` now does, and GitHub runs it on every change. A
first reading of the code had called this fault harmless.

**Six cannot, by comparison.** Yosys finds no difference in what the chip does.

**Six cannot, as far as we can argue.** Nobody has proved those.

| Fault: file, line:column | Can it matter? | Why |
| --- | --- | --- |
| `src/mimic_mrx.v`, 70:60 | **Yes** | At 48 MHz the receiver gives up when an expected edge is missing. With the fault it misses that at one position. After 75 samples of noise a machine that waits for a frame goes on (`EXECCTRL` reads `0001f000`, not `8001f000`) |
| `src/mimic_core.v`, 404:35 | No, compared | Only the early "setup" signal changes. The latches open on "go" |
| `src/mimic_cfg.v`, 52:22 | No, compared | The chip always takes that branch |
| `src/mimic_fifo.v`, 57:42 | No, compared | A zero of another width is still zero |
| `src/mimic_fifo.v`, 99:31 | No, compared | The changed bits are thrown away |
| `src/mimic_sm.v`, 136:53 | No, compared | Only the count 5 is treated differently, and the result is 5 both ways |
| `src/mimic_sm.v`, 499:25 | No, compared | An earlier case already handles 2, and 3 does what the empty case did |
| `src/mimic_spi.v`, 146:42 | No, argued | One write of zero to a register that is zero, right after reset |
| `src/mimic_seq.v`, 52:25 | No, argued | After reset the address selects no latch |
| `src/mimic_seq.v`, 54:25 | No, argued | The first real write replaces the data before anything uses it |
| `src/mimic_sm.v`, 681:25 | No, argued | The value is only used together with a flag that reset clears |
| `src/mimic_spi.v`, 144:23 | No, argued | The counter is cleared while the chip is not selected, which comes first |
| `src/mimic_spi.v`, 146:79 | No, argued | The first byte replaces the data before the first write |

The verdicts are for one fault at a time, after a reset.

## Five more, about reset values

A second run planted 524 faults in the same version of the chip. Five that no
check noticed change only what a register holds after reset: `match_b_q`,
`input_stage` and `mode` in `src/mimic_core.v`, `phase_hi` in
`src/mimic_mrx.v`, and `held_valid` in `src/mimic_sm.v`.

**None of the five can matter, and that is proven for the whole chip.**
`after_reset.py` lets such a register hold anything while every other one has
its reset value. A solver shows that all outputs and all next values are the
same, for every input. After one clock nothing is left of the fault. The same
question about the machines' enable bits fails, as it must.

## Repeat it

From the top of the repository:

```
python3 -B verif/mutation/e2double/check.py
python3 -B verif/mutation/e2double/prove.py
python3 -B verif/mutation/e2double/after_reset.py
```

`check.py` needs Icarus Verilog 13 and the foundry's models of the latch cell
and the memory, in the folders `PDK_CELLS` and `PDK_SRAM`. Icarus 12 does not
drive the delayed signals in those models, and even the correct chip fails.
The job `uncaught-faults` in `.github/workflows/verify.yaml` fetches all of it.

`prove.py` needs Yosys. It ran with 0.33 and takes about six minutes. The
GitHub job uses the oss-cad-suite of 2026-06-01.

Every block is compared with the settings it has in the chip. A first version
used the blocks' default settings. The 48 MHz receiver is off by default, so
there even the fault that matters looked harmless. `prove.py` now ends with
that fault and stops if it is not found.

`after_reset.py` needs Yosys 0.65, the one in that suite, and takes a quarter
of a minute.
