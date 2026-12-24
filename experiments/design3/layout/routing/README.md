# E1 clock spacing at 49%

The [routing procedure](../README.md#global-routing-at-49) uses
the frozen E1 source, clock period 20.833333 ns, LibreLane
3.1.0.dev4 and its selected PDK `89d42ee6`. Only the 49% start
is under test. These local measurements cannot qualify a placement.

**Do not use Metal1 for general routing on this build.**
The [seven-sink pilot](e1-49-hosted-groups8-m1-s7.json) passed
the signal-only repair guard at all three corners. It reached
+0.027377 ns setup and +0.243365 ns hold after extraction.
The router found zero final markers. Magic then counted 233,706
Metal1 spacing errors across the die and LVS found 6,940 fewer
nets in the layout than in the reference. The
[parser stop](e1-49-hosted-groups8-m1-s7-errors.log) followed a
real discrepancy. This run fails both physical verification
and the required setup margin. The [next 49% pilot](https://github.com/Tor1121/mimic/actions/runs/51454922147)
retains seven
sinks and returns general routing to Metal2 through Metal4.

## What did the seven-sink pilot measure?

The [hosted run](https://github.com/Tor1121/mimic/actions/runs/51417143192/job/158876009531)
used the grouped E1 placement at 49%, clock spacing set to
`none` and all 50 global iterations. The router reproduced the
three local Metal3 counts of 1,227, 1,832 and 1,328. It took
201, 306 and 286 s. The front-to-back flow ran for 3 h 8 min
38 s through the failed Netgen step.

The [proposal](e1-49-hosted-groups8-m1-s7-repairs.json.gz)
contained **no clocks**. There were 106 in the previous grouped
run. The same signal guard now let 12 internal signal splits
and 60 changes of drive strength through. No hold split was
requested. This is a change in fanout at clock synthesis.
The check still rejects a clock even if it has a routed wire.

| Dev4 extraction | Corner | Setup ns | Hold ns | Setup skew ns | Hold skew ns |
| --- | --- | ---: | ---: | ---: | ---: |
| [Before repair](e1-49-hosted-groups8-m1-s7-trial-metrics.json.gz) | Slow | −3.354742 | +1.084217 | +1.217399 | −0.896638 |
| Before repair | Typical | +5.364102 | +0.543822 | +0.905708 | −0.741222 |
| Before repair | Fast | +5.989530 | +0.241165 | +0.733053 | −0.673147 |
| [After repair](e1-49-hosted-groups8-m1-s7-failure.json) | Slow | +0.027377 | +1.080184 | +1.218809 | −0.899420 |
| After repair | Typical | +5.839591 | +0.544096 | +0.905530 | −0.736708 |
| After repair | Fast | +5.991218 | +0.243365 | +0.732799 | −0.669114 |

The slow setup gain was 3.382120 ns. The remaining gap to
+0.50 ns was 0.472623 ns. In the [six path lists](e1-49-hosted-groups8-m1-s7-paths.json)
20 slow endpoints fell below +0.50 ns. Twelve start at
`u_core.u_crc.setb`, three each at machine 3 PC bit 2 and
machine 2 PC bit 0, and two at machine 1 PC bit 0.
The [worst path](e1-49-hosted-groups8-m1-s7-paths.zip) goes from
machine 3 PC bit 2 back to itself. Its seven delay gates
contribute 5.237567 ns of slow gate delay. The fast report
includes just six of the 38 delay gates on those 20 paths.
It has no path to the worst endpoint. Shortening a delay on
that evidence alone would risk a new hold violation. Sixteen
printed fast endpoints were below +0.30 ns and none below
+0.15 ns. Each report contains 1,000 clocked paths and 1,000
asynchronous paths. Counts are for printed paths only.

The 44,082 standard cells occupied 650,542 µm². Wires totalled
3,232,256 µm. Power was 7.031686 mW. Both post-stripe grid
counts were zero. The native IR step read the same state as
the timing output and found worst drops of 0.187 mV on VPWR
and 0.132 mV on VGND. The post-route antenna count was zero.

**Physical rejection.** The [unaltered reports](e1-49-hosted-groups8-m1-s7-failure.zip)
include the skew and slack reports, grid and IR logs, Magic
feedback and Netgen's malformed JSON alongside its text report.
The latter found 44,087 devices on each side and 37,076 layout
nets against 44,016 circuit nets. Pin matching failed. The
[JSON exception](e1-49-hosted-groups8-m1-s7-errors.log) occurred at
the unescaped backslash in the name `\VDD!`. No substitution
was made to get past this error.

The final DEF was absent. Writing a DEF from this run's
`before.odb` reproduced the pre-repair DEF digest. The exact
SRAM instance, orientation and all 22 stripes match the
[saved geometry](../feedback_cases/geometry.def). On that early
DEF, the original checker attributed 13 extraction entries to
nine stretches clear of real metal. Its separate [DRC check](e1-49-hosted-groups8-m1-s7-outside.log)
rejected 233,992 boxes outside the SRAM, all Metal1. The other
115,237 were inside the SRAM. The early DEF has a different
hash from the timing DEF and cannot certify the placement.
The [failure-only collector](../stopped_views.py) now saves
the timing DEF itself if a later step stops.

Use [route_failure.py](../route_failure.py) for the two original
reports and capture, and [path_window.py](../path_window.py) for
the six timing reports. The inputs and archive hashes are listed
in the failure record above. From the parent directory run
`python3 -B -m pytest -q check_failed_lvs.py check_path_window.py`
to check the retained evidence without downloading a layout.

### Where did the setup margin go?

The [paired pin list](e1-49-hosted-groups8-m1-s7-estimates.tsv)
uses the 20 receivers below +0.50 ns after repair. The estimates
come from the same build's saved global guides. Nineteen setup
paths kept the same starting register but only seven kept the same
sequence of cells. At `_51215_/D`, even the launch changed, from
machine 2 PC bit 1 to bit 0. Fifteen blank hold readings mean that
the final report did not list those pins.

The worst setup path at `_51370_/D` kept the same 53 outputs in
the same order. Four logic cells had increased drive. Machine 3
PC bit 2 launched and received both paths. The table separates
time in the cells, which depends on wire loading, from the
additional time along the connections to their input pins.

| Slow path, dev4 | [Guide estimate](e1-49-hosted-groups8-m1-s7-slow-estimate.log.gz) ns | [After routing, repair and extraction](e1-49-hosted-groups8-m1-s7-paths.zip) ns | Change ns |
| --- | ---: | ---: | ---: |
| Launch register clock to Q | 0.329800 | 0.373607 | +0.043807 |
| 34 logic gates | 9.369531 | 10.584690 | +1.215159 |
| 11 buffers | 3.241423 | 3.952990 | +0.711567 |
| 7 delay gates | 5.022589 | 5.237567 | +0.214978 |
| Connections to inputs | 0.111042 | 0.219762 | +0.108720 |
| Total data path | 18.074384 | 20.368620 | +2.294236 |
| Time available | 20.395560 | 20.395997 | +0.000437 |
| **Setup slack** | **+2.321176** | **+0.027377** | **−2.293799** |

Totals use the time stamps. Rounded arc delays can differ by a
few femtoseconds. The logic and buffer times rose by 1.926726 ns
together. For example the reported load on `wire15843/X` rose
from 0.036633 to 0.076520 pF. Its delay rose by 0.136185 ns.
These changes include all intervening steps. This comparison
cannot isolate the contribution of each step.

The [fast query](e1-49-hosted-groups8-m1-s7-fast-estimate.log.gz)
also follows the fastest estimated path through each of the 38 delay
gates. Four of those slacks minus just the gate's own delay fall
below +0.15 ns. In the six gates present in printed extracted hold
paths, the same subtraction leaves +0.085937 ns for `hold21189`
and +0.124543 ns for `hold20812`. On the latter gate the fastest
estimated path ends at a different register from the extracted
path we can see. No cell was removed. Loading and routing would
change after removal.

[Repeat both queries](../delay_paths.py) inside dev4 with the same
`reference` and `seven` directories as the [earlier estimates](#do-other-electrical-limits-put-a-clock-in-the-list).
Each query also has to reproduce all 15 original reports byte for byte.
Run from the parent directory with new output paths.

```sh
for corner in slow fast; do
  python3 -B delay_paths.py "$corner" "$out/$corner" "$out/$corner.log.gz" --measure "$reference" "$seven"
done
python3 -B -m pytest -q check_delay_paths.py
```

### Can an earlier setup target help?

On the [saved global guides](e1-49-hosted-groups8-m1-s7-views.json)
all 20 register inputs that would later miss +0.50 ns had setup
estimates between +1.266200 and +2.632444 ns. None was below the
existing +1.20 ns target. Raising the internal target to +3.20 ns
put all 20 and 35 other inputs in scope. The 48 MHz clock, three
libraries at each corner and +0.25 ns hold target stayed fixed.

| Same dev4 guides, 49% | Estimated setup ns | Estimated hold ns | Hold < +0.30 ns | Added cells | Added cell area µm² |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Saved state](e1-49-hosted-groups8-m1-s7-budget-count.log.gz) | +1.266200 | +0.134084 | 459 | 0 | 0 |
| [Second pass at +1.20 ns](e1-49-hosted-groups8-m1-s7-budget-1.2.log.gz) | +1.266200 | +0.250013 | 301 | 49 | 800.1504 |
| [Second pass at +3.20 ns](e1-49-hosted-groups8-m1-s7-budget-3.2.log.gz) | +3.251131 | +0.250013 | 304 | 67 | 1,083.1968 |

Each second pass starts in a new process from the same output of
`OpenROAD.ResizerTimingPostGRT`. Both rerun the native setup and
hold commands in memory. The complete initial measurements were
identical. Both added 49 delay cells. Both left one fanout
violation and zero capacitance or slew violations. The +3.20 ns
case improved setup on all 20 pins by +0.953911 to +2.051305 ns.
Eight lost some hold slack, at most 0.065564 ns. Each direction
has 2,000 clocked and 2,000 asynchronous endpoints in this query.
All 4,000 shared values from the two earlier single-corner
reports agree to six decimal places.

**Cost of the higher target.** The log reports 44 resize operations,
18 inserted buffers and 12 pin swaps. The final counts show 18 extra
buffers and a net shift of 26 logic cells to the next higher drive.
The added widths are 90 and 66 placement sites respectively, or
283.0464 µm² total beyond the control. The two processes used 57.159
and 125.958 CPU seconds. This exercise has no legalization, rerouting
or extraction. It does not establish timing on standard layers,
or that a higher target will work before the first route is complete.

For a repeat, use the same dev4 image and PDK. Run from here with
`step` set to the saved timing resizer directory. The [probe](budget.py)
compares all five design-view hashes and the native commands.
The standard cell widths come from [the checked LEF](repair_cells.py).
Run the tests without a build or tool installation.

```sh
for goal in count 1.2 3.2; do
  python3 -B budget.py "$step" "$goal" "$out/case-$goal" "$out/$goal.log.gz" --measure
done
python3 -B -m pytest -q ../check_budget.py
```

### How expensive is the preferred hold margin?

The [two trials](e1-49-hosted-groups8-m1-s7-hold.json) start again
from the same guides, after the original timing resizer has run.
The database is read-only. Each process requests +3.20 ns of setup
margin. The first reproduces the archived output above, including the
full SHA-256 of the two timing windows. The second changes only
the hold target.

| Requested hold | Estimated setup ns | Estimated hold ns | Below +0.30 ns out of 4,000 | New delay cells | Added area µm² |
| ---: | ---: | ---: | ---: | ---: | ---: |
| +0.25 ns | +3.251131 | +0.250013 | 304 | 49 | 1,083.1968 |
| +0.35 ns | +3.252955 | +0.350066 | 0 | 548 | 9,231.6672 |

An extra 499 delay cells occupy 8,148.4704 µm². Both cases retain
one fanout violation. There were no slew or capacitance violations.
These are estimates on the rejected Metal1 placement. Neither case
places the extra cells or routes wires to them. Only a fresh route
on the legal layers can establish how much margin survives.

[Repeat the readback](../guide_margin.sh) with the pinned support
tools in `tools3` and a fresh working directory. It downloads the
[three verified inputs](e1-49-hosted-groups8-m1-s7-guides.json).
The dev4 image has no network and can write only the new results
on the host. It uses the original resizer commands and libraries.
The [two-window check](../check_saved_margin.py) runs offline.

```sh
bash "$lab/layout/guide_margin.sh" "$lab/layout/routing/e1-49-hosted-groups8-m1-s7-guides.json"
python3 -B -m pytest -q "$lab/layout/check_guide_margin.py" "$lab/layout/check_saved_margin.py"
```

## First global route

| Clock rule | Iterations per sequence | Router | Whole step | CPU | Metal3 overflow | Total overflow |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [none](e1-49-ndr-none.json) | 50 | 6 min 38 s | 402.432 s | 456.918 s | 31,341 | 32,291 |
| [half](e1-49-iters5.json) | 5 | 11 min 6 s | 671.164 s | 537.040 s | 34,688 | 35,210 |
| [half](e1-49-iters10.json) | 10 | 32 min 32 s | 1,957.032 s | 1,601.519 s | 31,007 | 31,384 |
| [half · default](e1-49-original.json) | 50 | 3 h 59 min 39 s | 14,386.290 s | 14,209.150 s | 32,109 | 32,453 |

The [default local route](e1-49-original.log.gz) took 36.1 times
as long as ordinary spacing on the same placement. CPU time for
the whole step was 31.1 times as high. Both ran on shared CPUs.
Ordinary spacing reduced Metal3 overflow by 768 and total
overflow by 162. Estimated wire **increased** by 520,653 µm,
or 11.1%, from 4,711,039 µm. The default reproduced the
hosted default's layer tables, 43,889 routed nets, wire length,
visible iteration sequence and ordered list of 57 warnings.
Only router time differed in the readback, 14,379 s locally
and 10,607 s hosted. The [local tail](e1-49-original-tail.log.gz)
shows 58 min 14 s from the first clock reduction after the
message limit through the final congestion warning.

The [router log](e1-49-ndr-none.log.gz) shows one sequence with
no spacing relaxations. It routed 43,889 nets over 5,231,692 µm.
Metal3 demand was 246,180 against 242,921 units of capacity.
Local excess demand can be much larger than the difference of
those two numbers because spare tracks elsewhere do not help
the overflowing regions. Metal2 and Metal4 contributed 311
and 639 respectively. The [5-iteration run](e1-49-iters5.log.gz)
completed 24 sequences of four iterations and one of five.
It used 435,895 µm less wire but had 3,347 more units of
Metal3 overflow. The [10-iteration trial](e1-49-iters10.log.gz)
ran 25 sequences of nine iterations and one of ten. It took
25 min 54 s longer in the router than ordinary spacing, with 334
less Metal3 overflow and 675,072 µm less estimated wire. It
has the lowest Metal3 overflow of these four. Ordinary spacing
has the smallest CPU cost and is first for the whole flow.

The shorter caps and the default ran concurrently
with each other and the remainder of the first flow on four
CPUs. Use a whole hosted run for the six-hour decision.

These figures describe the first pass. The timing repair runs
global routing twice more. Clock skew, setup and hold comparisons
require detailed routing and RC extraction.

## What changed in the first antenna repair?

The first three rows share a placement, netlist and clock tree.
The fourth uses the grouped placement with Metal1 enabled at
global routing. The fifth uses it throughout. The [first four logs](e1-49-global-antennas.json.gz)
and the [fifth](e1-49-groups8-m1-antenna.json.gz) cover antenna
repair after the first global route at 49% on dev4.

| Route | Violating nets | Violating pins | Jumpers | Diodes | Diode area µm² | Recheck nets / pins |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Default | 127 | 132 | 28 | 144 | 783.821 | 0 / 0 |
| Ordinary | 66 | 67 | 21 | 61 | 332.035 | 0 / 0 |
| Half, 10 iterations | 105 | 107 | 24 | 108 | 587.866 | 0 / 0 |
| Grouped input, Metal1 guides | 82 | 82 | 34 | 90 | 489.888 | 0 / 0 |
| Grouped input, Metal1 throughout | 71 | 73 | 22 | 78 | 424.570 | 0 / 0 |

Ordinary spacing saved 83 diodes and 451.786 µm² against
the default here. The tests for [the first four runs](../check_global_antennas.py)
and [the fifth](../check_native_antenna.py) check the input hashes, both antenna reports and the
individual repair rounds. Detailed routing can change the
antenna ratios. Signoff still requires its own checks.

## Timing repair and the guide step

The ordinary trial made three complete calls to the router.
The middle call estimates the delays for resizing. The last
rebuilds the guides after timing repair. These times overlap
with the step wall times. Add the three router times only once.

| Ordinary spacing at 49% | Router | Metal3 overflow | All layers | Routed nets |
| --- | ---: | ---: | ---: | ---: |
| First global route | 398 s | 31,341 | 32,291 | 43,889 |
| [Before resizing](e1-49-ndr-none-repair.json) | 694 s | 33,661 | 34,670 | 43,889 |
| [After resizing](e1-49-ndr-none-repair.log.gz) | 491 s | 32,151 | 33,084 | 44,189 |

The three calls took 26 min 23 s in total. The setup resizer
reported +1.078 ns against its internal 1.20 ns target. The
hold resizer reported +0.250 ns. Both are estimates before
detailed routing. During the last call the estimator reached
the warning limit for missing routes. [Checked the 334 pins](e1-49-ndr-none-guides.json)
named on 157 nets. All have a global guide with positive-area
overlap on the pin's own Metal1 shape. That check cannot
establish a final connection. A separate [reader](../connections.py)
compares the final DEF and SPEF pin sets on **every** signal and
clock net except the disconnected `ena` input. It follows only
resistors in the extracted network to check continuity, including
on nets beyond the warning limit. LVS remains required.

| Default spacing at 49% | Router | Metal3 overflow | All layers | Routed nets |
| --- | ---: | ---: | ---: | ---: |
| [First global route](e1-49-original.json) | 14,379 s | 32,109 | 32,453 | 43,889 |
| [Before resizing](e1-49-original-repair.json) | 24,841 s | 34,996 | 35,373 | 43,889 |
| [After resizing](e1-49-original-repair.log.gz) | 15,540 s | 32,251 | 32,628 | 43,985 |

The default took **15 h 12 min 40 s** for the same three
calls. Both later calls relaxed 58 clock rules. The two
lists share 56 names. The message cap hid the iteration
starts after the first 1,000 in that process. The last
call has zero **printed** starts. Its duration and overflow
are in the log. Setup repair reached +1.208 ns internally.
Hold repair stopped at +0.244 ns against its +0.250 ns
target with `[WARNING RSZ-0064] Unable to repair all hold checks within margin.`
The [334 pins on 157 nets](e1-49-original-guides.json) in
the capped warning log all had positive Metal1 overlap
with their guides. All [598 clock nets](e1-49-original-resized-clocks.json.gz)
kept their sinks. The guide count rose from 13,446 to 13,506
intervals. No detailed wires enter these measurements.

The third calls differ by only **100** in Metal3 overflow.
The [default](e1-49-original-resized-metal3.json.gz) and
[ordinary](e1-49-ndr-none-resized-metal3.json.gz) maps show
why this total is a poor guide to where routing gets hard.
Of 23,422 cells, 9,301 changed their stored excess. Of the
10,035 above capacity on both maps, **none** needed eight
extra tracks on both. Nine cells on the default map needed
at least eight, against 91 on ordinary spacing. For at
least ten, the counts were two and 32. The [comparison](../check_default_resized.py)
ties both maps to the same placement and separate routing
databases. These are the maps after resizing, before the
custom step that moves guides away from the SRAM.

The ten-iteration cap changes the work **per attempt**.
The router can relax more clock rules and start another
attempt. With the half-spacing option, the two calls inside
timing repair used 226 extra iterations each. They relaxed
56 and 55 clock rules.

| Half spacing at 49%, cap 10 | Router | Metal3 overflow | All layers | Routed nets |
| --- | ---: | ---: | ---: | ---: |
| [First global route](e1-49-iters10.json) | 1,952 s | 31,007 | 31,384 | 43,889 |
| [Before resizing](e1-49-iters10-repair.json) | 15,916 s | 33,897 | 34,333 | 43,889 |
| [After resizing](e1-49-iters10-repair.log.gz) | 7,039 s | 31,463 | 31,879 | 44,031 |

Together these calls took 6 h 55 min 7 s here. The timing
repair step alone used 23,487.361 s of wall time and
7,334.029 s of CPU time. This local trial had lower CPU
priority. Its elapsed time cannot predict hosted runtime.
The [cell lists](e1-49-iters10-repair-cells.json.gz) show
133 added delays, nine other buffers and 20 drive changes,
+2,311.5456 µm². The hold insertion counter reported zero.
The [334 named pins](e1-49-iters10-guides.json) on 157 nets
all had a positive Metal1 guide overlap. Of the [598 clock
nets](e1-49-iters10-resized-clocks.json.gz), all retained their
sinks. Total guide intervals fell from 13,302 to 13,165.
The [last Metal3 grid](e1-49-iters10-resized-metal3.json.gz)
had one cell at eight extra tracks. The first had none.
This run stopped as planned before detailed routing.

On the ordinary trial the custom SRAM guide step stopped at
the [old OpenDB lookup](e1-49-avoid-error.log).
The staged dev4 copy now obtains the same technology object from
`block.getTech()`. The chip, the tests, the planner algorithm,
the obstruction rules and the stripe step are unchanged. The
local continuation used the exact state that entered the failed
step. The original planner with access to its database, the new
lookup and the actual resumed step all produced the [same output
bytes](e1-49-avoid.json). Two nets had 14 boxes replaced with
14. One short link moved to a horizontal track.

To repeat that comparison, set `ORIGINAL_PLANNER` and
`ADAPTED_PLANNER` to the two planner files and `GUIDE_STEP`
to the `guides` directory under the repair step. Set
`ROUTE_ODB` to the post-global-routing resizer output next to
its log. The separate pin check reads that database before the
SRAM detour. Use the dev4 image for the first two commands.

```sh
openroad -no_init -no_splash -exit -python ../guide_api_read.py
openroad -no_init -no_splash -exit -python ../pin_guides.py
python3 -B ../connections.py "$work/chip/runs/ndr-none-post"
```

## What did the timing resizer add?

Compare the input and output of `OpenROAD.ResizerTimingPostGRT`
at 49% on dev4. Count each new instance and each retained
instance whose cell type changed. Both counts exclude the
earlier antenna repair. The area change is for standard cells.

| Route | Hold count in log | Delay cells added | Other cells added | Retained cells resized | Added area µm² |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Default](e1-49-original-repair-cells.json.gz) | 0 | 82 | 14 | 33 | 1,567.6416 |
| [Half, cap 10](e1-49-iters10-repair-cells.json.gz) | 0 | 133 | 9 | 20 | 2,311.5456 |
| [Ordinary](e1-49-ndr-none-repair-cells.json.gz) | 2 | 287 | 13 | 26 | 4,886.1792 |
| [Grouped, Metal1 at routing](e1-49-groups-floor-repair-cells.json.gz) | 18 | 336 | 0 | 1 | 5,494.0032 |

The [hold repair code](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/rsz/src/RepairHold.cc#L641-L659)
can set its counter back to zero when it rolls back a single
trial change. The [log and metric](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/rsz/src/RepairHold.cc#L453-L470)
both read this counter. In the ordinary run the DEF count
rose from 44,002 to 44,302. The input DEF already included 61
antenna cells. The Verilog at the input came from before
antenna insertion. At the output all instance names and types
agree between DEF and Verilog. The 287 new delay cells added
4,686.5952 µm². Thirteen buffers added 94.3488 µm². Changes
in drive strength added 105.2352 µm². This is an intermediate
measurement before either detailed route.

The default DEF count rose from 44,085 to 44,181 with 144
antenna cells already present. The 82 new delays and 14 other
buffers account for all 96 new cells. The net growth in drive
strength adds 66 more sites. The setup resizer logged 39
resizes. Comparing the complete input and output identifies
33 retained instances with different masters. No flip-flop
changed strength in that run.

For the grouped control the same comparison gave 336 delay
cells and one three-input NOR gate that grew by four sites.
The count rose from 43,835 to 44,171 with 90 antenna cells
already present. The measured growth was 607.8240 µm² larger
than in the ordinary run despite the smaller output count.

[Recompute](repair_cells.py) with the directory containing the
fourth step of the continuation and the dev4 standard cell LEF.
Each site is 0.48 × 3.78 µm. The [tests](../check_repair_cells.py)
check each area sum and the hashes against the two adjacent
stages. The rounded total instance areas can differ by up to
1 µm² from the difference of the exact sums.

```sh
python3 -B repair_cells.py "$work/chip/runs/ndr-none-post" ndr-none \
    "$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef" \
    "$new_output.json.gz"
```

## A control before detailed routing

These estimates are from the typical corner at 1.20 V and
25 °C. There is no SPEF at these steps. They cannot establish
the timing margins, the effect of clock spacing on the routed
chip or a submission result. The clock reports include
uncertainty and clock reconvergence pessimism removal (CRPR).

| Local dev4 at 49%, typical estimates | Setup ns | Hold ns | Setup skew ns | Hold skew ns |
| --- | ---: | ---: | ---: | ---: |
| [Default before global routing](e1-49-original-after-cts.json) | +5.511657 | +0.562118 | +0.717237 | −0.486071 |
| [Ordinary before global routing](e1-49-ndr-none-after-cts.json) | +5.511657 | +0.562118 | +0.717237 | −0.486071 |
| [Default after global routing and repair](e1-49-original-after-global.json) | +5.695819 | +0.408945 | +0.795693 | −0.779174 |
| [Ordinary after global routing and repair](e1-49-ndr-none-after-global.json) | +5.895324 | +0.437723 | +0.827083 | −0.893729 |

Before routing, the two clock rules produced byte-identical
slack and skew reports. The estimate after ordinary routing
has a different limiting hold pair. Its source is the SRAM
clock pin. The source-minus-target latency is −0.564751 ns
before adding −0.250000 ns uncertainty and −0.078977 ns CRPR.
The [test](../check_estimates.py) ties the reports back to
the corresponding ODB, netlist and SDC and verifies that
the three-corner comparison rejects these measurements.

Ordinary minus default after global repair, before detailed
routing, is +0.199505 ns setup, +0.028778 ns hold, +0.031390 ns
setup skew and −0.114555 ns hold skew. These are differences
of the unrounded typical estimates. The setup skew changed
source clock pin. The hold skew changed target clock pin.
Comparing the same endpoints alone would miss both changes.

Read the reports made by the step itself. Its cumulative
`state_out.json` can also contain slow and fast corner metrics
inherited from **before** placement. The extracted comparison
uses the reports that follow RC extraction for each corner.

### What can the placement tell us about timing?

These are **estimates before the first global route** with
ordinary spacing at 49% on dev4, typical corner only.
Each row uses its own placement after the post-CTS repair.
The clock uncertainties are the same as in the control.

| Placement | Setup ns | Hold ns | Setup skew ns | Hold skew ns |
| --- | ---: | ---: | ---: | ---: |
| [Original](e1-49-ndr-none-after-cts.json) | +5.511657 | +0.562118 | +0.717237 | −0.486071 |
| [257-pin cutoff](e1-49-init257-after-cts.json) | +5.629044 | +0.569774 | +0.713569 | −0.495282 |
| [Metal1 available](e1-49-signal-m1-after-cts.json) | +5.444855 | +0.573421 | +0.701609 | −0.478063 |
| [Eight groups](e1-49-groups8-after-cts.json) | +5.539153 | +0.566502 | +0.707094 | −0.485514 |
| [Strips by area](e1-49-strips8-after-cts.json) | +5.552432 | +0.568118 | +0.706146 | −0.481079 |
| [Eight groups with Metal1](e1-49-groups8-m1-after-cts.json) | +5.528406 | +0.565843 | +0.687315 | −0.483156 |

The [readback](../check_placement_estimates.py) recovers all
24 entries from the original report texts. Estimated hold
slack differs by just 0.011303 ns between the highest and
lowest values. The original placement alone moved by
0.124395 ns after global routing. Keep the choice open
until detailed routes and the extracted clocks are available.

## Inside the first detailed route

The [default spacing control](e1-49-original-probe0.log.gz)
needed 1 h 00 min 09 s for iteration 0, using 2 h 55 min 54 s
of CPU time. Its 67,638 initial markers included 45,099 on
Metal2 and 20,967 on Metal3. The total was 731 lower than with
ordinary spacing but the short count was 347 higher, at
42,415. These counts come after the iteration's connection
check. Neither control was close to a clean detailed route
at this point. Both still had the full 60-iteration budget.

The ordinary [local log excerpt](e1-49-ndr-none-probe50.log.gz)
is from the first invocation of the repair probe. The first
three steps in the [router strategy](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/drt/src/dr/FlexDR.cpp#L1570-L1581)
request a full rip-up. Iteration 3 starts targeted repairs.
The [strategy at iteration 17](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/drt/src/dr/FlexDR.cpp#L1590-L1596)
uses `RipUpMode::ALL` again. The marker total rose from
957 to 2,749 in that iteration. A falling trend cannot
give a reliable time to completion.
Count the marker summary after each iteration, including
rechecks. The progress line at 100% precedes a connectivity
check and can have a different number.

| Iteration | Wall time | CPU time | Metal2 | Metal3 | Other layers | Total markers |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 48 min 55 s | 2 h 24 min 23 s | 43,237 | 22,367 | 2,765 | 68,369 |
| 1 | 42 min 01 s | 1 h 59 min 37 s | 29,730 | 8,690 | 794 | 39,214 |
| 2 | 42 min 57 s | 2 h 01 min 58 s | 27,625 | 8,203 | 830 | 36,658 |
| 3 | 47 min 33 s | 2 h 00 min 47 s | 10,089 | 3,453 | 538 | 14,080 |
| 4 | 30 min 57 s | 1 h 11 min 33 s | 5,756 | 2,117 | 368 | 8,241 |
| 5 | 30 min 07 s | 1 h 02 min 37 s | 4,418 | 1,448 | 234 | 6,100 |
| 6 | 28 min 14 s | 59 min 52 s | 3,741 | 1,219 | 235 | 5,195 |
| 7 | 29 min 53 s | 1 h 00 min 24 s | 3,182 | 1,127 | 191 | 4,500 |
| 8 | 24 min 57 s | 52 min 40 s | 2,988 | 1,007 | 166 | 4,161 |
| 9 | 27 min 04 s | 54 min 34 s | 2,730 | 828 | 142 | 3,700 |
| 10 | 16 min 20 s | 33 min 13 s | 1,936 | 556 | 141 | 2,633 |
| 11 | 12 min 41 s | 25 min 56 s | 1,563 | 419 | 122 | 2,104 |
| 12 | 13 min 04 s | 23 min 58 s | 1,296 | 328 | 98 | 1,722 |
| 13 | 12 min 42 s | 24 min 53 s | 1,099 | 351 | 80 | 1,530 |
| 14 | 13 min 50 s | 21 min 32 s | 947 | 285 | 50 | 1,282 |
| 15 | 14 min 40 s | 24 min 27 s | 840 | 216 | 41 | 1,097 |
| 16 | 11 min 08 s | 22 min 05 s | 755 | 169 | 33 | 957 |
| 17 | 32 min 21 s | 1 h 07 min 45 s | 1,781 | 789 | 179 | 2,749 |
| 18 | 14 min 30 s | 21 min 24 s | 1,070 | 252 | 55 | 1,377 |
| 19 | 7 min 09 s | 13 min 08 s | 809 | 192 | 48 | 1,049 |
| 20 | 6 min 08 s | 11 min 46 s | 601 | 132 | 34 | 767 |
| 21 | 5 min 48 s | 10 min 38 s | 468 | 83 | 22 | 573 |
| 22 | 6 min 57 s | 10 min 11 s | 357 | 41 | 16 | 414 |
| 23 | 24 min 36 s | 39 min 07 s | 352 | 41 | 15 | 408 |
| 24 | 5 min 31 s | 7 min 19 s | 296 | 19 | 11 | 326 |
| 25 | 9 min 16 s | 16 min 20 s | 480 | 200 | 16 | 696 |
| 26 | 9 min 26 s | 12 min 51 s | 445 | 125 | 24 | 594 |
| 27 | 5 min 47 s | 7 min 51 s | 372 | 68 | 22 | 462 |
| 28 | 5 min 56 s | 8 min 23 s | 266 | 88 | 20 | 374 |
| 29 | 4 min 19 s | 6 min 45 s | 238 | 82 | 13 | 333 |
| 30 | 16 min 06 s | 24 min 40 s | 237 | 82 | 13 | 332 |
| 31 | 5 min 57 s | 7 min 28 s | 267 | 38 | 15 | 320 |
| 32 | 5 min 04 s | 7 min 34 s | 275 | 37 | 5 | 317 |
| 33 | 2 min 42 s | 5 min 42 s | 389 | 168 | 11 | 568 |
| 34 | 8 min 18 s | 10 min 46 s | 353 | 81 | 8 | 442 |
| 35 | 4 min 02 s | 5 min 37 s | 259 | 88 | 8 | 355 |
| 36 | 5 min 34 s | 7 min 55 s | 252 | 84 | 2 | 338 |
| 37 | 11 min 18 s | 22 min 13 s | 252 | 84 | 2 | 338 |
| 38 | 5 min 49 s | 8 min 49 s | 235 | 92 | 1 | 328 |
| 39 | 5 min 33 s | 8 min 12 s | 195 | 23 | 7 | 225 |
| 40 | 6 min 05 s | 9 min 13 s | 192 | 24 | 7 | 223 |
| 41 | 3 min 24 s | 6 min 49 s | 192 | 24 | 7 | 223 |
| 42 | 16 min 50 s | 20 min 47 s | 183 | 24 | 7 | 214 |
| 43 | 11 min 27 s | 16 min 02 s | 180 | 24 | 7 | 211 |
| 44 | 33 min 14 s | 1 h 15 min 40 s | 180 | 24 | 7 | 211 |
| 45 | 14 min 19 s | 22 min 28 s | 160 | 20 | 8 | 188 |
| 46 | 9 min 44 s | 18 min 32 s | 154 | 19 | 8 | 181 |
| 47 | 17 min 25 s | 26 min 10 s | 146 | 16 | 8 | 170 |
| 48 | 12 min 02 s | 18 min 57 s | 137 | 16 | 8 | 161 |
| 49 | 2 min 23 s | 5 min 57 s | 137 | 16 | 8 | 161 |
| 50 | 45 min 42 s | 1 h 09 min 12 s | 134 | 16 | 8 | 158 |

These 51 iterations took 13 h 47 min 45 s of wall
time and 27 h 56 min 40 s of CPU. Iteration 50 ended with
50 spacing markers and 108 shorts. The repair probe has
to finish before the main flow can run its own detailed route.

The [reader](iterations.py) sums each table twice, by category
and by layer. It keeps the probe, the final detailed route and
any antenna reroutes separate. It reports an open iteration
without guessing its count or its duration. Even an iteration
with zero markers cannot certify the layout.

```sh
python3 -B iterations.py e1-49-ndr-none-probe50.log.gz --all
python3 -B iterations.py "$work/chip/runs/ndr-none-post.log"
```

For a stopped hosted build, [save_markers.py](save_markers.py)
copies any remaining periodic DRT reports into
`periodic-markers.tar.gz` inside the diagnostic archive.
It uses the same build image with a read-only mount. The
[router](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/drt/src/dr/FlexDR.cpp#L694-L702)
writes a file with a suffix such as `.drc-5.rpt` on positive
multiples of the configured interval. Each index entry gives
the relative source, iteration, byte length and SHA-256.
Keep the provisional and outer reports separate, including
any antenna reroutes. A stop can leave the last file incomplete.
An empty index means no reports remained. Always use the
completed iteration tables in the logs for marker totals.

### A measurement before antenna rerouting

The first call to detailed routing can take hours on the two
original-layer controls. LibreLane 3.1.0.dev4 writes the
database and marker report to `drt-run-0` before checking the
antennas and starting any further passes. It can then run
six antenna repairs. The temporary directory closes at the
end of the custom step.

The [observer](../probe_first.py) opens that first database
only after the router closes it for writing. It preserves the
native DRC file, the inputs, the command and the configuration.
It writes into a new directory beside the run. The live
router keeps its full budget and every check.

Run the observer inside the dev4 container in a separate
terminal while iteration zero or a later iteration of the
first pass is running. Use the same mounted paths for the
[independent extraction](../probe_first_sta.py). The output
directory must be new, outside the original runs. For the
other half of the comparison change `ndr-none` to `original`.

```sh
post="$work/chip/runs/ndr-none-post"
python3 -B probe_first.py "$post/06-project-repairrouting"
python3 -B probe_first_sta.py "$post.first" "$out/ndr-none"
python3 -B clock_first.py "$work" "$out/ndr-none" --default "$out/original"
python3 -B -m pytest -q check_first_sta.py check_probe_first.py
```

The [readback](../export_first.tcl) requires detailed signal
and clock wires. It exports the database with the native
view writer. The remaining eight steps of the extraction
probe use their own input and output states, including an
antenna count, connectivity and wire reports, fill, RCX and
timing at all three corners. The [comparison](../clock_first.py)
checks the independent marker counts by type and layer,
the source and placement, the timing reports and both
signed skews. A pair must be at the same stage. A run
with shorts cannot demonstrate working silicon. This
diagnostic cannot enter the submission decision.

## Input to both clock trees

The [synthesis report](e1-49-synthesis.rpt.gz) contains 31,553
instances including the SRAM. Standard cells occupy 482,798.61 µm²
before placement. The mapped state uses 2,779 flip-flops, 2,963
latches and 40 clock gates. The synthesis report and netlist both
matched an interrupted run on a previous machine byte for byte.
The fresh placement completed all 36 enabled steps before clock
synthesis, from 05:48:12 to 05:53:48 UTC on December 23.

| Boundary | VPWR | VGND | Result |
| --- | ---: | ---: | --- |
| [Initial grid](e1-49-generate-pdn.log.gz) before modifying the stripes | 524,247 | 514,798 | PSM-0069 on both rails |
| [ExtendPowerStripes](e1-49-stripes.txt) | 11 new stripes | 11 new stripes | Six original stripes replaced per rail |
| [Mimic.CheckPowerGrid](e1-49-grid.txt) immediately after the changes | 0 | 0 | Both connected, empty error reports |
| Checker.PowerGridViolations after global placement | 0 | 0 | Passed |

Numbers in the grid rows are tool counts at each step. The
initial grid is missing the macro connections. The checker
reads the database after the stripe extension and runs a new
analysis on the unmodified SRAM LEF. The final extraction must
still pass the checks on the feedback from that same route.

The inputs to clock synthesis were as follows.

| Input | SHA-256 |
| --- | --- |
| Staged netlist after synthesis | `8eb6d66f7e3e765f9fe63b8c039b4e67414367eec6b87338d8e0c76f71f1e1c0` |
| Database after detailed placement | `81a7244d6dd2d0bee93e124d7af68e6450fdf7217262f591575c651dc1b6d53a` |
| Netlist after detailed placement | `6aeffa10c24de661d84a3bcf49f853e68b0dfb9c33d2b05f5c94ca02595b06b8` |
| Timing constraints | `781bcc6bba3dfb6f4fc1051bdbfe08c7b087d30885a89bd06229ff56e3ae5af6` |

## What changed on the clock nets?

The [two placements](e1-49-spacing.json) have 39,178 instances
after clock synthesis and 43,941 at the input to global routing.
At **both** boundaries the netlists and timing constraints match
byte for byte. There are 598 nets marked `USE CLOCK`. Under
`half`, 91 of them carry one of 42 nondefault rules. Each rule
specifies a 200 nm wire width and 420 nm spacing on Metal3.
Removing exactly those rule definitions and assignments from a
copy of the DEF leaves the ordinary DEF byte for byte, including
every component position and clock connection. No layout input
was edited. The three half-tree runs share a complete state file
including the same database and metrics.

Run [spacing.py](../spacing.py) after all four local trials
have entered global routing. It reads both real clock commands
and compares the DEF bytes without normalizing whitespace.

```sh
python3 -B spacing.py "$work" | cmp - routing/e1-49-spacing.json
python3 -B spacing.py "$work" --route iters5 | cmp - routing/e1-49-iters5-rules.json
python3 -B -m pytest -q check_spacing.py
```

## What did the router relax?

The [router](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/fastroute/src/FastRoute.cpp#L1863-L1900)
issues `GRT-0273` when it reduces a net's edge cost to one.
The [loop](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/fastroute/src/FastRoute.cpp#L1714-L1756)
can restart from iteration one after that. Look at the output
DEF to find which rules were actually kept.

| Rule | Iterations per sequence | Assigned at entry | Costs reduced | Assigned at exit |
| --- | ---: | ---: | ---: | ---: |
| [none](e1-49-ndr-none-rules.json) | 50 | 0 | 0 | 0 |
| [half](e1-49-iters5-rules.json) | 5 | 91 | 56 | 91 |
| [half](e1-49-iters10-rules.json) | 10 | 91 | 56 | 91 |
| [half · default](e1-49-original-rules.json) | 50 | 91 | 57 | 91 |

All 56 nets in each warning list still carried the same rule at
the output of the first global route. The two lists share 55
nets. The last difference is between the SM1 FIFO clocks for
words 1 and 2. The default warning list is the union of both.
It kept all 57 affected assignments too. The assignment by itself
cannot establish the spacing achieved during detailed routing.

## How far do the clock guides run?

Match all 598 clock nets on the identical placement. For
each net sum the grid intervals along its guides, including
overlaps. A box across three cells contributes two intervals,
a via in one cell contributes none. Compare the
[default guides](e1-49-original-clock-guides.json.gz) with
[ordinary spacing](e1-49-ndr-none-clock-guides.json.gz)
at the end of the first global route on dev4.

| Clock nets by default cost | Nets | Default intervals | Ordinary intervals | Shorter | Equal | Longer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reduced | 57 | 2,655 | 2,911 | 15 | 13 | 29 |
| Kept higher | 34 | 407 | 384 | 5 | 27 | 2 |
| No rule assigned | 507 | 10,384 | 10,722 | 129 | 205 | 173 |
| All | 598 | 13,446 | 14,017 | 149 | 245 | 204 |

Ordinary spacing increased the interval total by 4.25%.
Metal2 fell by 391, Metal3 grew by 59, and Metal4 grew by
903. No interval ran along Metal1. Only 121 clocks kept
exactly the same boxes, allowing for reordering. The last
branch feeding the SRAM had two intervals on Metal2 and
eight on Metal3 in both runs. Its vertical turn moved
14.4 µm to the left. Neither the count nor the location
establishes clock delay or skew.

On the same placement, a [five-iteration cap](e1-49-iters5-clock-guides.json.gz)
cut 35 intervals from the default. The [ten-iteration cap](e1-49-iters10-clock-guides.json.gz)
cut 144, with 204 fewer on Metal4. Metal1 spans were zero in
all four runs. Equal below requires the same count on every
layer of that net. A clock can keep its total while changing
layers. Shorter and longer compare the totals only.

| First global route | Metal2 | Metal3 | Metal4 | Total | Equal by layer | Shorter | Longer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Default | 6,426 | 6,047 | 973 | 13,446 | 598 | 0 | 0 |
| Ordinary | 6,035 | 6,106 | 1,876 | 14,017 | 221 | 149 | 204 |
| Half, 5 iterations | 6,369 | 6,049 | 993 | 13,411 | 254 | 158 | 167 |
| Half, 10 iterations | 6,468 | 6,065 | 769 | 13,302 | 280 | 175 | 127 |

[Recount](clock_spans.py) from the stored boxes, or pass
the directory containing the two local runs to check both
original file hashes. The [tests](../check_clock_spans.py)
also compare all four layers against the counts from OpenDB.

```sh
python3 -B clock_spans.py
python3 -B clock_spans.py --source "$work"
python3 -B clock_spans.py --layers iters5
python3 -B clock_spans.py --layers iters10
```

At the [last global call for ordinary spacing](e1-49-ndr-none-resized-clocks.json.gz)
all 598 clock names remained. The sum rose from 14,017 to
14,353. Compared with the first ordinary call, 304 counts,
283 per-layer totals and 158 sets of boxes were unchanged.
One register changed drive strength from 1 to 2. To replay
use `python3 -B clock_spans.py --resized ndr-none`. To check
the raw files too, add `--source "$work" --counts "$json"`
using [layer_use.py](layer_use.py) on the database output
from `OpenROAD.ResizerTimingPostGRT`.

## Where is congestion concentrated?

Read the global routing grid back from each output database.
Each map contains 239 × 98 cells. The lower left is the SRAM.
Both maps use the same scale. Select **8+** to isolate the
cells that need at least eight more tracks. This filter is an
exploration aid. The acceptance tests still apply to the whole die.

| Clock rule | Iterations per sequence | Over capacity | At least 8 extra | At least 10 extra | Largest excess | Cell sum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [none](e1-49-ndr-none-metal3.json.gz) | 50 | 10,300 | 63 | 18 | 17 | 31,340 |
| [half](e1-49-iters5-metal3.json.gz) | 5 | 7,921 | 1,485 | 694 | 17 | 34,688 |
| [half](e1-49-iters10-metal3.json.gz) | 10 | 12,009 | 0 | 0 | 7 | 31,007 |
| [half · default](e1-49-original-metal3.json.gz) | 50 | 11,894 | 3 | 0 | 8 | 32,109 |

The ten-iteration run spreads the excess across the largest
number of cells. Its peak is seven tracks. The router's
[official overflow](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/fastroute/src/FastRoute.cpp#L2044-L2086)
adds positive excess on each directional edge. Its [database](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/fastroute/src/FastRoute.cpp#L1203-L1273)
stores a combined count per cell with blockages included. Summing
the positive differences in the database can lose a unit of
overflow when the other direction has spare capacity. Use the log
value for comparisons and the map to locate congested regions.

Select **Ordinary · 50 before and after repair** and **8+**.
With ordinary spacing the first route had 63 cells at this level.
The [last route after timing repair](e1-49-ndr-none-resized-metal3.json.gz)
had 91, with only five cells in common. The maximum fell from 17
to 15 tracks. The number at ten or more increased from 18 to 32.
The last map has 10,768 cells over capacity with 32,149 excess
units in total. The router reported 32,151. Grid, SRAM and track
capacities match at every cell. Use the timing repair database
before the SRAM guide step to reproduce the last map. Neither
map counts the rule violations found by detailed routing.

To rebuild the interactive plot offline, run these in this directory.
The browser check needs Playwright. It reads back the colour of every
cell, checks the threshold control and tests wide and narrow screens.

```sh
python3 -B metal3.py map.html
python3 -B check_map.py map.html screenshots --chromium /usr/bin/chromium
python3 -B check_resized.py map.html --chromium /usr/bin/chromium
python3 -B check_alternatives.py map.html --chromium /usr/bin/chromium
```

To repeat a map extraction, expose the same files inside the dev4
container. Set `ROUTE_ODB` to the ODB in the trial's
`*-openroad-globalrouting` step and `ROUTE_TILES` to a new JSON
file. The [reader](metal3_odb.py) does not write any design views.

```sh
openroad -no_init -no_splash -exit -python metal3_odb.py
gzip -dc e1-49-ndr-none-metal3.json.gz | cmp - "$ROUTE_TILES"
```

## Hosted default at the same 49% request

The [job](https://github.com/Tor1121/mimic/actions/runs/51189364602/job/158104145659)
ran for the full 337 minutes allowed for the build. The
[default global router](e1-49-hosted-default-globalrouting.log.gz)
took **2 h 56 min 47 s**. It reported 32,109 Metal3 overflow
and 32,453 total. It started **at least 1,006 iterations in
at least 22 sequences** and reduced the routing cost on 57 nets.
The next invocation in
[timing repair](e1-49-hosted-default-resizertimingpostgrt.log.gz)
was on iteration 42 of sequence 15 when the build
[timed out](e1-49-hosted-default-errors.log). There is no final
overflow table for that call and no extracted timing for this job.
The [receipt](../evidence/e1-49-default.json) retains the last
intermediate metrics separately. A local route and a hosted
route can have different CPU and wall times.

The logger printed 20 sequences of 49 starts, then 20 more
starts before the 1,000-message limit on `GRT-0102`. Six
`GRT-0273` cost reductions followed the limit. They may be
in groups. The [loop](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/fastroute/src/FastRoute.cpp#L1486-L1499)
counts at most [one increase per start](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/fastroute/src/FastRoute.cpp#L1692-L1719).
After a reset the earliest possible reduction is at start 25
from increases, or at start 49 from the limit of 50. So at
least five more starts preceded the next group of reductions.
The group resets the counter to one while overflow remains
positive, forcing at least one further start. The precise count
cannot be recovered from this log. Raw `rounds` and `iterations`
are printed starts. Use `iteration_messages` for the bounds
when reporting is limited. The second call inside timing repair
can also inherit a limit reached in the preceding call.
Runtime and final overflow come from separate messages.

In the [timestamped end of the hosted log](e1-49-hosted-default-tail.log.gz)
the first warning after the limit came at 03:41:16 UTC. The
next five followed 384, 386, 386, 387 and 390 seconds apart.
Routing ended with the congestion warning at 04:20:08, another
399 seconds later. That leaves **at least 38 min 52 s** of work
after the iteration messages stopped. The timestamps show the
delay directly without estimating how long one iteration took.

To verify the [stopped route](e1-49-hosted-default.json), use the
two unmodified ZIP files named in the manifest. Use the same
working directory as for the map commands above.

```sh
python3 -B ../partial_grt.py e1-49-hosted-default-archives.json --cache "$zips" | cmp - e1-49-hosted-default.json
```

## Hosted ordinary spacing at 49%

The [second pilot](https://github.com/Tor1121/mimic/actions/runs/51269938222/job/158372051856)
also [timed out at 337 minutes](e1-49-hosted-ndr-none-errors.log).
This time it reached detailed routing. The bottleneck is now
the first of two detailed routes. **Neither pilot produced
extracted setup, hold or clock skew.**

| Hosted call, dev4 | Time | Metal3 overflow | Total overflow | Routed nets | Estimated wire (µm) |
| --- | ---: | ---: | ---: | ---: | ---: |
| [First global route](e1-49-hosted-ndr-none-globalrouting.log.gz) | 7 min 54 s | 31,341 | 32,291 | 43,889 | 5,231,692 |
| [Before resizing](e1-49-hosted-ndr-none-resizertimingpostgrt.log.gz) | 10 min 11 s | 33,661 | 34,670 | 43,889 | 5,274,511 |
| [After resizing](e1-49-hosted-ndr-none-resizertimingpostgrt.log.gz) | 8 min 25 s | 32,151 | 33,084 | 44,189 | 5,223,715 |

The [three global calls](e1-49-hosted-ndr-none.json) took
26 min 30 s. Every layer count, iteration sequence, routed net
count and wire length matched the local result. The hosted
first call was 22.4 times faster than the hosted default.

The [repair probe](e1-49-hosted-ndr-none-drt.log.gz) used
4 h 49 min 32 s in 15 completed iterations. Every entry
in the 15 marker tables and all per-layer wire lengths and
via counts [match the local probe](../check_shared_iterations.py).
After iteration 14 both had 3,548,968 µm of wire and 425,738 vias.
Iteration 14 left 1,282 markers, including 910 shorts and 372
spacing violations. Of these, 947 were on Metal2, 285 on Metal3
and 50 on Metal4. The count of 1,270 near the end of the
[later upload](e1-49-hosted-ndr-none-append.log.gz) came at
40% of iteration 15. There is no complete summary for it.

The [receipt](../evidence/e1-49-ndr-none.json) records the
original reports ZIP. The first excerpt runs from the first
`[INFO DRT-0194] Start detail routing.` through the end of
`evidence/flow.log`. The second is exactly the 324 additional
bytes in `chip/flow.log`. Both give the same completed tables.

The separate placement ZIP, artifact 17662766440, has SHA-256
`77b1768fe38a09f2a3891a875e31efc1f129a3cd208a41b7b31d7249ffd510f3`.
Verified all ten files against its manifest and the reports.
The pre-CTS database, DEF, both netlists, SDC and Verilog header
match the local inputs byte for byte. The JSON header differs
only in the checkout path, the three SDFs only in their dates.

The original diagnostics upload failed while trying to enter
the image's private scratch directory. For subsequent builds
[diagnostics.sh](diagnostics.sh) reads the stopped job through
a read-only mount in the same image. It copies selected regular
files into a separate directory the runner can upload, leaving
the layout, permissions and all checks alone.

```sh
python3 -B iterations.py e1-49-hosted-ndr-none-drt.log.gz --all
python3 -B ../grt_read.py --archive "$reports" | python3 -m json.tool
python3 -B ../placement.py "$reports" "$placement" --verify
```

### When is a saved marker file complete?

The next pilot saves a report every five iterations. In dev4,
[the router](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/drt/src/dr/FlexDR.cpp#L694-L702)
writes these after the summary. [OpenDB](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/odb/src/db/dbMarker.cpp#L810-L819)
can stop saving markers in one category at 10,000. In a separate
dev4 control, reading and rewriting 10,001 synthetic shorts
produced 10,000 reports of that type.

The [reader](marker_grid.py) verifies the manifest and each
raw file. It compares both the layer and category totals
with the completed summary for the same invocation. It does
not locate an unfinished or capped iteration. It places the
midpoint of a complete marker in a zero-based cell of the
239 × 98 grid. It also counts how many markers from the
previous saved iteration have exactly the same type, layer,
box and sources, including duplicates. The same defect can
move to a different box during repair.

Use the log from **one** detailed routing step. For the
outer route, set `--stage outer`. Change `--attempt` for
antenna reroutes in the same step.

```sh
python3 -B marker_grid.py periodic-markers.tar.gz "$step/openroad-detailedrouting.log" --stage probe --attempt 0
```

## Why is ordinary clock spacing still crowded?

The only layer with horizontal capacity in this global routing
model is Metal3. Changing the clock rule leaves every pin in
place at entry. Count the nets that must cross each of the 238
vertical boundaries of the routing grid. At the busiest one,
1,480 of the 1,502 nets are ordinary signals. Spacing on the
clock wires alone cannot change that lower bound.

| Ordinary spacing · dev4 | Nets | Cell pins | Top pins | Peak x (µm) | Signals | Clocks | Total at peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [First global route](e1-49-ndr-none-cuts.json) | 43,889 | 144,947 | 42 | 568.8 | 1,480 | 22 | 1,502 |
| [After timing repair](e1-49-resized-cuts.json) | 44,189 | 145,608 | 42 | 612.0 | 1,499 | 23 | 1,522 |

For each pin, the [reader](cuts.py) checks that the bounding
box covers all its metal shapes along x. A net counts once if
it has a complete pin box strictly left of the cut and another
strictly right. A touch does not count. Multi-drop nets still
count only once. Ignore supplies and the unused `ena` terminal.
Every counted net must cross somewhere. There is no assumption
about which branch crosses, where on the line, or which layer
it actually uses.

Metal3 has 1,691 horizontal tracks in 98 grid rows. The
[global router](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/GlobalRouter.cpp#L1612-L1660)
reduces the capacity of each edge individually and rounds down.
For an ideal cut without obstructions, the 30% reserve gives
84 × 11 + 13 × 12 + 20 = 1,100 tracks. Only the 30% setting
was used to make these two placements in the flow. The other
rows are arithmetic on the same pin positions.

| Reserve | Ideal tracks | Cuts over before repair | Cuts over after repair | Largest excess after repair |
| ---: | ---: | ---: | ---: | ---: |
| 30% | 1,100 | 127 | 127 | 422 |
| 20% | 1,297 | 76 | 83 | 225 |
| 15% | 1,395 | 27 | 27 | 127 |
| 10% | 1,494 | 1 | 4 | 28 |
| 5% | 1,592 | 0 | 0 | 0 |
| 0% | 1,691 | 0 | 0 | 0 |

Reducing the reserve gives the guide planner more of the existing
tracks. It adds no physical metal. Detours, vias, clock spacing
and blockages can raise real demand. Pin access and short jogs
on another layer can move a crossing. These estimates neither
replace the measured overflow nor predict a detailed routing pass.
An [earlier layout trial](../../../../docs/architecture.md#lesson-1-getting-it-to-fit-at-all)
recorded more violations at the start of detailed routing after
reducing the global reserve, even though reported overflow vanished.
Here the reserve remains at 30%.

### When does the peak form?

At x = 568.8 µm, global placement already requires **1,417
crossings**, 94% of the count at the first global route.
Clock synthesis adds 17 clock crossings there. The signal
count stays the same until the next repair, when it rises
by 33. Pin locations and net names can change between steps.

| Ordinary spacing · dev4 | Signals there | Clocks there | Count there | Peak anywhere | Cuts above 1,100 | Sum of counts over all 238 cuts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Global placement | 1,412 | 5 | 1,417 | 1,417 | 103 | 215,125 |
| After design repair and detailed placement | 1,447 | 5 | 1,452 | 1,455 | 112 | 220,506 |
| After clock synthesis | 1,447 | 22 | 1,469 | 1,472 | 124 | 226,965 |
| After timing repair following clock synthesis | 1,480 | 22 | 1,502 | 1,502 | 127 | 238,520 |
| After timing repair following global routing | 1,480 | 22 | 1,502 | 1,522 | 127 | 240,035 |

The [measurements](e1-49-cut-history.json) use physical coordinates
from the first global route for all earlier databases. The final
row uses the [resized database](e1-49-resized-cuts.json). The
[reader](cut_history.py) checks the die, placed instances and
track count. The signal and clock counts at every cut agree
before and after the first global route. To rerun, mount this directory
and the same local trial paths in the dev4 container.

```sh
ROUTE_WORK="$work" ROUTE_HISTORY="$out/history.json" openroad -no_init -no_splash -exit -python cut_history.py
cmp e1-49-cut-history.json "$out/history.json"
```

To reproduce the two reads, set `ROUTE_ODB` to the output database
of `OpenROAD.GlobalRouting`, then to the output database of
`OpenROAD.ResizerTimingPostGRT`. Use a fresh `ROUTE_CUTS` filename
for each. The second input is the same database used by the
pin guide check. The map reader checks both database digests.

```sh
openroad -no_init -no_splash -exit -python cuts.py
python3 -B check_section.py map.html --chromium /usr/bin/chromium
python3 -B check_starts.py map.html --chromium /usr/bin/chromium
```

## Which signals need those crossings?

The [branch reader](branches.py) walks each net through the buffer
and delay cells in the actual placement. A buffer tree is one
connection. An inverter or logic gate starts a new connection.
It keeps clock loads with no output as sinks. The two peak
coordinates give the following counts.

| Ordinary spacing · dev4 | Endpoint pairs spanning the cut, once per tree | Extra crossings on those trees | Crossings on other trees | Spanning trees with no individual net across | Total nets across |
| --- | ---: | ---: | ---: | ---: | ---: |
| [568.8 µm before repair](e1-49-ndr-none-branches.json) | 1,318 | +186 | +3 | −5 | 1,502 |
| [612.0 µm after repair](e1-49-resized-branches.json) | 1,325 | +194 | +10 | −7 | 1,522 |

An endpoint pair here means two terminals with pin boxes strictly
on opposite sides, regardless of signal direction. One of the
five or seven subtracted trees could cross through a buffer or
a terminal straddling the cut. The total counts only the nets
that must cross in this placement. All 238 totals agree with
the earlier pin projection, separately for clock and data.

The origins of all 2,048 instruction latches lie between
1,459.68 and 1,714.08 µm. At neither peak does a net driven
directly by an instruction latch or a program counter need to
cross, even counting its buffered branches. The first required
crossing from a latch is at 1,461.6 µm. In contrast, X, Y, ISR
and OSR together have 135 such crossings at the first peak and
107 at the second. Decoders, multiplexers and other logic start
new trees. These counts do not establish the cause of the
congestion or predict how moving a bank would affect it.

The interactive plot gives these counts at every cut. Repeat
the command below for the same two pairs of `ROUTE_ODB` and
`ROUTE_CUTS` as above. Supply a fresh `BRANCHES` output file.

```sh
openroad -no_init -no_splash -exit -python branches.py
python3 -B -m pytest -q ../check_branches.py
```

## Would a different placement help?

These local diagnostics reuse the exact design, constraints and
database entering global placement at 49%. The question is
whether both the busiest cut and total excess improve. Sum the
number of nets beyond the ideal budget of 1,100 at each of the
238 coordinates. This is before clock tree synthesis. A net can
cross several cuts. No route or timing result follows from this
test. The new placements ran at reduced priority.

| dev4 placement | Step seconds | CPU seconds | Cells including SRAM | Standard cell µm² | Peak | Peak x (µm) | Cuts above 1,100 | Sum of excess | All crossings |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Original](e1-49-place-base.json) | 136.301 | 301.149 | 36,176 | 516,431 | 1,417 | 568.8 | 103 | 15,036 | 215,125 |
| [Retain changes later](e1-49-place-retain.json) | 374.282 | 351.939 | 36,208 | 516,679 | 1,460 | 590.4 | 86 | 11,641 | 204,915 |
| [Check congestion later](e1-49-place-later.json) | 486.636 | 350.990 | 36,199 | 516,598 | 1,442 | 568.8 | 90 | 13,395 | 211,984 |
| [Use router estimates](e1-49-place-grt.json) | 277.412 | 216.789 | 36,180 | 516,460 | 1,508 | 604.8 | 111 | 18,124 | 218,368 |

**Retain changes later** kept timing feedback and delayed
committing the resized cells until placement overflow fell below
0.30. This cut aggregate excess by 22.6%. The busiest cut
needed 43 more crossings. **Check congestion later** kept the
original buffer policy and measured congestion at 0.21 instead
of 0.30. It had the same tradeoff. The last option used the
router during placement and made both measures worse. Keep
the original placement for the clock comparison.

All four [commands and logs](../check_placement_inputs.py)
have independent readback checks. The extra flag in the
[last diagnostic](router_place.py) is an OpenROAD placement
option absent from the public dev4 configuration. Run on a
copy of the original step inputs. Only the name of the step
and that option change. The saved grid has the same 23,422
cell capacities and 1,691 horizontal tracks. The [reader](place_read.py)
verifies that grid before it counts any pins.

From this directory, after measuring the ordinary profile,
run the first two screens with the existing dev4 toolchain.
For the last one mount the working paths in the same image.
Use an empty output directory and start in the prepared chip
directory with the measurement scripts and the two reference
JSON files together in `$out/measure`.

```sh
bash place.sh "$work" retain
bash place.sh "$work" later
cd "$work/chip"
python3 -B "$out/measure/router_place.py" "$out"
openroad -no_init -no_splash -exit -python "$out/measure/place_read.py"
```

### Which wires pull the four instruction banks together?

In E1 the first placement sends all 2,048 latch origins to
the last 265 µm on the right. The initial solver has a
[default cutoff of 200](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/gpl/include/gpl/Replace.h#L52).
It [skips nets with at least that many pins](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/gpl/src/initialPlace.cpp#L288-L303)
when it forms the equations for initial locations. All the
nets still take part in placement and routing afterwards.

The [initial DEF counts](e1-49-initial-banks.json) isolate
two choices. Each of 16 shared nets reaches the 128 instruction
latch inputs for one bit position. Each has 152–164 terminals
in total. The least significant bit of each of the four
program counters has 219–226 terminals. Only the clock and
reset have more. Vary the cutoff while keeping the original
design, target of 49%, timing feedback, routability feedback
and entire set of 31,587 nets. The same 31,552 movable cells
start at the core centre.

| Initial cutoff · dev4 | Shared inputs in first solve | PC bit 0 in first solve | Peak | Peak x (µm) | Cuts above 1,100 | Sum of excess | All crossings |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| [200](e1-49-place-base.json) | Yes | No | 1,417 | 568.8 | 103 | 15,036 | 215,125 |
| [150](e1-49-init150.json) | No | No | 1,314 | 590.4 | 74 | 7,699 | 217,356 |
| [257](e1-49-init257.json) | Yes | Yes | 1,270 | 612.0 | 60 | 6,442 | 214,448 |

At [150](e1-49-init150.log.gz), machine 2's instruction latches
move from x = 1,499–1,709 µm to 867–1,103 µm. The sum of
excess drops 48.8% and total crossings increase 1.0%. This is
a change in concentration before clock synthesis. The step
took 393.816 s and used 288.428 CPU seconds at low priority.
At [257](e1-49-init257.log.gz) the peak falls 10.4%, sum
of excess falls 57.2% and total crossings fall 0.3% relative
to the original. The step took 381.768 s and used 286.879 CPU
seconds. Machine 0's bank moved to x = 863–1,201 µm and
machine 2's to 863–1,321 µm. We chose this placement to
measure overflow with ordinary clock spacing.

Set `routing` to this directory. Use a new folder with the same
five files in `measure` as for the earlier diagnostic. Use [initial.py](initial.py) on both
the control and the new placement step. The last command runs
outside the container with the same dev4 toolchain. It checks
that the placement took the same input state with a verified
power grid, then checks each subsequent handover through
global routing. For the first diagnostic, use 150 and stop
after reading the placement.

```sh
cd "$work/chip"
python3 -B "$out/measure/router_place.py" "$out" --initial-pins 257
openroad -no_init -no_splash -exit -python "$out/measure/place_read.py"
python3 -B "$routing/initial.py" "$out"/*-mimic-routerplacement
bash "$routing/initial_route.sh" "$work" "$out" 257
```

To repeat the [later crossing measurements](e1-49-init257-cuts.json)
use the following command inside the same image with the same
`measure` directory. Both columns use 49%, ordinary clock
spacing, the original routing budget and the same 238 cuts.
These are pin counts before routing.

```sh
openroad -no_init -no_splash -exit -python "$out/measure/place_read.py" --after-clocks
cmp "$out/measure/positions.json" "$routing/e1-49-init257-cuts.json"
```

| Stage · dev4 | Peak · original | Peak · 257 | Sum over budget · original | Sum over budget · 257 |
| --- | ---: | ---: | ---: | ---: |
| Global placement | 1,417 | 1,270 | 15,036 | 6,442 |
| Detailed placement | 1,455 | 1,312 | 17,862 | 8,175 |
| Clock synthesis | 1,472 | 1,395 | 21,750 | 11,297 |
| Timing repair after clock synthesis | 1,502 | 1,451 | 27,516 | 14,975 |

The hold resizer added 4,602 buffers against 4,763 in the
original. At the start of global routing there were 43,818
instances including the SRAM against 43,941. Standard cells
occupied 642,174 µm² against 647,371 µm². At this point the
peak is 3.4% lower and the sum of excess is 45.6% lower.

| First route · ordinary clocks · dev4 | Router | Step | CPU | Metal2 | Metal3 | Metal4 | Total overflow | Estimated wire |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Original](e1-49-ndr-none.json) | 398 s | 402.432 s | 456.918 s | 311 | 31,341 | 639 | 32,291 | 5,231,692 µm |
| [257](e1-49-init257-route.json) | 817 s | 824.142 s | 588.580 s | 533 | 20,070 | 399 | 21,002 | 5,209,999 µm |

The [257-pin route](e1-49-init257-route.log.gz) cut Metal3
overflow 36.0%, at a cost of 131.662 additional CPU seconds.
This low-priority diagnostic ran concurrently with both clock
trials, so CPU times are more useful here than elapsed times.
The router still reported `GRT-0115`. No detailed routing,
timing claim or change to the clock comparison follows.

## What if signals can use Metal1?

Keep ordinary clock spacing and the exact input to the first
global route, including the timing constraints and the power
grid. Change the minimum layer for signals to Metal1. Set the
clock minimum to Metal2. This setting covers non-leaf branches
of the clock tree. Preserve every cell, rail, obstruction
and the 30% reserve. The original SRAM LEF obstructs its entire
rectangle on Metal1. The new layer is available in gaps
elsewhere in the design.

| First route at 49% · dev4 | Router | Step | CPU | Metal1 | Metal2 | Metal3 | Metal4 | Total overflow | Estimated wire |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Metal2–4](e1-49-ndr-none.json) | 398 s | 402.432 s | 456.918 s | 0 | 311 | 31,341 | 639 | 32,291 | 5,231,692 µm |
| [Metal1–4](e1-49-signal-floor.json) | 1,048 s | 1,057.296 s | 633.190 s | 1,943 | 106 | 8,202 | 248 | 10,499 | 5,186,858 µm |

The [second run](e1-49-signal-floor.log.gz) used 31,333 of
37,612 Metal1 resources. Total overflow fell 67.5% and Metal3
overflow fell 73.8%. Peak horizontal Metal3 overflow in one
place reached 13. The step still reported `GRT-0115`. The low
priority diagnostic cost 176.272 extra CPU seconds. A guide
does not guarantee an available track through the cell pins.
We need the actual detailed route and checks.

The following commands repeat the fixed-input measurement
after the ordinary trial. Run the middle command with the
pinned container and the same mounted input and kit directories.
Save its exit status even on failure.

```sh
cd "$work/chip"
state=$(python3 -B "$routing/signal_floor.py" "$work")
run="$PWD/runs/signal-floor-1"
rc=0
python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --hide-progress-bar -j 4 --from OpenROAD.GlobalRouting --to OpenROAD.GlobalRouting \
  --run-tag signal-floor-1 --force-run-dir "$run" --with-initial-state "$state" \
  src/config_metal1.json >"$run.log" 2>&1 || rc=$?
echo "$rc" >"$run.exit"
python3 -B "$routing/signal_floor.py" "$work" --after "$run"
```

In a full build the placer sees the new layer range too.
Check that separately with `bash "$routing/place.sh" "$work" signal-m1`.
This runs the original placement step, including timing and
congestion feedback, on the same input as the other placement
diagnostics. Always compare clocks on the original layer range.

The [placement](e1-49-signal-m1.json) did change. It took
617.782 seconds with 312.770 CPU seconds. The [log](e1-49-signal-m1.log.gz)
records a minimum congestion estimate of 1.2301 and a
final estimate of 1.2032. It still had 103 cuts above
the ideal Metal3 budget. The 8,202 figure above applies
only to the original placement.

[After legalization](e1-49-signal-m1-cuts.json), this
new placement needed 1,446 crossings at the busiest cut.
The clock tree raised it to 1,468. With 4,746 hold buffers
inserted, it reached 1,499 compared with 1,502 for the
original. The excess over 1,100 fell from 27,516 to 23,511.
Both calculations deliberately exclude Metal1 capacity.

The [full replacement placement](e1-49-signal-m1-route.json)
passed the grid check. Its [first global route](e1-49-signal-m1-route.log.gz)
took 2,145 s on the shared machine. The step took 2,163.992 s
of wall time and 588.260 s of CPU time. It assigned 43,533
nets with an estimated wire length of 5,059,620 µm. Metal1
capacity was 36,107 and demand was 30,626. There were still
1,281 units of local overflow on that layer.

### Which placements are worth a detailed route?

All these local dev4 trials use 49%, ordinary clock spacing,
the 30% routing reserve and 50 global iterations. Only the
Metal1 row changes the available signal layers. The final
three columns are counts from each output database on Metal3.

| First global route | Metal1 | Metal2 | Metal3 | Metal4 | Total overflow | Cells over | Cells at 8+ | Peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Original](e1-49-ndr-none-metal3.json.gz) | 0 | 311 | 31,341 | 639 | 32,291 | 10,300 | 63 | 17 |
| [257-pin cutoff](e1-49-init257-metal3.json.gz) | 0 | 533 | 20,070 | 399 | 21,002 | 8,538 | 54 | 13 |
| [Metal1 available](e1-49-signal-m1-metal3.json.gz) | 1,281 | 87 | 5,618 | 187 | 7,173 | 3,356 | 6 | 11 |
| [Eight groups](e1-49-groups8-metal3.json.gz) | 0 | 44 | 9,165 | 116 | 9,325 | 5,498 | 4 | 13 |
| [Strips by area](e1-49-strips8-metal3.json.gz) | 0 | 190 | 12,275 | 309 | 12,774 | 5,924 | 43 | 13 |

The new Metal1 placement reduced total overflow by 77.8%
relative to the original. Only one cell on Metal3 needed at
least ten more tracks. The signal wires can compete with pins
and rails on Metal1. The table cannot settle pin access or
the time taken by detailed routing.

The [grouped placement](e1-49-groups8-route.json) gave the
shortest estimated wire length of these trials at 5,035,075 µm.
Its [first router call](e1-49-groups8-route.log.gz) took
2,012 s for 43,692 nets on the shared machine. The whole
step took 2,027.015 s including 677.299 s of CPU time.
It has two fewer cells needing at least eight extra tracks
than the Metal1 placement, but three need at least ten.
Metal1 wins on total overflow by 2,152 and on peak excess
by two tracks. Use the Metal1 setting for the next 49%
pilot. Keep the non-leaf clock branches on Metal2–4.

## Which clocks can use Metal1?

The dev4 global router [selects the clock range](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/GlobalRouter.cpp#L1435-L1453)
only on non-leaf clock nets. A net connected to a
[register clock or pad](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/grt/src/GlobalRouter.cpp#L4309-L4336)
gets the ordinary signal range. Thus `RT_CLOCK_MIN_LAYER=Metal2`
can coexist with a horizontal Metal1 guide on the last branch.
This matters for skew even though spacing is ordinary.

Each archive contains the [measured layer limits](layer_use.py),
the number of nets and the clock inputs on every clock net.
Count Metal1 rectangles that span more than one routing cell.
An interval is the distance between adjacent grid cells. A
rectangle covering three cells contributes two intervals.
Ignore single-cell via guides. The interval counts sum spans,
including overlaps. They cannot give the final wire length.

| First route at 49% · dev4 | Clock nets | With Metal1 spans | Metal1 intervals | Flip-flop clock inputs on those nets | SRAM clock inputs on those nets |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Default](e1-49-original-layers.json.gz) | 598 | 0 | 0 | 0 | 0 |
| [Ordinary](e1-49-ndr-none-layers.json.gz) | 598 | 0 | 0 | 0 | 0 |
| [Eight groups](e1-49-groups8-layers.json.gz) | 579 | 0 | 0 | 0 | 0 |
| [Strips by area](e1-49-strips8-layers.json.gz) | 578 | 0 | 0 | 0 | 0 |
| [Ordinary input, Metal1 guides](e1-49-signal-floor-layers.json.gz) | 598 | 61 | 213 | 562 | 1 |
| [Metal1 from placement](e1-49-signal-m1-layers.json.gz) | 558 | 81 | 255 | 682 | 1 |
| [Grouped input, Metal1 guides](e1-49-groups-floor-layers.json.gz) | 579 | 81 | 253 | 740 | 1 |
| [Eight groups with Metal1 from the start](e1-49-groups8-m1-layers.json.gz) | 556 | 95 | 228 | 752 | 1 |

In each trial with 81 affected nets, the SRAM has its own
branch. The other 80 feed flip-flops. Even without Metal1
spans, the first ordinary route has 3,884 Metal1 clock via
guides. The counts for every clock net also matched the
independently written `after_grt.guide` files. The post-route
clock comparison still requires extraction at each corner.

On the grouped placement with Metal1 added at routing, the
[first](e1-49-groups-floor-clock-guides.json.gz) and
[last](e1-49-groups-floor-resized-clocks.json.gz) calls shared
all 579 clock names and pin types. The span count fell from
13,834 to 13,736 intervals. Of 85 clocks on Metal1 after
resizing, 66 had used it before. The last memory branch
retained five intervals on Metal1 and two on Metal2.
The [test](../check_clock_layers.py) recounts the spans.

```sh
ROUTE_ODB="$database" ROUTE_COUNTS="$new_json" \
    openroad -no_init -no_splash -exit -python layer_use.py
python3 -B -m pytest -q ../check_layer_use.py
python3 -B clock_spans.py --resized groups-floor
```

## How do grouping and Metal1 work together?

Keep the input database, constraints and netlist from each of
two ordinary placements. Change the two layer minima at the
entrance to global routing. All four runs used dev4 at 49%.
The two rows in each pair therefore have identical positions,
clock connections and power grids.

| Input to first global route | Signal layers | Metal1 | Metal2 | Metal3 | Metal4 | Total overflow | Metal3 cells over | Peak |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Original](e1-49-ndr-none-metal3.json.gz) | 2–4 | 0 | 311 | 31,341 | 639 | 32,291 | 10,300 | 17 |
| [Original](e1-49-signal-floor-metal3.json.gz) | 1–4 | 1,943 | 106 | 8,202 | 248 | 10,499 | 4,519 | 13 |
| [Eight groups](e1-49-groups8-metal3.json.gz) | 2–4 | 0 | 44 | 9,165 | 116 | 9,325 | 5,498 | 13 |
| [Eight groups](e1-49-groups-floor-metal3.json.gz) | 1–4 | 163 | 8 | 878 | 15 | 1,064 | 788 | 3 |

For the [grouped input](e1-49-groups-floor.json), allowing
Metal1 reduced total overflow by 88.6%. Of the 788 Metal3
cells still over capacity, 455 had already been over and
333 were newly over. The Metal1 guides spanned multiple
cells on 9,588 signal nets and 81 clock nets. The estimated
wire length fell by 414,663 µm to 4,620,412 µm on 43,692 nets.
The [router](e1-49-groups-floor.log.gz) took 1,498 s at low
priority. The step took 1,533.262 s and 465.779 CPU seconds.
Both congestion warnings `GRT-0704` and `GRT-0115` remain.
The 30% reserve stayed in force.

In the map, choose **Connected groups** under **Add Metal1
after placement and clock synthesis** for the second pair.
To reproduce the second pair with the original diagnostic
in `$grouped`, pass `--grouped "$grouped"` to both invocations
of [signal_floor.py](signal_floor.py) and use a new run
directory. This measures a change at global routing only.
The separate `groups8-m1` trial starts at synthesis so that
the placer can respond to the extra layer as well.

## When should Metal1 become available?

Start each placement with the same 31,552 movable cells at
the [same positions](e1-49-seeds.json). In the first row,
add Metal1 just before global routing. In the second, let
the placer see it from the start. Both use ordinary clock
spacing, 50 iterations, a 30% reserve and a 49% start on
dev4. The placements and clock trees differ.

| First global route | Metal1 | Metal2 | Metal3 | Metal4 | Total overflow | Metal3 cells over | Peak | Wire estimate µm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [At routing](e1-49-groups-floor-metal3.json.gz) | 163 | 8 | 878 | 15 | 1,064 | 788 | 3 | 4,620,412 |
| [From the start](e1-49-groups8-m1-metal3.json.gz) | 241 | 16 | 999 | 44 | 1,300 | 941 | 2 | 4,563,972 |

The [native run](e1-49-groups8-m1-route.json) went through
all 42 steps from synthesis to global routing in 1 h 51 min
50 s on shared CPUs. The [router](e1-49-groups8-m1-route.log.gz)
took 1,233 s to assign 43,528 nets. The step took 1,240.308 s
including 483.048 CPU seconds. Compared with Metal1 alone,
total overflow fell 81.9% and Metal3 overflow fell 82.2%.
There are 9,517 signal nets and 95 clocks with Metal1 spans.

Only 85 Metal3 cells are over capacity in both grouped runs.
Allowing Metal1 earlier cost 236 more units of overflow but
cut the peak by one track and the wire estimate by 56,440 µm.
In the map, use **Metal1 at route or from the start** to
compare the two grids. The normal flow can reproduce the
second row from synthesis using `groups8-m1`.

The initial PDN generation raised `PSM-0038`, `PSM-0039` and
`PSM-0069` before the custom stripe step. The [grid check](e1-49-groups8-m1-grid.log.gz)
immediately after stripe extension reported all shapes on
VPWR and VGND connected using the original LEF. The router
still reported `GRT-0704` and `GRT-0115`. There is no final
grid, detailed route or extracted timing result in these rows.

### Does the reduction survive timing repair?

The grouped control first allowed Metal1 at global routing.
All three router calls used ordinary clock spacing, a
50-iteration cap and the same layer limits.

| Grouped control at 49% | Router | Metal3 overflow | All layers | Nets |
| --- | ---: | ---: | ---: | ---: |
| [First route](e1-49-groups-floor.json) | 1,498 s | 878 | 1,064 | 43,692 |
| [Before resizing](e1-49-groups-floor-repair.json) | 3,393 s | 1,362 | 1,691 | 43,692 |
| [After resizing](e1-49-groups-floor-repair.log.gz) | 2,462 s | 1,082 | 1,380 | 44,028 |

The repair step took 6,407.214 wall seconds and 1,908.059
CPU seconds, including the two later calls. Its setup estimate
rose from +1.032 ns to +1.310 ns. Its separate hold estimate
rose from +0.050 ns to +0.250 ns. These values come from
different points inside the resizer, before extraction.
The ordinary run had 32,151 Metal3 overflow after resizing.
Grouping and adding Metal1 reduced that by 96.6% here.

The [last grid](e1-49-groups-floor-resized-metal3.json.gz)
has 948 cells over capacity. Only 298 were over in the
first grid too. The peak rose from three tracks to four.
The estimator issued 1,000 missing-route warnings before
logging stopped. The [37 distinct pins](e1-49-groups-floor-guides.json)
include 23 on the SRAM and 14 at the boundary. All have a
guide overlapping their own metal. This check cannot establish
connectivity after detailed routing or cover suppressed messages.

When Metal1 was available from the start, the native run
retained most of that benefit. Each row below is a router
call on the same local 49% dev4 trial. Times include periods
sharing the CPUs with other trials.

| Eight groups with Metal1 | Router | Metal3 overflow | All layers | Nets |
| --- | ---: | ---: | ---: | ---: |
| [First route](e1-49-groups8-m1-route.json) | 1,233 s | 999 | 1,300 | 43,528 |
| [Before resizing](e1-49-groups8-m1-repair.json) | 1,449 s | 1,631 | 2,071 | 43,528 |
| [After resizing](e1-49-groups8-m1-repair.log.gz) | 1,390 s | 1,158 | 1,468 | 43,614 |

The last two calls were part of a repair step taking
2,981.764 wall seconds and 1,840.369 CPU seconds.
The setup estimate rose from +1.035 to +1.342 ns. The
separate hold estimate rose from +0.129 to +0.250 ns.
The [cell changes](e1-49-groups8-m1-repair-cells.json.gz)
show 86 new delay cells and two resizings, a quarter of
the repair area increase in the late Metal1 control.
The [last grid](e1-49-groups8-m1-resized-metal3.json.gz)
has 1,074 cells over capacity. Of those, 322 were already
over in the first call. The worst excess was three.
The [42 named pins](e1-49-groups8-m1-guides.json) include
28 SRAM pins and 14 boundary ports. Each has a guide over
its own metal. Of 556 [clock nets](e1-49-groups8-m1-resized-clocks.json.gz),
93 have Metal1 spans now and 75 had spans in both routes.

### What happened with Metal1 alone?

The separate [hosted trial](e1-49-hosted-signal-m1-logs.json)
allowed Metal1 from the start without groups at 49% on dev4.
Its three global calls took 274, 379 and 388 seconds, with
5,618, 6,845 and 6,101 Metal3 overflow. Each [detailed pass](e1-49-hosted-signal-m1-logs-drt.log.gz)
ended with zero markers. The antenna checks found 51, three
then zero violating nets. The three iteration timers sum to
9,026 s. This excludes extraction and other work between passes.

| Extracted trial before custom repair, ns | Setup | Hold | Setup skew | Hold skew |
| --- | ---: | ---: | ---: | ---: |
| Slow | −3.276657 | +1.078372 | +1.294656 | −0.928815 |
| Typical | +5.585658 | +0.577726 | +0.950867 | −0.808850 |
| Fast | +5.810164 | +0.298318 | +0.762948 | −0.718888 |

The [trial metrics](e1-49-hosted-signal-m1-logs-trial-metrics.json.gz)
record 82 setup violations. The [reader failure](e1-49-hosted-signal-m1-logs-errors.log)
ended the job before repair. This cannot stand in for the
local ordinary spacing trial, which keeps the original layers
and shares placement with the default.

### How did a clock enter the repair list?

**It came from a maximum fanout violation.** In the [saved
trace](e1-49-hosted-signal-m1-logs-electrical.log.gz) from
[run 51334817332](https://github.com/Tor1121/mimic/actions/runs/51334817332)
on E1 at 49%, every corner reports 12 loads for
`clkbuf_leaf_0_clk_regs/X`. The library allows eight.
All three detailed passes completed with zero markers. This
was a full routing budget, with ordinary clock spacing and
Metal1 available from placement.

1. The electrical planner maps each violating pin to its net.
   The [trace reader](repair_targets.py) checks each corner's
   pin counts against the saved metrics. It recovers **117
   distinct nets** in the same order as the planner. Fanout
   comes first, then slew and capacitance. Within a class,
   the planner sorts the net names.
2. The first 109 are clock branches, starting with
   `clknet_leaf_0_clk_regs`. Each drove 10–19 loads and **zero
   diodes**. The last fanout entry, `net15343`, drove ten loads
   including three diodes. The remaining seven nets account
   for 17 slow pins and one capacitance violation. Hold repairs
   append to the list. The sizing reader stopped this run
   before it could write the final options or apply repairs.
3. Independently, the [pin check](repair_pins.py) used the
   frozen planner's own violation reader, netlist connections
   and settings on saved local data. It matched each offending
   driver to a net typed **CLOCK** by OpenDB. The first offending
   net had 11 loads in the [ordinary tree](e1-49-clock-pins-ndr-none.json.gz)
   and 14 in the [grouped tree](e1-49-clock-pins-groups8-m1.json.gz)
   after global repair. These are fanout-only queries. The
   check does not apply the proposed edits.

The splitter requires an internal, routed, non-special SIGNAL.
A clock fails the type test even if it has a wire. The control
on the pre-route database also lacks the detailed wire. Keep
the type check and the electrical limits intact. The clock
tree has to meet the fanout limit before the signal repair.
These observations apply to E1. The four-round trial on
main has a different circuit.

Reproduce the hosted list from both downloaded archives and
the local pin mapping with their original netlists.

```sh
p=e1-49-hosted-signal-m1-logs
python3 -B repair_targets.py "$downloads" "$p" "$out/electrical.log.gz"
python3 -B repair_pins.py "$chip" "$netlist" e1-49-clock-loads-groups8-m1.json.gz "$out/pins.json.gz"
python3 -B -m pytest -q ../check_repair_targets.py ../check_cluster_route.py
```

### What did the complete grouped repair list contain?

[Run 51377657190](https://github.com/Tor1121/mimic/actions/runs/51377657190/job/158738802423)
was the first hosted E1 run using the [independent dev4 timing
reader](../strength_setup.py). It got through sizing and
wrote [122 net names and 60 size changes](e1-49-hosted-groups8-m1-repairs.json.gz).
**All of the first 106 nets are clocks.** Their identities,
drivers, loads, limits and diode counts match the preceding
[local fanout check](e1-49-clock-pins-groups8-m1.json.gz) at
each extracted corner. The first one,
`clknet_leaf_0_clk_regs`, had 14 loads, a limit of eight
and no diodes. It was 138.285 µm long. Extra routing rounds
did not remove the problem.

The [apply log](e1-49-hosted-groups8-m1-apply.log.gz) ends
with `Error: mimic_repair.tcl, 266 expected a routed internal signal on clknet_leaf_0_clk_regs`.
The build reached the same check as the shorter trial on
main. Its line number differs in this staged script. The
collector reported `ValueError: Incomplete project-repairrouting`.
The stops are [preserved](e1-49-hosted-groups8-m1-errors.log).
Neither the signal guard nor the eight-load limit changed.

| Order in the actual list | Nets | Reason |
| --- | ---: | --- |
| 1–106 | 106 | Clock fanout above eight |
| 107–114 | 8 | Slew, including two nets also over the capacitance limit |
| 115–117 | 3 | Capacitance only |
| 118–122 | 5 | Seven hold pins selected with 35 ps extra margin above +0.150 ns |

The [electrical report](e1-49-hosted-groups8-m1-electrical.log.gz)
contains 20 slew pins in the slow corner. Five capacitance
hits appeared in fast, four in typical and four in slow.
The global estimates had shown none. The slowest reported
slew was 3.26178 ns against 2.5074 ns. The largest capacitance
was 0.339416 pF against 0.300000 pF. **Neither kind selected a clock.**

| Grouped E1 at 49% on dev4 | Router time | Metal3 overflow | Total |
| --- | ---: | ---: | ---: |
| [First global](e1-49-hosted-groups8-m1-globalrouting.log.gz) | 292 s | 999 | 1,300 |
| [Before resizing](e1-49-hosted-groups8-m1.json) | 459 s | 1,631 | 2,071 |
| [After resizing](e1-49-hosted-groups8-m1-resizertimingpostgrt.log.gz) | 456 s | 1,158 | 1,468 |

All three used 50 iterations for a combined 20 min 07 s.
[Detailed routing](e1-49-hosted-groups8-m1-drt.log.gz) took
eight, five and four iterations. Their iteration timers add
to 2 h 15 min 13 s. All three passes reached zero markers.
Antenna rechecks found 51 nets with 53 pins, then four nets
with four pins, then zero. Extraction saw 43,810 standard
cells, 643,018 µm² of standard-cell area and 3,210,388 µm of
wire. The stage had 43 setup failures, −75.492439 ns total
negative setup slack and no hold failures.

| [First extraction](e1-49-hosted-groups8-m1-trial-metrics.json.gz) before repair, ns | Setup | Hold | Setup skew | Hold skew |
| --- | ---: | ---: | ---: | ---: |
| Slow | −2.864230 | +1.020659 | +1.066387 | −0.805626 |
| Typical | +5.309968 | +0.506958 | +0.775059 | −0.755611 |
| Fast | +5.916144 | +0.164878 | +0.709809 | −0.710919 |

Against the grouped automatic [guide-based estimates](#do-other-electrical-limits-put-a-clock-in-the-list),
the slow setup limit moved by −4.285006 ns and the fast
hold limit by +0.073791 ns. The first number makes it unsafe
to predict post-route setup from the global pass alone.

No split or size change took effect. The proposed signal
buffers occupy 159.6672 µm² at eleven cells, the five delays
81.6480 µm², and the 60 stronger cells would add 273.9744 µm².
This is cell width accounting only. No area is assigned to
the rejected clocks. Even the seven hold inputs need a fresh
measurement. In the automatic local netlist, `_51954_/D`
connects directly to `u_core.g_sm[3].u_fifo.a_wdata[2]`.
With the seven-sink setting a delay named `hold20473`
already separates that pin from the bus.

[Rebuild the ordered list](../check_group_probe.py) using the
two archives and the saved local tree. For the proposed area,
run from this directory with the dev4 PDK.

```sh
python3 -B -m pytest -q ../check_group_probe.py
python3 -B - "$PDK_ROOT" <<'PY'
from pathlib import Path
from sys import argv
import gzip, json, repair_cells as c
w = c.sizes(Path(argv[1]) / "ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef")
plan = json.loads(gzip.decompress(Path("e1-49-hosted-groups8-m1-repairs.json.gz").read_bytes()))
t = plan["MIMIC_REPAIR_SIZES"]
assert len(t) == 180
print(c.SITE * sum(w[new] - w[old] for old, new in zip(t[1::3], t[2::3])))
print(c.SITE * 11 * w["sg13cmos5l_buf_4"], c.SITE * 5 * w[c.HOLD])
PY
```

### How many loads can a clock drive?

The library limit on these clock buffers is eight. In the
Metal1 trial, 109 of 110 fanout violations were on clock nets.
The planner only splits internal data signals. On the
[ordinary](e1-49-clock-loads-ndr-none.json.gz) and
[grouped](e1-49-clock-loads-groups8-m1.json.gz) databases
after global repair, 106 clock nets still exceeded eight.
The planner rejected the first with
`expected a routed internal signal on clknet_leaf_0_clk_regs`.
This is a read-only check of a saved clock, before detailed
routing. No clock was reclassified or ignored.

The [three standard cell libraries](e1-49-fanout-limits.json)
each assign a load of one to an input and limit the driver
to eight. The design-wide limit is ten. The STA reports show
the lower limit applies. The automatic choice reports a best
clustering size of eight, yet **all 41 register trees** use
the buffer's capacitance to form groups. Setting
`CTS_SINK_CLUSTERING_SIZE` explicitly switches all 41 to a
pin count. The macro tree is separate. These diagnostics start from the same
49% placement, with ordinary spacing, eight placement groups
and Metal1 enabled from placement. All have 42 roots and
2,820 sinks. Each link includes per-net counts, the independent
OpenSTA report, input and output hashes and typical timing.

| E1 dev4 after CTS | Buffers inserted | Cells | Standard area µm² | Clock nets | Worst load | At eight | Over eight |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Automatic](e1-49-clock-loads-auto.json.gz) | 506 | 38,741 | 561,751 | 556 | 18 | 45 | 106 |
| [Explicit 8](e1-49-clock-loads-s8.json.gz) | 696 | 38,962 | 567,735 | 745 | 8 | 173 | 0 |
| [Explicit 7](e1-49-clock-loads-s7.json.gz) | 714 | 39,011 | 568,609 | 763 | 8 | 42 | 0 |

| E1 dev4 typical estimate in ns, before hold repair | Setup | Hold | Setup skew | Hold skew |
| --- | ---: | ---: | ---: | ---: |
| Automatic | +5.722700 | −0.492691 | +0.687332 | −0.483156 |
| Explicit 8 | +5.714804 | −0.494897 | +0.689545 | −0.515502 |
| Explicit 7 | +5.707157 | −0.498198 | +0.686036 | −0.515409 |

Of the nets named `clknet_leaf_`, 133 are at the limit with
size eight. With seven, two are at the limit. Later antenna
diodes count as loads. The additional 874 µm² at size seven
buys room for those loads on more branches. Recheck after
routing. This comparison uses only the fresh typical report
from the first STA after clock synthesis. Fast and slow values
in the cumulative state can come from an earlier step.

The [next estimate](e1-49-clock-cluster-hold.json.gz) comes
from the fresh typical report **after hold repair**, still
before routing. Setup fell 0.003137 ns with the explicit size,
while hold improved by 0.004072 ns. The change in standard
cell area, now 7,300 µm², includes 27 extra hold buffers.

| E1 dev4 after hold repair | Added buffers | Area µm² | Fanout violations | Setup ns | Hold ns | Setup skew ns | Hold skew ns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Automatic | 4,843 | 640,835 | 106 | +5.528406 | +0.565843 | +0.687315 | −0.483156 |
| Explicit 7 | 4,870 | 648,135 | 0 | +5.525269 | +0.569916 | +0.686036 | −0.515409 |

With seven, the [first global route](e1-49-groups8-m1-s7-route.json)
took 710 s locally. It ran the full 50 iterations. Overflow
was 282 on Metal1, 8 on Metal2, 1,227 on Metal3 and 33 on
Metal4, or **1,550 total**. Automatic clustering gave 999 on
Metal3 and 1,300 total. The [log](e1-49-groups8-m1-s7-route.log.gz)
records 43,762 nets and 4,597,473 µm of estimated wire for
seven. [Antenna repair](e1-49-groups8-m1-s7-antenna.json.gz)
reduced violations from 44 to 36, 21, 4 and zero. The
independent recheck found zero bad nets and zero bad pins.
The 47 new diodes and 28 jumpers did not add any clock
loads. The logical netlist did not change. The database did.
The [before](e1-49-clock-loads-s7-global.json.gz) and
[after](e1-49-clock-loads-s7-antenna.json.gz) database queries
found the same drivers and input counts on all 763 clocks,
including zero diodes.

### Which repairs remain with a group size of seven?

| E1 dev4 49% | Router | Metal3 overflow | All layers | Routed nets |
| --- | ---: | ---: | ---: | ---: |
| [First global route](e1-49-groups8-m1-s7-route.json) | 710 s | 1,227 | 1,550 | 43,762 |
| [Before resizing](e1-49-groups8-m1-s7-repair.json) | 835 s | 1,832 | 2,265 | 43,762 |
| [After resizing](e1-49-groups8-m1-s7-repair.log.gz) | 796 s | 1,328 | 1,687 | 43,849 |

The three calls took 39 min 1 s locally. The [layout](e1-49-groups8-m1-s7-repair-cells.json.gz)
gained 87 delay cells and 1,420.6752 µm². The hold counter
reported only four. No other cell changed strength. The
[47 pins](e1-49-groups8-m1-s7-guides.json) in the capped
warning log all had a guide over the pin. These checks
precede detailed routing, extraction and final timing.

The first comparison stopped with
`ValueError: DB and STA fanout violations differ`. It compared
only clocks in OpenDB with **all** STA fanout violations.
The [replay test](../check_seven_resized.py) still requires
the original comparison to fail on those inputs. A separate
[database pass](fanout_all.tcl) counted the inputs of every
clock and signal in the saved database. It called the original
`choose_branch` on the overloaded internal signal without
changing the database. The two STA runs agreed byte for byte.

* **Clocks.** All 763 matched the preceding clock counts.
  None exceeded eight.
* **Signals.** Of 43,087 signals, only `net15985` exceeded
  eight. Its driver `wire15985/X` had seven logic loads.
  Diodes 24, 25 and 26 added three. The physical design
  already had them after antenna repair. The logical netlist
  first showed them after resizing. The [saved inputs](e1-49-clock-loads-s7-resized.json.gz)
  include all three DEF entries and all eleven pin names.
* **Proposal only.** Five loads would move, including two
  diodes. The original branch would keep five and add a buffer
  input, for six. No buffer was inserted here. Only a detailed
  route can exercise the full split, placement and reroute.

To repeat the independent count from this directory in the
dev4 image, use the prepared candidate and the saved
`OpenROAD.ResizerTimingPostGRT` step. The following reads
the database into a separate process, calls only the branch
selector and writes no design views.

```sh
python3 -B - "$chip" "$step" <<'PY'
from pathlib import Path
import subprocess, sys
import clock_loads as c
chip,step=map(Path,sys.argv[1:])
src=chip/"src/mimic_repair.tcl"
assert c.digest(src)==c.SCRIPT
defs=src.read_text().split("if {[llength [info commands read_db]]} {")[0]
assert "read_current_odb" not in defs
views=c.load(step/"state_out.json")
db=defs+"\nread_db "+c.sta.quote(views["odb"])+"\n"+Path("fanout_all.tcl").read_text()
sta=c.commands(c.load(step.parent/"resolved.json"),Path(views["nl"]))
for tool,script in (("openroad",db),("sta",sta)):
    subprocess.run([tool,"-no_splash","-exit","/dev/stdin"],input=script,text=True,check=True)
PY
```

To measure a saved step in the pinned image, pass the build
copy and the complete step directory. The [reader](clock_loads.py)
loads the original database, counts every clock input and
compares driver names and fanouts with a separate timing run.

```sh
python3 -B clock_loads.py "$chip" "$step" clock-counts.json.gz
python3 -B -m pytest -q ../check_clock_loads.py ../check_seven_resized.py
```

Use the grouping controls on the [offline map](metal3.html.in)
to compare the two first routes and each repaired grid with its
own initial state. To verify these selections after generating
`map.html`, run the following from this directory.

```sh
python3 -B check_fixed.py map.html --chromium /usr/bin/chromium
python3 -B check_grouped.py map.html --chromium /usr/bin/chromium
```

### Do other electrical limits put a clock in the list?

The [saved reports](e1-49-after-clustering.json.gz) put the two
grouped trees on the same footing. Both use E1 at 49%, ordinary
clock spacing, signal routes from Metal1 and clock routes from
Metal2. Only the sink count setting changed. Each estimate uses
that tree's own global guides after resizing. None uses extracted
parasitics. The slow corner runs at 1.08 V and 125 °C, typical
at 1.20 V and 25 °C and fast at 1.32 V and −40 °C.

| Dev4 estimate | Corner | Setup ns | Hold ns | Setup skew ns | Hold skew ns | Clock / signal fanout violations |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Automatic | Slow | +1.420776 | +0.938982 | +1.000201 | −0.783293 | 106 / 0 |
| Automatic | Typical | +5.648807 | +0.378073 | +0.758095 | −0.735674 | 106 / 0 |
| Automatic | Fast | +5.845816 | +0.091087 | +0.683332 | −0.687245 | 106 / 0 |
| Seven | Slow | +1.266200 | +0.977623 | +1.042751 | −0.812696 | 0 / 1 |
| Seven | Typical | +5.821655 | +0.425780 | +0.818872 | −0.703415 | 0 / 1 |
| Seven | Fast | +5.995129 | +0.134084 | +0.690931 | −0.631212 | 0 / 1 |

There were **no slew or capacitance hits** on either design at
any corner. At seven, the worst estimated slow slew margin was
+0.400870 ns and the worst capacitance margin was +0.051785 pF.
Both were at SRAM data or address pins. All fanout hits match
the independent load counts, including `wire15985/X` on the
seven-sink tree. Only extraction can settle which wires need repair.

Each corner printed 1,000 clock paths and 1,000 asynchronous
paths per direction. Fast hold below +0.15 ns went from 73 pins
to four. Below +0.30 ns it went from 883 to 459. The four pins
all take `u_core.g_sm[3].u_fifo.b_wdata[3]`. These are the
individual estimates on that connection.

| FIFO word | Register pin | Hold ns | Setup ns |
| --- | --- | ---: | ---: |
| 4 | `_52087_/D` | +0.134084 | +5.884078 |
| 5 | `_52055_/D` | +0.141352 | +5.881401 |
| 6 | `_52023_/D` | +0.143292 | +5.871877 |
| 7 | `_51991_/D` | +0.143288 | +5.873677 |

There is setup room on each of these paths. An optional hold
pass has to make its selection from the actual post-route
reports. The existing 330 ps selector stops on the estimated
+0.306900 ns at the SRAM write enable. Its allowlist accepts
address and data pins and excludes write enable. The [test](../check_mid_estimate.py)
preserves this refusal. No hold plan was applied.

The `clock.rpt` heading in dev4 says `Virtual: yes` and
`Propagated: no`. Lines 378–379 in the installed
`openroad/sta/corner.tcl` assign the result of the propagation
check to the virtual flag. [Asking OpenSTA](properties.tcl)
directly returned virtual 0 and propagated 1 on the seven-sink
slow case and the original ordinary typical control. Each replay
matched all 15 original reports including the misleading heading.
The unpropagated lists were empty. In both grouped designs,
all unannotated drivers were the unused enable input or outputs
of clock load cells without any connected output wire.

[Reproduce](mid.py) inside the same dev4 image with the original
paths mounted. Use the ordinary mid-PnR step as `reference`,
its parent as `ordinary`, and the other two run directories
containing their own completed `OpenROAD.ResizerTimingPostGRT`
as `auto` and `seven`. Pick fresh output directories.

```sh
python3 -B mid.py run "$reference" "$ordinary" typ control
python3 -B mid.py run "$reference" "$ordinary" typ control-clock --query
for corner in slow typ fast; do
  python3 -B mid.py run "$reference" "$auto" "$corner" "auto-$corner"
  python3 -B mid.py run "$reference" "$seven" "$corner" "seven-$corner"
done
python3 -B mid.py run "$reference" "$seven" slow seven-clock --query
python3 -B mid.py save estimated.json.gz control auto-slow auto-typ auto-fast \
    seven-slow seven-typ seven-fast control-clock seven-clock
```

## Can a better starting point help?

An additional diagnostic keeps the 49% target and the same
cells, nets, clock constraints, reserve and timing feedback.
[partition.py](partition.py) reads the fixed SRAM and the
31,552 movable instances from the placement input. It weights
each cell by its width in placement sites, 266,137 sites in all.
The graph contains one edge per net reaching at least two
movable cells. The partitioner sees 31,475 such edges. It uses
connectivity and cell area only. The standard placement step
afterwards still uses both timing and congestion feedback.

There are eight groups. To order them, put the terminals
of the SRAM and the pads on the left. Count the nets spanning
each boundary for **all** 31,587 nets. Minimize the busiest
boundary, then the sum. The [tests](../check_partition.py)
compare both results with exhaustive enumeration on small
graphs. The initial partition exceeded the 10% tolerance on
area relative to an equal share. [Rebalance adjacent groups](balance.py)
in this order, preferring moves which reduce the number of
nets crossing that boundary. Recompute the best order on the
new groups. A boundary between groups says nothing about cuts
inside those groups. Measure the actual crossings at all
238 positions after placement.

[seed.tcl](seed.tcl) supplies one starting point per group.
Each cell remains movable. The first group starts above the
fixed SRAM. The others start in approximately equal strips
of the remaining area. Only the initial linear solve is
replaced. The placer can move any cell out of its strip.

### Measurements immediately after global placement

| Start at 49%, dev4 | Peak nets | Position | Cuts over 1,100 | Sum of excess |
| --- | ---: | ---: | ---: | ---: |
| [Original](e1-49-place-base.json) | 1,417 | 568.8 µm | 103 | 15,036 |
| [257-pin cutoff](e1-49-init257.json) | 1,270 | 612.0 µm | 60 | 6,442 |
| [Metal1 available](e1-49-signal-m1.json) | 1,422 | 568.8 µm | 103 | 14,275 |
| [Eight groups](e1-49-groups8.json) | 1,234 | 878.4 µm | 26 | 1,841 |
| [Strips by area](e1-49-strips8.json) | 1,178 | 892.8 µm | 28 | 1,148 |
| [Eight groups with Metal1](e1-49-groups8-m1.json) | 1,239 | 849.6 µm | 34 | 1,875 |

The [grouped placement](e1-49-groups8.log.gz) took 769.113 s
with 297.528 CPU seconds. It reduced excess over the same
1,100-track line by 87.8% from the original. A long net
contributes at every cut it spans. The sum measures repeated
pressure across the die. It cannot predict the exact global
overflow or a detailed router's violation count.
In the [interactive map](metal3.py), compare the six starts
on the same grid. Each later stage becomes available only
when the input files include measurements for that stage.

### How much survives the clock tree?

These placements use ordinary clock spacing. Both rows
marked Metal1 allow that layer for signals. Counts at the
end of the timing repair after clock synthesis use the
same 238 horizontal positions and 1,100-track reference.

| 49%, dev4 | Peak nets | Cuts over 1,100 | Sum of excess | Sum of crossings |
| --- | ---: | ---: | ---: | ---: |
| [Original](e1-49-cut-history.json) | 1,502 | 127 | 27,516 | 238,520 |
| [257-pin cutoff](e1-49-init257-cuts.json) | 1,451 | 91 | 14,975 | 238,034 |
| [Metal1 available](e1-49-signal-m1-cuts.json) | 1,499 | 124 | 23,511 | 233,102 |
| [Eight groups](e1-49-groups8-cuts.json) | 1,277 | 79 | 4,874 | 220,132 |
| [Strips by area](e1-49-strips8-cuts.json) | 1,356 | 83 | 7,701 | 222,197 |
| [Eight groups with Metal1](e1-49-groups8-m1-cuts.json) | 1,275 | 71 | 5,076 | 215,028 |

With equal-width groups and signals restricted to Metal2–4,
the peak rose from 1,234 to 1,254 at legal positions,
then 1,271 after the clock tree. The timing step inserted
4,681 hold buffers. The peak rose by just six more nets,
but the number of cuts above the line grew from 45 to 79.
The sum of excess was 82.3% below the original after repair.
These are physical net crossings before global routing.

With the same eight groups and Metal1 enabled from the start,
the [placement step](e1-49-groups8-m1-place.log.gz) selected
65.58% effective density during optimization. It reported
1.2122 when selecting the density and 1.2086 at the end.
Every peak was at 849.6 µm. It rose from 1,239 to 1,247
after legalization, to 1,263 with the clock tree and to
1,275 after [timing repair](e1-49-groups8-m1-hold.log.gz).
All 38,742 cells from clock synthesis remained. Another
4,843 delay cells brought the count to 43,585. The peak
was two crossings below the other equal-width start and
the sum of excess was 202 higher. This comparison excludes
any contribution from Metal1 to the available tracks.

For a build, the [dev4 step](groups_plugin.py) reads the
[stored partition](e1-49-bands.part.gz) and [recomputes](hints.py)
the corrected order, areas and coordinates from the actual
graph and standard cell LEF. It compares the full result
against the [reference](e1-49-bands.json). Rebalancing moved
635 cells and reduced the largest group to 35,926 sites.
The step took 2.627 s on the original input and reproduced
the [31,552 locations](e1-49-seeds.json). It checks the
entire input DEF after reversing the location edits.
The 16 min 28 s search for the initial grouping runs only
when generating the starting data.
See the [build instructions](../README.md#global-routing-at-49)
for the separate `groups8` profile.

The native [placement log](e1-49-groups8-native.log.gz)
shows the original density argument of 0.49, both feedback
options and all 31,552 database locations. All five
[output hashes](e1-49-groups8-native.json) matched the
diagnostic after comparing each file byte for byte. The
placement ran at low priority on shared CPUs for 2,497.365 s
and used 341.729 CPU seconds. The extra step preserved the
netlist and constraints. The grid error count stayed zero
across both handovers. The later global route measures
a continuation of the diagnostic. A full build still needs
its own checks.

### What if the strips follow the original group sizes?

Another [calculation](strips.py) leaves all 31,552 cells
in their original eight groups. It measures the 618,408
legal sites in the input DEF. The first 516 columns have
94 rows and the other 3,064 have 186. For every group
boundary it rounds cumulative cell area to the nearest
available column and checks the resulting area. Each strip
gets its share of the sites to within one full column.
This is a different area rule from the equal-width experiment.

The [new coordinates](e1-49-strips.json) are the centroids
of the legal sites in each strip, rounded to 1 nm. For
example, the first point is (200.360, 454.372) µm, above
the memory. The [check](../check_strips.py) independently
enumerates every site. The largest boundary has 948 nets
and the eight boundaries sum to 5,197. The corresponding
counts after moving cells were 1,058 and 5,351. These are
group boundaries before running global placement.

The [global placement](e1-49-strips8.log.gz) ran at low
priority for 1,713.907 s with 354.549 s of CPU time. Its
peak fell by 56 nets compared with the equal-width start.
There were two more cuts over 1,100, but the sum of excess
fell by 693. These figures justified continuing to clock
synthesis and routing.

After legalization the peak was 1,197 and after clocks it
was 1,214, both at 892.8 µm. Timing repair inserted 4,804
hold buffers. The busiest cut shifted to 1,288.8 µm where
the number of signal nets crossing rose from 1,081 to 1,334.
The number of clock nets crossing stayed at 22. The earlier
peak at 892.8 µm grew by only 16. The new peak of 1,356 and
sum of excess 7,701 both exceed the equal-width placement.
That fails the first criterion for a second reroute on Metal1.

The [first global route](e1-49-strips8-route.json) also
missed the second criterion. It took 2,397 s and routed
43,861 nets. The step ran for 2,413.673 s on shared CPUs,
using 755.800 s of CPU time. Estimated wire was 5,043,636 µm.
Against equal-width groups, the [router](e1-49-strips8-route.log.gz)
reported 3,449 more units of overflow and 8,561 µm more
wire. There were 43 Metal3 cells needing at least eight
extra tracks, up from four. The cell sum on that layer was
12,274 against the router's directional count of 12,275.

Counting [buffer branches](e1-49-strips8-branches.json.gz)
at 1,288.8 µm explains the increase of 253. The count
from sources to their original endpoints rose by 142.
Extra branches on those connections added another 91 and
local connections added 25. Five more crossings fit inside
buffer cells, so subtract five. The [test](../check_strips_timing.py)
checks that identity on every cut before and after repair.

To create an independent set of starting positions from the
same archived partition, run

```sh
python3 -B "$routing/strips.py" runs/base/*-openroad-globalplacement "$fresh"
cmp "$fresh/seed.json" "$routing/e1-49-strips.json"
```

### Can moving a few starting positions lower the peak?

The [adjacent exchange study](refine.py) uses the same cell
areas, graph, eight coordinates and fixed terminal group as
the [original equal-width start](e1-49-bands.json).
A cell can change its initial group. It remains movable in
the actual placer. The active pilot still uses the original
start. The numbers below count nets between groups before
placement.

| Starting positions | Fixed left | 1–2 | 2–3 | 3–4 | 4–5 | 5–6 | 6–7 | 7–8 | Sum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 151 | 617 | 911 | 1,058 | 948 | 928 | 570 | 168 | 5,351 |
| [970 positions changed](e1-49-refine8-seeds.json) | 151 | 521 | 780 | 862 | 776 | 854 | 526 | 139 | 4,609 |

Move one cell across one boundary at a time. This changes
no other boundary count. Start with the busiest boundary.
A move that closes a crossing saves one. A move that opens
one costs one. Pick the lowest cost available, resolving ties
by area balance and then input order. Allow a temporary
increase to make exchanges possible. Move each cell at most
once per visit, keeping both groups within 8% of an equal
share of the area. Stop after 500 moves without improvement
or when no move is available. Keep only the best prefix of
the visit and only if the count falls.

[Six sweeps](e1-49-refine8-sweeps.json) took 7.65 CPU seconds.
The last sweep found no improvement. The starting peak fell
18.5%, and the sum fell 13.9%. These counts omit crossings
within a group. The native placement diagnostic at 49% uses
the same 238 physical cuts as the other measurements. Both
the peak and the excess over 1,100 tracks have to beat the
earlier 1,234 and 1,841 respectively before considering
further steps.

To reproduce the [new grouping](e1-49-refine8.part.gz) from the
original E1 template DEF and dev4 standard-cell LEF, use a
new output path. The comparison of compressed files can use
the decompressed bytes across Python versions.

```sh
python3 -B refine.py "$before" "$lef" "$out"
cmp "$out/seed.json" e1-49-refine8-seeds.json
cmp "$out/results.json" e1-49-refine8-sweeps.json
python3 -B -m pytest -q ../check_refine.py
```

### Recreate the eight equal-width starts

Start with a fresh `out`, the same five inputs in `out/measure`
as before and [seed.tcl](seed.tcl) in that directory. Run in
the pinned image. Use the original global placement directory
as the input even though only its incoming state is needed.

```sh
cd "$work/chip"
python3 -B "$routing/partition.py" runs/base/*-openroad-globalplacement "$out"
(
    cd "$out"
    openroad -threads 1 -no_splash -no_init -exit /dev/stdin <<'TCL'
triton_part_hypergraph -hypergraph_file input.hgr -num_parts 8 -balance_constraint 2 -seed 42
exit
TCL
)
python3 -B "$routing/partition.py" runs/base/*-openroad-globalplacement "$out" --solve --balance >"$out/seed.json"
python3 -B "$out/measure/router_place.py" "$out" --seed
openroad -no_init -no_splash -exit -python "$out/measure/place_read.py"
```

## Does a quick first route suffice on main?

[Reference run](https://github.com/Tor1121/mimic/actions/runs/51246483913)
on the other circuit, commit `d7801d52`, requested 40% and
started at 46%. This dev4 run omitted the post-global-route
timing resizer used by E1. Its elapsed times cannot stand in
for a clock comparison on E1.

| dev4 setting | Global router | Metal3 | Total | Completed detailed iterations | Last markers | Open iteration |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [none · 50](main-46-ndr-none-drt.log.gz) | 258 s | 6,319 | 6,551 | 53 | 5 | 53 |
| [half · 5](main-46-iters5-drt.log.gz) | 1,231 s | 6,653 | 6,800 | 46 | 55 | 46 |
| [half · 10](main-46-iters10-drt.log.gz) | 2,354 s | 6,140 | 6,277 | 43 | 16 | 43 |

The [job](https://github.com/Tor1121/mimic/actions/runs/51246483913/job/158295198568)
reported success, but the last line was `gave up after 335 minutes`.
The 53 complete iterations took 14,750 seconds. Seven of those
used 7,260 seconds on stubborn tiles. The unfinished iteration
had spent a further 4,626 seconds on those tiles at the last
update. Together these took at least 198 minutes. Iteration 52
left one short on Metal2 and four on Metal4. There is no
post-route timing measurement in this archive.

The excerpt starts at the first `[INFO DRT-0194] Start detail routing.`
in `flow.log` and ends at EOF. Original artifact 17650638061 has
SHA-256 `88a7e26e16e414927cf6babb5368f8165654bd607257ec7be83353e0fc69c61f`.

The five-iteration case had the same stop. Its last complete
iteration left 25 shorts and 30 spacing markers. It spent
16,265 s on completed iterations and another 1,426 s on the
next one by 30% progress. Artifact 17652779461 has SHA-256
`fc539025a808bef2fb719c050d8e89500a7eb13d5cd2dd8e14b609d770935c5c`.

The ten-iteration cap stopped at 335 minutes too. The last
complete count was 16, all Metal2, with 13 shorts and three
spacing markers. Iteration 43 showed 12 at 90% progress and
had spent 4,405 s. Artifact 17653662555 has SHA-256
`13afb69870708d271c3089e4d37d418391c61d2cdeb3c80f5aa18851f999ca3f`.

```sh
python3 -B iterations.py main-46-ndr-none-drt.log.gz --all
```
