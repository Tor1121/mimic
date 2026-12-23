# The 83 E1 edits without a mismatch on the first trace

**70 observable, 13 proved equivalent after reset, zero open.** These
are single edits on the four-machine design. The question is whether
an input at the package can distinguish that edit from clean E1.
A difference between two internal bits alone earns no detection.

From the repository root, use the simulation and formal environment with
`PDK_CELLS` set to the standard-cell Verilog directory. Run

```sh
python3 -B verif/mutation/settle/verify.py
```

The checker requires exactly the 83 original open IDs. [sites.py](sites.py)
checks the Git source tree and regenerates each single edit in memory
with [the original generator](../mutate.py). The label and resulting file
SHA-256 must match [the original trace ledger](../e1-results.tsv).
That ledger still describes the first trace. Join it by ID with
[results.tsv](results.tsv) for the follow-up. The checker compares the
fresh results to every row, rejects overlap and requires both proof controls.
Temporary directories hold all modified source copies.

## Pin observations

[pins.sv](pins.sv) drives only clock, reset, enable, SPI and the receive
line. It uses the complete package, its reset synchronizer, four machines
and their store. Each case starts in a fresh simulation and runs unchanged
against a clean and a planted compilation. The test must pass cleanly
and fail at the specified known-value comparison on the edit. An unknown,
a tool failure or a timeout cannot supply a verdict. The recorded words
are hexadecimal. `MISO-xx` is the SPI reply, where `xx`
stands for the hexadecimal address. GPIO12 is dedicated output 4.

To repeat just the latch write and the wait-index case, run
`python3 -B verif/mutation/settle/pins.py 24 348`. Use `--clean-only`
for the unmodified controls alone. The full checker always runs both.

| Edit IDs | What distinguishes them |
| --- | --- |
| 17, 93, 94 | Force a coded IN. With no frame it must stall. In 93, delay consumption of a real pending bit beyond frame end. |
| 24, 25, 28, 29, 32, 33, 36, 37, 40, 41, 44, 45 | Write a selected word, then another destination. Read the first word back. These edits affect the latch enable, so the bench uses the process latch and clock-gate models. The other 58 observations use flip-flops. |
| 46, 77, 80, 82 | Check receiver rate writes with the pair alone enabled, and whether disabling or retaining the output option clears EXECCTRL fields. |
| 96 through 186 with GPIO12 observations | Mirror virtual input 27 onto a pad each clock. Distinguish the frame decisions on a specific pair of samples. |
| 223, 224, 226, 227 | Read Y after a reversed or combined MOV of X. |
| 249, 278 | Suppress both halves of a coded OUT, or protect a neighbouring high bit from its second half. |
| 276, 277, 283, 285, 286, 299, 301 | Separate SET and OUT bases, check left alignment, and select enable bits inside and outside the shifted field. |
| 304–308 | Qualify a coded pair by its complement or by a bit above the pair. |
| 328 | Disable retention, write zero and re-enable retention. No obsolete write may return. |
| 348 | Switch into measured mode in a live legacy IRQ WAIT 1. Flag 0 is clear and flag 1 set. With the reset index zero PC reaches 1. With index one it stays at 0. This deliberately exercises the documented live-switch hazard outside recommended use. |
| 398, 413 | Read page policy after enabling rotation or immediately after reset. |

[frames.txt](frames.txt) gives ID, receiver rate, clean output bit and
chronological pad 6 samples, rising then falling. To find these inputs
we enumerated the compiled sample function on both sides and searched
pairs of states from idle until their DATA indications differed. Leading
quiet samples align the last decision with the end of a pair. The test
uses the saved samples and the external pin only. These are digital
patterns and need not be valid frames on a cable.

## Machine proofs

**Receiver edits 92, 134, 143, 157, 194.** [receiver.py](receiver.py)
builds the two receivers and inserts the actual clock selection register
from the core. The [comparison](receiver.sv) leaves both input samples,
consumption, enable and rate writes free. It starts in reset and checks
all three outputs, including the bit even when invalid. Both clock edges
are modelled. Five-step induction proves the invariant for arbitrary
duration. The phase and age bounds are assertions proved alongside
output equality. Edit 94 must yield a counterexample.

**Header edit 200.** [reset.py](reset.py) elaborates both complete
implementations and compares every cell type, connection, parameter
and package port after flattening and removing unused logic. No logic
differs. The changed mask is unused by the hardware.

**Reset edits 6, 72, 76, 320–323.** The same comparison permits only the
specified asynchronous reset bits to differ. The checker validates their
positions, values and clocks, including all four replicated machines.
The following two SAT obligations use that common transition graph.

1. At startup, select one edit and apply its exact reset difference.
   All pin inputs are arbitrary. Leave the reset synchronizer and falling
   sample free. Compare package outputs, all macro requests and next
   state from reset through the first active rise. Check that all latch
   enables are closed. The reset-only differences must disappear except
   for invalid retained data.
2. Thereafter, allow arbitrary common state and independent differences
   in the three affected payload bits per writer whose retained write is
   invalid. Compare the same outputs and requests. Require equal next
   state, allowing differences only in those bits if the next valid bit
   is low. Valid bits themselves must agree. Removing that exception
   must produce a counterexample. This checks the proof really considers
   unequal stored payloads.

The flip-flop comparison covers 5,745 flops. The other implementation
has 2,782 flops, 2,963 latches and 40 clock gates. The memory read data
is arbitrary and shared, with all 94 memory input bits compared. For
the cell implementation, compare latch and gate inputs as well, 9,063
macro input bits in total. Latch outputs start at zero. Subsequent
shared cell outputs are unrestricted. Identical requests to the same
digital cells preserve that relation. Both implementations passed both
obligations. No restriction on host pacing or program legality is needed.

These results cover digital operation starting with reset. They do not
address unreset power-up, analog timing, metastability or combinations
of multiple edits.
