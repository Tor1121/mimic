# Do the outputs reach the pins in time?

The two-feature chip can change protocols while the clock keeps
running. This check uses a digital full-speed USB exchange, then
two address matches during reception of a 65-byte Ethernet frame.
The sender need not stop for the host. Each transaction goes through
the ordinary SPI port. There is no reset between protocols.

The model loads a DATA1 reply of eight bytes. A simulated host reads
it, acknowledges it and tries again. This time it expects a NAK.
The host then clears the machines and starts the Ethernet receiver and
two address responders. During the frame, two address bits and a select
bit take all eight possible values five times. The host reads back
the frame, including the checksum verdict, then checks for an empty
queue. [The program](workload.py) runs first on the model and in the
ordinary cycle replay.

[The pin test](timed_pins.py) repeats the exchange with a live USB
peer. It uses 20,834 ps per clock, the nearest even number of
picoseconds to a 48 MHz period. Chip-select and SPI data lead a
rising edge by 5,000 ps. The USB peer updates on falling edges.
The Ethernet input transitions halfway between samples, within
5,209 ps of the ideal transition times. This test exercises both
edges without putting a data transition on a sampling edge.

The model waits the full 4,096 clocks for the USB phase. The pin test
moves on once the peer finishes. The clock-by-clock comparison here
uses the same pin test on RTL and on the routed netlist. It starts
at reset release and includes the loading clocks. A monitor records
each port at each rising edge and the bidirectional inputs and all
outputs at each falling edge. The comparator checks those records
in order, including all output enables. It also checks the times
of the host's input changes and that MISO is known before every
rising SCK. An unknown output while running is allowed only on
MISO between reads. Both simulations must show it at the same
sampled edges.

A separate [check between samples](transitions.py) compares each
recorded output transition with RTL. It allows different bits to
arrive in a different order. On any one bit, every change must be in
the right clock period and in the right order. Skew is the difference
between the first and last changes at the block outputs in one clock
period. An extra ten-picosecond pulse between sample instants fails
this check in a synthetic trace.

## What the simulator can check

The input files are the final netlist and its matching SDF file
from the post-route timing step. Use minimum delays for the fast
corner and maximum delays for slow. The simulator reads the
unconditional cell paths and the wire delays. [The audit](annotation.py)
reads each cell path back through VPI, allowing half a 10 ps model
tick for rounding. It requires one interconnect path and a log of
the correct rise and fall assignments for every wire entry in the
SDF file, including zeroes. It counts the conditional paths and
timing-check blocks that the simulator ignores.

[The adapter](../../../flow/sdf/prepare.py) uses the earliest fast
or latest slow delay across the 16 memory output bits for the model's
single vector path. It removes one unsupported SRAM timing-check
block. The [memory check](memory.py) finds all 16 outputs in the
wire log. The only extra path in the model starts on the memory's
test clock. That clock and the test enable are tied low.

These simulations use nominal extracted wires. Passing them does
not establish static timing, pad delays, electrical compliance,
metastability behaviour or tolerance to all input phases.

## Repeat the run

Start with a [staged two-feature design](../README.md) at absolute
path `chip`. Use the repository's tool environment. Supply a new
directory `work` and the original final layout directories `fast`
and `slow`. Each must contain `nl` and `sdf`.

```sh
lab="$PWD/experiments/design2"
check="$lab/delays"
ref="$PDK_ROOT/ihp-sg13cmos5l/libs.ref"
make -C "$chip/verif/replay"
(cd "$chip/sw" && PYTHONPATH="$lab/combined:.:tests" python3 -m pytest -q "$check/workload.py")
(cd "$chip/sw" && PYTHONPATH="$lab/combined:../verif/replay:.:tests" python3 -m pytest -q -p recorder "$check/workload.py")
mkdir -p "$work"/{rtl,fast,slow}
(cd "$work/rtl" && bash "$check/run.sh" "$chip" "$ref" rtl)
for corner in fast slow
do
  final=${!corner}
  (cd "$work/$corner" && bash "$check/run.sh" "$chip" "$ref" "$corner" "$final") || exit 1
  python3 "$check/annotation.py" "$work/$corner" "$corner" || exit 1
  python3 "$check/memory.py" "$work/$corner" "$final"/nl/*.nl.v || exit 1
  python3 "$check/compare.py" "$work/rtl" "$work/$corner" || exit 1
  python3 "$check/transitions.py" "$work/rtl" "$work/$corner" || exit 1
done
```

For the wider set of programs use [the same 67 input recordings](../pin_replay/README.md).
In each new directory put a copy of `vectors.txt` from the RTL run.
Set `corner` to `fast` or `slow` and `final` to the corresponding route.
Use the same staged chip as for the recordings.

```sh
bash "$lab/pin_replay/driver.sh" "$chip" "$ref" "$corner" "$final"
python3 "$check/annotation.py" . "$corner"
python3 "$check/memory.py" . "$final"/nl/*.nl.v
```

This second test checks the intervals after the first enable, one
picosecond before each next rising edge. It omits MISO and host loading
clocks. The test prints the number of clocks checked in each interval
and fails if a single data or enable bit is wrong.
