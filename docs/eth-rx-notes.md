# Ethernet receiving: notes of a feature being tried

**On branch `eth-rx`. Nothing here is in the chip.** Arsenii asked for it on
December 6: the chip already sends 10 Mbit Ethernet, and "both ways" would
be a stronger claim. This page is the working record, newest state first.

*New here? [start-here.md](start-here.md) explains the chip, and
"Ethernet, sending" in [architecture.md](architecture.md) explains the
signal.*

## Where it stands (December 6)

| Question | Answer so far |
| --- | --- |
| Can a program on a state machine do it? | No. A bit lasts 100 ns and the machine needs two instructions per bit; nothing is left for finding the sender's edges |
| What is needed instead? | A small fixed block: it samples the line on both edges of the clock, finds the bits, and hands them to a state machine, as the line coder does for USB |
| How many samples per bit does it take? | **Four are not enough. Six work with edges up to about 8 ns out of place, eight up to about 12 ns** (prototype, below) |
| What clock is that? | Six samples: 30 MHz. Eight: 40 MHz. Sending needs a whole number of clocks per half-bit, which 20 and 40 MHz have and 30 MHz has not |
| Can the chip run at 40 MHz? | **At room temperature and nominal voltage, with 7.6 ns to spare. In the worst case the tools check (125 C, 1.08 V), it misses by 1.0 ns, on eight paths** (trial builds, below) |

### The 40 MHz trial builds

The current design, built with a tighter clock target (explore run
47702834078, through timing after routing). *Slack* is how much time is
left over on the slowest path; below zero the path is too slow.

| Clock target | Slack, worst case (slow corner) | Slack, typical | Hold slack | Routing errors |
| --- | --- | --- | --- | --- |
| 27 ns (37 MHz) | +0.4 ns | +8.3 ns | 132 ps | 0 |
| **25 ns (40 MHz)** | **-1.0 ns** (8 paths) | +7.6 ns | 78 ps | 0 |
| 25 ns, density 44 | -1.5 ns (21 paths) | +6.9 ns | 123 ps | 0 |

So: the chip as it is can be signed off at 37 MHz. At 40 MHz it works with
a wide margin under ordinary conditions and is 1 ns short of a guarantee
under the worst ones. The sign-off requirement is 25 MHz and is not
affected by any of this; 40 MHz would be the clock for Ethernet only.

What follows: the receiver is being built for eight samples per bit. The
missing nanosecond is on a handful of paths, and making the chip faster is
the third item on the list of things to try anyway.

## Why four samples per bit are not enough

Manchester coding puts an edge in the middle of every bit, and sometimes
one between two bits. The two kinds are 50 ns apart. A receiver has to
tell them apart by *when* they come, so it must know where the middle of
the bit is to much better than 50 ns.

With a sample every 25 ns, all the receiver knows about an edge is which
25 ns slot it fell into. Four slots per bit: two belong to "mid-bit edge",
two to "edge between bits", and there is nothing in between. When the true
edges sit near the border of two slots, the smallest wobble moves them
from one to the other, and the receiver cannot tell a mid-bit edge that
came a little late from the other kind that came a little early.

With six or eight slots per bit there are slots in between. Edges that land
there say "you are drifting", and the receiver shifts by one sample before
anything is misread.

## The prototype

`verif/ethrx/study.py`: the receiver written as the hardware would work
(one step per sample, a few small counters), against a line modelled to a
fraction of a nanosecond. The line can have *jitter* (each edge moved at
random) and *distortion* (rising edges late and falling edges early, which
is what an input pin with an off-centre threshold does). A frame counts as
read only if every bit after the start pattern is right.

Frames of 102 bytes (a ping), 200 per point, fraction read right:

| Samples per bit | Clean line | Jitter ±4 ns, distortion 8 ns | Jitter ±8 ns, distortion 8 ns | Jitter ±12 ns | Jitter ±16 ns |
| --- | --- | --- | --- | --- | --- |
| 4 (three different decoders tried) | 1.00 | 0.3 to 0.9 | 0.0 to 0.75 | below 0.6 | below 0.2 |
| 6 | 1.00 | 1.00 | 0.6 | 0.6 | 0.1 |
| 8 | 1.00 | 1.00 | 1.00 | 1.00 | 0.4 |

With six or eight samples the sender's clock may be off by 1,000 parts per
million (the standard allows 100) and full-size frames of 1,518 bytes come
through; the receiver follows the drift. With four samples full-size
frames almost never did. (The three four-sample decoders were dead ends
and are not kept in the repository; the file has the decoder that works.)

For scale: the standard lets the edges at a receiver be up to about 13 ns
out of place. A short cable from a laptop will be far better than that.
Our input pin is not a real Ethernet receiver and will add distortion of
its own; how much is one of the things the FPGA test is for.

## The plan

1. The block: sampler on both clock edges, the decoder above, detection of
   the start pattern, and a one-bit hand-over to a state machine's `in`.
2. The state machine: one instruction per bit into the FIFO chain (the
   same chain that holds a frame for sending), the CRC unit checking as
   the bits pass.
3. Frames of up to about 150 bytes, as for sending. That covers a ping.
4. The demo: the board answers `ping`. The four machines are loaded as a
   receiver, then as a transmitter for the answer, then as a receiver
   again.
5. Then the missing nanosecond, so that 40 MHz can be signed off and not
   only observed.

## What is not known yet

- What the block costs in area and whether the chip still routes with it.
- What a real cable through a real input pin looks like. The prototype's
  line is an idealisation.
