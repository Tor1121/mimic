# Time left at 48 MHz

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** 48 MHz is a target. The following margins belong to the earlier layout. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

**The December 17 layout passed all three corners.** The least time left was
**0.833579 ns for setup** and **0.177135 ns for hold**. Both include the
flow's **0.250 ns clock uncertainty**. Subtracting it again would count
the same allowance twice.

A corner is one combination of transistor speed, supply voltage and
temperature. Setup asks whether the data arrives early enough before
the clock edge. Hold asks whether it stays put long enough afterwards.
Positive slack means time to spare.

| Corner | Supply | Temperature | Worst setup (ns) | Worst hold (ns) | Setup / hold violations |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slow | 1.08 V | 125 °C | +0.833579 | +1.066487 | 0 / 0 |
| Typical | 1.20 V | 25 °C | +5.106772 | +0.510680 | 0 / 0 |
| Fast | 1.32 V | −40 °C | +5.592595 | +0.177135 | 0 / 0 |

These are the chip corner labels. The [configuration](../src/config.json)
pairs the fast corner with the SRAM library marked −55 °C.

## Where to check

[Build 50136308829](https://github.com/Tor1121/mimic/actions/runs/50136308829)
on `main` at `e8f5b9d` requested 40% placement density and a 20.833333 ns
period. The [report job](https://github.com/Tor1121/mimic/actions/runs/50190708259/job/154787012471)
read that build's `GDS_logs` artifact 17172621492. Under
`build/runs/wokwi/`, compare these entries in the job output.

- In `final/metrics.json`, read `timing__setup__ws__corner` and
  `timing__hold__ws__corner` for each corner. These cover all timed paths.
  The `r2r` entries cover only paths between registers.
- In `58-openroad-stapostpnr/`, the slow corner's `max.rpt` moves the
  setup deadline earlier by 0.250000 ns. The fast corner's `min.rpt`
  moves the hold limit later by 0.250000 ns. Look for `clock uncertainty`.

## Two layouts left out

The [placement trials](codex-experiment.md#three-placements-at-48-mhz)
asked the placer to pack cells more closely. The **47%** trial had
**+0.622304 ns** slow setup and +0.0363 ns fast hold. The **48%** trial
had +0.6381 ns slow setup and **+0.029082 ns** fast hold. The two smallest
figures came from different trials. The 40% choice left the most hold
time. Moving the cells changes wire delays, so another layout needs
another timing check.
