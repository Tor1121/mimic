# A second design experiment at 48 MHz

Each trial adds **one feature to the same chip**, commit `e8f5b9d`. The
numbers measure the cost of choosing that feature alone. A combination
needs a new layout. The reference chip stays frozen.

The [first notebook](codex-experiment.md) explains the routing repair and
the short hold margins. The limits studied here come from the
[program survey](../experiments/design2/README.md#scope). The [build
instructions](../experiments/design2/README.md) describe how to try one
change and inspect its Verilog, model and tests.

## Reading the results

A clock at 48 MHz lasts 20.833333 ns. Positive setup slack means the data
arrives in time for the next clock. Positive hold slack means the old data
stays valid long enough after the current clock. Both have to pass. A
single change smaller than 0.5 ns gives little evidence of a speed gain.
A negative margin still fails.

The placement columns give the requested density and the density OpenROAD
used at the start. It can raise a request that is too low. The cell count
and area exclude the memory macro. Wire is the length after detailed
routing. Setup is at 1.08 V and 125 °C, hold at 1.32 V and −40 °C.
The grid column counts power-grid errors after the stripes have been
connected to the memory. The last two columns give the largest estimated
voltage drops on power and ground at 1.20 V and 25 °C. The flow uses its
default supply locations. Board wiring and activity on a particular bus
can change the voltage drop.

## Frozen chip

The smallest margin is **29.1 ps of hold**. All three routes meet timing.
The memory is one 1,024 × 16 SRAM of 79,673.7 µm².

| Request | Start | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Grid | VPWR (mV) | VGND (mV) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [40%](../experiments/design2/results/base-40.json) | 46% | 41,224 | 602,818 | 2,993,470 | +0.8336 | +0.1771 | 0 | 0.297 | 0.154 |
| [47%](../experiments/design2/results/base-47.json) | 47% | 41,260 | 603,275 | 3,016,117 | +0.6223 | +0.0363 | 0 | 0.259 | 0.214 |
| [48%](../experiments/design2/results/base-48.json) | 48% | 41,325 | 600,770 | 3,020,752 | +0.6381 | +0.0291 | 0 | 0.270 | 0.205 |

I checked the archived builds against every file in the frozen source
directory. I restored the inputs to the IR step by SHA-256 and reran that
step on all three routes. The 40% result reproduced the original report.
Both nets are connected on each route. All three have zero routing
errors, antenna violations, critical disconnected pins and violations
of slew, capacitance or fanout. The unused enable input is still open.

The [original complete build](codex-experiment.md) at 40% passed
precheck and LVS. Magic marked 115,239 boxes inside the SRAM and zero
outside. The memory exception requires a separate check of the actual
supply shapes. It does not excuse an error elsewhere.

**What I did not check.** I reused the existing placements and routes for
the control. I did not repeat their synthesis or run new silicon tests.
