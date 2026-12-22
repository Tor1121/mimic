# More hold margin on the existing chip

The [notebook](../../../docs/codex-experiment-2.md#more-hold-margin-on-the-frozen-chip)
gives the costs. This trial keeps the clock at 48 MHz and leaves the
entire source directory alone. Each placement needs its original
route and a second route with the extra delays. At 48% I retried that
second step twice, once to protect the reset signal and once to fix
fanout. Each attempt starts from that placement's own first route.
It needs no list of nets from a different build.

## How to run it

Use the [same environment](../README.md#layout) and a checkout containing
`9c0d8b7`. Start with the ordinary 40%, 47% or 48% build of that commit.
Keep its merged configuration, run folder and timing reports. The code
also accepts compressed views and an archive with `raw-checksums` in
the build directory. In the following commands `base` is the absolute
path to the original build, `work` is an unused directory outside the
repository, and both are on disk visible to the layout tools.

```sh
lab="$PWD/experiments/design2"
mkdir "$work"
git archive 9c0d8b7 | tar -x -C "$work"
cp -a "$base/tt" "$work/tt"
python3 "$lab/reserve/stage.py" "$base" "$work" --threshold 0.330
cd "$work"
mkdir -p runs/wokwi
python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 \
  reserve.json --from Project.RestoreObstructions --with-initial-state "$PWD/initial.json"
python3 "$lab/reserve/verify.py" "$work" "$work/runs/wokwi"
python3 "$lab/measure.py" runs/wokwi --placement-run "$base/runs/wokwi"
python3 "$lab/corners.py" runs/wokwi
```

The short run adds `--to Mimic.OpenROAD.IRDropReport`. It gives the
final routed timing and supply estimates. GDS checks and the routed
pin tests are separate. Do not count a short run as a complete build.

## What the numbers mean

The original placement and global routing margins are 0.30 and 0.25 ns.
They use estimated wire delays. A 0.330 ns **selection threshold** here
means that any endpoint with less hold slack than that in the extracted
fast report is a candidate for delay. It allows 30 ps of change from
rerouting before an untouched path reaches 0.300 ns.

| Fast hold before the second route | Cell on the new branch |
| --- | --- |
| Below 0.135 ns | Delay 2 followed by delay 3 |
| 0.135 to below 0.240 ns | Delay 3 |
| 0.240 to below 0.285 ns | Delay 2 |
| 0.285 ns to below the threshold | Delay 1 |

The numbers refer to the library's `dlygate4sd` variants. A pin with
less than 1.2 ns of slow setup slack gets only a small buffer. If that
pin also has less than 0.275 ns of hold, selection stops for review.
Selected pins on the same signal share the longest requested delay.
The script rejects an unexpected pin, clock connection, special net
or excessive fanout. It also rejects a list of paths too short to
cover the chosen threshold.

The next trial adds `--reset-threshold 0.400` to the same command
in a fresh directory. It still selects other pins below 0.330 ns.
Sharing a delay can remove enough load from the reset tree to speed
up its other branches by nearly 0.1 ns. For a reset pin the revised
rule uses a pair below 0.135 ns, delay 3 from there to below 0.285 ns
and delay 2 up to the new threshold. The setup guard still applies.
Comparing the two `reserve-pins.txt` files shows whether a reroute
would change anything. The files and all layout inputs were identical
at the 40% and 47% requests.

The first route removed the three routing obstructions over memory.
The extra step restores them before making the new branches. It locks
the old logic in place, adds the delays near the loads, places the
new cells and updates the routing guides. Ordinary detailed routing,
antenna repair, filling, extraction and timing follow.

`stage.py` checks all source files and the seven views it takes from the
first route. `verify.py` compares the two DEF files and both netlists.
It traces each new delay back to the original net and checks that
exactly the selected inputs pass through it. It checks the type,
position and orientation of every original logic cell and the SRAM.
Filler cells and antenna diodes can change during routing.

## Checking the finished grid from scratch

The ordinary grid check runs before detailed routing. Its result can
remain in the later reports. Run the same check once more with only
the final database and timing constraints. This starts with an empty
set of measurements and leaves the database unchanged. In the second
build directory use the same environment as above.

```sh
python3 "$lab/reserve/grid.py" prepare runs/wokwi grid-input
mkdir -p runs/grid
python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag grid --force-run-dir runs/grid --hide-progress-bar -j 4 \
  reserve.json --from Mimic.SRAMCheckPowerGrid --to Mimic.SRAMCheckPowerGrid \
  --with-initial-state "$PWD/grid-input/state.json"
python3 "$lab/reserve/grid.py" check runs/wokwi runs/grid
```

The check compares the database and constraints to those used for
timing. It requires both rails to connect, both error reports to be
empty and the flow to restore the original memory outline. The
independent geometry check of the actual supply stripes still applies.

## If antenna protection pushes a driver over the limit

Run this step only when the second route reports excess fanout from
added diodes. A diode protects a gate while the chip is being made.
It also loads the signal. The electrical checker counts those loads.

Keep that failed build as `previous`. Make a fresh copy of the same
source and tools in `work` as in the first example. Stage the same
settings on the same original placement. Before starting the layout
run, ask the script to read all three reports from the failed route.

```sh
python3 "$lab/reserve/stage.py" "$base" "$work" --threshold 0.330 --reset-threshold 0.400
python3 "$lab/reserve/retry.py" "$work" "$previous" "$previous/runs/wokwi"
```

Continue with the same LibreLane command and checks as above. The
retry verifies the earlier selection, placement hashes, configuration
and timed netlist. It requires the same original driver and functional
loads. It leaves room for the observed diode count on either branch,
then connects the farthest loads through a small buffer. The router
chooses the new wires and adds diodes again if it needs them. No
instance, net or position is specified by hand. If more than one
new buffer would be needed on a signal, the script stops.

A dry run on the first 48% result checked the grouping. The first
version misread the placement status as a coordinate and stopped.
After correcting the reader it chose four of the six loads.

## Trying the same rule on the combined chip

[The comparison](overlap.py) reads the three combined layouts. It
checks the final netlists and the worst setup and hold times against
the routed results, then tries both thresholds for reset. It lists
all pins at which the selector would stop. These are observations
from the layouts. The script creates no changes to the chip.

Pass the three final `OpenROAD.STAPostPNR` directories in density
order. Keep their sibling `final/nl` directories in place.

```sh
python3 experiments/design2/reserve/overlap.py "$sta40" "$sta47" "$sta48"
```

[The saved comparison](overlap.json) includes the checksums
of all six timing reports.

## Routing the two-feature candidate with the same hold target

First make the ordinary [combined layout](../README.md#routing-the-combined-chip-around-the-memory).
Use the revision for layout, whose tree is recorded in
`combined/near-pins.json`. Keep the inputs to the post-route timing
step. The first route has to finish before the next step can choose
the pins. A fresh checkout can recreate the synthetic tree by running
`python3 experiments/design2/review.py`.

The recipe above also works on the two-feature chip. Make the fresh
second copy from that same tree instead of the frozen chip. Use these
commands for the staging step, with `work` a new empty directory and
`base` pointing to this density's ordinary build.

```sh
lab="$PWD/experiments/design2"
tree=$(python3 -c 'import json; print(json.load(open("experiments/design2/combined/near-pins.json"))["staged_tree"])')
git archive "$tree" | tar -x -C "$work"
cp -a "$base/tt" "$work/tt"
python3 "$lab/reserve/stage.py" "$base" "$work" \
    --threshold 0.330 --reset-threshold 0.400 --combined
```

Continue with the run from `Project.RestoreObstructions`, the original
placement comparison and the independent grid check described above.
Always compute a new selection from the current build. The
[recorded counts and checksums](paired.json) are for comparison.

The only change in selection is for a data pin with between 0.225 ns
(inclusive) and 0.275 ns (exclusive) of hold and at least 1.080 ns
but less than 1.200 ns of setup. Try delay 2 there. The guard still
stops below either lower limit. A reset pin cannot use this exception.
The final requirements remain 0.300 ns of hold and 0.500 ns of setup.

## Did the rule checker finish?

Use the directory that contains the numbered steps and the final
layout, for example `run="$work/runs/wokwi"`.

```sh
python3 experiments/design2/reserve/completion.py "$run"
```

A zero exit code from the flow can accompany an empty report. With
this kit and this SRAM we expect findings inside the macro. Require
the count, completion and save lines in order. Check that the log,
report, step and final count agree. Read the actual boxes against the
final DEF with the existing macro check. Any box outside the macro
or a finding on the stripe layer fails. The returned checksums tie the
evidence to this report and this DEF. The separate routing error count
must still be zero.

## Which pins set the margin?

Use the two `OpenROAD.STAPostPNR` directories from the same placement.
The first is the ordinary route. The second is the route with more
hold margin. Use a density that has a complete record in `combined`.

```sh
lab="$PWD/experiments/design2"
python3 -B "$lab/reserve/headroom.py" 47 "$ordinary" "$extra"
python3 -B "$lab/test_hold_paths.py"
```

The [reader](headroom.py) checks both netlist hashes, the corner
slacks, the starting reports and the exact delay selection. It reads
2,000 distinct endpoints per corner in each route. Counts use
the printed values and exclude an endpoint exactly on the stated
limit. The overall decision uses the full slack values from the
flow. `null` for the other route's slack means that the pin did
not appear among those 2,000. A missing delay means the selector
did not request one at that pin. A pair of values in `both_limits`
gives fast hold first and slow setup second, both in ns.

## Check the memory hold time

On the 48% placement, use the same timing directories as above.
Supply the unmodified fast model of the single-port 1024 by 16
memory. Only the installed model is read.

```sh
lib="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib"
python3 -B "$lab/reserve/address_hold.py" "$ordinary" "$extra" \
    "$lib/RM_IHPSG13_1P_1024x16_c2_bm_bist_fast_1p32V_m55C.lib"
python3 -B "$lab/test_address_hold.py"
```

The [calculation](address_hold.py) takes the two fast reports
identified in [paths-48.json](paths-48.json). It reads the address
pin that now has the least hold slack. For a rising address and a
rising clock the first axis of the hold table is clock transition
time. The second is address transition time. Interpolate on each
axis. The result must match the value in the report within
0.003 ps to allow for rounding. The script also checks the reported
arrival, required time and slack. It rejects a different clock pin,
falling data and extrapolation outside the table.
