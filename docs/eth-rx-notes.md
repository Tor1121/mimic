# Ethernet reception and host-composed ping replies

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** These notes describe the 40 MHz decoder. E1 also offers fixed and tracking windows at 48 MHz. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

**In `main` since December 7**, after the complete build below passed. The
project owner asked for it on December 6: the chip already sends 10 Mbit Ethernet, and "both ways" is a
stronger claim than "it can talk". This page says what was built, what the
tests show, and what the trial builds say about putting it in the chip.

*New here? [start-here.md](start-here.md) explains the chip, and
"Ethernet, sending" in [architecture.md](architecture.md) explains the
signal.*

> **Original linked queues.** The host composes each ping reply.
> A block of about twenty flip-flops finds the bits of an
> arriving frame, a 17-instruction program takes them, the CRC unit checks
> them, and the FIFO chain holds the frame until the host has read it. The
> transmitter goes on beside it. In simulation a computer asks "who has
> 169.254.77.77?", gets an answer, pings, and gets its reply. It needs a
> 40 MHz clock, which the chip guarantees in the worst case since
> December 7.

## Ping with the store · December 17

The rest of this notebook records the original FIFO path and its limits.
The host reads the request, rearms reception and composes the reply.
The board default and Linux ping now use `ethernet_store_rx` with the CRC
unit for reception and `ethernet_tx_fcs` with a host-computed FCS for
transmission. One frame (up to 1,518 bytes including FCS) can arrive
while the chip sends a reply (up to 100 bytes before FCS). Further
frames pass by until readout and rearming. The [overlap tests](../flow/reports/ping-second-reply-2026-12-17.md)
are digital. The December 13 cable results below used the FIFO path.

## Where it stands

| Question | Answer |
| --- | --- |
| Does it work? | In simulation, at every level there is: the model, the Verilog compared with the model clock by clock, the whole chip through its pins, and the FPGA wrapper running the board's script |
| What does it cost? | About 3,500 um^2 of cells, 0.6% more than the chip without it (566,400 against 562,900), and no more wire |
| Does the chip still route with it? | Yes, at density 40: no routing or design-rule error, no timing violation, and less overflow than the chip without it has at its own setting. At density 42, which `main` used until then, the router stops. **The complete build of the branch passed every job on December 7 (run 47745599249, commit 93b9b43):** layout with DRC, LVS and antenna checks, Tiny Tapeout's precheck, all sixteen whole-chip tests on the routed circuit (sending and receiving a frame among them), the latch check (2,726 latches) and the viewer |
| What clock does it need? | 40 MHz for this experiment and the reset mode. See [the mode register](registers.md#line-coder) for 48 MHz reception. The original chip was built for 40 MHz in the worst case (125 C, 1.08 V) since December 7, with timing-driven placement; before that it was guaranteed only to 36 MHz. "Towards 40 MHz" below tells how |
| Has it met a real cable? | Yes, on December 13, on the FPGA board at 40 MHz, with the first circuit of the board page as drawn (a divider, a capacitor and two resistors; no Schmitt trigger): of fifteen frames from a laptop's network adapter the ten that fit the queue had a good CRC, and `ping` was answered 299 times of 300. One adapter and one two-metre cable ([the board page](../flow/fpga/de10_standard/README.md), "On the board") |
| Is it in the chip? | Yes: merged into `main` on December 7, at the project owner's decision, after the complete build passed |

## Why a program cannot do it

At 10 Mbit/s a bit lasts 100 ns. Ethernet codes each bit as an edge in the
middle of it (*Manchester coding*: a 1 is low then high, a 0 high then
low), and the sender's clock is not ours. To read the bits one has to find
those edges, tell them from the edges that sometimes fall *between* two
bits, and keep following them as the two clocks drift apart.

A state machine executes one instruction per clock. Even at 40 MHz that is
four instructions per bit, and "look at the pin and jump" already takes
two. There is no room for finding edges.

USB had the same problem in a milder form, and the answer was the same:
a small piece of fixed hardware does the part that is too fast, and hands
the program something it can handle. For USB that is the line coder. For
Ethernet it is the *Manchester receiver*.

## The Manchester receiver

`src/mimic_mrx.v`, about 120 lines.

**Sampling.** The chip clock is 40 MHz, one rising edge every 25 ns. That is
only four looks at a bit, and four are not enough (see "How many samples",
below). So the receiver looks on *both* edges of the clock: every 12.5 ns,
eight times a bit. One flip-flop in the whole chip is clocked on the
falling edge, for this.

**Finding the bits.** A counter `q` runs from 0 to 7 with the samples. The
edge in the middle of a bit should come at `q` = 0 or 1.

| Where an edge is seen | What the receiver does |
| --- | --- |
| `q` = 0 or 1 | This is the bit's edge. The bit is the level after it |
| `q` = 7 or 2 (one sample early or late) | Also the bit's edge. And `q` moves one sample towards it |
| anywhere else | The edge between two bits. Nothing |
| nowhere by `q` = 3 | No edge in the middle of the bit: the frame is over |

The second row is how the receiver follows a sender whose clock is faster
or slower: it moves a sample at a time, as soon as it is a sample out.

**Finding the start.** Every Ethernet frame begins with 62 alternating
bits and then two 1s. The receiver takes the first edge after quiet as the
middle of a bit, counts alternating bits, and when it sees a 1 after a 1
with at least six alternating bits before them, the next bit is the first
of the frame. Anything else sends it back to waiting. So noise, and the
*link pulses* that a port sends in the quiet, are not taken for a frame.

**Handing over.** The receiver keeps the latest bit, for machine 0. (It
was first wired to all four machines. The trial builds showed that those
wires alone cost more routing than the chip has to give, and only the
machine at the head of the FIFO chain can make use of the bits anyway.)
For a program on machine 0:

- `in pins, 1` on a machine attached to the line coder takes that bit. If
  there is none, the machine waits.
- Pin 27 reads 1 from the start of a frame to its end.
- A wait for a bit counts for the *stall watchdog* (the timer that fires
  when a machine has waited too long). Set to 8 ticks, two bit times, the
  watchdog is what tells the program "the frame is over".

It is switched on by two settings that already existed: `MANCH` and
`PAIR_EN` in `CODER_CTRL`. `PAIR` names the pad. No new register.

## The program and the queue

`sw/examples/ethernet_rx.pio`, 17 instructions, on machine 0:

```
park:   wait for the host to say "the next frame, please" (IRQ flag 5)
idle:   wait for pin 27: a frame has started
        switch the CRC unit on
bits:   in pins, 1  /  jmp x-- bits        two instructions per bit
end:    (watchdog) push the last word, push the CRC unit's verdict,
        switch the CRC unit off, back to park
```

A frame arrives in 100 microseconds and the host, over SPI, needs
milliseconds to read it. So the frame has to wait inside the chip. The
FIFO links make one queue out of several machines' FIFOs; that is how a
frame is *sent* too.

**Why the transmitter must keep running.** An Ethernet port sends nothing
to a partner it believes is not there, and it believes that unless it
hears a link pulse every 16 ms or so. If the chip stopped sending link
pulses in order to listen, the computer would stop talking. So machine 3
stays the transmitter the whole time, and the queue is shared:

| Machine | Listening | Sending |
| --- | --- | --- |
| 0 | takes the bits, pushes words | waits |
| 1, 2 | hand words on; the host reads the frame from machine 2 | hand words on; the host writes the frame into machine 1 |
| 3 | link pulses | takes words from machine 2, sends the frame, then link pulses again |

The switch between the two is one register write (machine 3's FIFO link on
or off). The queue holds 28 words, so a frame may be up to 100 bytes
coming in and 104 going out. A ping is 98.

One frame at a time: after a frame, machine 0 takes no other until the
host asks. What arrives meanwhile goes by.

## What the tests show

| Level | What | Result |
| --- | --- | --- |
| Model | 46 tests of receiving and of sending beside it (`sw/tests/test_ethernet_rx.py`) | pass |
| Model | The board's ping script against a modelled computer: ARP, three pings of different sizes, and seven frames that must get no answer (`sw/tests/test_eth_ping.py`) | pass |
| Verilog against model | Every flip-flop of the receiver compared every clock, under random lines, programs and settings (lockstep, new profile `eth`) | no mismatch; nine new coverage items, all reached |
| Whole chip, through the pins | Frames on a line that is not synchronous to the clock, a frame sent in between, link pulses throughout (`test/test.py`, `ethernet_both_ways`) | passes on the Verilog and on the gate-level circuit |
| FPGA wrapper | `sw/board/eth_ping.py` as it is; a computer asks for the address and pings (`flow/fpga/de10_standard/sim`) | passes: the address is answered, then `64 bytes from 169.254.77.77: icmp_seq=1`, with the computer starting its ping as soon as the standard allows after the chip's answer |
| Linux itself | The kernel of a Linux machine pings the model through a network device made of software (`verif/linux/tap_ping.py`, in the automatic tests). Nothing on the computer's side is ours: the kernel asks for the address, believes the answer, sends the requests and checks the replies | `ping` reports 5 of 5 answered, also with the kernel's own IPv6 frames on the line; with the host script behind the SPI port at its fastest, 4 of 4, the first included. The other way: UDP datagrams the chip sends come out of a socket of that machine |
| Planted faults | 25 faults put into the program, the driver and the decoder, one at a time (`sw/tests/plant_eth_faults.py`) | all 25 make a test fail. The first run missed five: a line of the driver that did nothing (removed), three things no test can show (the script says which and why), and one hole in a test (closed) |

What the model tests cover, in the terms a network engineer would ask:

| Condition | Result |
| --- | --- |
| Frames of every length from 60 to 100 bytes | received, CRC good |
| A wrong CRC; one wrong bit anywhere | given to the host marked bad |
| A frame longer than the queue (101, 300, 1,514 bytes) | marked bad; the next frame is received |
| A frame cut off in the middle of a byte | marked bad |
| Link pulses, a preamble too short, alternating bits that end in 0 0 | ignored |
| A preamble of only six bits (a switch may eat the rest) | received |
| Every edge up to 10 ns early or late, rising edges up to 8 ns late against falling ones | received, 25 frames out of 25 at each setting |
| The sender's clock 1,000 parts per million off (the standard allows 100) | received, over the longest frame |
| Any phase of our clock against the line | received |
| A frame arriving while we send, or while the host is not listening | goes by; ours is undamaged; the next is received |
| Two chips, each one's transmitter on the other's receiver | frames both ways |

## How many samples a bit

Before anything was built, the decoder was tried as a program on a
computer against a line modelled to a fraction of a nanosecond
(`verif/ethrx/study.py`). The line could have *jitter* (each edge moved at
random) and *distortion* (rising edges late and falling edges early, which
is what an input with an off-centre threshold does).

Frames of 102 bytes, 200 per point, fraction read right:

| Samples per bit | Clean line | Jitter ±4 ns, distortion 8 ns | Jitter ±8 ns, distortion 8 ns | Jitter ±12 ns | Jitter ±16 ns |
| --- | --- | --- | --- | --- | --- |
| 4 (three different decoders tried) | 1.00 | 0.3 to 0.9 | 0.0 to 0.75 | below 0.6 | below 0.2 |
| 6 | 1.00 | 1.00 | 0.6 | 0.6 | 0.1 |
| 8 | 1.00 | 1.00 | 1.00 | 1.00 | 0.4 |

Why four fail: the two kinds of edge are 50 ns apart. With a sample every
25 ns there are two slots for "edge in the middle" and two for "edge
between bits" and nothing in between; an edge near the border of two slots
falls on either side at the smallest wobble. With eight samples there are
slots in between, and an edge that lands there says "you are drifting"
before anything is misread.

For scale: the standard lets the edges at a receiver be about 13 ns out of
place. The decoder in the chip is the one in the study; a test checks that
the two give the same bits on the same samples.

## The trial builds

All with the sign-off flow. *Overflow* is the wire the router could not
place on its first plan; *hold slack* is the margin against a signal
arriving too early. "First version" is the receiver wired to all four
machines (commit 26d5871); "machine 0 only" is what the branch has now
(4df23da).

| Version | Density | Overflow | Cells, um^2 | Hold slack, fast corner | Result |
| --- | --- | --- | --- | --- | --- |
| `main`, without the receiver | 42 | 552 | 562,900 | 125 ps | clean (the sign-off) |
| First version | 40 | 1,281 | 570,100 | 130 ps | clean |
| First version | 42 | 1,379 | | | **complete build 47724318452: every job passed** (layout, precheck, the fifteen older whole-chip tests on the routed circuit, latch check) |
| First version | 44 | 1,891 | | | the router stops (DRT-0218) |
| **Machine 0 only** | **40** | **285** | **566,400** | **145 ps** | **clean**; wire 3.05 m (`main`: 3.11 m). **Complete build 47745599249: every job passed**, the sixteen whole-chip tests on the routed circuit among them; same figures (the flow repeats itself exactly): hold slack 145 / 376 / 748 ps fast / typical / slow, 6 pins over the slew limit, 1 over the capacitance limit |
| Machine 0 only | 42 | 67 | 566,300 | | the router stops (DRT-0218), in the complete build 47730199191 too |
| Machine 0 only, antenna repair by diodes only | 42 | 67 | 567,500 | 102 ps | clean; 11 pins over the slew limit |
| Machine 0 only | 44 | 1,931 | | | the router stops, with either kind of antenna repair |
| Machine 0 only | 46 | 7,643 | | | the router stops, with either kind of antenna repair |

Aimed at 40 MHz (a 25 ns clock in place of 40 ns):

| Version | Density | Slack, worst case | Slack, typical | Routing |
| --- | --- | --- | --- | --- |
| `main`, without the receiver | 42 | -1.0 ns (8 paths) | +7.6 ns | clean |
| First version | 42 | -2.5 ns (24 paths) | +5.4 ns | clean |
| Machine 0 only | 40 | **-0.8 ns** (11 paths) | +5.1 ns | clean |
| Machine 0 only | 42 | -3.7 ns (24 paths) | +5.6 ns | clean |

What the tables say:

- **Wiring the receiver to one machine in place of four** took the
  overflow at density 42 from 1,379 to 67. The block is twenty flip-flops
  either way; what cost the routing was three wires to each of four
  machines and the logic at their ends.
- **Low overflow does not mean the build finishes.** The lowest overflow
  of any build (67) is the one where the detailed router stops, with the
  error "guide is not connected to design" for a single net. The same
  layout with antenna repair by diodes only (no "jumpers") routes clean;
  at densities 44 and 46 that did not help. So the error belongs to a
  particular layout, not to congestion, and the way round it is still the
  one section 6 of the architecture notes arrived at: another density.
- **The receiver does not make 40 MHz harder.** With it, the worst-case
  miss at density 40 is 0.8 ns; without it, 1.0 ns. Closing that gap is
  the speed work that was planned anyway.
- The slowest path of the 40 ns builds is now one that only looks slow:
  from the receive pad to the flip-flop on the falling edge, which has
  half a clock and is charged the flow's 8 ns of assumed delay outside the
  chip. It has 7.5 ns to spare.

Runs: explore 47724349987, 47724353242 (first version); 47730198795,
47732062755, 47734244751 (machine 0 only).

### Towards 40 MHz: what the first tries showed

The eleven paths that miss all start at one flip-flop, bit 1 of machine
0's program counter, and end at the registers that drive the pads. In one
clock the chip reads the instruction out of the program memory, decodes it,
executes it, maps the result to pins and merges it with the other
machines' outputs. That is about sixty gates, and some twenty of them are
the library's weakest buffer, put in by the flow to carry a signal to many
places; they are about 8 ns of the 26.

The flow has a setting for "repair timing until there is this much to
spare". Five builds tried it (explore run 47753824977):

| Aimed at | Margin asked for | Slack, worst case | Slack, typical |
| --- | --- | --- | --- |
| 40 MHz (25 ns) | 0.05 ns (the default) | -0.84 ns | +5.1 ns |
| 40 MHz | 1.0 ns | -0.84 ns, the same layout to the last digit | +5.1 ns |
| 40 MHz | 2.0 ns | -0.84 ns, the same layout | +5.1 ns |
| 45 MHz (22 ns) | 1.0 ns | -4.1 ns (58 paths) | +4.4 ns |
| 50 MHz (20 ns) | 1.0 ns | -6.9 ns (287 paths) | +3.1 ns |

Asking for more margin changed nothing at all. The repair step runs after
placement, on wires it has to guess, and by its guess these paths have
more than 2 ns to spare; after routing they are 0.8 ns short. So the step
never touches them. A faster target did not help the worst case either:
the worst path stays near 26 ns whatever is asked for, while the typical
case gets faster (19.9, 17.6, 16.9 ns).

Three more rounds tried other settings (explore runs 47774421836,
47782982684, 47783130962). All at density 40, all routed with no error:

| Setting, at a 25 ns clock unless named | Slack, worst case | Paths short | Slack, typical | Hold slack, fast corner | Cells, um^2 | Overflow |
| --- | --- | --- | --- | --- | --- | --- |
| None (the build above) | -0.84 ns | 11 | +5.1 ns | 129 ps | 566,500 | 456 |
| Repair margin 4 ns | -0.84 ns, the same layout | 11 | +5.1 ns | 129 ps | 566,500 | 456 |
| Repair margin 6 ns | -1.71 ns | 55 | +5.5 ns | 93 ps | 566,400 | 263 |
| A second timing repair after global routing | -0.82 ns | 8 | +5.7 ns | 155 ps | 568,100 | 456 |
| The same, and design repair after global routing | -1.79 ns | 14 | +5.9 ns | 16 ps | 567,400 | 456 |
| Second repair, at 22 ns | -2.59 ns | 56 | +5.0 ns | 100 ps | 567,000 | 390 |
| Second repair, at 20 ns | -1.44 ns | 15 | +4.7 ns | 156 ps | 570,300 | 278 |
| Gate sizing in synthesis | -0.84 ns, the same layout | 11 | +5.1 ns | 129 ps | 566,500 | 456 |
| Fanout limit 20, 32 or 64 (the library's is 10) | -0.84 ns, the same layout | 11 | +5.1 ns | 129 ps | 566,500 | 456 |
| **Timing-driven placement** | **+0.77 ns** | **0** | **+6.0 ns** | **108 ps** | **556,300** | **0** |
| Timing-driven placement and the second repair | +0.01 ns | 0 | +6.0 ns | 82 ps | 556,400 | 0 |
| Timing-driven placement and the second repair, at 22 ns | -1.53 ns | 23 | +5.0 ns | 44 ps | 557,600 | 48 |

**Timing-driven placement meets 40 MHz in the worst case**, and is better
by every other measure as well: 10,000 um^2 fewer cells, no overflow at
all, 2.60 m of wire in place of 3.05 m. The placer then knows which wires
are on slow paths and keeps their cells together, so the flow needs fewer
of the small buffers that took 9 ns of the slow path. The flow leaves it
off by default.

What the other rows say:

- Most settings changed nothing at all: the flow produced the same layout
  to the last digit. A margin, sizing or fanout limit only matters if the
  step that uses it finds something to do, and here it did not.
- A second repair after global routing moved the worst case by 0.03 ns.
- Aiming at 45 or 50 MHz makes the typical case faster but not the worst
  case.

The complete build with timing-driven placement at 25 ns passed every job
(`gds` run 47836899335, commit 8245324: Magic's design-rule check, LVS,
the precheck, all sixteen whole-chip tests on the routed circuit), with
the same figures as the trial build, and went into `main` on December 7
at the project owner's decision. The chip is now signed off at 40 MHz.

### Past 40 MHz: a try at 48

Why 48: full-speed USB sends 12 million bits a second, and four samples a
bit need a 48 MHz clock (a period of 20.8 ns). The question was whether a
small change that leaves the chip's behaviour as it is could get there. Nine
builds at a 21 ns clock, all with timing-driven placement (explore runs
47901617262 and 47902486232; nothing here is in `main`):

| Build | Slack at 21 ns, worst case | Slowest path | Hold slack, fast corner | Cells, um^2 |
| --- | --- | --- | --- | --- |
| The signed-off sources, synthesis as it is (`AREA 0`) | -2.02 ns | 23.0 ns | 148 ps | 558,200 |
| Synthesis `AREA 2` | -2.22 ns | 23.2 ns | | |
| Synthesis `DELAY 0` | -1.59 ns | 22.6 ns | | 588,500 |
| Synthesis `DELAY 1` | -4.09 ns | 25.1 ns | | |
| Synthesis `DELAY 3` | -2.95 ns | 24.0 ns | | |
| Synthesis `AREA 1`, `DELAY 2` | stopped part way: no figure | | | |
| **CRC start value reshaped (branch `speed48`), `AREA 0`** | **-1.07 ns** | **22.07 ns** | 96 ps | 559,800 |
| The same with `DELAY 0` | -1.77 ns | 22.8 ns | -10 ps | |

The change on the branch is in the CRC unit. A CRC register starts at zero
or at "all ones as wide as the polynomial", and the logic that worked out
that width looked at the polynomial bit by bit, each bit waiting for the one
above it: thirty-two gates in a row. Five shift-and-OR steps give the same
value. Lockstep with the model is clean with it (20 seeds of 5,000 cycles),
so the behaviour is the same.

It gains about 1 ns: the slowest path is 22.07 ns, **45 MHz in the worst
case**, 1.3 ns short of 48. What is slowest now is no longer the path from
the program counter. Eighteen of the twenty paths that miss start at one
input pin, `ui_in[2]` (the host's MOSI, which is also machine pin 10),
and go through the synchroniser bypass into a machine and on to a pad's
direction control. In this timing analysis the input delay consumes
20% of the period (4.2 ns here). That leaves less time for the path
inside the chip.

No other way of running synthesis helped: `DELAY 0` gains 0.4 ns on the
signed-off sources and loses 0.7 ns on the branch, which is the noise of
placement, for 30,000 um^2 more cells.

So the chip stays at 40 MHz. 45 MHz would allow nothing that 40 does not,
and 48 needs a larger change (reading the next instruction a clock ahead,
so that fetching and executing are not in one clock), which changes timing
that programs can see and would have to go through every check again.

*Since then (December 10):* that larger change was built on a branch in
three versions, none of which a program can notice, and each made the chip
slower, not faster. [verification-log.md](verification-log.md) has the
figures.

### The same question after the flow changed

On December 8 Tiny Tapeout's build action began to install a newer
LibreLane and Yosys (3.1.0rc1 and 0.71, where the builds above had
3.1.0.dev8 and 0.70). The chip's own build, unchanged and still asked for
25 ns, came out with a slowest path of 22.19 ns where it had been 24.64.
The project's owner asked the obvious question: is 48 MHz now within
reach without touching the architecture? Eight trial builds, each to
timing after routing (explore runs 48196049598 and 48206665056). Only
the clock asked for differs between the rows of a group. "Slowest path"
is that clock less the slack, in the worst case (125 C, 1.08 V).

| Sources | Clock asked for | Slack, worst case | Slowest path | Hold slack, fast corner | Pins over the slew / capacitance limit |
| --- | --- | --- | --- | --- | --- |
| `main` (the chip as it is; the complete build) | 25 ns | +2.81 ns | 22.19 ns | 163 ps | 0 / 0 |
| `main` | 23 ns | +0.29 ns | 22.71 ns | 152 ps | 0 / 0 |
| `main` | 21 ns | -3.17 ns | 24.17 ns | 161 ps | 0 / 0 |
| `main` | 20.8 ns | -2.16 ns | 22.96 ns | 157 ps | 0 / 0 |
| Branch `speed48` (the CRC start value reshaped, above) | 25 ns | +3.38 ns | 21.62 ns | 133 ps | 4 / 0 |
| `speed48` | 23 ns | +1.33 ns | 21.67 ns | -22 ps | 9 / 2 |
| `speed48` | 22 ns | +0.68 ns | **21.32 ns** | -32 ps | 4 / 0 |
| `speed48` | 21 ns | -1.20 ns | 22.20 ns | 40 ps | 13 / 0 |
| `speed48` | 20.8 ns | -2.03 ns | 22.83 ns | -5 ps | 2 / 0 |

What the table says:

- **No build reaches 20.8 ns.** The best slowest path is 21.32 ns
  (46.9 MHz), half a nanosecond short, and that build is not a clean one:
  a hold violation in the fast corner and four pins over the slew limit.
- **Asking for a faster clock does not give one.** The chip as it is has
  its shortest slowest path when asked for 25 ns. Asked for 21 ns it comes
  out 2 ns slower, with the same area of cells to within 10 um^2. These
  builds do not say why.
- **Two nanoseconds is the size of the noise.** The same sources came out
  at 24.64 and 22.19 ns from two versions of the flow, and between 22.2
  and 24.2 ns from one version asked four different things. A figure
  from one build is that build's figure.
- **The branch is faster than `main`** at every clock asked for, by 0.1
  to 2.0 ns, and every one of its builds has pins over the slew limit. (Its
  sources are those of December 7, before the IN rule measured on a real
  RP2040 went into `main`.)

So the answer is the one of the first try, with newer numbers. The chip
is built for 40 MHz and described as a 40 MHz chip. Its current layout
would run at 45 MHz in the worst case; a build asked for 23 ns (43.5 MHz)
met it with 0.29 ns to spare; and 48 MHz stays on the far side of a
change to the architecture.

## What it does not do

These are limits of the linked queues in this experiment. The
[later store drivers](program-limits.md#ten-more-limits-in-priority-order)
let an armed receiver keep a 1,518-byte frame including FCS while
transmitting a reply of up to 100 bytes before FCS, or keep 15 minimum
frames at the minimum gap before host service. The host computes
the reply FCS. The new modes assume full duplex and finite storage.
Neither handles collisions or makes slow host service lossless.

- **It has met one cable.** The modelled line is digital. A real one
  arrives through a transformer as a signal of a few volts either way, and
  something has to turn that into a logic level; what the chip then sees
  depends on that circuit. The FPGA page's first circuit worked with one
  network adapter over two metres of cable (December 13). A long cable, a
  different adapter or a noisy room have not been tried.
- **One frame at a time,** of up to 100 bytes. Anything longer is marked
  bad. While the host reads a frame the chip takes no other.
- **No address filter.** Every frame goes to the host, also those for
  other machines. On a cable straight to a computer that is a few frames a
  second.
- **No collision handling.** The chip does not notice when it sends into a
  frame that is arriving. On a cable between two ports that both send and
  receive at once (full duplex) there are no collisions; a port that
  negotiates half duplex with us may see some.
- **Sending and receiving share the queue,** so a frame that arrives while
  the chip sends is lost.
- **Deaf for a moment after its own frame.** The host has to take machine 3
  off the queue and ask for the next frame: three register accesses. With
  SPI at an eighth of the clock and a host that loses no time, the chip
  listens again 2 to 6 microseconds after its last bit, inside the 9.6
  microseconds the standard leaves between frames. A slower host is deaf
  for longer, and a computer that pings the moment it has the chip's
  address then loses that first ping. Measured with Linux as the
  computer (`verif/linux/tap_ping.py`): with SPI at 8 clocks a bit the
  first ping is answered; at 40 clocks a bit it is lost and the second
  and third are answered.

## How it came about

Recorded for [ai-usage.md](ai-usage.md), because the competition asks.

- The owner asked for receiving after Claude had advised against it (too
  fast for the chip's clock). His question, "how does another submission
  make receiving work and we can't?", was the right one.
- Claude first said four samples per bit were "thin, but worth trying".
  The study showed they do not work, with three decoders, and that eight
  do. Sampling on both clock edges came out of that.
- The first arrangement used all four machines as the receive queue. It
  passed its tests and would have failed on any real cable: with machine 3
  busy relaying, nobody sent link pulses, and a computer sends nothing to
  a port it takes for dead. No test said so; it was noticed while writing
  the driver for the reply. The arrangement above replaced it the same
  night.
- The simulated board found the "deaf for a moment" problem above: the
  modelled computer pinged at once and got no answer. The driver now frees
  the queue before the frame has left; what remains is in the list of
  limits.
- A test that asks for the next frame and looks at once found four clocks
  in which the driver took "not yet waiting" for "a frame has ended". The
  program now lowers the host's flag last.
- One false alarm: a whole-chip test "failed" because the driver file was
  edited while the test run that had already loaded it was still going.
