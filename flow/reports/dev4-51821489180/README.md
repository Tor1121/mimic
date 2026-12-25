# The memory checks of build 51821489180, repeated with LibreLane 3.1.0.dev4

**All four checks passed on the layout of
[build 51821489180](https://github.com/Tor1121/mimic/actions/runs/51821489180).**
They read the foundry's own outline of the memory, unmodified.
[The two-step check](../../../docs/two-step-check.md) says why they are
repeated.

These files are the output of
[the job](https://github.com/Tor1121/mimic/actions/runs/51855436394), as it
wrote them. The layout (GDS) they belong to has the SHA-256
`437b30acf3db97b8586533025bcdffbaad49de3f3b2983259df619a3e2b60541`.

| File | What it says |
| --- | --- |
| `summary.txt` | The verdict and all counts. Start here |
| `2-…-VPWR-grid-errors.rpt`, `2-…-VGND-grid-errors.rpt` | Power-grid errors. Both are empty: there are none |
| `3-…-irdrop.rpt` and `3-….log` | Voltage drop, and that all shapes of both supplies are connected |
| `4-…-feedback.txt` | The 24 overlaps Magic lists where a stripe crosses an empty gap |
| `5-…-lvs.netgen.rpt` | The comparison of the layout's circuit with the netlist |
