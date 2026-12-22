# Does leaving every new option off preserve the latch build?

The first [comparison](../prove_off.py) works with ordinary configuration
flip-flops. This independent elaboration follows the same shared state
through the clock gates and configuration latches used for fabrication.
It compares C2 or D2 with candidate-A, or E1 with C2 while the older
settings remain live. Both sides use the same storage technology.

## What must match

* Elaborate `mimic_core` from each recorded source tree with
  `LATCH=1`, `MIMIC_IHP_CELLS` and `MIMIC_SRAM_MACRO`. Pair each
  latch and gate by its complete instance path. Reject a different
  reset polarity, an unrecognized clock or any gated clock used as
  data. There are 40 gates, each driving exactly 32 bits.
* For all 2,963 latches, supply the same arbitrary Q on both sides.
  Check the physical D and GATE pins even when a latch is closed.
  All RESET_B inputs must be the same top-level reset. This includes
  the inverted storage of bits that reset high.
* Check the exact driver of each of the 2,455 common flip-flop clock
  inputs, including all 1,280 bits on the gated clocks. Compare the
  input enables of the clock gates. Every added flip-flop must use
  the original system clock. Only after saving the clock assignment
  can the comparison discard clock pins for its combinational step.
  With C2 as reference there are 2,645 common flip-flops.
* Pair the remaining state by named signal and bit. Compare reset
  values and edges, then every D input, SRAM control and core output.
  The same arbitrary read values enter from the SRAM. Compare the
  four fetched instructions and separately supply arbitrary identical
  instructions to all consumers. This factorization is stronger than
  testing only instructions reached by particular memories.

If every matched cell sees equal inputs and starts in the same state,
it continues to produce the same output values. This is a digital
argument for the same cell type on both sides. It covers both open
and closed latch phases and any gated update. It assumes a common
clock and reset and settled digital logic. The [layout checks](../layout)
handle actual delay, setup, hold and simulation limits separately.

## Scope and controls

Start with reset released after a shared reset, all extra controls
off, and no activating write to word addresses 0x6A or 0x6B. All
other extra state is arbitrary. Prove equality and that the controls
stay zero. Check there is a legal input and that writing one to
**each** address from reset can break the control invariant. Repeat
with both fills of unspecified bits.

For E1, only host writes that set bits 6 or 7 of 0x6A are excluded.
Check both writes separately. Bits 0–4 can change, as can all 28
output settings and the page policy. The pre-optimization extraction
retains the masked zero bit 5. Hold that bit and both new controls
at zero. The other 16 extra bits are arbitrary.

[E1 vs C2](e1.json), [C2 vs candidate-A](c2.json) and
[D2 vs candidate-A](d2.json) all passed the two fills and rejected
all three pin changes on each fill.

Swap two complete gated banks as a structural control. This preserves
fanout but must fail clock matching. Independently cross a data bit, a
latch enable and a clock enable at their input boundaries. Each change
must have a counterexample with activation writes still forbidden.
These negative tests check the strength of the comparison. They make
no claim that a particular application will reach the faulty state.

## Reproduce

Run from the experiment directory with the pinned synthesis suite
and Python 3.11. First [stage](../README.md) the variant so both
identified Git source trees exist locally. Use a new work directory.

```sh
python3 -B cells/proof.py e1 "$work"
cmp "$work/result.json" cells/e1.json
python3 -B -m pytest -q cells/check_domains.py
```

Use `c2` or `d2` to check those variants. The two raw extractions, generated
comparison, solver transcripts and summary remain in the work directory.
The assertions in the Python comparison must be enabled.
