# E1 clock spacing at 49%

The [routing procedure](../README.md#global-routing-at-49) uses
the frozen E1 source, clock period 20.833333 ns, LibreLane
3.1.0.dev4 and its selected PDK `89d42ee6`. Only the 49% start
is under test. These local measurements cannot qualify a placement.

## First global route

| Clock rule | Iterations per sequence | Router | Whole step | CPU | Metal3 overflow | Total overflow |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [none](e1-49-ndr-none.json) | 50 | 6 min 38 s | 402.432 s | 456.918 s | 31,341 | 32,291 |
| [half](e1-49-iters5.json) | 5 | 11 min 6 s | 671.164 s | 537.040 s | 34,688 | 35,210 |
| [half](e1-49-iters10.json) | 10 | 32 min 32 s | 1,957.032 s | 1,601.519 s | 31,007 | 31,384 |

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
has the lowest Metal3 overflow of these three. Ordinary spacing
has the smallest CPU cost and is first for the whole flow.

The shorter caps and the default ran concurrently
with each other and the remainder of the first flow on four
CPUs. Use a whole hosted run for the six-hour decision.

These figures describe the first pass. The timing repair runs
global routing twice more. Clock skew, setup and hold comparisons
require detailed routing and RC extraction.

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

The custom SRAM guide step then stopped at the [old OpenDB lookup](e1-49-avoid-error.log).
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

## Inside the first detailed route

The ordinary [local log excerpt](e1-49-ndr-none-probe3.log.gz)
is from the first invocation of the repair probe. The first
three steps in the [router strategy](https://github.com/The-OpenROAD-Project/OpenROAD/blob/dcf36133a369abc8f3c5e5738cd4d82e4903c0e0/src/drt/src/dr/FlexDR.cpp#L1570-L1581)
request a full rip-up. Iteration 3 starts targeted repairs.
Count the marker summary after each iteration, including
rechecks. The progress line at 100% precedes a connectivity
check and can have a different number.

| Iteration | Wall time | CPU time | Metal2 | Metal3 | Other layers | Total markers |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 48 min 55 s | 2 h 24 min 23 s | 43,237 | 22,367 | 2,765 | 68,369 |
| 1 | 42 min 01 s | 1 h 59 min 37 s | 29,730 | 8,690 | 794 | 39,214 |
| 2 | 42 min 57 s | 2 h 01 min 58 s | 27,625 | 8,203 | 830 | 36,658 |
| 3 | 47 min 33 s | 2 h 00 min 47 s | 10,089 | 3,453 | 538 | 14,080 |

The [reader](iterations.py) sums each table twice, by category
and by layer. It keeps the probe, the final detailed route and
any antenna reroutes separate. It reports an open iteration
without guessing its count or its duration. Even an iteration
with zero markers cannot certify the layout.

```sh
python3 -B iterations.py e1-49-ndr-none-probe3.log.gz --all
python3 -B iterations.py "$work/chip/runs/ndr-none-post.log"
```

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

All 56 nets in each warning list still carried the same rule at
the output of the first global route. The two lists share 55
nets. The last difference is between the SM1 FIFO clocks for
words 1 and 2. The assignment by itself
cannot establish the spacing achieved during detailed routing.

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
