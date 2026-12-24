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

## A 1 MB/s stream with a one-clock penalty

One machine can carry a full stream of useful data during a continuous
queue of page requests from the other three. Here is a way to do it at
48 MHz without adding any logic to the chip. Run the filtered quad-write
port at 8 MHz and let each byte take 12 system clocks. Extra gaps may
be any whole number of **three** clocks.

The [five pin captures](bridge-d2.json) use the same 141 boot transactions
and the same 12 rising edges on GPIO7. Their positions cover all 12
clock phases. Machines 0 and 1 reload their programs continuously. Machine
2 responds to the rising edge by requesting its own page. Machine 3
pulls the host bytes from its FIFO. It presents data on GPIO0…3,
a clock on GPIO4 and a low-nibble flag on GPIO5. The observer reads
both nibbles at rising edges. The 512 bytes cover each possible value
twice. The bit rate given above excludes the command header and select
timing.

The C2 and D2 packages produced identical reports for all five
stimuli, 212,172 clocks on each. The independent reader also caught
all nine corruptions on each set. The table gives the longest
observed wait of machine 2. The proven bounds above allow different
request times and competing traffic.

| Order and host traffic | Bytes recovered | Replies | Longest wait to release | Page issues delayed by one clock |
|---|---:|---:|---:|---:|
| Fair, idle | 0 | 12 | 261 | 0 |
| Priority, 12 clocks/byte | 512 | 0 | — | 1 |
| Fair, 12 clocks/byte | 512 | 12 | 262 | 1 |
| Fair, one extra clock per byte | 512 | 12 | 312 | 510 |
| Fair, six extra clocks every 19 bytes | 512 | 12 | 262 | 1 |

Each capture includes the boot sequence. The last column counts
conflicts across the whole run including both workers. It comes from
an independent schedule reconstructed from the inputs. The reader
checks **every** page-completion marker on the four output pins.
The three clients raise their pins one clock after release. Machine
2 captures the request three clocks after the GPIO edge. Its 12
input events count as a single outstanding request in the priority
case. Once it stalls it cannot execute a new wait. See the
[unbounded proof](../README.md) for what happens after the trace ends.

### Why the extra clock suffices

The page engine issues a word every three clocks. Its last command
jumps into the new program. From that command to the next page's
first word is also three clocks. FIFO accesses at the host port take
one slot and have priority over those issues. If the series ever
collides, the page work slides one clock later and stays out of
the host's slot until the queue empties. Skipping a transfer leaves
the phase unchanged. Stretching **each** byte by one clock walks
through all three phases and loses that protection.

The [induction](phase.sv) applies to the actual store and sequencer.
It assumes fair order, no queued host write, no refill in progress
at entry, normal page execution and no receive stream accessing
the host pointer. It admits reads and writes to any FIFO register
on one fixed residue modulo three, and the four safe status reads
at any time. The [decoder check](prove.py) verifies those addresses
against the staged core. The proof permits more strobes than
the serial port can produce. Keep the physical port limits above.

Use the idle case's clocks left in service plus 99 for each further
turn. Allow one extra clock only if the next issue is in the host
slot. For a jump already executing, consider the issue two clocks
later. The resulting number strictly decreases on each step with
the request outstanding. The extra clock cannot reappear after a
conflict while the engine stays busy. Hence **298 clocks to grant
and 397 to release** cover any fresh request, including traffic.
An already queued second request by the active machine takes at
most 397 and 496 respectively. A freshly reset, idle engine does
not always use the extra clock. The test reaches four-way starting
budgets of both 396 and 397. Letting the host move off phase
breaks the proof as intended. See the receipts for [C2](phase-c2.json)
and [D2](phase-d2.json).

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

For the service proof and useful stream, use Verilator as well.
The package harness has two sockets. Only the first participates.
The decoder checks the second socket's exact idle sequence.

```sh
cd "$traffic"
PYTHONPATH=.. python3 -B phase.py "$chip" "$work/phase"
PYTHONPATH=.. python3 -B phase.py "$chip" "$work/phase" --review
bash "$lab/learn/waveforms/package.sh" "$chip" "$work/socket"
export PYTHONPATH="$chip/sw"
python3 -B bus.py "$work/stream" --sim "$work/socket/obj_dir/chain"
python3 -B check_stream.py "$work/stream"
```

The last step reopens the five original files and checks nine
corruptions in memory. It changes the page marker, data, clock,
nibble flag, direction, record count, input length, SPI data
stability and command. For the full FIFO sweep, compare all
51 marker times for [C2](loaded-c2.json) and [D2](loaded-d2.json).
The package outputs match across all 52,870 clocks and 2,902
SPI writes. To repeat the marker test
on gates, set `PDK_ROOT` and pass `--gates` with the routed
Verilog file to `loaded.py`.
