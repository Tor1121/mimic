# CAN: a node on three state machines

**Three of the four machines are a whole CAN node: they send, receive, confirm good frames and step back when
another node wins the bus.** This works in simulation. No CAN bus has been connected yet, and
[one of the five real parts](parts-evening.md) is a CAN adapter.

It needs one setting of the line coder, `CODER_CTRL.LEVELS`, which went
into the chip on December 6, 2026, after the trial builds at the end of
this page. Everything else is programs.

*New here? Read [start-here.md](start-here.md) first; words like "state
machine", "tick" and "FIFO" are explained there and in the
[glossary](glossary.md).*

> **In short.** CAN is the bus that connects the computers in a car. With
> one small addition to the line coder, three of the chip's four state
> machines form a CAN node: one sends frames, one receives them and
> acknowledges the good ones, and one watches for the moment another node
> wins the bus. The programs are in `sw/examples/can.pio`, the driver in
> `sw/mimic/drivers/can.py`, the tests in `sw/tests/test_can.py` and
> `test/test.py` (`can_node`).

## What CAN asks for

A CAN bus is two wires that every node is connected to through a small
chip called a *transceiver*. Towards our chip the transceiver has two pins:
`TXD` (what we want to send) and `RXD` (what is on the bus right now).

Four things make CAN different from the protocols the chip already speaks.

1. **A 0 beats a 1.** If any node sends a 0, the bus is 0. A 0 is called
   *dominant*, a 1 *recessive*. An idle bus is recessive.
2. **Bit stuffing on levels.** After five equal bits in a row, the sender
   inserts one bit of the opposite level, and every receiver removes it.
   This guarantees an edge at least every five bits, which is what the
   receivers use to stay in step. (USB also stuffs bits, but only after
   six 1s. That is why the coder needed a new setting.)
3. **The receivers answer inside the frame.** A frame ends with a 15-bit
   checksum (CRC-15), one recessive bit, and then one bit time, the *ACK
   slot*, in which every node that received the frame correctly pulls the
   bus to 0. So a receiver must have checked the CRC by the end of the
   frame's last bit. No computer on the far side of SPI can do that.
4. **Arbitration.** If two nodes start at the same moment, both send their
   identifier, bit for bit, and both watch the bus. A node that sends a 1
   and sees a 0 has lost: it stops at once, and the other node's frame
   goes on undamaged. The lower identifier always wins.

A frame, for reference:

```
 start | identifier | RTR IDE r0 | length | data          | CRC  | del | ACK | del | end
   0   |  11 bits   |  3 bits    | 4 bits | 0 to 8 bytes  | 15   |  1  |     |  1  | 1111111
 |<------------------- bit stuffing applies -------------------->|
 |<----------- input to the CRC calculation ----->|
```

Compute the checksum from the original bits from start through the
last data bit. Include the control fields even with no data bytes.
Stuffing applies through the checksum itself. The delimiter is separate.
See [the frame tests](../sw/tests/test_can.py).

## The one change to the hardware

`CODER_CTRL.LEVELS` (bit 11). With it set, the line coder of a machine

- counts equal *levels* of either kind (not 1s) towards a stuff bit;
- sends the opposite level as the stuff bit, and on the receiving side
  drops the bit that follows five equal ones;
- hands the CRC unit the levels themselves.

It costs a few gates per machine. Whether the chip would still route with
it was the open question, and the trial builds answered it ("Does the chip
still route", below).

Everything else below is programs and driver: no further hardware.

## The three programs

### The receiver (30 instructions, eight ticks per bit)

It listens to every frame on the bus.

- **Finding the start.** Inside a frame the bus is never recessive for more
  than five bit times; between frames it is, for at least eleven. So the
  program waits for the bus to go low, over and over, and the stall
  watchdog (a timer that fires when a `wait` lasts too long) is set to
  eight bit times. When it fires, the bus is idle, and the next falling
  edge is a start bit. This also finds the next frame after a bad one, and
  when the machine is switched on in the middle of a frame.
- **Staying in step.** The machine's clock divider follows the edges of
  `RXD` (EDGESYNC), and each bit is read three quarters of the way through.
- **Counting the bits.** The first 18 bits (identifier to length) go to
  the host as one word. The program then takes the length out of them,
  multiplies it by eight by shifting, and uses that as the count for its
  loop over the data. Every bit passes through the coder (which removes
  the stuff bits) and the CRC unit.
- **The verdict and the ACK.** One tick after the bit that follows the
  CRC, the program asks the CRC unit "good?" with a `jmp pin`. If yes, it
  switches `TXD` to output for one bit time. `TXD`'s latch holds a 0, so
  that is the ACK.
- **What the host gets.** For every frame, good or bad: the header word,
  then the data, CRC and one more bit as a string cut into 32-bit words.
  The last word is 0xFFFFFFFF if the frame was bad. Because the program
  always pushes the same number of words for a given length, the driver
  never loses its place, whatever happens on the bus.

### The transmitter (21 instructions, eight ticks per bit)

- The host writes a count and the frame's bits (identifier to CRC; the
  host computes the CRC, it has the frame anyway) into the TX FIFO, at most
  four words, and then raises an IRQ flag: "it is all there". The machine
  does not start before that, so a slow host can never leave it without
  bits in the middle of a frame.
- It looks at the bus twice per bit time and starts only after 22
  recessive looks in a row, eleven bit times. Its start bit begins one
  tick after the last look. (Until December 9 it looked once per bit
  time; "A transmitter that could start too early", below, is why that
  was not enough.)
- The coder adds the stuff bits.
- At its tick 6 of the ACK slot's 8 it reads the pins and pushes them:
  bit 0 tells the host whether anybody acknowledged. On the wire that is
  not three quarters of the slot but a little past its middle at 1 Mbit/s
  from 24 MHz: an input passes two flip-flops, so the bus is read as it
  was about 4 clocks earlier, 13 clocks into the slot's 24. Another
  node's ACK has to be on `RXD` by then.

### The arbiter (10 instructions, a tick every clock)

In the middle of every bit the transmitter sends, it raises an IRQ flag.
The arbiter wakes, reads `TXD` and `RXD`, and if `TXD` is 1 and `RXD` is 0
(we send recessive, the bus is dominant), it

1. raises the flag "we lost the bus", at which the transmitter stops where
   it is;
2. switches `TXD` off, well before the next bit begins;
3. lowers the flag "the frame on the bus is ours".

The other node's frame goes on, the receiver receives and acknowledges it
like any other, and the driver, when it sees the "lost" flag, restarts the
transmitter and sends the frame again.

Our own frames come back through `RXD` like everybody else's. The receiver
checks them too (that is why the CRC unit is not used for sending: it is
busy checking). It does not acknowledge them: while our transmitter drives
the pad there is a 1 in `TXD`'s latch, so switching the pad to output
changes nothing. It marks them for the driver with a last word of 2.

## What went wrong on the way

Each of these was found by a test before it was written down here.

- **A stuff bit between two loops.** The coder sends (or drops) a stuff bit
  on the *next* bit instruction, and a counting jump (`jmp x--`) that knows
  a stuff bit is due jumps without counting. That only works if the
  instruction between two bit instructions *is* a counting jump. The first
  transmitter had a plain `set` there, between the last data bit and the
  CRC, and sent the CRC one bit short when the data ended in five equal
  bits. The USB sending program, written days before, had the same fault;
  it is fixed on `main` ("A stuff bit between the data and its checksum" in
  the architecture notes).
- **A counting jump where none was wanted.** The receiver tested "is this
  frame ours?" with `mov x, status` and `jmp x--`. After a CRC that ends in
  four 1s, the recessive bit behind it makes five, a stuff bit is "due",
  and the counting jump jumped whatever X held: the frame was taken for
  our own and not acknowledged. Now `jmp !x`.
- **A one-tick blind spot.** The first version of "finding the start" had
  an extra `wait 1 pin 0` at the watchdog's vector. The watchdog fires
  again and again while the bus is idle; if a start bit arrived in the one
  tick in which that extra wait was being executed, the wait stalled on the
  dominant start bit and the frame was lost. About one frame in sixty.
- **A bus stuck low looked like a frame.** All zeros, with a CRC of zero,
  is a valid frame as far as the CRC is concerned. The bit after the CRC
  (which must be recessive) now goes through the CRC unit as well, and the
  "good" value is set to what the register holds after it.
- **Two nodes ready at once.** The first transmitter only waited for a
  quiet bus. When both nodes had a frame waiting, both started when the bus
  fell quiet, and both frames were lost. This is the normal case on a busy
  bus, and what the arbiter is for.
- **A slow host.** A frame is up to five words with a 32-bit count, and the
  FIFO holds four. The count is now 8 bits (four words always suffice),
  and the "it is all there" flag was added.

## What the tests show

On the reference model, against a second node written from the CAN
specification (`sw/mimic/peers_can.py`), 72 tests; and one whole-chip test
on the Verilog and on the gate-level circuit, with frames both ways, a bad
frame, and both nodes starting in the same bit with either outcome.

| What | Result |
| --- | --- |
| Frames of every length, both directions | received, acknowledged |
| A stuff bit at each place where a program changes loops | received |
| A frame with a wrong CRC | not acknowledged, not passed on; the next frame is received |
| Switched on in the middle of a frame | that frame ignored, the next received |
| A bus stuck low | no frames |
| Both nodes start in the same bit | the lower identifier goes first, the other follows; nothing lost |
| The other node's clock off | receiving: fine at ±1% at 250 kbit/s, ±0.6% at 500 kbit/s, ±0.3% at 1 Mbit/s (limits found: about 1.2%, 0.9%, 0.5%). Sending: fine at ±1% |
| A slow transceiver | our ACK is seen with `RXD` a quarter of a bit late by a node that looks at 75% of each bit, and three eighths late by one that looks at 87.5% |
| A slow transceiver while both nodes start at once (added December 9) | at 1 Mbit/s from 24 MHz, with `RXD` 0 to 8 clocks late (up to a third of a bit), at every phase of the two clocks: the lower identifier goes first, the other follows, nothing lost. At 9 clocks and more it fails, as worked out below |
| One dominant bit in a quiet bus, at every phase (added December 9) | a waiting frame never starts sooner than ten and a half bit times after it |
| The eleven tests that faults planted in the programs led to (December 9) | pass; the table in "faults planted in the three programs" has what each asks |

The clock tolerance comes from the way the ticks follow the bus: between
two edges, which are five bit times apart at most, the two clocks may drift
by half a tick, a sixteenth of a bit. That is about what an ordinary CAN
controller allows when set generously, and far more than two crystals
differ.

## December 9: a transmitter that could start too early

> **In short.** The transmitter waited for eleven quiet bit times by
> looking at the bus once per bit time. One dominant bit could fall
> between two looks, and the one dominant bit that always stands in the
> quiet at the end of a frame is the ACK. When that happened, a waiting
> frame started up to three bit times too early, inside the end of the
> frame before it, and the other node threw it away. It took a slow
> transceiver *and* a lost arbitration together to show it, and no test
> had tried the two together. The transmitter now looks twice per bit
> time. No change to the chip; the program is as long as before.

**How it was found.** The tool of [usb-notes.md](usb-notes.md)
(`sw/mimic/paths.py`) was being used to write down the node's timing
(next section). To check its numbers against the model, the test "both
nodes start at once" was run with a transceiver that shows the bus on
`RXD` late, which had only ever been tried for the ACK. With `RXD` 5
clocks late (208 ns at 1 Mbit/s, an ordinary transceiver), 16 of 72 runs
lost a frame.

**What happened in those runs.** A frame ends with eleven recessive bit
times, and CAN lets a new frame begin after them:

```
 ... CRC | delimiter | ACK | delimiter | end of frame (7 bits) | intermission (3 bits) | next frame
            1           0       1          1 1 1 1 1 1 1            1 1 1
```

The ACK is the receivers' one dominant bit. Our transmitter looked once
every 24 clocks. Our own receiver's ACK, seen through a transceiver 5
clocks slow, was dominant on `RXD` for 23 clocks. In one of the runs the
looks fell at clocks 4801 and 4825, and the ACK was on `RXD` from just
after the first to just before the second. The transmitter never saw it.
It counted the delimiter and the last CRC bit before the ACK as part of
the quiet, reached eleven three bit times early, and put its start bit
into the last bit of the other frame's end. The other node, a model
written from the CAN specification, did not take that for a start, lost
its place in our frame, and reported a stuffing error. A real node would
have answered with an error or overload frame.

**Why no test had caught it.** With no transceiver delay our ACK is 24
clocks wide, exactly the distance between two looks, and cannot be
missed. The delay made the bit one clock shorter, and a lost arbitration
put a waiting frame at exactly the right place. (The ACK of *another*
node can be stepped over the same way when that node's clock is a little
faster than ours, which makes its bit shorter than the distance between
two looks. How often was not measured.)

**The change.** Two instructions of `can_tx` have other numbers:

| | Before | Now |
| --- | --- | --- |
| Looks at the bus | every 8 ticks (one bit time) | every 4 ticks |
| Quiet looks before a start | 11 | 22 |
| A dominant bit it cannot miss | longer than a bit time | longer than 5 ticks, five eighths of a bit |
| Start, after the end of the last dominant bit | 10.1 to 11.3 bit times, or far too early | 10.6 to 11.3 bit times |

**Checked.** Two tests were written and seen to fail on the old program
before the new one was put in (`sw/tests/test_can.py`): one dominant bit
of 17, 23 and 24 clocks at each of 48 phases against a waiting frame, and
the lost arbitration at four transceiver delays and twelve phases. The 54
tests from before pass unchanged, and so does the whole-chip test
`can_node` on the Verilog.

## The node's timing, worked out from the programs

The same tool gives the ticks between two instructions over every way
through a program. For the three moments where the node has a deadline
there is exactly one way each, so nothing in a frame changes them:

| From | To | Ticks | Ways |
| --- | --- | --- | --- |
| The receiver's look at the bit after the CRC (three quarters into it) | `TXD` on: the ACK | 2 | 1 |
| The ACK on | the ACK off | 8, one bit time | 1 |
| The transmitter puts a bit out | it asks the arbiter to compare | 3 | 1 |
| The arbiter sees the request, a clock after it was made (its ticks are single clocks) | it reads `TXD` and `RXD` | 2 clocks | 1 |
| The same | it raises the flag "we lost the bus" | 5 clocks | 1 |
| The same | `TXD` off | 6 clocks | 1 |
| The transmitter has asked | it looks at the flag | 3 | 1 |

What follows from them, for a bit time of $8d$ clocks ($d$ is the
transmitter's clock divider; 3 at 1 Mbit/s from 24 MHz):

- **The ACK begins on the bit boundary as the receiver sees it**: the look
  is at tick 6 of 8 and the ACK two ticks later. The receiver's ticks
  follow the edges of the bus, so the ACK is late by what the transceiver
  adds and by less than one tick; the tests above have it 3 to 11 clocks
  into the slot at 24 clocks a bit.
- **The arbiter reads the pins $3d + 3$ clocks into our bit**, a little
  before the middle. A real controller compares at its sample point, at
  75% or later. Ours compares earlier, so it tolerates less delay.
- **The transceiver's delay must stay below $3d$ clocks**, three eighths
  of a bit time (375 ns at 1 Mbit/s). `TXD` changes a clock after its
  instruction and `RXD` passes through two flip-flops, so our own last
  bit is still on `RXD` for the delay plus 3 clocks into the next. If
  that reaches the moment the arbiter reads, a recessive bit after a
  dominant one looks like another node's dominant bit and we give the bus
  up for nothing, in every frame. The sweep agrees to the clock: at
  $d = 3$, 8 clocks of delay work at every phase and 9 never do. This is
  a limit that a real controller does not have. Whether a given
  transceiver and cable stay under it has to be read from their data
  sheets; none has been tried.
- **The flag reaches the transmitter within the same bit when $d$ is 3 or
  more**: it looks $3d$ clocks after asking, and the flag is up 6 clocks
  after. With fewer clocks to a tick it would see the flag a bit later.
  On the model, frames still arrive with both nodes starting at once down
  to 8 clocks a bit (one run each at 8, 12, 16 and 20; not a sweep).

This is an argument from the programs and four facts about the chip
around them, checked against the model by the sweeps named above. It is
not a proof.

## December 9, later: faults planted in the three programs

> **In short.** The fault of the section above had passed 54 tests, so
> the tests themselves were put to the question the Verilog's checks were
> put to earlier: a tool changes one small thing in a program and runs
> the tests. Of 236 such faults the tests noticed 188. Of the 48 they did
> not, 19 were holes, now closed by 11 tests, and 29 were read one by one
> and change nothing another node or the host can see.

**The tool.** `verif/mutation/programs.py`. For each instruction of a
program it makes every one of these changes that still assembles: a tick
more or less of delay; the side-set value flipped or left out; a number
one more or one less, and a level inverted; a conditional jump always
taken, any jump never; X for Y; `pins` for `pindirs`; the instruction
replaced by one that does nothing in the same time. Each result goes
through `sw/tests/test_can.py` in a copy of the repository.

**What the 19 holes were.** Each line is something the programs promise
and no test had asked for:

| What a fault could change unnoticed | Faults | The test that now notices |
| --- | --- | --- |
| The transmitter starts without waiting for the driver's "all the words are in" flag | 1 | a host fifty bit times slow over each word |
| A tick more on the way from that flag to the start bit; one look fewer before a start | 4 | the start bit comes 88 ticks after the flag, the number counted from the program by the path tool |
| The transmitter does not look at the bus last thing before it starts | 2 | another node starting at each clock of the two bit times around our start |
| The start bit a tick too long | 2 | every edge of our frame on a grid of 24 clocks |
| Where in the ACK slot the transmitter reads the bus | 4 | an ACK that fills only a part of the slot |
| Where in each bit the receiver reads, and how long its ACK is | 3 | the ACK begins 3 or 6 clocks into the slot at each of 24 phases, and lasts 24 |
| When the arbiter reads the pins; a pin beside `RXD` read as well | 3 | the transceiver's delay has the limit worked out above (8 clocks work, 9 do not); every pad the node does not use is high in all the tests |

The third line is the kind of fault the section above is about, from the
other side: a transmitter that starts into another node's start bit. The
fifth corrected this page: it said the transmitter reads the ACK slot
three quarters of the way through, which is true of the program's ticks
and not of the wire (see "The transmitter").

**The 29 that are left**, and why each makes no difference:

| Faults | What they are | Why nothing sees them |
| --- | --- | --- |
| 3 | `in y, 3` for `in x, 3`; `jmp y--` for `jmp x--` between the receiver's two bit loops; `out null, 31` for `out null, 32` | The same result by another way: Y's low three bits are ones there as X's are; one bit moves from one loop to the other, and the loops are alike; at least one bit of the last word has always gone |
| 11 | A tick more while a machine waits for the bus or has finished a frame: the receiver's hunt for a quiet bus (2), its way out of a bad frame (2), its steps after the ACK (6), the arbiter's first instruction | They move when a machine is back at its waiting place, by a tick, bit times before anything can come |
| 5 | A tick more after the transmitter saw a dominant bit while waiting (2); a clock more after the arbiter has switched `TXD` off (3) | The same |
| 4 | A clock more on the arbiter's way from reading the pins to the flag and to `TXD` off | The transmitter looks for the flag 9 clocks after asking and the flag is up after 6, or 7 with the fault. This margin is two clocks at 1 Mbit/s from 24 MHz and grows with the clocks in a bit |
| 6 | A tick more or less at the end of the transmitter's frame, after it has read the ACK slot | They move the moment the flag "the frame is ours" falls, which the receiver looks at once, 8 ticks before it falls |

"Makes no difference" is a judgement from reading the programs, as it was
for the Verilog, where one such judgement in 61 turned out wrong. Three
of these lines rest on a margin, and a margin can be eaten by a second
change; single changes are all the tool tries.

## Does the chip still route with the new setting?

The design is tight: after Ethernet sending it routes well at two densities
only (section 7 of the architecture notes). So the setting was built on its
own, on a branch, with the sign-off flow, before the programs above were
finished (explore runs 47667305184 and 47669276994).

*Overflow* is how much wire the router could not place on its first plan;
it works the rest out later, and a few hundred is healthy for this design.
*Hold slack* is the margin against a signal arriving too early; below zero
the build fails.

| Density | Overflow | Cells, um^2 | Slowest path, slow corner | Hold slack, fast corner | Design-rule errors | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| 40 | 504 | 564,500 | 26.0 ns | **-4 ps** (one violation) | 0 | fails on hold |
| **42** | 552 | 562,900 | 27.4 ns (36 MHz) | 125 ps | 0 | **clean** |
| 44 | 895 | 564,500 | 27.8 ns | 54 ps | 0 | clean, less margin |
| 46 | 2,340 | (quick build, to global routing only) | | | | |
| `main` as signed off then, 42 | 664 | 565,500 | 27.3 ns | 166 ps | 0 | clean |

At density 42, the setting the signed-off chip already used, the chip with
`LEVELS` is as fast and as large as without it, and has 125 ps of hold
slack where the build before it had 166. The project owner was shown this table and
decided that the setting goes in if the complete build is clean too.

It was: `gds` run 47680974386 built the branch with the sign-off flow and
every job passed. Routing and design rules clean, layout matches
schematic, no timing violation in any corner, Tiny Tapeout's precheck, the
latch check (2,726 latches), and all fifteen whole-chip tests, the CAN
node among them, on the netlist that came out of place and route.

## What it does not do

The list below describes the original three-machine node. The later
[11-bit receiver](../sw/examples/can_dlc.pio) uses a helper to keep the
raw DLC and count the actual payload. All 16 codes work on data and
remote frames with `CanNode(..., full_dlc=True)`. This mode needs
four machines and does not handle 29-bit identifiers or error frames.


- **Error frames.** A real node that sees a broken frame says so by
  sending six dominant bits. Ours stays silent and does not acknowledge.
- **29-bit identifiers**, a length field above 8, and remote frames with a
  length other than 0. Each comes out as a bad frame. The program may still
  be counting bits when such a frame is over, and then misses the next one
  too.
- **Filtering.** Every frame goes to the host. The RX FIFO holds four
  words, one long frame or two short ones; if the host is slower than the
  bus, the receiver stops until it is read, and misses what comes
  meanwhile.
- **A late start.** If another node's start bit falls in the one tick
  between our last look at the bus and our own start bit, we start an
  eighth of a bit after it. The arbiter still sorts the two out; the only
  evidence for that is a sweep of start times on the model.
- **A transceiver slower than three eighths of a bit time**, and so a long bus
  at 1 Mbit/s: the arbiter compares before the middle of the bit ("The
  node's timing", above).
- It has not met a real transceiver or a real CAN node.
