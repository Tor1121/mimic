# A logic analyser that is only a program

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Input 30 can record a second registered match. Keep PAD_INPUTS clear to see virtual signals. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

The chip can record its own pins: up to 1,216 samples of one pin, a sample
a clock, starting at a level or an edge of any pin. The sampling loop is one instruction. Edge triggers
add two waits and each relay runs two instructions. This version uses
up to 38 words of queues. The separate [store recorder](../sw/tests/test_store_analyser.py)
keeps up to 1,024 samples of 16 bits, including samples before the trigger.

*New here? [start-here.md](start-here.md) explains what a program for this
chip is.*

> **Why it is in this repository.** The competition asks whether the chip
> can do things it was not designed for. A logic analyser on such a chip is
> not a new idea: other entries build one in hardware. Here the question
> came up when the hardware was finished, and the answer needed no change
> to it.

## Using it

Run this from `sw/` in Python. The model starts pin 2 high, then drives
it low while raising pin 3. With a board, use [the UART example](../sw/board/la_demo.py)
for a real source of edges.

```python
from mimic.drivers.logic_analyser import LogicAnalyser, to_vcd
from mimic.sim import Sim

sim = Sim()
host = sim.host
sim.pads_in = 1 << 2

# With a 40 MHz chip clock, dividing by two gives a 50 ns sample period.
la = LogicAnalyser(host, first_pin=2, pins=2, div=2)   # pins 2 and 3, every second clock
la.arm("falling", 2)                                   # start when pin 2 falls
sim.run(20)
sim.pads_in = 1 << 3
sim.run(2000)
if not la.done():
    raise RuntimeError("capture incomplete, check the trigger and clock")
samples = la.read()                                    # oldest first
assert len(samples) == 608 and samples[0] == 2
with open("capture.vcd", "w") as output:
    output.write(to_vcd(samples, pins=2, period_ns=50, first_pin=2))
```

[Queue capacity](../sw/tests/test_logic_analyser.py#L40-L51) is 8 words
plus 10 per relay. With three relays that is 38 × 32 = 1,216 bits,
or 608 two-pin samples. The VCD file opens in GTKWave, Surfer or PulseView.

| Setting | Choices |
| --- | --- |
| Pins | 1 to 32 next to each other, from any first pin |
| Rate | The clock divided by anything from 1 to 65,536, fractions allowed |
| Trigger | None; a pin high or low; a pin rising or falling. Any pin, not only a recorded one |
| Machines used | The one that samples and as many after it as you give it; the rest keep running |

"Pins" here are everything a program can read: the 16 pads, the eight IRQ
flags (pins 16 to 23), CRC status (24 and 25), pad match (26) and
frame arrival (27 with `PAIR_EN` and `MANCH`) or pair activity (27 with `PAIR_EN`
and no `MANCH`). Otherwise 27 reads zero, as do 28, 29 and 31. Pin 30 reads PIN_MATCH_B.
So a recording can start when another machine raises a flag, and
can show the flags next to the pads.

With `SYSCFG.LOOPBACK` set, a pad reads what the chip itself drives, so one
machine can record what another sends with no wire between them.

## How it works

```
.program logic_analyser
    wait 1 gpio 0       ; the trigger: pad 0 high ...
    wait 0 gpio 0       ; ... and then low
.wrap_target
    in pins, 1          ; a sample every tick, until the queue is full
.wrap
```

- **Sampling** is `in pins, N` wrapped onto itself. While there is room, this takes
  one tick, so there is a sample at every tick and no instruction between two
  samples. With autopush the machine hands over a word whenever one is full.
- **The trigger** is one or two `wait` instructions in front. A level needs
  one; an edge needs two (wait for the other level first).
- **Memory** is the FIFOs. The sampling machine joins its two into one of
  8 words. Each machine after it runs the two-instruction `relay` with its
  FIFO link on, and adds 10 words. [architecture.md](architecture.md)
  explains FIFO links.
- **The end.** When the queue is full the sampling machine waits for room.
  The chip notes that in a register (`FDEBUG`), the host sees it, stops the
  machine, and reads the words at its own pace.

| Machines used | Words | Samples of 1 pin | of 2 pins | of 8 pins | of all 32 |
| --- | --- | --- | --- | --- | --- |
| 1 | 8 | 256 | 128 | 32 | 8 |
| 2 | 18 | 576 | 288 | 72 | 18 |
| 3 | 28 | 896 | 448 | 112 | 28 |
| 4 | 38 | 1,216 | 608 | 152 | 38 |

## What it cannot do

For nonadjacent pads, use [PadAnalyser](../sw/mimic/drivers/logic_analyser.py).
For example, `PadAnalyser(host, [11, 0, 4])` returns three bits per
sample in that order, using the space for a 12-bit window. Calling
`arm({9: 1, 7: 1})` reserves the shared match unit and waits for
both pads high. At one sample per clock the first sample is two clocks
after the pattern. A single-pin WAIT still takes one. The limits below apply to both FIFO recorders. The
[store recorder](../sw/tests/test_store_analyser.py) can retain samples
from before the trigger.

- **It is short.** 38 words is enough for a few UART bytes or an I2C
  address and a byte. A bench instrument holds millions of samples. A slower
  rate stretches the time covered, not the number of samples.
- **Nothing before the trigger is kept in FIFO mode.** At one sample per
  clock a single-pin trigger gives the first sample one clock later.
- **Wide and fast at once needs the short queue.** A relay passes a word
  every two clocks. Up to sixteen pins a word lasts at least that long, so
  any rate is fine. With more than sixteen pins a word is one sample, so
  the fastest rate with relays is every second clock; at every clock only
  the sampling machine's own 8 words can be used. The driver refuses the
  combination that would lose samples.
- **The machines it uses do nothing else** until the words are read.
- **Ordinary pad inputs arrive two clocks late** unless their individual
  synchronisers are bypassed. The host SPI clock has a separate path.
  In [this one-sample-per-clock test](../sw/tests/test_logic_analyser.py#L146-L160),
  an edge at clock 0 ends the wait at clock 2. The sample at clock 3
  contains the pad levels from clock 1. That calculation assumes no bypass.

## How it was tested

Mostly on the software model of the chip ([sample, relay and trigger checks](../sw/tests/test_logic_analyser.py)
in `sw/tests/test_logic_analyser.py`, 72 tests). The Verilog is compared with that model clock by clock under
random programs ([verification.md](verification.md), "Lockstep").

One run goes through the chip's Verilog itself. `sw/board/la_demo.py` is a
script for a board: a UART machine sends eight bytes, the analyser records
the pad, and the script decodes the bytes from the samples. It runs on the
model, under MicroPython, and in the simulation of the FPGA board
(`flow/fpga/de10_standard/sim`), where it reaches the chip's Verilog
through the SPI pins only and reads back what was sent. On December 8 it
ran on the real board and read back what was sent there too; the
[board instructions](../flow/fpga/de10_standard/README.md) have it as part
of step 2.

| Question | Test |
| --- | --- |
| Is any sample missing, doubled or out of place? | The pads carry a pattern that differs at every clock; every recording is compared with it, at 1 to 16 pins with 0 to 3 relays, at slower rates, with a fractional divider, and with all 32 pins |
| Is the rule about relays needed? | The refused combination is forced, and samples are lost |
| Do the triggers start at the right clock? | Level and edge, both polarities; an edge trigger ignores a level that is already there and the wrong edge |
| A UART recorded | One machine sends three bytes, another records the line through the loopback from the start bit on; the bytes are decoded from the recording |
| An I2C transfer recorded | Raspberry Pi's own I2C controller writes to a modelled target; the recording, started by SDA falling, is read by the I2C decoder and says the same as the wires |
| Eight pins of a running chip | A counter on eight pads, recorded every clock |
| A slow host on the real bus | Through the SPI port, with the host looking thousands of clocks late: the words wait |
| Are the tests alive? | 20 faults planted in the driver one at a time ([fault script](../sw/tests/plant_la_faults.py)): all 20 make a test fail |

One thing the tests showed that was not planned: a relay's pace. The first
design note said "the relays must keep up" without a number. The tests gave
it (a word every two clocks), and the driver's rule comes from that.
