# Z80 · non-blind second attempt

**Speaks part of it**. All five cycle types decode with external waits at 4 MHz. The full bus still needs 29 driven lines and the chip has 16.

With the [first result](../../runs2/z80/REPORT.md) known, this adds
the WAIT input from UM008005-0205, pp. 11–15, figures 5–7.
Input 15 is independent of output 15 (/WR). Two machines sample the
same synchronized, inverted /WAIT on the falling half of T2 for
memory, or the automatic wait for I/O, then once per added T state.
The request must reach the input synchronizer two chip clocks before
the sampling tick.

The 32-instruction bus program shares its dispatch instruction by
wrapping. The five-instruction sampler captures both edges of T3.
The host takes the earlier byte for fetch and the later byte for memory
and port reads. Round two's two-instruction machine releases the data
bus after writes. No store is needed.

The pinned decoder returned the expected memory or I/O operation and
byte for each of 60 cycles per seed, three seeds, with zero or one
added wait at 10 MHz and zero, one or three at 4 MHz. The chip's
reads and the board's writes agreed. Separate runs with late read
data checked every strobe, driven address bit and data enable over
five consecutive cycles with zero or two added waits. Ignoring /WAIT
on fetch fails the decoder comparison.

No address channels were filled in. Only A0–A2 fit alongside the
eight data pins and five strobes. The memory role ran in the unchanged
round tests. I did not test interrupt acknowledge or /WAIT at 20 MHz.
