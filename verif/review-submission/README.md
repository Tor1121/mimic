# A fresh review of the submission

A fresh session of Codex, one of our two AI tools, checked our pages on January 1. It had not written them. It worked at commit `85e05c86`. It ran our Python
suite again (4,063 tests passed, 32 failures are expected and explained), the quick start from an empty folder, 23
samples of the 212 and the comparison with the Pico.

- [The report](REPORT.md) lists what it would correct. **Its line numbers and quotes are those of that commit.**
- [The notes](NOTES.md) say how it checked, and [claims.tsv](claims.tsv) has a verdict for each of 495 claims.

**What we did with it.** We checked its main findings and corrected the sentences that said too much: the timing of a Pico,
the wire delays, the shared memory, and the processor rule beside "40 of 40". We kept two headlines. The chip
[gives 212 protocols and devices](../../docs/everything.md) as we count them. The reviewer would defend 194 by
narrower rules, and the list says so. All 40 invented protocols give right answers, and by our strict rule for the
processor 26 count.
