# Does a different setting expose another PIO timing rule?

**No. A Pico W ran all 3,000 cases twice on December 27, 2026, and none
differed from the predictions.** They were written down before the first
run. The [readings](readings-2026-12-27.txt) are kept as printed.

Changing how many bits trigger a refill can move the next OUT by one tick.
Could another such rule show up when we change settings on real programs?
It did not in these cases. That does not prove that none exists: the
settings and steps that were not tried are listed below.

## Run on a Pico W

Use a freshly power-cycled RP2040 Pico W with stock 125 MHz MicroPython,
no startup program and USB only. Leave every header pin disconnected.
Close other serial tools. Use a dedicated board. The script takes over
PIO0, including stopped programs that its checks cannot detect.

From the checkout root in Windows Command Prompt, with Python 3.11 or
newer and a fresh filename, run

```cmd
py verif\silicon\changed\changed.py run COM9 changed-readings.txt
py verif\silicon\changed\changed.py compare changed-readings.txt
```

The first command downloads missing [public inputs](../public/sources.csv)
from raw.githubusercontent.com, checks their hashes, runs each case twice
and compares. The second compares offline. No packages are needed.
We allowed ten minutes for it. The time of the real run was not noted.

[board.py](board.py) checks reset registers before each batch. Instruction
memory can contain anything. We write the words we use. After success or
an exception it stops the machines, restores GPIO1–5 and resets only PIO0.
Power loss or a firmware crash can prevent cleanup.

## Read a difference

Ticks start at one. The report shows the first **visible** difference per
trial. A cause may lie earlier. Check whether the two trials agree.

* In 2,400 cases each tick advances SM0 once, including delays and stalls.
  Each seven-digit hex sample gives PC plus IRQ0 in bit 5, FIFO levels
  (RX then TX), output bits 7–0 and direction bits 3–0, in groups of
  2, 2, 2 and 1 digits. TX@10 adds the last word after tick 10.
  RX@10 removes one word if available. We clear IRQ0 between ticks.
  A helper supplies input bits. The trace stops after 28 ticks.
* In 600 fractional-divider cases a tick is one system clock. SM1 raises
  GPIO1 after seeing GPIO2 high. SM2 records both for 128 clocks, GPIO2
  in the high bit. Each eight-digit hex word holds 16 samples, oldest
  first. We ignore when the processor happens to stop the machines.

## What was missing?

[Public cases](../public/corpus.py) vary data, dividers and nine late
feeds. Each program keeps its own thresholds, directions and FIFO join.
The [reader](../public/reader.py) samples wires and final levels, with
a short PC check around late feeds. It does not trace both FIFO levels
through every retry. I2C already uses optional direction side-set and SPI
uses IFEMPTY. Public EXEC parents have zero delay. The
[earlier replay](../pairs/prior.tsv) shows no public MOV STATUS,
PUSH IFFULL or nested OUT EXEC.

[Single-machine random cases](../pico_random.py) vary thresholds, directions
and conditional transfers, including IFFULL. The [first](../pio_machines.py),
[second](../pio_second.py) and [third](../pio_third.py) paired generators
include fractional clocks, optional side-set, delayed EXEC, joined queues
and MOV STATUS across the three sets. Their child choices do not chain
OUT EXEC into OUT EXEC. [Step pairs](../pairs/README.md) release stalls
with threshold eight, right shifts and separate queues.

[cases.py](cases.py) uses seed 204012 and 16 public declarations. It varies
one or two settings per case in a common test fixture. The I2C group uses
short command frames with controlled children, including nested EXEC.
Two declarations share an output loop, leaving 2,931 distinct board
inputs. Some settings never take effect within the window. We cannot see
every data error or test complete peripherals.

The stepped model reached 444 cases with PULL IFEMPTY, 141 with PUSH
IFFULL, 123 with MOV STATUS, 88 with nested OUT EXEC and 1,698 where a
stall ended. Of 730 distinct consecutive [step pairs](../pairs/steps.py),
530 are absent from the earlier tables. Those tables describe model
replays and include predictions made before the refill fix.

## Offline checks

[Predictions](expected.tsv) use the unchanged model at PIO_COMPAT 0x50.
SHA-256 binds the uploaded script (LF text) and each input tuple. The log
identifies the prediction file. From the checkout root with Verilator
and the repository's Python test environment, run

```sh
sh verif/silicon/third-build.sh
cd verif/silicon/changed
python check.py ~/.mimic-pio-sources /tmp/third-core/third.so
python coverage_steps.py ~/.mimic-pio-sources
python -m pytest -q test_changed.py
```

The comparator checks every simulated clock of both runs, including bus
accesses, machine state, dividers, IRQ, pads and FIFO contents. It allows
140 clocks for the 128-sample capture. USB, the reset controller, physical
wires and processor timing are outside this simulation.

The model and Verilog agreed for 4,423,867 simulated clocks. Removing
one rule at a time in memory changed these case counts relative to the
frozen traces. The first case is numbered zero.

| Change | Different cases | First case |
|---|---:|---:|
| Release IRQ WAIT only on a tick | 92 | 602 |
| Drop the EXEC parent's delay | 264 | 604 |
| Apply the divider carry early | 531 | 0 |
| Give WAIT GPIO the extra input stage | 600 | 0 |
| Refill immediately after passing the threshold | 891 | 600 |
