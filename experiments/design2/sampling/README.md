# How much edge movement can the routed receiver allow?

The two samples in a clock do not travel through the same gates.
[The ideal timing check](../combined/edge_bounds.py) spaces them
exactly half a clock apart. Here we allow the sampling instant to
move within a different interval on each half of every clock.

## From a timing report to a sampling interval

A line that changes near a clock edge may read as old or new. Assume
each sampler returns a stable bit by the time the next register needs
it. One register samples on the rising edge. A second register, fed
by the input selector, samples on the falling edge.

[Find both registers](sta.py) from the signals they drive. Trace each
of the 16 inputs to those two registers in the routed netlist. Read
setup and hold with the original cells, wires and timing constraints.
One slow path and one fast path per sample give an interval. The
time origin is the matching edge of the clock at the input of the
block. An interval can start before zero.

[Convert the reports](aperture.py) using the clock edges printed by
the tool. Start with the launch edge plus the specified external
delay, minus the capture edge. Add setup slack for the early end.
Subtract hold slack for the late end. This removes the artificial
launch time used by the synchronous input check. It works even when
the launch edge is the **next** rising edge after a falling sample.
Round the limits outwards to picoseconds and allow an extra picosecond
each way for rounding the exported timing constraints and reports.

The result includes the propagated clock, the setup and hold times,
the 0.25 ns clock uncertainty and the 5% timing derate. It uses the
nominal extracted wires at each of the three cell corners. Setup
and hold may choose different polarities or paths. Allowing any time
in the interval is conservative for the paths the tool considered.

## Where the timing allowance goes

Cover both intervals with one interval of width W. Its center only
changes the phase of the frame. The ideal proof already allows
any starting phase. Moving either sample by at most W/2 can appear
to move the corresponding input transition by that much in the
opposite direction. So subtract half the width, rounded up, from
the ideal 7,270 ps allowance.

[Check the two edges separately](alternate.py) as a second calculation.
For an observed transition, the previous sample must have been able
to see the old level and this sample the new one. This puts the
transition between the previous setup limit and the present hold
limit. The interval widens by the allowed input jitter in each
direction. Keep the clock edge as part of the state so the bounds
alternate in the right order.

The check tries both initial clock edges, every preamble phase, both
possible next bits until no state or interval grows, then the end
pulse. It uses the same rate range of 9.999 to 10.001 Mbit/s as the
ideal proof. The proof of the decoder step compares all 18,432
combinations with Verilog. Both calculations assume a 50% duty cycle
at the block boundary.

## Repeat one layout

Use the same [two-feature chip](../README.md), its final output
directory and the matching libraries. Start in the repository root
with absolute paths. Use a fresh directory for each run so a missing
report cannot leave an old number in its place.

```sh
lab="$PWD/experiments/design2"
tech="$PDK_ROOT/ihp-sg13cmos5l/libs.ref"
for corner in slow typ fast
do
  mkdir "$work/$corner" || exit 1
  (
    cd "$work/$corner" || exit 1
    python3 "$lab/sampling/sta.py" "$final" "$tech" "$corner" || exit 1
    sta -no_init -exit observe.tcl > sta.log || exit 1
    PYTHONPATH="$chip/sw:$lab/combined" python3 "$lab/sampling/alternate.py" . > checked.json
  ) || exit 1
done
```

Each row in [the record](results.json) identifies the netlist,
constraints and extracted wire data by hash. Under `samples` each
array gives the input number, rising setup and hold limits, falling
setup and hold limits and remaining jitter allowance. Times are
integer picoseconds. The same 16 inputs include the three shared
with ordinary SPI. Input numbers 8 to 10 cannot carry an independent
line while the host is using them.

This is a bound in a digital model. It depends on the timing model
and the sampler assumption above. It does not measure metastability,
duty cycle error, package or board delays, a physical receiver or
the level on a cable. The calculation does not establish a failure
threshold outside the stated interval.

## When the clock is high for 45%, 50% or 55% of the period

The receiver samples on both edges. If the clock spends longer
high, the second sample moves later. [The sweep](duty.py) changes
only the falling edge. It checks slow, typical and fast conditions
on all three combined layouts. For comparison, it also checks the
original and extra-hold layouts with a 50% duty cycle.

[The report reader](report.py) checks the clock time in the timing
paths. A 5% shift of a 48 MHz clock moves the falling sample by
1,041⅔ ps. [The calculation](bounds.py) rounds both ends of each
sampling interval outwards. The last allowance for each pin covers
all three measured intervals together at that pin and corner.
It does not establish a bound for clocks that change duty cycle
while in use.

Start as for the nominal run, with the same chip, libraries and
an empty directory `work`. Use a different directory for each corner
and each final layout. Set `mode=combined` or `mode=control`. The
input timing calculation needs the two-feature model even if the
control reports cover just the internal timing and clock drivers.

```sh
export PYTHONPATH="$lab:$lab/combined:$chip/sw"
times="50"
if [ "$mode" = combined ]; then times="45 50 55"; fi
for high in $times
do
    mkdir "$work/$high" || exit 1
    (
        cd "$work/$high" || exit 1
        python3 "$lab/sampling/duty.py" "$final" "$tech" "$corner" "$high" || exit 1
        if [ "$mode" = control ]; then
            sed -i '/^report_checks -from/d' observe.tcl || exit 1
        fi
        sta -no_init -exit observe.tcl > sta.log || exit 1
    ) || exit 1
done
python3 "$lab/sampling/report.py" "$final" "$work" "$mode"
```

Each row in [the record](shapes.json) has one design, placement
and corner. Under `timing`, each entry has the same six fields as
the nominal check, then the number of states reached in the separate
check of alternate edges. Under `envelope`, the three fields are
input number, remaining allowance in ps and state count. Control
runs omit the receiver paths.

The extra load report checks the lower limit on capacitance. The
standard electrical check covers the upper limit. [The reader](loadcheck.py)
matches every lower-limit flag to a zero load on an unused output
in that specific netlist. It rejects any connected load. No minimum
period or clock gating path was reported by the separate queries.
