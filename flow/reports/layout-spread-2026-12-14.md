# How much does timing change between layouts?

**Changing the target density from 48% to 50% moved worst setup slack by
1.339 ns and worst hold slack by 0.129 ns.** Both layouts routed with
zero detailed-router errors. At 25 ns (40 MHz), the 48% layout met setup
with 1.080 ns to spare. The 50% layout missed by 0.259 ns. Both met hold.

These are lower bounds on the spread across the requested settings.
Two runs reached verified post-route timing before the cloud computer
went offline. The 53% and 56% runs were in detailed routing at last
contact. The two extra runs were queued behind them.

## What the differences mean

| Corner | Setup range (ns) | Hold range (ns) |
| --- | ---: | ---: |
| Slow, 1.08 V, 125 °C | 1.339 | 0.195 |
| Typical, 1.20 V, 25 °C | 0.013 | 0.169 |
| Fast, 1.32 V, −40 °C | 0.057 | 0.129 |

Each range is the largest minus the smallest worst slack in that corner,
calculated before rounding. Slow setup and fast hold limit both layouts.

- **A 0.080 ns setup gain** is about 6% of the slow-corner spread.
  It exceeds the typical and fast setup spreads in this pair. A single
  improvement in worst setup is too small to separate from the effect
  of changing layout. Compare both versions at the same set of placements.
- **A 0.044 ns hold margin** passes on the layout where it was measured.
  The fast-corner difference here is nearly three times that margin.
  A change of that size in the adverse direction could erase it. Neither
  measured layout failed hold.

Two placements cannot establish a typical variation or the probability
of a timing failure.

## Post-route measurements

The clock, RTL, SRAM and timing constraints stayed fixed. Each slack
triple gives the worst slack in **slow / typical / fast** order. A clean
route means zero detailed-router rule errors. The electrical counts
are overall violations of slew, fan-out and capacitance limits. Both
completed layouts still have electrical violations. Area covers standard
cells excluding SRAM and fillers. Wall time includes container startup.
The two completed runs shared the machine. The flow logged
power-grid warnings before extending the SRAM stripes. The clean-route
column covers only the detailed router's final error count.

| Density | Wire coefficient | Clean route? | Setup (ns) | Hold (ns) | Cell area (µm²) | Wire (µm) | Slew / fan-out / capacitance | Wall (h:mm:ss) |
| ---: | ---: | :---: | --- | --- | ---: | ---: | :---: | ---: |
| 48% | 0.25 | Yes | 1.080 / 5.787 / 6.415 | 1.105 / 0.589 / 0.280 | 638,582 | 3,101,977 | 25 / 0 / 7 | 3:23:09 |
| 50% | 0.25 | Yes | −0.259 / 5.800 / 6.472 | 0.910 / 0.420 / 0.151 | 637,587 | 3,059,998 | 14 / 0 / 3 | 3:27:50 |
| 53% | 0.25 | Unknown | — | — | — | — | — | — |
| 56% | 0.25 | Unknown | — | — | — | — | — | — |
| 48% | 0.20 | Queued | — | — | — | — | — | — |
| 48% | 0.30 | Queued | — | — | — | — | — | — |

Dashes mark unavailable results. Only the two completed runs enter
the ranges. Their global placement DEFs already differed before routing.

| Density | Final DEF SHA-256 |
| ---: | --- |
| 48% | `da422bd17c88f90d51a8b28886466c697223dfb1e67ea279e0ee2ee657764cea` |
| 50% | `7f151096d4cfd128316471d79a47734012c84e52b51fc6990cbbbc0412b2ee2e` |

## How to repeat the comparison

The starting point was main at `7a634dd375deb70d8747e8ca48ae7329621c8366`.
Its `src/` tree (`79703cbb8aea0af51f7d7104da8e9bd4b1228918`) matches
PR #107. Main subsequently changed the SRAM configuration. Use the
pinned revision to reproduce this comparison.

In #107 OpenROAD raised 39–42% to 47%. Here the placer log
(`GPL-0023`) confirmed 48%, 50%, 53% and 56% as requested. For the
extra cases, keep density at 48% and change only `PL_WIRE_LENGTH_COEF`
from its 0.25 default. LibreLane passes this to global placement as
`-init_wirelength_coef`. It changes the initial weight on wire length
when positioning cells and leaves the circuit definition alone.

Use the layout machine and the same toolchain as #107. The support
tools revision was `a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd`,
with LibreLane 3.1.0rc1, OpenROAD `lln-26.4.post5` and IHP
`ihp-sg13cmos5l` at `e73adb4045731ddec21634146d536380057f6a26`.
The machine's `run.sh` uses four jobs and stops at
`OpenROAD.STAPostPNR`. Run from the repository root in Bash.

```bash
set -eo pipefail
L=/workspace/mimic-tools/layout
R=$(git rev-parse --show-toplevel)
W=$(mktemp -d /workspace/scratch/spread-XXXXXXXX)
rev=7a634dd375deb70d8747e8ca48ae7329621c8366
for case_id in 48 50 53 56 48-0.20 48-0.30; do
  D="$W/$case_id"
  mkdir "$D"
  git -C "$R" archive "$rev" | tar -x -C "$D"
  (
    cd "$D"
    cp -a "$L/tt" tt
    sed -i "s/\"PL_TARGET_DENSITY_PCT\": 40,/\"PL_TARGET_DENSITY_PCT\": ${case_id%%-*},/" src/config.json
    if [[ $case_id == *-* ]]; then
      sed -i "2i \"PL_WIRE_LENGTH_COEF\": ${case_id#*-}," src/config.json
    fi
    mkdir -p runs/wokwi
    HOME="$L/home" PATH="$L/tt-env/bin:$PATH" ./tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l
    if ! bash "$L/run.sh" "$D"; then
      echo "Check $D/flow.log for the failed run" >&2
      exit 0
    fi
    python3 "$L/report.py" "$D"
    python3 flow/explore_report.py runs/wokwi | grep -E '^(design__instance__area__stdcell |route__(wirelength|drc_errors) |design__max_(slew|fanout|cap)_violation__count )'
    grep GPL-0023 flow.log || true
    sha256sum runs/wokwi/final/def/*.def
  )
done
```

## What I did not check

I could not verify post-route results at 53% or 56%, or measure the
two alternative wire coefficients. I did not test the proposed design
change across layouts, rerun the later SRAM configuration, or check
GDS, independent DRC, LVS or silicon timing.
