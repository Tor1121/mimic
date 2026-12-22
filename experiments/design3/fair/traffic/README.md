# Can a busy SPI host starve a machine?

No, while the fairness setting and the selected request are
preserved. The package cannot produce a strobe on every clock.
A testbench driving the register bus directly can. This difference
matters when predicting the longest wait.

Use [the sharper idle-host bounds](../README.md) when possible.
The numbers here also cover adversarially timed reads and writes.
They are **upper bounds**, in core clock edges.

| SPI inputs during service | Grant | Through release | Through release of an earlier duplicate |
| --- | ---: | ---: | ---: |
| Silent host or only the four safe status reads | 298 | 397 | 496 |
| High and low at least 4 samples, either fixed filter setting | 318 | 424 | 530 |
| One half at least 3, the other at least 4, fixed filter | 321 | 428 | 535 |
| At least 3 each, either fixed filter setting | 326 | 434 | 542 |
| One half at least 2, the other at least 3, fixed filter | 332 | 442 | 552 |
| At least 2 each, either fixed filter setting | 341 | 454 | 567 |
| Any digital samples, even changing the filter | 398 | 530 | 662 |

The host port specification still applies. At 48 MHz, use at most
6 MHz SCK for reads, 8 MHz for filtered writes and 12 MHz for
unfiltered writes. The bounds assume minimum **sample counts** in
both halves. Keep the setting and minimum dwell times fixed from
reset, or establish them at least six clocks before starting the
measurement. A short high time at the same average frequency is a
different case. Use the last row if unsure. A faster digital test
makes no claim about a physical SPI transaction or analog effects.

Count from capture to grant or release, excluding the capture edge.
A backlog can instead be timed from any clock where it is already
present. A duplicate means the active machine also has a pending
request when timing starts. Even a fresh request by machine 0 can
need an initial budget of 397 if a host write occurs on the capture
edge. At that point the idle-host shortcut for machines 0…2 need
not apply.

Throughout, the chip remains clocked and out of reset. Fair service
is on and stays on. Do not write PAGE_LOAD for the measured machine
from capture through release. A host can replace the request, change
SRAM before some words are fetched, write the instruction memory
itself, or disable a machine. The claim concerns completion of
service, independent of the usefulness of the loaded code.

## The cost of an interruption

Start with the [same store and sequencer](../progress.sv). For
either budget R, until its first zero, [one transition](charge.sv)
satisfies the following inequality.

    R(next) + 1 ≤ R(now) + cost

A quiet clock costs zero. A FIFO strobe can steal a bus slot and
costs at most one. A strobe to any other word can also launch a
sequenced write, for a total charge of at most three. These are
individual worst cases. Many strobes lose no time at all. The proof
admits arbitrary stream and memory inputs, new competing requests
and pending host retries. It also checks that the hold bit persists
until the right jump. The parent structural invariant checks page
identity. A [truth table](prove.py) computed from the core itself
checks the eight FIFO addresses and four positive controls over all
128 addresses. If a FIFO write can start a sequencer operation, the
one-clock charge fails.

## How often can the package interrupt?

* In [the SPI receiver](spacing.sv), count detected rising edges
  remaining to the next possible strobe and to the next possible
  non-FIFO strobe. A command prefix has 8 minus the bit position
  remaining, then at least one data edge. Four-wire FIFO words can
  be as short as two edges. A serial byte takes eight. Using the
  actual bit and byte counters, each bound falls by at most one per
  detected edge, and cannot fall on a quiet clock. The final edge
  requires a count of one. Immediately after a strobe the new
  budgets are at least 2 and 8 respectively. After a non-FIFO
  strobe both are at least 8. Chip deselection and arbitrary changes
  of word width are covered. This is a one-step induction.
* [The second check](dwell.sv) counts the sample clocks between
  rises in the actual synchronizer. Two suffice as a lower bound
  even without any input assumptions. With a fixed filter and at
  least L low and H high samples the checked pairs give L + H.
  A sliding window of that length following a five-clock prefix
  contains any pair closer than the claimed distance. Start it
  anywhere, with arbitrary receiver state. A [reset proof](start.sv)
  excludes earlier strobes at startup.
* The strobe has one clock of latency from the detected edge. Equal
  latency on both ends of the interval leaves the gaps unchanged.
  With q = 2(L + H), two successive FIFO strobes are at least q
  clocks apart. If either is a non-FIFO strobe the gap is at least
  4q. Without assumptions use q = 4. A separate [window](spi.sv)
  checks the shortest cases directly on the pin-to-bus path.

## From costs to clocks

In T consecutive clocks let there be n strobes, m of them non-FIFO.
The total charge is n + 2m. For T ≥ 6q this is at most ceil(T/q).

1. If all strobes are FIFO the bound follows from spacing alone.
2. In a mixed sequence there are at least m long gaps, since each
   run of non-FIFO strobes has at least one FIFO neighbour. Each
   long gap adds at least 3q to the basic q. Thus T is at least
   1 + (n − 1 + 3m)q.
3. If all are non-FIFO, ceil(T/q) is at least 4m − 3. That covers
   3m for m ≥ 3. For one or two, use T ≥ 6q.

It therefore suffices to allow ceil(R × q / (q − 1)) edges. Every
budget here is large enough for the argument. The independent
[dynamic program](rates.py) takes the best possible preceding
sequence of each type at every edge and checks the result, including
windows too short for the counting shortcut. It maximizes legal
*charges*, without assuming that the store can incur all of them.

## Repeat the checks

Use a staged chip in a fresh workspace as in [the idle case](../).
Use Python with assertions, Yosys and Icarus Verilog.

```sh
traffic="$lab/fair/traffic"
python3 -B "$traffic/prove.py" "$chip" "$work/loads"
python3 -B "$traffic/spacing.py" "$chip" "$work/edges"
python3 -B "$traffic/rates.py" --chip "$chip" --out "$work/windows"
python3 -B "$traffic/loaded.py" "$chip" "$work/markers"
```

The [pin experiment](loaded.py) uploads a marker program and
releases four waiting machines together. Four separate outputs
tell the observer exactly when each machine has started the new
program. A long quad-write burst addresses the same eight-bit
FIFO throughout each run. The queue becomes full. Its overflow
is intentional. The experiment observes **traffic**, with no
requirement to retain the data. Each sweep moves the trigger
through every relative clock phase.

To reproduce the log audit use the directories just produced.
It checks the SAT commands, imported assertion and assumption
counts, edge-distance counterexamples, strobe flags, and cost
witnesses against the staged sources.

```sh
python3 -B "$traffic/review.py" "$chip" "$work/loads" "$work/edges"
```
