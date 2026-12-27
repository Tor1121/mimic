# Planted faults on the lines that changed last

**Every one of the 519 faults that leave a working description of a chip is
settled: 502 are caught, 11 are proven harmless, and 6 are harmless by
reading the code.** None is known that could matter and goes unnoticed.

The faults are small edits of the Verilog, such as `==` for `!=`. They cover
every line that changed between 979dd1c1 and 49fe66de: the second half of the
store, the second checksum unit, the 48 MHz receiver and the four machines'
newer features. There are 524 edits, and `lines.py` finds them again.

| Verdict | Faults |
|---|---|
| Caught by the checks of that day | 498 |
| Not noticed then, caught by a check since | 4 |
| Not noticed, proven harmless | 11 |
| Not noticed, harmless by reading | 6 |
| Cannot be built, for example a loop that counts the wrong way | 5 |
| **All** | **524** |

`results.tsv` gives the verdict for each edit, and the check that caught it or
the script that proves it.

## What is only read, not proven

All six are in `src/mimic_store.v`.

- Three (line 209) change inputs of the memory's self-test, which the same
  line switches off.
- Two (line 217) are in the stand-in for the memory that simulations use. The
  chip has the foundry's memory there.
- One (line 383) swaps the two halves of the store for every reader and
  writer alike.

## Where the verdicts come from

The run was `mutation` run 51889687193 on GitHub, at e1a32810, whose `src/` is
the same as at 49fe66de. Codex listed the edits. On its machine the unchanged
chip did not finish within the time limit, so it planted none. Claude ran them
on GitHub, wrote the four checks and the proofs.

Two edits ended in a tool error there (`mimic_core.v:459` and `:615`). Both
make a generate loop count down for ever, so no chip comes out.

    python3 verif/mutation/newlines/lines.py
    MUTATE_YOSYS=<yosys 0.65> python3 -B verif/mutation/newlines/prove.py
