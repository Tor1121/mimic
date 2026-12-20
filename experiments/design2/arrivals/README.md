# How fast can bits reach a program?

With `MRX_CLOCK = 2`, the largest long-term rate is **ten reads in
47 clocks**. This matters when estimating the traffic to the memory.
The normal line rate is ten bits in 48 clocks. The receiver can
follow an input that runs a little faster.

For any interval of C clocks with B successful bit reads,

```
47 B ≤ 10 C + 101
```

This includes a pending bit at the start. It allows the input wire
to change arbitrarily. It does not require a decodable Ethernet frame.

## Why the bound works

In the [proof](traffic.v), every read adds 47 and every rising edge
subtracts ten. The counter stops at zero. It therefore holds the
largest excess over all intervals ending now, including the empty
interval. The check proves that the counter never goes above 101.
An eight-bit counter is enough because a single step can add at most
37 to a previous value of at most 101.

Changing 47 to 48 fails. A separate cover check reaches 101 with the
original rule. Both use the whole receiver, including its falling-edge
sample. The solver leaves both digital inputs and the time of each
read free. It keeps the receiver enabled in tracking mode after reset.

## How to see the limit

The [model search](bound.py) starts at reset. For each pair of sample
levels it tries reading or waiting. It keeps only the largest counter
at each state, since a larger balance can never lead to a smaller one
under the same inputs. The value of the held data bit affects the
output but cannot affect the time of a read.

The first example reaches 101 with three reads in four clocks, including
a bit already waiting. The second has ten reads in 47 clocks and returns
to the same state. The [Verilog test](samples.v) checks each register,
including the stored data bit. It also checks the two input registers
at the start and end of the cycle. The same sequence can repeat.
These two examples fix both numbers in the bound.

Use a [staged combined chip](../README.md) at the absolute path
`chip` and an empty directory `work`. Start in the repository root.

```sh
lab="$PWD/experiments/design2"
PYTHONPATH="$chip/sw:$lab/combined" python3 "$lab/arrivals/bound.py"
cp "$lab/arrivals/traffic."{v,sby} "$work"
ln -s "$chip/src" "$work/src"
cd "$work"
for task in rate tight nominal
do
  sby -f traffic.sby "$task" || exit 1
done
```

The last task expects a counterexample. The [record](results.json)
gives hashes for the design and the checks. None of these runs
measure the limits of a pad or line receiver.
