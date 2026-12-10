# LPC (sigrok decoder `lpc`): report of the run

Started 2026-12-10 15:00:43 UTC (`date -u` at the first command).

Specification used: Intel Low Pin Count (LPC) Interface Specification,
revision 1.1, August 2002, document 251289-001, read from the address in
`verif/heldout/specs.tsv`. Nothing else about the protocol was read. The
decoder's source was not read; two lines of it appeared in a traceback that
sigrok-cli printed when the decoder stopped with an exception.

## Verdict: speaks part of it

The part: **the host role, read cycles (I/O read and memory read), at an
LCLK of 20 MHz** from a 40 MHz chip clock. For three contents drawn from
one seed (12 cycles each, I/O and memory mixed, random addresses and
bytes) the unmodified decoder at the pinned commit reads the pads from the
reference model and prints every field of every cycle as sent: START,
cycle type, address, both turn-arounds as 1111, SYNC 0000, the data byte.
Programs made wrong on purpose are not accepted.

What is missing from "speaks it", in order of weight:

1. **Speed.** The specification names a 33 MHz clock. A program needs two
   ticks for one clock period, so 20 MHz is the most a 40 MHz chip can
   make. Nothing in the document forbids a slower clock (it lets the host
   stop it), but 33 MHz was not shown and cannot be.
2. **Writes are done, but the judge cannot confirm them.** The program
   sends I/O and memory writes in the order the specification gives
   (ADDR, DATA, TAR, SYNC, TAR), and a bench peripheral written from the
   specification receives every byte. The decoder prints the right cycle
   type and address for them and then goes on in the order of a read (TAR,
   SYNC, DATA, TAR): it shows the two data nibbles under the name "TAR"
   with "expected 1111". The test checks exactly that much against it. I
   did not bend the write to the judge.
3. **Wait states, the error SYNC and the abort are done, and the judge
   cannot follow them either.** It takes wait SYNCs (0101, 0110) for data,
   and on an abort (LFRAME# low for four clocks with LAD 1111) it stops
   with `ValueError: negative shift count`. These are tested against the
   bench peripheral only.
4. **Not attempted:** DMA and bus-master cycles (LDRQ#), firmware memory
   cycles (START 1101/1110), SERIRQ, LRESET#, CLKRUN#, LPCPD#, LPME#, LSMI#.

## One thing done because of the judge, and why I think it is still the specification

Run as a black box on waveforms I made by hand, the decoder behaves as
if it did this: it acts on every sample at which LCLK is high and any of
its wires has changed; and it takes START not from the clock at which
LFRAME# is low, but from the next such sample at which LFRAME# is high
again. (A hand-made cycle with LFRAME# low for one clock or for two, START
on LAD during it, sampled on the rising edges, is read one nibble late
both times. With LAD changing one sample after the edge while LCLK is
still high, every nibble is counted twice.)

My first program was the plain reading of the specification: LAD and
LFRAME# both change while LCLK is low, LFRAME# is low across one rising
edge, every period is two ticks. The bench peripheral answered it. The
decoder did not read it: on the first run of four cycles it stopped with
`ValueError: negative shift count`. The variant kept in the test, where
LFRAME# again goes high together with LAD, shows why. For one I/O read of
0x02E4 (byte 0xA7), which the peripheral answers correctly, the decoder
prints everything one nibble late:

```
Start of cycle for a target          <- in fact CYCTYPE 0000
Cycle type: I/O read                 <- in fact the first address nibble
Address: 0x2e4f
TAR, cycle 0: 1111
TAR, cycle 1: 0000
TAR, cycle 1: 0000 (expected 1111)
SYNC, cycle 0: 0111 (reserved value)
SYNC, cycle 0: 0111
DATA: 0xfa
TAR, cycle 0: 1111
TAR, cycle 1: 1111
```

The delivered program differs in one place: in the START clock LCLK stays
high for two ticks, and LFRAME# goes high on the second of them, one tick
after the rising edge on which the peripheral takes START. For a
peripheral that is one clock with LFRAME# low and START on LAD, with one
tick (25 ns) of set-up and one of hold, which is what the document asks.
The cost is one clock period per cycle that is 75 ns instead of 50 ns. I
judge this to be inside the specification, but it was chosen to suit the
decoder, and a reader should know that. `test_the_judge_wants_lframe_high_a_tick_after_the_edge`
keeps the experiment.

For the same reason the decoder can only read a recording in which the
peripheral's nibbles change while LCLK is low or exactly one sample after
the edge. With LCLK high for one sample (the host role) that is always so.
In the second role I made the chip change LAD after the falling edge.

## The programs (`lpc.pio`)

| Program | Role | Instructions | Machines |
| --- | --- | --- | --- |
| `lpc_host` | host: I/O and memory read and write, wait states, error SYNC, abort when nobody answers | 32 of 32 | 1 |
| `lpc_target` | peripheral: answers I/O reads and writes | 31 of 32 | 1 |

Pads: LAD[3:0] on four bidirectional pads, LCLK and LFRAME# on two more.
No CRC unit, coder, watchdog or FIFO link is used.

`lpc_host`, in short. Side-set makes LCLK and LFRAME#; LCLK also runs while
the machine waits for a request. A request from the chip's host is two
words: how many nibbles to drive, how many SYNC clocks to wait, and the
nibbles (CYCTYPE+DIR, ADDR most significant nibble first, DATA low nibble
first). The program drives them, drives 1111, lets go, and waits for SYNC
with `jmp pin` on LAD[2] (1 in both wait codes and on an undriven bus, 0 in
"ready" and "error"). It then captures SYNC and two more nibbles and gives
them to the host. When the wait runs out it aborts the cycle the way the
document describes and gives the host 0xFFFFFFFF.

Two points a reader of the program should know:

- It is written for divider 1 with the input synchronisers on. Their two
  clocks of delay are then one LCLK period, which lets `jmp pin` (decide)
  and `in pins` (capture) look at the same SYNC nibble on two successive
  ticks. At another divider the two would see different nibbles.
- A request starts only when both its words are in the chip (a word that
  is still in the FIFO one clock later). Without that, over SPI, the cycle
  started on the first word and LCLK stood still for 661 clocks in the
  middle of it. A test over the SPI model found this; it is fixed and
  tested (`test_over_spi_the_bus_does_not_wait_for_the_host`).

## Rate, for a 40 MHz chip clock

- Host role: LCLK 20 MHz (two ticks a period, divider 1). An I/O read
  takes 13 clocks and a tick; back to back one starts every 31 chip
  clocks, 1.29 million a second. This is the fastest shown and the fastest
  possible.
- Peripheral role: correct at an LCLK period of 8 chip clocks (5 MHz) and
  slower (8, 12, 16, 40 tested); wrong at 6.

## What the decoder printed

Host role, I/O read of 0x02E4 (byte 0xA7) and memory read of 0x12345678
(byte 0x3C), as in every cycle of the three contents:

```
Start of cycle for a target          Start of cycle for a target
Cycle type: I/O read                 Cycle type: Memory read
Address: 0x02e4                      Address: 0x12345678
TAR, cycle 0: 1111                   TAR, cycle 0: 1111
TAR, cycle 1: 1111                   TAR, cycle 1: 1111
SYNC, cycle 0: 0000                  SYNC, cycle 0: 0000
DATA: 0xa7                           DATA: 0x3c
TAR, cycle 0: 1111                   TAR, cycle 0: 1111
TAR, cycle 1: 1111                   TAR, cycle 1: 1111
```

Host role, I/O write of 0x5B to 0x0CF8, sent as the specification orders
it (the peripheral stored 0x5B):

```
Start of cycle for a target
Cycle type: I/O write
Address: 0x0cf8
TAR, cycle 0: 1011                   <- DATA, low nibble
TAR, cycle 0: 1011 (expected 1111)
TAR, cycle 1: 0101                   <- DATA, high nibble
TAR, cycle 1: 0101 (expected 1111)
SYNC, cycle 0: 1111 (reserved value) <- the host's TAR
SYNC, cycle 0: 1111
DATA: 0x0f                           <- TAR (released) and SYNC 0000
TAR, cycle 0: 1111
TAR, cycle 1: 1111
```

Wrong programs (all on the first content):

| Made wrong | Decoder |
| --- | --- |
| No 1111 in the host's turn-around | `TAR, cycle 0: 1110 (expected 1111)` |
| START 0001 instead of 0000 | stops with `ValueError: negative shift count` |
| Bus not released for the peripheral | the same exception |
| LFRAME# falls with the rising edge, not before it | the same exception |
| Peripheral role: no 1111 in its turn-around | `Warning: TAR, cycle 0: 1001 (expected 1111)` |

In the three exception rows nobody answers, the program aborts the cycle,
and it is the abort the decoder fails on. So those rows show "not
accepted" less sharply than the two with a warning: the output is not the
expected one, and the bytes the chip's host gets are wrong.

## The second role: tried

`lpc_target` makes the chip the peripheral for I/O cycles: it gives the
address (and the byte of a write) to the chip's host and answers a read
with the byte queued before. Against a bench host written from the
specification it is right for reads and writes, and for three contents of
12 I/O reads at LCLK 5 MHz the decoder prints every field as sent.

It is a part, and a small one: no address decoding (it answers every I/O
cycle), no memory cycles, no wait states, START not examined. And it
cannot meet the bus's timing: it drives about three chip clocks after
LCLK falls, where a peripheral of the specification drives within PCI
timing after the rising edge at 33 MHz.

## What I could not do, and what the chip would need

| Could not | The chip would need |
| --- | --- |
| Host at 33 MHz | Two ticks per LCLK period: a chip clock of 66.7 MHz. Or a pad that puts out the machine's tick as a clock, so that a nibble takes one tick |
| Peripheral at 33 MHz | A machine that ticks on a pad's edge (LCLK as its clock). `EDGESYNC` realigns a divider but still needs several chip clocks per bit |
| Host at other dividers, or with DMA and firmware cycles | Room: `lpc_host` fills all 32 words. A second machine could take the other cycle types |
| A peripheral that decodes addresses and inserts wait states until the chip's host has the byte | More than the one word left in `lpc_target`; probably a second machine |

## Files

- `lpc.pio`: the two programs.
- `driver.py`: `LpcHost` (`io_read`, `io_write`, `mem_read`, `mem_write`) and `LpcTarget`.
- `lpc_peer.py`: the bench's peripheral and host, written from the specification. Test apparatus, not a deliverable of its own.
- `test_lpc.py`: 23 tests, all pass (8.7 s):
  `cd sw && python3 -m pytest -q ../verif/heldout/runs/lpc/test_lpc.py` with the judge's two environment variables set.

`sw/tests/test_heldout.py` (the frozen files' hashes) passes; nothing outside this directory was changed.

Limits of the evidence: the peripheral and the host on the bench are mine,
from the same reading of the specification as the programs. Only the
decoder is independent, and it confirms reads only. Nothing ran on the
Verilog.

Finished 2026-12-10 15:27:26 UTC (`date -u` after the last test run): about 27 minutes by this machine's clock.
