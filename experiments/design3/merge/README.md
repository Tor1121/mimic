# Four writers meet on the same clock

On clock 235, pin 0 starts driving high and pin 3 stops driving.
Two machines withdraw their writes while two others supply **new**
data on that same edge. The data and output enables resolve separately.

For the visible difference on E1, see [one hidden bit](MOV.md).
Two driven pins swap their steady values when the hidden bit
changes. [The transfer check](TRANSFER.md) establishes that the E1
writer-port graphs match both proven C2 graphs exactly.
[A separate watchdog test](WATCHDOG.md) found a retained delay on
E1. [The E2 sweep](RECOVERY.md) verifies the first recovery issue
for every delay length and both paths to that condition.

## Checked so far, 22 December, 21:17 UTC

| Evidence | C2 | D2 |
| --- | --- | --- |
| [FF / latch](contract.sv) assertion sites | [17 / 19 passed](proof-c2.json) | [17 / 19 passed](proof-d2.json) |
| Activity models per storage choice | 3 of 3 | 3 of 3 |
| Deliberate faults caught by SAT and by replay per storage choice | 16 of 16 | 16 of 16 |
| Proof driver CPU time, including all controls | 133.64 s | 138.36 s |
| Uncut core, 246 clocks per clean case | 7 passed, 4 faults detected | 7 passed, 4 faults detected |
| Uncut FF package via SPI | [Both 30,132-clock runs checked](wire-c2.json) | [Both 30,132-clock runs checked](wire-d2.json) |
| Uncut behavioral latch package via SPI | Deferred | Deferred |

The proof receipts cover the writer-port property and fixed
four-state replay. Combined latch receipts are deferred. Both clean
package runs gave the expected change on clock 23,344 and read
all twelve responses, including the quad FIFO word.
The core tapes were byte-identical across C2 and D2, including the
four altered inputs. The FF package stimuli and complete captured
responses also matched byte for byte across C2 and D2. All checks
here are digital and add no hardware.

## Try the four programs

[The programs](release.pio) use 6, 6, 4 and 4 words respectively, one
TX FIFO word each, no store and no interrupts. SM0 changes eight levels
and SM1 changes eight directions every clock. SM2 and SM3 have higher
priority. Both use sticky OUT and shift nine bits onto eight lanes.
Their ninth bit controls the write. The first field claims the pins
through a delay. Both second fields have that bit clear. Their data
would be `96/c9` if the writes were enabled.

These are hexadecimal **level / output enable** pairs immediately
after rising edges of the core. Clock zero is the first record of
the replay after reset. The last host write is on clock 231.

| Clock | SM0 and SM1 | SM2 and SM3 | Visible pair | Driven high bits |
| ---: | --- | --- | --- | --- |
| 232 | Pull | Pull | 00/00 | 00 |
| 233 | a5/53 | 5a/ac | 5a/ac | 08 |
| 234 | f0/ff | Delay, retain claim | 5a/ac | 08 |
| 235 | 0f/33 | Both transparent | **0f/33** | **03** |
| 236 | 69/3c | Park | 69/3c | 28 |
| 237–239 | Park | Park | 69/3c | 28 |

Both pairs of machines update the same eight pins. The level register
keeps a value even for a disabled driver. The last column masks it by
the enable. The host reads both registers and all four shift counts
afterwards. Each transparent OUT still used nine bits, bringing both
upper counts to 18.

The [core trial](release.py) predicts these values without consulting
the emulator or searching the trace for a match. Delaying just SM2
by a clock gives `5a/33` on 235. Delaying just SM3 gives `0f/ac`.
With no lower write that clock, the result stays `5a/ac`. Other
controls change the lower data, keep the upper field opaque or turn
the option off. With the option off, the delay exposes `f0/ff` and
the next OUT writes `96/c9`. Flipping one TX bit for SM0, SM1, SM2
or SM3 separately while retaining the original expectations first
fails at 235 in all four cases.

## Reach the pins through SPI

[The second trial](pins.py) runs the same bus tapes on the staged
emulator, including the changed TX words. It also uses [an uncut
four-state package simulation](pins.sv) with FF configuration storage.
Only the external digital ports are connected. The host sends the
original 78 setup writes via SPI mode 0 at one SCK per eight system
clocks, equivalent to 6 MHz at 48 MHz.

The pin trial starts with reset on clock 0. The last rising SCK of
the enable write is on 23,336. The filter and synchronizer take the
bit and the core samples the write on 23,340. The four machines pull
on 23,341. Both overlays should withdraw on **23,344**, the first
clock with chip select high. These offsets are fixed before running.
After the handoff the host reads the pad registers and shift counts
over SPI. A second waveform changes one bit of SM3's FIFO data on
MOSI during clocks 22,928–22,935. Nothing else in the stimulus
changes. At the handoff the expected error is `0f/c9` in place
of `0f/33`.

After the programs park, the host writes the two inversion registers.
This changes the low levels and enables separately to `e3/a0`, while
the raw registers stay at `69/3c`. It enables the interrupt pin and
then reads `5ac3960f` from a FIFO on four wires. A pull, a move and
a push through SM0 put that word there. The IRQ must give way to the
read, reappear afterwards and disappear when switched off.

[A separate reviewer](wirecheck.py) predicts the XOR of all 24
outputs on **every** clock between the good and altered runs. On C2 and D2,
enables differ for 6,788 clocks and MISO for exactly 106. Each OE read
has six differing data bits, eight clocks apiece. The first bit of
the next prefetched word is also visible for five clocks before
filtered deselection. That gives 53 per read. The reviewer catches
eight edited samples or sequences. Delaying either MISO difference
by one clock preserves every normal SPI sample, yet fails this check.

Each tape has 30,132 clocks. The observer checks both bidirectional
output buses every clock, the dedicated GPIO or IRQ bits when routed
to their pins, and all 792 status bits, 352 single data bits and
eight data nibbles just before rising SCK. It rejects unknown output
digits even between these sample points. The test uses zero for
`uio_in`. There is no physical load or board in this simulation.

A [second storage run](storage.py) repeats both pin waveforms.
It defines the package's existing cell switch only around the top
source, so the top chooses latch storage and the configuration
elements use their behavioral latch model. The runner checks all
171 elaborated storage parameters and compares the hierarchical
names of all 2,963 stored and 177 fixed configuration bits. These
counts cover configuration and instruction memory, not all chip
state. An independent decoder recovers all 99 SPI commands from the
actual input records, checking clock cells, select margins, addresses
and data. Both digital models must agree at every output sample, even
between SPI data bits and after the deliberately changed input.

## What holds for any writers

For **each** of 16 levels and eight enables, take the highest-numbered
machine whose mask bit is one. Use its data bit. When every mask bit is
zero, retain the prior register bit. Reset clears both banks. Independent
inversion registers act on the result.

[Extraction](extract.py) starts at the actual package top for four
machines. Yosys reads the core, configuration elements and wrapper.
The seven peripheral types supply their real port declarations.
The cut uses all four 32-bit mask and value ports on each machine,
before the core packs the physical lanes. Their 512 bits vary
independently. This includes arbitrary stale data on a masked lane
and arbitrary high bits outside the pad range. The extractor checks
the exact low lanes reaching the output cone and retains the original
drivers and state all the way to the package connections. No core
merge expression is copied into the test.

The independent [contract](contract.sv) uses a per-bit truth table
for the sixteen sets of writers. It also checks both stages of reset
release, the two inversion registers and the routing to the pins.
On the dedicated outputs, MISO owns bit 3. The quad read takes
bits 2–0. Otherwise IRQ can replace GPIO10 on bit 2. These checks
use arbitrary SPI outputs and sequencer controls. The reset assertion
covers the pad registers and enables. The cut SPI signals remain
free even during reset.

A Yosys SAT query checks the transition with arbitrary prior state
and arbitrary inputs. The only initialized bit tells the checker
when it has seen one sample. There are no assumption cells or
extra constraints in the clean proof. Assertion counts include wiring
equalities which can simplify to true. Two frames suffice because
**every** pair of adjacent samples must satisfy this rule, independent
of what happened before the pair. The check covers both configuration
storage choices separately. FF storage loads on setup. A behavioral
latch follows its input while open on go and otherwise retains its
last sampled value.

## How to tell the check is active

* Three separate SAT queries require models for reset release,
  simultaneous handoff followed by a no-writer clock, and the package
  overrides. Only these witness queries constrain the clean inputs.
* The [43-edge replay](replay.py) runs the extracted Verilog before
  the formal reset and latch conversion. It starts from reset, uses a
  separate Python selector, sees all 16 writer sets on every one of
  24 lanes and sees both winner values for each nonempty set.
* [Fifteen source faults](faults.py) run one at a time on temporary
  copies. They include giving SM0 first priority, leaking stale data,
  swapping lanes and bypassing inversion or overrides. A sixteenth
  fault resets level bit 0 high in the extracted netlist. Each must
  fail the assertion check **and** the fixed replay. With no fault
  selected the instrumented design must pass as well.

[A separate WAIT and side-set proof](SIDE.md) covers arbitrary
stalls and both planes even on a returning Manchester half for all
eight E1 and E2 instances. [The observed IRQ WAIT case](irqwait/README.md)
shows the difference on a shared bit after the two machines park.

The [single-machine proof](../step) checks how ordinary PIO produces
its mask and data. This proof starts at those ports and accepts even
unreachable combinations. It covers the merge for any producer,
including extensions, without proving any extension's own decisions.
The formal results concern sampled, two-state digital logic after
`async2sync`. They exclude glitches, metastability, library-cell
behavior, electrical contention and the external device's semantics.
These tests add no gates and make no new claim about routed timing.

## Reproduce

Start with [staged C2 and D2 trees](../README.md) under `$work`, and
fresh result directories. Use Python 3.10 or newer, Yosys (tested
with 0.65+71), Icarus Verilog (tested with a 14.0 development build)
and Verilator. The storage audit reads the Icarus textual VVP image
and depends on its parameter and scope syntax. The core program check
uses each staged tree's own compiled simulator. The package check
builds directly from the staged source. Existing tests stay unchanged.

To reproduce the completed proof receipts without waiting for any
uncut package simulation, use these commands.

```sh
set -e
lab="$PWD/experiments/design3/merge"
for v in c2 d2; do
    nice -n 10 python3 -BS "$lab/prove.py" "$work/$v" "$work/full-$v"
    nice -n 10 python3 -BS "$lab/review.py" --proof-only "$work/$v" "$work/full-$v" \
        > "$work/proof-$v.json"
    cmp "$work/proof-$v.json" "$lab/proof-$v.json"
done
```

For the full check start with fresh result directories. The last
comparison requires the combined receipts when available.

```sh
set -e
lab="$PWD/experiments/design3/merge"
for v in c2 d2; do
    chip="$work/$v"
    make -C "$chip/verif/replay"
    nice -n 10 python3 -BS "$lab/release.py" "$chip" "$work/core-$v" > "$work/core-$v.log"
    nice -n 10 python3 -BS "$lab/pins.py" "$chip" "$work/core-$v" "$work/pins-$v" > "$work/pins-$v.log"
    nice -n 10 python3 -BS "$lab/wirecheck.py" "$chip" "$work/pins-$v" > "$work/wire-$v.json"
    nice -n 10 python3 -BS "$lab/storage.py" "$chip" "$work/pins-$v" "$work/latch-$v"
    nice -n 10 python3 -BS "$lab/wirecheck.py" "$chip" "$work/latch-$v" > "$work/latch-wire-$v.json"
    cmp "$work/wire-$v.json" "$work/latch-wire-$v.json"
    nice -n 10 python3 -BS "$lab/prove.py" "$chip" "$work/full-$v"
    nice -n 10 python3 -BS "$lab/review.py" "$chip" "$work/full-$v" \
        "$work/core-$v" "$work/pins-$v" "$work/latch-$v" > "$work/merge-$v.json"
    if test -f "$lab/$v.json"; then cmp "$work/merge-$v.json" "$lab/$v.json"; fi
done
```

The [reviewer](review.py) reads the jobs, solver verdicts, VCD witness
values, fault selectors, sampled outputs and core and package records.
A fresh run is needed to establish that a particular simulator came
from the stated inputs. A receipt alone cannot prove that provenance.
