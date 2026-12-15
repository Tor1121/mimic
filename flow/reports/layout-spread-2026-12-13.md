# How much did timing change with the layout settings?

**The four completed runs produced one layout.** At a 25 ns clock
(40 MHz), the smallest setup slack was 0.506 ns and the smallest hold
slack was 0.090 ns. Both match GitHub run `49151044998` to three decimal
places.

## What changed

Each run started from a fresh copy of main at `acf953a9`, with the
complete design, including the memory block. The Verilog stayed the
same. The usual setting asks the placer to fill 40% of the available
area with cells. Three runs changed only that request
(`PL_TARGET_DENSITY_PCT`). The fifth kept 40% and changed only the
extra hold time requested after global routing
(`GRT_RESIZER_HOLD_SLACK_MARGIN`) from 0.25 to 0.20 ns. The earlier
hold repair margin stayed at 0.30 ns.

## What the numbers mean

Setup slack is how much earlier the data arrives than its deadline.
Hold slack is how much longer the old data stays stable than required.
A positive number means time to spare. Each triple gives the worst
slack in **slow / typical / fast** order, in ns, after routing. These
corners model different chip speeds, supply voltages and temperatures.

A clean route means the detailed router finished with zero rule errors.
The three electrical counts are separate limits on how slowly a signal
can change (slew), how many inputs it drives (fan-out) and how much
electrical load it drives (capacitance). They come from the overall
counts in the final metrics. Area covers standard cells, excluding
the memory block and fillers. Time is elapsed wall time through
post-route timing, including container startup.

| Density requested | Hold margin (ns) | Clean route? | Setup (ns) | Hold (ns) | Cell area (µm²) | Wire (µm) | Slew / fan-out / capacitance | Time (h:mm:ss) |
| ---: | ---: | :---: | --- | --- | ---: | ---: | :---: | ---: |
| 39% | 0.25 | Yes | 0.506 / 5.849 / 6.521 | 0.972 / 0.430 / 0.090 | 638,712 | 3,083,934 | 3 / 0 / 4 | 2:22:34 |
| 40% | 0.25 | Yes | 0.506 / 5.849 / 6.521 | 0.972 / 0.430 / 0.090 | 638,712 | 3,083,934 | 3 / 0 / 4 | 2:21:49 |
| 41% | 0.25 | Yes | 0.506 / 5.849 / 6.521 | 0.972 / 0.430 / 0.090 | 638,712 | 3,083,934 | 3 / 0 / 4 | 2:21:15 |
| 42% | 0.25 | Yes | 0.506 / 5.849 / 6.521 | 0.972 / 0.430 / 0.090 | 638,712 | 3,083,934 | 3 / 0 / 4 | 2:20:50 |
| 40% | 0.20 | Interrupted | — | — | — | — | — | — |

The cloud machine's lease expired during the fifth run. Dashes mean
there was no verified result. There was no time left on the machine
to run the five cases with `src/` from `52093d80`.

## What the comparison shows

The measured range (largest minus smallest) was **0.000 ns for both
setup and hold in every corner** across the four completed runs.
OpenROAD raised all four requests to the same starting density of 47%
because the cells needed at least that much space. The final layout
files (DEF) were byte-for-byte identical. The baseline also has
`RUN_POST_GRT_RESIZER_TIMING` set to `false`, so the step that uses
the fifth run's margin is disabled. With only one distinct layout,
we cannot estimate how much slack varies between different layouts
or how much of the reported 0.731 ns setup drop and 0.160 ns hold
drop came from the four changes of December 12.

## How to repeat the runs

Run this Bash block from the repository root on the layout machine.
The Tiny Tapeout support tools are at `a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd`.
The local `run.sh` uses LibreLane 3.1.0rc1 with OpenROAD
`lln-26.4.post5` and the IHP `ihp-sg13cmos5l` process files at
`e73adb4045731ddec21634146d536380057f6a26`. It records the time just
before and after `docker run` in `start.epoch` and `end.epoch`.

```bash
set -eo pipefail
L=/workspace/mimic-tools/layout
export HOME="$L/home" PATH="$L/tt-env/bin:$PATH"
R=$(git rev-parse --show-toplevel)
W=$(mktemp -d /workspace/work/layout-XXXXXXXX)
main=acf953a92dbecea2e78a0064aed8861a3582808d
for v in 40 39 41 42 40h; do
  D="$W/$v"
  mkdir "$D"
  git -C "$R" archive "$main" | tar -x -C "$D"
  (
    cd "$D"
    cp -a "$L/tt" tt
    case "$v" in
      40) ;;
      40h) sed -i 's/"GRT_RESIZER_HOLD_SLACK_MARGIN": 0.25,/"GRT_RESIZER_HOLD_SLACK_MARGIN": 0.20,/' src/config.json ;;
      *) sed -i "s/\"PL_TARGET_DENSITY_PCT\": 40,/\"PL_TARGET_DENSITY_PCT\": $v,/" src/config.json ;;
    esac
    mkdir -p runs/wokwi
    ./tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l
    bash "$L/run.sh" "$D"
    python3 "$L/report.py" "$D"
    python3 flow/explore_report.py runs/wokwi | grep -E '^(design__instance__area__stdcell |route__(wirelength|drc_errors) |design__max_(slew|fanout|cap)_violation__count )'
    grep -E 'GPL-0302|GPL-0023|ResizerTimingPostGRT' flow.log
    grep RUN_POST_GRT_RESIZER_TIMING runs/wokwi/resolved.json
    sha256sum runs/wokwi/final/def/*.def
  )
done
```

All four completed runs gave the same SHA-256 hash for the final DEF file,
`45223bbf36b72bfa8187e49581fd1a2f3cc7dc1189d32ed56f6aa622e68424d6`.

The layout command inside `run.sh` is equivalent to the following in
each prepared directory. `P` points to the process files and `D` to
the directory containing the design.

```bash
P="$L/pdks/ihp-sg13/versions/e73adb4045731ddec21634146d536380057f6a26"
image=sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190
docker run --rm --network none -v "$P:$P:ro" -v "$D:$D" -w "$D" "$image" \
  python3 -m librelane --manual-pdk --pdk-root "$P" --pdk ihp-sg13cmos5l \
  --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 \
  src/config_merged.json --to OpenROAD.STAPostPNR
```
