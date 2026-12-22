# Side-set while a machine retries

An issue can have two writers inside one machine. A side bit takes
priority over the main write at its assigned position, even if the
instruction stalls. The direction and level planes are separate.
A later poll of an already retired IRQ in measured mode does not
issue the instruction again. A sticky main writer can still be
visible during that poll. The [D3Y program](irqwait/README.md)
shows the effect of the one-time side-set on a contended bit.
That check uses complete RTL and compares with Pico latch readings.

## What is checked

[The independent reference](side.vh) chooses an arbitrary five-bit
target. The [driver](sideproof.py) binds it separately to every
state-machine parameterization on E1 and E2. The universal query
takes an arbitrary current state and arbitrary inputs with reset
deasserted. It places no limits on instruction, divider, prior phase,
FIFO state, relative flag number or any of the four option bits at
the SM boundary. All 32 writer positions are considered, including
ones that do not reach physical pads.

* Select the slot or memory word. Reconstruct issue eligibility from
  forced execution, enable, divider residue, pending wait and delay.
  Compute side data by aligning the raw field with a left shift.
  Enumerate the five possible destinations forwards, wrapping at 32.
  Clip width to five and remove the optional enable from the data.
* Check both masks and values after the priority mux, with no exception
  for stall or the automatic second Manchester half. For ordinary main
  writes the proof starts at the main masks and aligned data. For the
  second half it checks the two level bits and absence of a direction
  replay independently, using the pending flip, current first-half
  request, main-write requests and stored level.
* Decode all WAIT sources from the word, pins, configuration and IRQ
  flags. Verify both stall indicators, the exact IRQ clear mask and
  absence of a main write, jump, IRQ set or EXEC issue. For source 3
  the ordinary extension selects JMP_PIN plus the low two index bits
  modulo 32. V0 suppresses this stall. Side-set still follows the
  instruction. This is an implementation check on the chip, including
  the choice made for reserved words. It does not assign a portable
  meaning to reserved encodings on the RP2040.

The query proves a combinational predicate for every pre-edge state.
The reset examples below check that particular overlapping requests
can occur. They do not prove scheduling over an unlimited run.
The [four-machine comparison](README.md) checks the merge from the
writer ports onwards. This test alone covers neither the package nor
electrical timing.

## Witnesses

Seven one-frame searches on each SM0 check a JMP_PIN mismatch in
four option settings, a disabled optional side write, a clipped
field wrapping from 31 to 3 and a pending IRQ poll. Four additional
searches use reset and three successive active clocks at the
standalone SM interface. The divider is one, the configured JMP_PIN
is 3 and the pins read zero.

1. Supply `6001` (coded OUT PINS, 1) followed by `30e0` twice
   (WAIT with source 3, polarity 1 and mandatory side 1). On the
   first WAIT the returning Manchester half requests a low on bit
   0 while side-set requests a high. The next WAIT still stalls.
   Run once with side-set targeting levels, then directions. On
   the direction run, the low level and high direction coexist.
2. Leave the machine disabled and force `38e0` (the same WAIT
   with optional side 1). The next two clocks both attempt the
   forced instruction and drive the side bit. Repeat for directions.

The memory word is an input to this boundary. No program loader is
required for these witnesses. Here a SAT model falsifying the claim
that the named event is always zero demonstrates activity. The
universal query is separate.

## Fault controls

A separate temporary SM0 from E1 has a four-bit fault selector.
Require the original property to pass with the selector zero. Each
nonzero test selects just one changed expression. Three alter WAIT
source 3, three alter the optional gate, clipping or stalled side
writes, and three damage the returning half or its overlap on one
plane. Each must falsify the same property under the corresponding
condition. The reference is added after the edits.

## Repeat

Use [the staged hardware](../README.md) and a fresh proof directory.
The command leaves the instrumented sources, Yosys commands, solver
logs and VCD activity or fault witnesses there. An optional `--resume`
accepts completed local jobs after comparing the generated hardware
and proof text byte for byte, checking the solver verdicts and checking
each expected trace. A fresh run is the independent reproduction.

```sh
set -e
lab=experiments/design3/merge
nice -n 10 python3 -BS "$lab/sideproof.py" "$work" "$work/side" > "$work/side.json"
cmp "$work/side.json" "$lab/side.json"
```

[All eight original instances passed](side.json). Both SM0 runs
reached all eleven witnesses. The instrumented SM0 passed with no
fault selected and rejected all nine individual faults. The case
hashes cover generated Verilog, the query hashes cover the parameter
settings and Yosys commands with the staged source path replaced by
`SRC`. The check adds no hardware.
