# The first receive sample

**Drive pad 0 before the first clock, even when Ethernet uses pad 6.**
Until software selects a pair, pad 0 is the receiver input. In a
four-state simulation an open pin reads as Z. A gate that tries to
use it as a logic level can then produce X, an unknown bit.

Use the [checked candidate](../README.md#read-just-the-combined-change)
in `../review-chip`. Set `PDK_ROOT` as for layout and set `netlist` to
the final routed Verilog file. Run from the experiment checkout with
the software dependencies, Icarus Verilog and the formal tools installed.

```sh
here="$PWD/experiments/design2/startup"
candidate="$PWD/../review-chip"
python3 -B "$here/check.py" "$candidate" "$netlist"
work=$(mktemp -d)
cp "$candidate/src/mimic_mrx.v" "$here/handoff.v" "$here/handoff.sby" "$work/"
(cd "$work" && sby -f -j 2 handoff.sby)
```

The first command runs four independent simulations of the same gate
image with the real cell and SRAM models. It prints the netlist hash.
The first run deliberately floats only pad 0 and checks **when** the
first bad sample reaches each stage. The second forces X into one
receiver register on rising edge 150. The checker must fail there.
The reported fatal error in this control is expected.

The next two runs drive every chip input before the first clock. Pad 0
is held low, then high in the other run. The driver sends the SPI
setup for the shipped receive program, including `MRX_CLOCK = 2`.
The test checks the register and active stream, sends an independent
64-byte frame on pad 6 at +100 ppm with 5 ns of jitter, then reads
the entire frame including its FCS back over SPI. A second check at
the SRAM pins requires consecutive writes to words 0 through 33 and
a good CRC flag at bit 14 of the last write. Reading the 32 frame
words causes read-ahead into the already written tail. A read before
a write fails the test. The test never fills the memory model by hand.

The monitor finds every library Q output in the netlist. It checks
the stored bits, inputs and all three output buses one picosecond
after each rising and falling edge, including reset. An X or Z at a
disabled output also fails. This is a settled-value check on a digital
netlist with no delay annotation.

The proof checks what happens when the old pad had a real binary
level which could change at any sample. It compares two receivers.
One starts with arbitrary state and gets two rising edges while off.
The other starts in reset on an idle line. They switch on at step 3.
Both sample inputs of the first can vary independently through step 5.
Steps 6 through 31 give both receivers the same low line. From step 32
on, the two streams and the take signal can change freely, with the
same inputs to both copies. The clock alternates every formal step.

The proof compares frame, valid and each valid bit from step 4 on. It
checks there is no frame or valid bit during the initial quiet period.
It covers different internal states at step 8 and a valid one bit in a
frame in each of the three modes. A binary proof cannot model a floating
pin. The separate gate simulations show the effect of that input.

**What I did not check.** The 13 quiet clocks are a sufficient interval
for this proof. I did not find the shortest interval, simulate analog
pin behaviour or check a physical link.

## Compare different routes

Save the output of the four runs. Check it against the routed
layout record for exactly that netlist. For example, for the
initial 47% layout use the following commands.

```sh
python3 -B "$here/check.py" "$candidate" "$netlist" > receive.log
python3 -B "$here/observe.py" "$here/../results/routed-47.json" receive.log
```

[The transcript check](observe.py) looks for the netlist hash, both
controls and the two runs with opposite input levels. For each run it
checks 18 observations around reset. It computes the expected levels
from the pad value, clock edge and reset length. This is a check on
the reported events. The simulator checks every edge while it runs.

The [saved runs](receipts.json) share one [transcript](startup.txt).
The first line of each run is `Netlist ` followed by that run's full
netlist hash. Every remaining line matched byte for byte after taking
out the local directory before `receive.sv` and dropping the final
blank line. [The test](../test_startup.py) rebuilds each transcript,
checks its full hash, repeats the edge checks and tries six deliberate
errors, including the wrong netlist and a bad reset edge.

```sh
python3 experiments/design2/test_startup.py
```
