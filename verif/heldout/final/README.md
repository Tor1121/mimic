# The earlier blind programs, again on the final chip

**All 40 protocols of rounds 1 to 4B that work in full also work on the final chip.** The programs were written for
earlier versions. On December 31, 2026 we ran all of them again on commit `732aea0`, whose Verilog is
the build of record, with the original tests. This is not a new blind round and changes no score.

| Rounds | Who read the pins | Result |
| --- | --- | --- |
| 1 to 3 | sigrok's decoders at commit `71f4514` | All 32 pass, caliper and 7-segment with their later programs |
| 4B | DSView's decoders at commit `2e9e2c8` | All 4 pass, PXX1 with its later program |
| 4, infrared remotes | IrpTransmogrifier 1.2.14, in December | All 4: the recordings of the pins are the same files, byte for byte, that this decoder had read |

**The Verilog ran beside the model** in 981 tests, on 1,177 simulated chips for 409,698,293 clocks. Every clock was
[identical](replay.tsv).

**What was not done.** We could not download IrpTransmogrifier on this machine, so it did not read the
infrared recordings again. We compared their [hashes](../draw4/checks) instead. The seven protocols that work only in part
[still do](../../../docs/blind-trials.md).

To repeat it, follow the [instructions of the second attempts](../second/README.md#reproduce-from-the-repository-root)
for rounds 1 to 3 and [those of round 4](../second4/README.md) for the rest.
