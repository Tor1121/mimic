# Time left at 48 MHz

**The frozen layout passed all three corners.** The least time left was
**0.979368 ns for setup** and **0.225199 ns for hold**. Both include the
flow's **0.250 ns clock uncertainty**. Subtracting it again would count
the same allowance twice.

A corner is one combination of transistor speed, supply voltage and
temperature. Setup asks whether the data arrives early enough before
the clock edge. Hold asks whether it stays put long enough afterwards.
Positive slack means time to spare.

| Corner | Supply | Temperature | Worst setup (ns) | Worst hold (ns) | Setup / hold violations |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slow | 1.08 V | 125 °C | +0.979368 | +1.042016 | 0 / 0 |
| Typical | 1.20 V | 25 °C | +5.366117 | +0.527022 | 0 / 0 |
| Fast | 1.32 V | −40 °C | +5.751022 | +0.225199 | 0 / 0 |

These are the chip corner labels. The [configuration](../src/config.json)
pairs the fast corner with the SRAM library marked −55 °C.

**The pin tests also ran with these delays.** At each corner 67 of 68 pass. The other one asks reset to act within
1 ns, and with real wires it takes up to 9.465 ns. [The report](../flow/reports/final-chip-52417529541.md) has every case.

## Where to check

[Build 52417529541](https://github.com/Tor1121/mimic/actions/runs/52417529541)
at `f891c23` requested 62% placement density and a 20.833333 ns
period. The [report job](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469)
read that build's reports. Under `runs/wokwi/` in its `GDS_logs`, compare these entries in the job output.

- In `final/metrics.json`, read `timing__setup__ws__corner` and
  `timing__hold__ws__corner` for each corner. These cover all timed paths.
  The `r2r` entries cover only paths between registers.
- In `59-openroad-stapostpnr/`, the slow corner's `max.rpt` moves the
  setup deadline earlier by 0.250000 ns. The fast corner's `min.rpt`
  moves the hold limit later by 0.250000 ns. Look for `clock uncertainty`.

## Two layouts of the smaller chip

Before the second half of the store was added, the build asked for 40%.
The [placement trials](codex-experiment.md#three-placements-at-48-mhz)
asked the placer to pack cells more closely. The **47%** trial had
**+0.622304 ns** slow setup and +0.0363 ns fast hold. The **48%** trial
had +0.6381 ns slow setup and **+0.029082 ns** fast hold. The two smallest
figures came from different trials. 40% left the most hold time there. Moving the cells changes wire delays, so another layout needs
another timing check.
