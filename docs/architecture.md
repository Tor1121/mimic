# Mimic architecture

Mimic is a protocol emulator: four small processors whose only job is to read
pins, write pins and count clock cycles exactly. A protocol (UART, SPI, I2C,
...) is a short program, loaded after fabrication over SPI.

This document explains what is in the chip and, for every decision, why. It
describes the design as it stands; features that are planned but not built are
listed at the end and marked as such.

**How to read this.** If you are new to the project, read
[start-here.md](start-here.md) first: it explains what a state machine,
a FIFO, side-set, a CRC and the build steps are, and this document assumes
them. Words you do not know are in the [glossary](glossary.md). Every
section below starts with a box marked **In short**, written without
jargon; the boxes alone are the ten-minute version of this document. The
text after each box is the full argument with the measurements, and it is
dense on purpose: it is the record of what was tried.

## 1. The design question

> **In short.** We kept the Raspberry Pi Pico's instruction set (PIO) exactly,
> because it is proven and hundreds of programs exist for it. But PIO was
> designed to sit next to a fast processor that helps it: the processor
> computes checksums, restarts stuck programs, moves data between state
> machines. Our chip has no such neighbour; its controller is at the far end
> of a slow serial link. So every feature we added answers one question:
> *what does the processor normally do for PIO, and how can the chip do
> without it?* The table in this section is that list.

The competition brief points at the RP2040's PIO and asks what you would do
differently. Two observations set the direction.

The competition brief points at the PIO block of the Raspberry Pi Pico's
RP2040 chip and asks: what would you do differently? Two observations set the
direction of the whole project.

**First: PIO's instruction set is already right, so we kept it.** PIO has
nine instructions, and each takes exactly one tick. Two small fields on every
instruction do most of the work of making protocols compact:

- *side-set* changes pins in the same tick as the instruction, whatever the
  instruction is;
- *delay* makes the instruction last a chosen number of extra ticks.

It has been used for hundreds of protocols, and programs already exist for
the competition's own stretch goals (USB, CAN and Ethernet transmitters have
all been written for PIO). A new instruction set would throw that library
away and would have to earn trust from zero.

**Second: PIO was designed to sit next to a processor, and our chip has
none.** On an RP2040, a 133 MHz dual-core processor is one bus cycle away
from the state machines. It does a lot for them that is easy to overlook:

- When it loads a program, it adjusts the jump addresses so that several
  programs can share one memory (this is called *relocation*).
- It computes checksums and handles the line coding that some protocols
  need.
- If a program gets stuck waiting on a pin, the processor notices and
  resets it.
- It moves data in and out of the state machines' queues as fast as they
  can take it, using *DMA* (hardware that copies data without the processor
  executing an instruction per word).

A protocol emulator chip has none of that. Its host is at the far end of a
serial link, hundreds of clock cycles away. So everything PIO leaves to the
processor must either move into the chip or stop being necessary.

That gives the design rule. Mimic is **binary-compatible with PIO**: it runs
exactly what the standard assembler `pioasm` produces. What it does
differently is the list of things a far-away host cannot do for it:

| The CPU next to PIO does this | Mimic |
| --- | --- |
| Relocates jump targets when loading a program; only one program per block can sit at address 0 | Each machine has its own 32-word program memory. Programs are loaded as assembled, at address 0. Built. |
| Notices a machine is stuck (slave never released the clock, start bit never came) and resets it | Stall watchdog: after 2^N ticks stuck on a WAIT the machine jumps to a recovery address by itself. Built. |
| Reads X, Y, shift registers by injecting instructions; single-steps for debug | Registers are readable directly; any instruction can be injected. Built. |
| Wires TX to RX on the board to test | Internal loopback, including open-drain behaviour. Built. |
| Feeds FIFOs with DMA, one bus cycle per word; writes bytes and half-words that the bus repeats across the 32-bit word | Streamed SPI transactions with 1, 2 or 4 bytes per FIFO word, repeated the same way; narrow reads from either end of the word. Built. |
| Inverts a pad's level or output enable in the GPIO override muxes (open-drain I2C, SPI clock polarity, inverted UART) | Per-pad invert of level, output enable and input. Built. |
| Takes what one machine received and hands it to another (a protocol bridge is a loop in C) | FIFO links: a machine's TX FIFO can be fed by the RX FIFO of the machine before it, a word a clock, with no host in the path. Built. |
| Computes checksums (CRCs), inserts stuff bits, does NRZI coding | A CRC unit and a line coder, controlled and read through pin numbers 24 to 27 (section 7). Built. |
| Combines pins in software (USB's "both lines low") | One dedicated pin number for that case (section 7). Built. General lookup tables on the pins were considered and postponed: USB turned out not to need them. |
| Captures traces with DMA into RAM | Not planned: a program can time edges by counting. |

One rule kept all of this compatible: **every addition is reached through
a setting or a pin number, never through a new instruction.** Pin numbers 16
to 31 do not exist on the chip's package, so we use them for internal
signals (section 4). The assembler never needs to know.

## 2. Block diagram

> **In short.** A serial (SPI) interface on the left turns the host's
> messages into reads and writes of numbered registers. Behind it are four
> identical state machines, each with its own program memory and its own
> pair of queues (FIFOs). At the bottom, the machines share the pins: if two
> write the same pin at once, the higher-numbered machine wins.

```
                 +------------------------------------------------------------+
  HOST_CSN  ---->|            +-----------+   register bus (7-bit addr,       |
  HOST_SCK  ---->|  mimic_spi |  SPI to   |   32-bit data, 1 access / clock)  |
  HOST_MOSI ---->|            |  bus      |------------+                      |
  HOST_MISO <----|            +-----------+            |                      |
                 |                                     v                      |
                 |   +------------------------- mimic_core ----------------+  |
                 |   |  four program memories,       global registers      |  |
                 |   |  32 x 16 each                  (CTRL, IRQ, FDEBUG)  |  |
                 |   |    mem     mem    mem    mem                        |  |
                 |   |      v      v      v      v                         |  |
                 |   |   +-----+ +-----+ +-----+ +-----+   each: PC, X, Y, |  |
                 |   |   | SM0 | | SM1 | | SM2 | | SM3 |   ISR, OSR, clock |  |
                 |   |   +-----+ +-----+ +-----+ +-----+   divider, config |  |
                 |   |    |FIFO|  |FIFO|  |FIFO|  |FIFO|   TX 4 + RX 4 x32 |  |
                 |   |      \       \      /       /                       |  |
                 |   |    pin write merge (highest machine wins)           |  |
                 |   |    8 IRQ flags (set wins over clear)                |  |
                 |   |    input synchronisers, loopback                    |  |
                 |   +-----------------------------------------------------+  |
                 +---------|---------------------|----------------|-----------+
                    GPIO0..7 (uio)        GPIO8..15 out (uo)   GPIO8..15 in (ui)
```

Reading the diagram from the top: the host's SPI signals enter `mimic_spi`,
which turns each transaction into one access on an internal *register bus*
(an address of 7 bits, a data word of 32 bits, at most one access per
clock). Everything else, `mimic_core`, hangs off that bus: the four program
memories, the four state machines with their FIFOs, and a few registers
that belong to no machine in particular. At the bottom the machines' pin
writes are merged and go out to the pads, and the pads' values come back in
through synchronisers.

Where each part lives in the source:

| File | What it is |
| --- | --- |
| `src/mimic_sm.v` | One state machine |
| `src/mimic_fifo.v` | One pair of queues (TX and RX) |
| `src/mimic_core.v` | Everything behind the register bus |
| `src/mimic_spi.v` | The host interface |
| `src/tt_um_tor1121_mimic.v` | The top level: which signal is on which pin |

## 3. The state machine

> **In short.** A state machine does one instruction per tick, start to
> finish, with nothing carried over to the next tick. That is the whole
> point: if every instruction takes exactly one tick, a program's timing can
> be read off by counting its instructions. This section then covers what
> the four machines share (pins and eight flag bits, and who wins when two
> machines touch the same one), and four things we built that PIO does not
> have:
>
> - **FIFO links.** One machine's output queue can feed the next machine's
>   input queue directly. Example: a UART receiver hands bytes to an LED
>   driver with no host in between.
> - **A program memory per machine.** PIO shares 32 slots among four
>   machines; here each machine has 32. Our first attempt (one big shared
>   memory) could not be wired up on the chip, which is why it changed.
> - **Settings kept in latches.** Half the chip's storage is programs and
>   settings that are written once and then only read. A latch is a smaller
>   storage cell than a flip-flop, so we use latches for these, with a small
>   controller that makes writing them safe.
> - **A watchdog.** If a program has been waiting on a pin for too long, it
>   jumps to a recovery point instead of hanging forever.

### What a machine has

A machine executes one instruction per *tick*. A tick is a clock cycle on
which the machine's clock divider fires; the divider has a 16-bit whole part
and an 8-bit fraction, the same layout as on the RP2040, so a tick can be
any length from one clock up to 65,536 clocks. Each machine has:

- a 5-bit program counter, with a programmable *wrap*: when it reaches a
  chosen last instruction it continues at a chosen first one, which gives
  every program one free loop;
- two 32-bit registers, X and Y, for counting loops and holding values to
  compare against;
- a 32-bit input shift register (ISR) and output shift register (OSR), each
  with a counter of how many bits have been shifted, and the option to push
  or pull automatically when the count reaches a threshold;
- a 4-word TX FIFO and a 4-word RX FIFO, which can be joined into one
  8-word FIFO in either direction;
- a 5-bit counter for the delay field.

The instructions themselves are in [isa.md](isa.md).

### One instruction, one clock, nothing left over

The hardware does an entire instruction as combinational logic within one
clock cycle: fetch it from the program memory, decode it, read what it
needs (pins, registers, the front of a FIFO), shift, decide whether it has
to wait, and work out the machine's next state.

Most processors split this work across several clock cycles (a *pipeline*)
to run at a higher clock frequency. We deliberately do not. In a pipeline,
an instruction's effect appears some cycles after it starts, and a jump
costs extra cycles. Here an instruction that sets a pin sets it on that
tick, always. **A program's instruction count is its timing**, and that
only holds if nothing is in flight between ticks.

Two instructions genuinely cannot finish in the tick they start in, and
each needs one bit of memory (called `phase`) to remember that it is
half-done:

- an `in` that fills the ISR and must push it automatically, but finds the
  RX FIFO full: the shift has happened, the push is still owed;
- an `irq ... wait`, which raises a flag and then waits for someone to
  clear it.

### What the machines share, and who wins

- **Pins.** Each pad has one output value and one direction, shared by all
  machines, as on the RP2040. If several machines write the same pin on the
  same clock, the highest-numbered machine wins. Within one machine,
  side-set wins over the instruction's own pin write.
- **IRQ flags.** Eight single-bit flags. If one machine sets a flag on the
  same clock that another clears it, the set wins, so an event is never
  lost.
- **Timing between machines.** Every machine decides what to do based on
  the state at the start of the clock. A flag raised on clock *t* is seen
  by the others on clock *t*+1. A pin written on clock *t* is on the pad on
  clock *t*+1.

### FIFO links

**The need.** Suppose you want to receive bytes on a serial port and send
them to an LED strip. On an RP2040 that is a few lines of C: read a word
from the UART machine's RX FIFO, write it to the LED machine's TX FIFO,
repeat. Mimic's host could do the same over SPI, but far too slowly, and it
should not have to be there at all.

**What we built.** A setting, `SMx_EXTCTRL.TXLINK`, connects machine x's TX
FIFO to the RX FIFO of the machine before it. The four machines form a
chain (machine 0 has no machine before it, so its bit does nothing). On any
clock on which the earlier RX FIFO holds a word and the later TX FIFO has
room, one word moves across.

Nothing else changes, and that is what makes it safe. The receiving program
pushes as it always did; the sending program pulls as it always did; each
one waits on a full or empty FIFO as it always did. So if the last machine
in a chain is slow, the wait travels back up the chain (this is called
*back-pressure*), and no word is lost or duplicated.

**A worked example.** The word moves unchanged, all 32 bits. Sometimes the
two programs disagree about where in the word the data sits: a receiver
that shifts right leaves its byte at the top of the word, and a transmitter
that shifts right wants it at the bottom. A program can fix that in one
instruction, or a machine in the middle can do something more useful.
`sw/examples/bridge.pio` contains `pack3`, seven instructions that collect
three bytes into one 24-bit word. With it, three linked machines running a
UART receiver, `pack3` and the official `ws2812.pio` are a serial-to-LED
converter that needs the host only to set it up
(`sw/tests/test_fifo_link.py`).

**The host is not locked out.** It can still write to a linked TX FIFO (to
send a header before the stream, for example) and read from a linked RX
FIFO. On a clock on which the host does either, the host goes first and the
link waits one clock.

**Cost.** One multiplexer on each TX FIFO's input and 32 wires between
neighbours: 4,300 um^2 in synthesis, 1% of the chip.

**Why a chain and not a ring.** The first version closed the loop, so that
machine 0 took its words from machine 3. In logic that is one more
multiplexer. In layout it made the difference between a design that wires
up comfortably and one that barely does. We built it nine ways to find out
(three link styles at three placement densities, each all the way through
routing):

| Link | Density | Global-routing overflow | Track demand | Wire | Cells after routing | Hold slack |
| --- | --- | --- | --- | --- | --- | --- |
| none (the design before links) | 48 / 50 / 52 | 1,322 / 2,143 / 1,802 | 57 to 59% | 2.64 to 2.76 m | 522,700 to 525,900 um^2 | 89 to 109 ps |
| ring of four | 48 / 50 / 52 | 4,746 / 4,693 / 5,448 | 60 to 63% | 2.78 to 2.89 m | 530,400 to 533,300 um^2 | 131 to 175 ps |
| chain, 0 to 3 | 48 / 50 / 52 | 80 / 33 / 31 | 53 to 55% | 2.56 to 2.61 m | 533,400 to 535,700 um^2 | 82 to 172 ps |

How to read this table: *overflow* is the routing tool's count of places
where more wires want to pass than there is room for, so lower is better.
The ring is around 5,000; the chain is under 100.

All nine builds finished with no violations, so this is a difference in
margin, not pass against fail. But margin is what a later feature has to
live on, and the ring builds also needed 19 to 28 repair rounds in routing
where the chain needed 16 to 18. (The first row was built with a smaller
hold margin, which is why it has fewer cells and less hold slack; three
more ring builds with that margin had overflow 4,550 to 5,342.)

Notice that the chain routes *better than having no link at all*, with the
same cells. Our explanation, which we have not proven: the links tell the
placement tool which machines are neighbours. A chain can be laid out in a
row with short wires between each pair. A ring has to bring its two ends
back together across everything in between.

What a ring would add is a pipeline whose last stage feeds its first. No
protocol we have tried wants that, and a pipeline of four still works.

A caution about the measurement: overflow varies a lot between builds that
ought to be alike (a ring build with the CRC unit added came out at 1,719).
We treat a difference as real only when it is this large and repeats at all
three densities.

### Program memories

Each machine fetches its instructions from a 32-word memory of its own.

On the RP2040, all four machines share one 32-word memory. That has three
consequences, all of which go away here:

- **No relocation.** A program is assembled to start at address 0 and is
  loaded at address 0 of the machine that runs it. Nobody has to adjust its
  jump addresses.
- **Computed jumps work for everyone.** Some programs calculate a jump
  target (`mov pc, x`, or a jump table). Those only work when the program
  sits at address 0, so on a shared memory only one such program fits. Here
  every machine can run one.
- **A program can be 32 instructions long whatever the others are doing.**
  Real multi-machine protocols need this: our USB device uses four programs
  of 13, 24, 32 and 13 instructions, 82 in total, which is far more than 32.

Loading the same program into several machines is still one operation: a
load can be addressed to any set of machines at once.

This is not the design we started with. The first one had a single 64-word
memory with a movable 32-word window per machine. On paper it did the same
job. In practice it could not be wired: every bit of the memory had to
reach four large multiplexers spread across the chip (section 6). Four
small memories, each next to the one machine that reads it, hold twice as
much and wire up easily.

### Settings and programs are stored in latches

**The observation.** About half of the chip's storage never changes while a
program runs: the program memories (2,048 bits) and the configuration
registers (about 500 bits). The host writes them once, before anything
starts.

**Why that matters.** The usual storage element is a flip-flop, which takes
a new value on every clock edge. To make a flip-flop *keep* its value, its
output is fed back to its input through a multiplexer. In this cell library
that costs:

| | Area |
| --- | --- |
| The flip-flop | 49 um^2 |
| The multiplexer that feeds its output back | 18 um^2 |
| A delay cell, needed in practice because that feedback path is so short it violates the hold requirement | 16 um^2 |
| **Total per stored bit** | **83 um^2** |
| A latch instead | 27 um^2 |

A *latch* is a simpler element: it passes its input through while an enable
signal is high and holds the value when the enable goes low. It needs no
feedback path. For 2,500 bits the saving is large, and the reduction in
wiring matters even more than the area.

**The risk, and how it is handled.** Latches have a bad reputation because
they are easy to get wrong: if the data changes while the latch is closing,
or the enable signal glitches, the stored value is unpredictable. So every
write to this storage goes through one small controller in `mimic_core`
(the *write sequencer*), which makes the timing trivially safe:

1. The word to write and its address are captured into ordinary flip-flops
   and held still for three clocks.
2. During the middle clock, one flip-flop output (`sw_go`) opens the
   addressed latch.
3. So the data is not moving while a latch is open or closing, and the
   enable rises once and falls once.

Nothing here depends on matched delays or on clock skew. The price is that
such a write lands one clock later than it would with flip-flops, and each
takes two clocks. The SPI interface needs at least sixteen clocks per word,
so the host cannot tell.

**How we know it is right.** The reference model contains the same
sequencer, so the lockstep comparison checks it clock by clock, including a
run that uses the factory's simulation model of the real latch cell
(`make -C verif/lockstep STORAGE=latch`). The sequencer is also one of the
three blocks proven formally, and a separate script checks every latch
enable in the final gate-level circuit.

**A bug this caught, worth knowing about.** The latch is the library's own
latch-with-reset cell, placed by name in the Verilog. Our first attempt let
the synthesis tool infer latches from ordinary Verilog instead. The tool
built each one from a plain latch, with the reset mixed into both the data
and the enable. For a bit that should reset to 1, those two signals then
change at the same moment when reset is released, and which one wins is a
race. A gate-level simulation caught exactly that: the `EXECCTRL` register
read 0 after reset instead of `0x1F000`. With the reset on the cell's own
pin there is nothing to race. (Bits that reset to 1 are simply stored
inverted.)

Builds that do not use the factory's cell library, such as an FPGA build or
a plain Verilog simulation, use flip-flops driven by the same sequencer.
They behave identically at every clock edge.

### Stall watchdog

**The problem.** A program often waits for something: `wait 1 pin 0` means
"do nothing until pin 0 goes high". If the other device never responds, the
program waits forever. An I2C device that holds the clock line low, or a
UART byte that is cut off halfway, would hang a program until someone
noticed. On an RP2040 the processor notices. Here nobody would.

**What we built.** Each machine has a watchdog with three settings: on or
off, a timeout of 2^N ticks, and a recovery address. When a `wait` (or an
`irq ... wait`) has been stuck for 2^N ticks in a row, the machine gives
up, jumps to the recovery address, and sets a flag that the host can read
or be interrupted by.

Waiting on a FIFO does not count. Waiting for the host to supply data is
normal and may take arbitrarily long.

In the USB device this does real work. The receiving program waits for
the CRC unit to say "the checksum was right". For a damaged packet that
never happens, and the watchdog takes the program back to its "wait for the
next packet" instruction.

## 4. Pins

> **In short.** A program sees 32 numbered "pins". Numbers 0 to 15 are the
> chip's real pads. Numbers 16 and up are not pads at all: they are signals
> inside the chip (the eight flag bits, the CRC unit's "the checksum was
> right" signal, and so on) presented as if they were pins. This is the
> trick that lets us add features without adding instructions: a program
> tests "pin 24" with the ordinary jump-if-pin-high instruction and is
> really asking the CRC unit a question. The section also covers three
> conveniences: inverting a pad (some standard programs need it), a
> synchroniser on every input (so an outside signal changing at a bad
> moment cannot confuse the logic), and loopback (outputs wired to inputs
> inside the chip, for testing without hardware).

A program sees 32 pin numbers:

| Pin numbers | Reading | Writing |
| --- | --- | --- |
| 0 to 7 | `uio_in[7:0]` | `uio_out[7:0]`, direction per pin |
| 8 to 15 | `ui_in[7:0]` | `uo_out[7:0]` (always driven) |
| 16 to 23 | IRQ flags 0 to 7 | ignored |
| 24 to 26 | CRC unit: `CRC_OK`, `CRC_BIT`, 0 | CRC unit: `CRC_EN`, `CRC_SEND`, `CRC_SET`, for a machine attached to it; otherwise ignored |
| 27 | "the pair is driven": not both pads of the pair named in `CODER_CTRL` are low | ignored |
| 28 to 31 | 0 (reserved for extension status) | ignored (reserved for extension controls) |

Four of the real pads are needed for the host's SPI link: pins 8 to 10 as
inputs are the host's three SPI inputs (chip select, clock and data-in),
and pin 11 as an output is replaced by the SPI data-out. Pin 10 as an output can be replaced by an
interrupt signal to the host.

### Why internal signals are presented as pins

A PIO program can only ask questions about pins: `jmp pin` ("jump if this
pin is high") and `wait` ("wait until this pin has this value"). By giving
internal signals pin numbers, those same instructions can ask about things
inside the chip. Two examples:

- Pin 24 reads "the CRC came out right". A receiving program ends with
  `jmp pin good_packet`.
- Pins 16 to 23 read the eight IRQ flags. PIO's own way of testing a flag
  also clears it. Reading it as a pin tests it and leaves it alone, which
  PIO cannot do.

### Pad inverts

Each pad has three settings that flip a signal: its output level
(`PAD_OUT_INV`), its direction (`PAD_OE_INV`) and its input level
(`PAD_IN_INV`). They exist because standard programs depend on them.

The official I2C program is the clearest case. An I2C line is *open-drain*:
a device either pulls the line low or lets go of it, and never drives it
high. The program expresses this by writing 1 to a pin's direction to let
go and 0 to pull low, and relies on the RP2040 inverting the direction
signal outside PIO. Without `PAD_OE_INV` that program would have to be
rewritten. The official SPI program gets its clock polarity the same way.

### Synchronisers

An outside signal can change at any moment, including the instant a
flip-flop is sampling it, which can leave the flip-flop briefly undecided.
Every input therefore passes through two flip-flops in a row (a
*synchroniser*) before any logic sees it. That costs two clocks of delay.
For a signal that is already timed by the chip's own clock (the data line
of an SPI device we are clocking, for example) the delay is unnecessary and
harmful, so each pin has a bypass setting.

### Loopback

With `SYSCFG.LOOPBACK` set, every pad reads what the chip itself is driving
instead of the outside world. A bidirectional pad that no machine is
driving reads 1, like a line with a pull-up resistor.

A transmitter on one machine can then be tested against a receiver on
another with no hardware at all, and open-drain protocols like I2C behave
correctly. The first thing to run on the manufactured chip is a loopback
self-test: it tells us the logic works before any wiring is involved.

### The pin assignment

The pins are chosen to match the Tiny Tapeout demo board. The host SPI pins
land on a hardware SPI port of the board's own microcontroller, and
`ui_in[3]` and `uo_out[4]` are its usual UART pins.

## 5. Host interface

> **In short.** The host talks to the chip over SPI: one byte that says
> "read or write register number N", then the data. Two details matter in
> practice. Data words can be 1, 2 or 4 bytes, so sending a stream of bytes
> does not cost four bytes each. And a read only takes effect once the host
> actually clocks the data out, so an interrupted read never loses data
> from a queue.

The link is SPI mode 0. The chip samples the SPI signals with its own
clock, so the SPI clock may run at up to one eighth of the chip clock.

**A transaction** is one command byte followed by data for as long as chip
select stays low:

```
  command byte:   1 bit: write or read      7 bits: register address
  then:           data words, least significant byte first, all to that same register
```

So writing 100 words to a FIFO is one transaction, not 100. While the
command byte is being clocked in, the chip sends back a status byte that
says, for each machine, whether its TX FIFO has room and its RX FIFO has
data. Polling the chip therefore costs one byte.

**Word sizes.** Most registers are 4 bytes. Instructions are 2. The FIFOs
are 4, 1 or 2 bytes, set per machine, so that a stream of UART bytes costs
one SPI byte per byte and not four.

A narrow word written to a TX FIFO is repeated to fill all 32 bits (the
byte `0x41` becomes `0x41414141`). That looks odd but is exactly what the
RP2040's bus does with a byte write, and the official drivers rely on it:
the data is then in the right place whether the program shifts left (takes
bits from the top) or right (takes them from the bottom). A narrow read
takes the bottom of the RX word or, per machine, the top.

**Reads are safe to abandon.** Reading a FIFO removes a word from it. The
chip does that only when the host actually clocks out the first bit of the
word, not when the transaction starts. A read that is cut short, or one
that asks for more words than there are, never loses data.

**Compatibility.** The register map is in [registers.md](registers.md).
Registers that exist on the RP2040 keep the RP2040's bit layout, and
`sw/mimic/host.py` uses the same function names as the official SDK, so
configuration code written for a Pico carries over almost line for line.

## 6. Size, speed and the physical build

> **In short.** This is the story of getting the design to fit on the
> silicon, and it did not go the way we expected.
>
> - **Area was never the problem; wires were.** The cells fill under half
>   of the block. But this manufacturing process gives us only *one* layer
>   of metal for horizontal wires, in a block that is two and a half times
>   wider than tall. Early versions fitted easily and could not be wired.
> - **What fixed it.** (1) Giving each machine its own small program
>   memory next to it, instead of one shared memory whose every bit had to
>   reach all four machines across the chip. (2) Storing programs and
>   settings in latches, which are a third the size of what a flip-flop
>   ends up costing. (3) Tuning how tightly the placement tool packs the
>   cells (the "density" setting), which turned out to matter a great deal
>   and unpredictably.
> - **Speed.** The slowest signal path takes 26.7 ns in the worst case, so
>   the chip could run at 37 MHz; we require 25 MHz.
> - **How decisions were made.** By building. A full build takes about four
>   hours, so we ran many builds side by side with one setting changed in
>   each, and the tables here are their results. Where a table has fourteen
>   rows, that is fourteen builds.
>
> If you read only one part of the detail, read "What these say" under the
> first table.

### Where the design stands

The build that is signed off today (commit ae78e72, December 5):

| | |
| --- | --- |
| Logic after synthesis | 438,000 um^2, about 28,000 cells |
| Cells after place and route (the tools add buffers) | 557,900 um^2, 46% of the block |
| Slowest path: slow / typical / fast corner | 26.7 / 19.6 / 15.5 ns. The requirement is 40 ns (25 MHz) |
| Hold slack, fast corner | 57 ps |
| DRC, LVS, antenna, precheck | all pass |
| Whole-chip tests on the manufactured circuit's netlist | 12 of 12 |

The rest of this section is how it got there. It is organised as five
lessons, in the order we learned them.

### Words used in this section

All of these are in the [glossary](glossary.md); the ones that carry the
argument here:

| Word | Meaning here |
| --- | --- |
| **Density** | A setting of the placement tool: how tightly, in percent, it packs the cells. We change it often |
| **Overflow** | The routing tool's count of places where more wires want to pass than fit. Zero is ideal; a few thousand can still be routed, with effort |
| **Slack** | By how much a timing requirement is met. We quote it against the 40 ns clock: a slack of 13.3 ns means the slowest path takes 26.7 ns |
| **Corner** | Slow (hot, low voltage), typical, or fast (cold, high voltage). Setup is tightest in the slow corner, hold in the fast one |
| **Hold margin** | How much extra hold slack we ask the tool to create by inserting delay cells. More margin is safer and costs area |
| **Slew** | How long a signal takes to switch. The cell library is only characterised up to 2.51 ns; slower than that is a warning |
| **Repair margin** | How early the tool starts strengthening weak signals. Explained in lesson 2 |
| **Sign-off build** | The full official build on `main`, about four hours, with every check |
| **Experiment build** | The same flow run on the side with one setting changed, to compare. Many run at once |

### The block, and why wires were the limit

The block we may use is 8 by 4 Tiny Tapeout tiles: 1,724 by 711 um, which
is 1.21 mm^2.

A chip's wires run in stacked layers of metal, and by convention each layer
runs in one direction only. This process gives a Tiny Tapeout design three
layers for signals. Metal2 and Metal4 run vertically. **Metal3 is the only
horizontal layer**, and the block is two and a half times wider than it is
tall. One row of cells is only nine Metal3 tracks high.

Everything below follows from that. The design was never too big in cell
area. It needed more horizontal wire than exists.

For orientation, this is where the logic was at the first sign-off (four
machines, before FIFO links, the CRC unit and the USB units), from
synthesis:

| Block | Cells | Area (um^2) |
| --- | --- | --- |
| State machine, each of 4 | 3,800 | 52,500 |
| FIFO pair, each of 4 | 990 | 23,700 |
| Program memories (4 x 32 words), configuration, sequencer, pin merge, bus read mux | 6,800 | 129,000 |
| **Whole chip, flattened, with the SPI interface** | **26,400** | **415,500** |

Most of a state machine is its 32-bit datapath: the shift registers can
shift by any amount from 1 to 32 bits in either direction in one tick, and
mapping a program's "pin 0" onto a real pin is a 32-bit rotation.

### Lesson 1: getting it to fit at all

Every row below is one complete build with the Tiny Tapeout flow on
GitHub's servers. The later ones ran through our experiment workflow
(`.github/workflows/explore.yaml`), which builds several configurations
side by side.

| # | Design | Flow settings | Cells after hold fixing | Metal3 use, overflow | Detailed routing |
| --- | --- | --- | --- | --- | --- |
| 1 | First design: 4 machines, one 64-word memory with four read ports | defaults | 1.22 mm^2 (101%) | did not place | |
| 2 | same | `SYNTH_STRATEGY` AREA 0 | 630,000 (52%) | 117% | stopped at 46,600 violations |
| 3 | same, 2 machines | density 60 | 382,000 | 55%, 3,899 | stuck at 11,000 after 9 passes |
| 4 | same, 3 machines, 32 words | density 60 | 441,000 | 61%, 2,107 | clean after two hours |
| 5 | as 3 | density 35 | 380,000 | 69%, 59 | converging quickly when stopped |
| 6 | as 4 | density 40 | 441,000 | 77%, 116 | clean in under an hour |
| 7 | One memory per machine (latches), shared rotators; 4 machines | density 50 | 557,000 | 79%, 5,400 | stopped early, superseded |
| 8 | as 7 with the memories in flip-flops | density 55 | 679,000 | 83%, 7,400 | |
| 9 | as 7, 3 machines | density 45 | 423,000 | 63%, 0 | clean in half an hour |
| 10 | **Configuration in latches too (the design described here); 4 machines** | **density 50** | **528,000 (44%)** | **87%, 4,700** | **clean after 9 passes** |
| 11 | same | density 45, hold margin 0.03 | 520,700 | 88%, 5,900 | still running |
| 12 | same | density 55, hold margin 0.03 | 520,600 (43%) | 83%, 1,377 | clean after 10 passes; one hold violation |
| 13 | same | density 60, hold margin 0.03 | | 73%, 4,200 | still running |
| 14 | same, 3 machines | density 42 | 403,000 | 66%, 0 | clean after 6 passes |

What the fourteen builds taught us:

**1. The density setting was our first mistake (rows 3 to 6).** We assumed
`PL_TARGET_DENSITY_PCT` was a ceiling the design would stay under. It is
not: the placement tool packs the cells *to* that density and leaves the
rest of the block empty. At the default of 60, a design that needs a
quarter of the block is squeezed into a corner and wired as if the block
were full. A two-machine design failed at 60 and was nearly free of
overflow at 35.

**2. The tools add a fifth more cells after placement.** Once the cells are
placed, the flow adds buffers for signals with many destinations (about
5,600 cells), the clock distribution network, and delay cells to fix hold
(2,000 to 2,500). These are dropped into the already-chosen region, which
is not spread out again. So the density the routing tool faces is about a
fifth higher than the one we asked for.

Lower density is not always better, and the result is noisy. Rows 10 to 13
are the same design at densities 50, 45, 55 and 60, with overflow 4,700,
5,900, 1,377 and 4,200. Below what the design needs, the placement tool
starts spreading cells to relieve congestion and the wires get longer.

**3. Storage that the host writes belongs in latches (rows 7 and 8).** This
is the measurement behind section 3: a flip-flop that holds its value costs
83 um^2 per bit once its feedback multiplexer and hold buffer are counted,
a latch 27. The same design with its program memories in flip-flops came
out 122,000 um^2 larger.

**4. The shape of a memory mattered more than its size (rows 2 and 7).** A
single 64-word memory read by four machines sends every one of its 1,024
bits to four large multiplexers spread over the block. Four 32-word
memories, each next to its only reader, hold twice as much and use less
wire.

**5. Making the report look better is not the same as making routing
easier.** The routing tool has a safety margin setting (`GRT_ADJUSTMENT`).
Reducing it from 0.3 to 0.2 made the overflow report read zero, and the
real routing step then started with *more* violations to fix (57,500
against 48,900). We left it at the default.

**Where the remaining congestion is.** We ran the routing tool locally on
the placed design (`flow/local/`, six minutes per run) to look. About 1,100
wires cross any vertical line drawn through the design, and there are
roughly 1,180 Metal3 tracks available. Two thirds of those wires are the
internal wiring of whichever state machine the line passes through, not
buses between machines. A 32-bit datapath is wide in exactly the direction
this process is short of. (The local tool is an older version without the
power grid and does not reproduce the official numbers. It is for finding
out *where* and *why*, not for predicting whether a build passes.)

### Lesson 2: a warning we could have ignored was hiding a quarter of the speed

**Starting point.** Timing after routing for the first designs that fitted,
against the 40 ns clock:

| Corner | Four machines (row 12) | Three machines (row 14) |
| --- | --- | --- |
| slow, 1.08 V, 125 C | 30.6 ns (32 MHz) | 27.8 ns (36 MHz) |
| typical, 1.20 V, 25 C | 20.9 ns (47 MHz) | 17.4 ns (57 MHz) |
| fast, 1.32 V, -40 C | 16.4 ns | 13.8 ns |

The slow-corner figure moved with placement: 30.6 to 34.2 ns across the
four-machine builds.

**A hold failure, 23 ps wide.** The first attempt at a sign-off build
routed, passed the design rule check (70 minutes by itself) and LVS, and
then stopped: one path between two flip-flops missed its hold requirement
by 23 ps in the fast corner.

The cause was ours. To save area we had lowered the hold margin from the
template's 0.1 ns to 0.03 ns. That saved 7,000 um^2 of delay cells and left
no room for what routing does to a short path. With the margin back at 0.1,
five builds went through the whole flow and all five passed everything:

| Build | Cells after hold fixing | Slow-corner path | Hold slack, fast corner | Antenna nets left |
| --- | --- | --- | --- | --- |
| density 50, six antenna rounds (`main`, the `gds` workflow) | 527,800 | passes at 40 ns | positive | 0 |
| density 50, three antenna rounds | 527,800 | 33.3 ns | 87 ps | 1 |
| density 55 | 527,400 | 32.8 ns | 62 ps | 0 |
| density 50, hold margin 0.15 | 537,800 | 32.2 ns | 170 ps | 0 |
| density 50, timing repair after global routing | 527,800 | 34.2 ns | 72 ps | 0 |

A full build takes a little over four hours, 70 minutes of it the design
rule check.

**The warnings.** Every one of those passing builds also printed 550 to 760
*slew* warnings and 80 to 120 *capacitance* warnings. Nothing failed, and
it would have been easy to move on. We asked what they meant instead.

Slew is how long a signal takes to switch between low and high. The cell
library's delay tables only go up to a slew of 2.51 ns. In the first
signed-off build, 606 pins were slower than that, the worst at 6.3 ns. The
cause in almost every case: a small, weak gate in a datapath driving a wire
that turned out to be long once it was routed. The cure is a buffer (a cell
that re-drives the signal), and the flow has a step that adds buffers. But
that step runs *before* routing, on estimated wire lengths, and its
estimates were too optimistic.

Why it matters even though timing passed: beyond 2.51 ns the tools
extrapolate the delays instead of looking them up, so those paths are known
less accurately than the rest. And a slow edge is a slow path.

**The handle.** The buffering step has a margin. At its default of 20% it
fixes anything it estimates to be above 80% of the limit. Since the
estimate is what is wrong, raising the margin makes it act sooner. We built
fourteen variants, identical except for this setting (and density, where
shown):

| Build | Margin | Other | Slew / cap warnings | Worst slew | Slack at 40 ns, slow / typical | Hold slack, fast | Cells, um^2 | Global-routing overflow |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| H1 | 20% | | 606 / 84 | 6.28 ns | 6 to 8 ns slow | | 527,800 | |
| I1 | 50% | | 253 / 17 | 5.17 ns | 11.7 / 19.3 ns | 108 ps | 532,900 | 4,680 |
| I2 | 50% | and again after global routing | 233 / 13 | 5.69 ns | 11.2 / 19.8 ns | 100 ps | 532,400 | 4,680 |
| I3 | 70% | | 67 / 2 | 3.87 ns | 13.2 / 20.3 ns | 110 ps | 542,200 | 5,007 |
| I7 | 70% | density 48 | 57 / 6 | 4.88 ns | 11.6 / 19.2 ns | 103 ps | 542,300 | 4,275 |
| I8 | 70% | density 52 | 49 / 7 | 4.52 ns | 13.2 / 20.1 ns | 109 ps | 540,100 | 4,458 |
| I6 | 70% | and again after global routing | 71 / 2 | 4.72 ns | 11.8 / 19.4 ns | 108 ps | 542,100 | 5,007 |
| I4 | 80% | | 5 / 4 | 2.60 ns | 16.8 / 22.4 ns | 99 ps | 563,800 | 6,193 |
| J3 | 75% | | 34 / 2 | 3.78 ns | 14.6 / 21.0 ns | 110 ps | 546,300 | 5,186 |
| J5 | 80% | density 45 | 3 / 1 | 2.54 ns | 16.6 / 22.5 ns | 105 ps | 563,800 | 2,563 |
| J1 | 80% | density 48 | 12 / 0 | 3.95 ns | 16.3 / 22.2 ns | 99 ps | 563,600 | 5,069 |
| J2 | 80% | density 52 | 10 / 8 | 4.72 ns | 14.4 / 20.9 ns | 103 ps | 558,600 | 5,062 |
| J4 | 85% | | 9 / 0 | 3.13 ns | 18.4 / 23.4 ns | 98 ps | 597,200 | 6,993 |
| I5 | 90% | | 2 / 0 | 2.84 ns | 15.9 / 21.8 ns | 98 ps | 657,000 | 8,290 |

All fourteen routed cleanly with no timing violation. What the table shows:

- **It works, and steeply.** A margin of 50% removes three warnings in
  five; 70%, nine in ten; 80%, all but a dozen; 90%, all but two.
- **It buys speed.** With the long wires buffered, the slowest path is
  about 5 ns shorter at 70% and 8 ns or more at 90%.
- **It is cheap up to a point.** 3% more cells at 70%, 7% at 80%. Then it
  gets expensive: a quarter more cells at 90%, with nothing more gained
  than at 80%.
- **Doing the repair a second time later in the flow** (builds I2, I6)
  changed nothing worth the extra time.

**Choosing the setting.** We first adopted 70%, because three builds at
three densities agreed on it, and that version passed a full sign-off
(commit 2dcf754). Then build I4 finished: at 80% it had five warnings and
was the fastest build so far, for 21,000 um^2 more. One build is not enough
to change a setting, so we ran 80% at three more densities, with 75% and
85% on either side. All four 80% builds were clean, with 3 to 12 warnings
and 23 to 26 ns in the slow corner. `src/config.json` has used 80% since.

The three sign-off builds side by side. The logic is the same in all
three; only the setting changed:

| | Flow default (first sign-off) | 70% | 80% (current) |
| --- | --- | --- | --- |
| Cells after routing | 527,800 um^2 (44%) | 543,000 um^2 (45%) | 566,500 um^2 (47%) |
| Pins over the slew limit | 606 | 74 | 2 |
| Worst slew (limit 2.51 ns) | 6.28 ns | 4.68 ns | 3.00 ns |
| Pins over the capacitance limit | 84 | 9 | 1 |
| Slow corner, 1.08 V, 125 C | 32 to 34 ns | 26.6 ns (37 MHz) | 24.3 ns (41 MHz) |
| Typical, 1.20 V, 25 C | about 21 ns | 19.4 ns (51 MHz) | 17.2 ns (58 MHz) |
| Fast, 1.32 V, -40 C | about 16 ns | 15.3 ns | 14.1 ns |
| Hold slack, fast corner | 62 to 170 ps | 101 ps | 90 ps |
| Antenna violations, DRC, LVS | none | none | none |

**So a tool setting, found by asking why a warning was printed, was worth a
quarter of the cycle time** (32 to 34 ns down to 24.3 ns).

Two more facts from this stage:

- The slowest path at this point started at a program counter and ran
  through the instruction fetch, the decoder, the source multiplexer, the
  shifter and the FIFO decision. That is one instruction, end to end, as
  section 3 describes.
- Relaxing the clock requirement from 20 ns to 40 ns did not change the
  area. The buffers the flow adds are for hold, not for speed.

### Lesson 3: finding where the area is, and taking some back

With a signed-off design, the next question was what a new feature would
have to displace. The script `flow/ablate.py` answers it directly: it
synthesizes the chip with one thing removed at a time and prints the
difference. (These variants change what the chip does, so they are
measurements, not proposals. Differences under about 2,000 um^2 are within
the noise of synthesis.)

| Cut out (in all four machines) | Cells saved, um^2 | Of the chip |
| --- | --- | --- |
| Writing pins: OUT/SET/MOV PINS and PINDIRS, side-set, the pad merge | 44,500 | 10% |
| of which side-set | 8,600 | 2% |
| The instruction fetch multiplexers (32 words to 1, four times) | about 33,000 | 8% |
| FIFOs that can be joined, as first written | 29,800 | 7% |
| The shifter of IN and OUT | 19,000 | 4% |
| The IN pin rotator (IN_BASE) | 13,300 | 3% |
| The stall watchdog | 13,000 | 3% |
| OUT, the instruction | 13,100 | 3% |
| The Y register | 11,600 | 3% |
| The clock divider | 8,200 | 2% |
| Read-back of X, Y, ISR, OSR and state | 7,000 | 2% |
| EXEC and host-forced instructions | 5,800 | 1% |
| Bit reversal in MOV | 4,900 | 1% |
| Read-back of the five configuration registers | 4,800 | 1% |
| JMP X!=Y | 3,900 | 1% |

A quarter of the area is flip-flops and a sixth is the program memories'
latches; both are as small as this library makes them. The rest is spread
thin. No single part of a state machine is worth more than a few percent,
which is what you would expect of nine instructions that all share one
datapath.

**Three rewrites that change nothing the chip does**, and were adopted:

- **The FIFO pair as two banks (saved 15,200 um^2).** The eight words had
  been one memory that both sides could write and read anywhere, because a
  joined FIFO may use all eight. But in every mode, each half of four words
  has exactly one writer. So the choice "is this the TX side or the RX
  side?" can be made once per half instead of once per stored bit. The
  formal proof of the FIFO pair was extended to cover the change and
  passes.
- **Masks that were applied twice (5,800 um^2).** Data headed for the pins
  was trimmed to the pin count, rotated into position, and then masked
  again with a mask that already removed everything the first trim removed.
- **One decrementer shared by X and Y (2,800 um^2).** A jump looks at X or
  at Y, never both.

Two candidates were measured and *not* adopted: a cheaper watchdog (saves
5,400 um^2 but would no longer count the machine's own ticks exactly), and
a different way of reading the program memory (saves only 1,100).

In synthesis the three rewrites took the chip from 439,000 to 415,100
um^2, 5.4%. After place and route they are worth more, because every cell
removed takes its wires and buffers with it:

| | Before | After |
| --- | --- | --- |
| Cells after routing | 558,600 to 563,800 um^2 | 522,700 to 525,900 um^2 |
| Routed wire | 2.9 to 3.2 m | 2.6 to 2.8 m |
| Global-routing overflow | 2,563 to 6,193 | 1,322 to 2,143 |
| Slow-corner path | 23.2 to 25.6 ns | 23.5 to 24.6 ns |
| Pins over the slew limit | 3 to 12 | 12 to 16 |
| Hold slack, fast corner | 99 to 105 ps | 89 to 109 ps |

The row that matters is overflow. It is routing room, not cell area, that
a new feature needs.

**A side effect: less hold slack.** The full build of the smaller design
passed everything, but its hold slack in the fast corner was 35 ps, where
the previous sign-off had 90 ps and three experiment builds of the same
design had 89 to 109 ps. Nothing was violated. But the variation between
builds that ought to be alike was larger than the margin left, which is
not comfortable for a failure that cannot be fixed after manufacture. We
tried larger hold margins one at a time:

| Hold margin after placement / after global routing | Hold slack, fast corner | Cells |
| --- | --- | --- |
| 0.10 / 0.05 (as signed off) | 89 ps | 522,700 um^2 |
| 0.10 / 0.10 | no change | no change |
| 0.15 / 0.10 | 169 ps | + 6,700 um^2 |
| 0.20 / 0.15 | 203 to 212 ps | + 29,000 um^2 |

0.15 / 0.10 costs 6,700 um^2 and is what `src/config.json` uses now. Seven later
experiment builds with it had 82 to 175 ps.

### Lesson 4: one bad shape, and what an experiment can and cannot tell you

The rewrites, the FIFO links and the CRC unit went to `main` together. The
first full build of that version (commit 9b677ef, density 50) passed
routing, the antenna check, LVS and timing in every corner. Then the design
rule check found **one** piece of Metal2 smaller than the minimum area
allowed.

The routing tool had reported no violations. The shape is a scrap of metal
under a connection between layers that the tool did not enlarge. Nothing in
our design causes it and nothing in our design can fix it. The flow is
exactly repeatable, so the same commit would fail the same way every time.

The practical fix is to make the tools produce a different layout. We
changed the density from 50 to 48, and that build (commit b485c77) passed
everything:

| | dab4e59 (sign-off of Dec 4) | b485c77 (sign-off of Dec 5) |
| --- | --- | --- |
| Design | four machines | plus FIFO links and CRC unit |
| Cells after routing | 566,500 um^2 (47%) | 545,900 um^2 (45%) |
| Wire | 3.37 m | 2.90 m |
| Global-routing demand, overflow | 69% of the tracks, 4,102 | 58%, 10 |
| Slow corner / typical / fast path | 24.3 / 17.2 / 14.1 ns | 23.4 / 17.0 / 13.9 ns |
| Hold slack, fast corner | 90 ps | 153 ps |
| Slew / capacitance warnings | 2 / 1 | 4 / 0 |

So the chip had two more features than the day before and was smaller,
faster and far easier to route.

**The lesson about method.** Our experiment builds had been stopping after
the timing analysis, one hour short of the one check that failed. They now
run through the design rule check as well.

**And a mistake in our own tooling.** When we tried to reproduce that
failure in an experiment build, it would not fail. The reason: the
experiment workflow installed a fixed version of the flow software
(LibreLane 3.1.0.dev4), and the official build had since moved to a newer
one (dev8). Each version repeats itself exactly, but they do not produce
the same layout as each other:

| Merged design (9b677ef / b485c77) | Experiment workflow (dev4) | Sign-off build (dev8) |
| --- | --- | --- |
| Routing tracks counted by the global router | 681,091 | 683,729 |
| Density 48: cells, overflow | 543,700 um^2, 705 | 545,900 um^2, 10 |
| Density 48: slow-corner slack, hold slack (fast corner) | 15.7 ns, 168 ps | 16.6 ns, 153 ps |
| Density 50: cells, overflow | 538,800 um^2, 799 | 548,200 um^2, 77 |
| Density 50: slow-corner slack, hold slack (fast corner) | 15.8 ns, 166 ps | 15.4 ns, 85 ps |
| Density 50: Magic DRC | clean | 1 error |
| Densities 51, 52: Magic DRC | clean, clean | not built |

What this means for everything above:

- **Comparisons still hold.** Ring against chain, the repair margins, the
  hold margins, the densities: each was measured within one version of the
  flow, and the two versions agree on the size of things (cell area within
  2%, slowest path within 1 ns).
- **Exact outcomes do not carry over.** One leftover shape, the overflow
  count, and hold slack (which differs by 15 ps at one density and 81 ps at
  the other) depend on the exact layout. A clean experiment build made a
  clean sign-off likely, not certain.

The workflow now reads the version from the official build action every
time it runs. The first run after the fix rebuilt both commits: b485c77
matched its sign-off build in every figure, and 9b677ef failed with the
same single error. An experiment build is now the build the sign-off will
do.

### Lesson 5: the current sign-off, and two cautions

The USB units (section 7) were added next. The sign-off build is commit
ae78e72, and alongside it we built the same design at two other densities:

| USB units, sign-off flow | Density 48 (signed off) | 50 | 52 |
| --- | --- | --- | --- |
| Outcome | clean | detailed routing stops with an error | clean |
| Cells, um^2 | 557,900 (46%) | | 559,000 |
| Wire | 3.02 m | | 3.09 m |
| Global-routing overflow | 822 | 1,306 | 515 |
| Slack at 40 ns: slow / typical / fast | 13.3 / 20.4 / 24.5 ns | | 13.2 / 20.2 / 24.3 ns |
| Hold slack, fast corner | 57 ps | | 159 ps |
| Slew / capacitance warnings | 9 / 1 | | 6 / 3 |

Two things to take from this:

- **Density 50 no longer builds at all.** Every sign-off before this one
  used 50. With the USB units, the routing tool stops immediately with an
  internal error at that density. It is a failure of the tool, not a rule
  our design breaks, but it shows how sensitive the result is to this one
  setting.
- **Hold slack is the smallest any sign-off of this chip has had.** 57 ps,
  where the version before had 153 ps. To keep this in proportion: the
  flow's hold check already assumes 0.25 ns of clock uncertainty, and 57 ps
  is what is left after that. It passes in every corner. But density 52
  gives 159 ps for the same area and speed, so the next change to `src/`
  should be built at 52 as well as 48 before a density is chosen.

### Record: the builds referred to above

For anyone who wants to check a figure. A `gds` run is a full sign-off
build on GitHub (`gh run view <run> -R Tor1121/mimic`); the figures of a
finished run can be printed with `gh workflow run explore.yaml --ref
exp/report -f run_id=<run> -f cases='[{"name":"none"}]'`.

| What | Commit | Run |
| --- | --- | --- |
| Sign-off with the flow's default repair margin (rows of the five-build table) | 3ee4b14 | |
| Sign-off at 70% repair margin | 2dcf754 | 47095477189 |
| Sign-off at 80% repair margin (the "Dec 4" column) | 0eb1b37, again at dab4e59 with every figure identical | 47187083364, 47248053275 |
| Full build after the three rewrites (hold slack 35 ps) | | 47393454475 |
| The build that failed on one Metal2 shape (rule M2.d, minimum area 0.144 um^2, at 1598.8, 85.2 um) | 9b677ef, density 50 | 47473309756 |
| Sign-off with FIFO links and CRC unit (the "Dec 5" column) | b485c77, density 48 | 47496124798 |
| First experiment run with the sign-off's flow version | | 47522634291 |
| Sign-off with the USB units (current) | ae78e72, density 48 | 47524402088 |

In the three-column table of lesson 2, the default column's slew and area
figures come from experiment build H1 and its timing from the five-build
table; the other two columns are each one sign-off run's own figures. Path
lengths are 40 ns minus the reported slack.

## 7. Extensions for USB, and what is planned


> **In short.** USB was the stretch goal that showed what was still
> missing. A PIO program can wiggle the USB lines, but on a Pico the
> processor does the hard parts. We moved three of them into the chip:
>
> - **A CRC unit.** USB packets end in a checksum (a CRC). The unit
>   computes it on the bits as a program shifts them, and the program asks
>   "was it right?" by testing a pin.
> - **A line coder.** USB sends a 0 as a change of level and a 1 as no
>   change, and inserts an extra 0 after six 1s. The coder does both as
>   bits pass through.
> - **A clock divider that follows the line.** The host's clock and ours
>   are never exactly equal, so the receiver re-aligns itself at every edge
>   it sees.
>
> With these, four programs (82 instructions in total, one per machine)
> make the chip a low-speed USB device that answers a computer's requests
> with correct timing while the host library only supplies the data. It
> works in simulation and has not yet met a real computer.

The order, set by what USB needs: the CRC unit (built, below) and the line
coder (next), then the pin lookup tables. Each is added with its model,
lockstep coverage and a protocol program that needs it.

### What USB leaves to the CPU, and what that asks of the chip

Pico-PIO-USB is the reference for USB on PIO, and reading it settles what
the two units are for.

- **Receiving.** It already decodes NRZI and drops stuff bits in PIO: an
  edge detector (17 instructions, eight samples a bit) and a decoder (15
  instructions) on two machines. What it leaves to the CPU is the CRC check,
  the packet identifier and the address, and the decision what to answer.
  A USB device has about seven bit times to begin its answer. A CPU on the
  same chip can; a host on the far side of SPI cannot.
- **Transmitting.** The CPU prepares the whole packet before it starts:
  NRZI, stuff bits and CRC are computed in C and written to the FIFO as two
  bits per symbol. Mimic's host can do the same in advance, for packets it
  can foresee, but two bits per symbol in a FIFO of eight words is at most
  128 symbols: a packet of about eleven bytes.

So the units have to do two things a prepared FIFO cannot: **tell the
program, in time, whether what it just received was good**, and **let the
FIFO hold plain data bits** (twice as many per word, and no CRC to compute
anywhere).

Low-speed USB (1.5 Mbit/s) is the target: eight samples a bit is 12 MHz.
Full speed needs 48 to 96 MHz, above what this chip is signed off for.

### CRC unit (built)

`src/mimic_crc.v`; the programmer's view is in `docs/registers.md`. One
unit, shared, bit-serial: it takes one bit per instruction from a machine
that shifts one bit at a time, which is how every program that puts a CRC on
a wire already works.

**The register.** 32 bits, shifting left: `fb = reg[31] ^ bit;
reg = (reg << 1) ^ (fb ? POLY : 0)`. A CRC of width W is held in the top W
bits, with its polynomial written left-aligned; the bits below stay zero by
themselves, so there is no width setting. Bits enter in the order they are
on the wire, which is what makes "reflected" CRCs (USB, Modbus, 1-Wire) and
unreflected ones (CAN, SD cards, CCITT) the same hardware.

**Two parameter sets**, A and B, each a polynomial, a residue to compare
with, whether the register starts as ones or zeros, and whether the CRC is
sent inverted. Two, because a USB token carries a 5-bit CRC and the data
packet that follows it a microsecond later a 16-bit one, and the host cannot
reconfigure in between.

**Which bits.** A machine with `EXTCTRL.CRC` set can use the unit; the one
that switches it on owns it, and every `IN` or `OUT` that machine executes
with a bit count of one steps the register with that bit. Stuff bits will never reach it, because the
program does not shift them.

**The program's side is pins.** Three control pins, 24 to 26 (`CRC_EN`,
`CRC_SEND`, `CRC_SET`), written by `set pins` or side-set; two status pins,
24 and 25 as inputs (`CRC_OK`, `CRC_BIT`), read by anything that reads pins.
`jmp pin` on `CRC_OK` is the whole of "acknowledge only good packets". No
new instruction and no change to an existing encoding: the official
assembler produces these programs.

**What changed while building it**, each found by writing the test before
the hardware:

- *A CRC-sending `OUT` does not use the OSR.* As first written it sent the
  unit's bit but still counted as an `OUT`: it used up OSR positions, and
  with autopull it stopped for a TX FIFO that had nothing more to give,
  halfway through the CRC. Now it leaves the OSR, its count and the FIFO
  alone.
- *Nothing changes for a machine that is not attached.* The first model let
  any machine drive the control pins, and `CRC_OK` read 1 on a unit nobody
  had configured (0 equals 0). Random programs then behaved differently from
  the RP2040 emulator the model is compared with. Now only attached machines
  drive the controls, and both status pins read 0 while the unit is off, so
  with `EXTCTRL` = 0 the pin map is the old one. The emulator comparison
  runs with the unit present and is clean.
- *One `set pins` selects the set and starts the unit.* The start value
  depends on the set, and the first model took it from the set selected
  before the instruction that raised `CRC_EN`. The register now reads as the
  start value of the set selected at that moment until `CRC_EN` has been 1
  for a whole clock.
- *The controls have their own narrow path.* They were first taken from the
  general pin write, which made pins 24 to 26 reachable by any instruction
  with any base, and cost three more outputs on two 32-bit rotators in each
  machine: 6,500 um^2 for the four, half as much again as the unit itself.
  `set pins` and side-set with a base of 24, 25 or 26 are what programs use;
  those are decoded directly, and the unit's total fell from 19,200 to
  12,600 um^2.
- *The host reads the stored register,* not the value the next step would
  use. The difference shows only while the unit is off: the result of the
  last run stays readable until the next run begins.

- *The unit has an owner* (added for USB, Dec 5). As first built, every
  attached machine's shifts stepped it and every attached machine could
  write its controls, the higher-numbered machine winning a tie. The USB
  device has several machines attached that listen to the same line: while
  one sends a packet with its CRC, the others shift the same bits on other
  clocks, and one that loses interest executes its `set pins, 0`. The unit
  now belongs to the machine that raised `CRC_EN` until it is low again;
  only that machine's shifts and control writes count.

**Cost after routing.** Three builds of the whole design with the unit
(chain links, densities 48 / 50 / 52), all without violations: 538,400 to
543,700 um^2 of cells against 533,400 to 535,700 without it, wire 2.62 to
2.88 m against 2.56 to 2.61 m, global-routing overflow 705 / 799 / 1,224
against 80 / 33 / 31, hold slack 146 to 168 ps, and 15.7 to 16.2 ns of
slack at 40 ns in the slow corner. So the unit costs about 6,000 um^2 of
cells after buffering and takes back some of the routing room the chain
gave; the overflow is still below that of the design before any link.

**Cost in synthesis.** By itself the unit synthesizes to 10,600 um^2: 132 latches (four
parameter words and the control bits), 36 flip-flops, and about 500 gates
for the shift, the two multiplexed parameter sets, the comparison and the
start value. In the chip it adds 12,600 um^2 (3.0%). The options were
measured by removing them one at a time (`flow/ablate.py`): a 16-bit
register saves about 3,300 um^2; one parameter set instead of two, no send
mode, or a start value of zero only each change the total by less than
synthesis varies from run to run (about 3,000 um^2 here). None is worth
giving up.

**Checked.** Ten published CRCs from their check values (CRC-16/USB,
MODBUS, XMODEM, CCITT-FALSE, CRC-32, CRC-32/MPEG-2, CRC-8/MAXIM, CRC-7/MMC,
CRC-15/CAN, CRC-5/USB), bits shifted in and bits shifted out, the two USB
residues, and a sender and receiver (`sw/examples/crc.pio`) that exchange a
packet whose CRC is never in a FIFO, on the model and through the pins of
the chip. In lockstep the register, the control bits and every read of the
unit's registers are compared with the model on every clock, with a
stimulus profile that aims programs at the unit.

**Limit.** One register: one CRC in progress at a time. That is a
half-duplex bus, which USB, 1-Wire, CAN and SD commands are; two machines
that need CRCs at the same moment (a full-duplex link) would need a second
unit.

### Bit timing and line coding (built)

The budget decided the design. A USB device that answers by itself has four
machines of 32 instructions for everything: finding the bits, NRZI, stuff
bits, CRC, packet types, the address, and the answers. Pico-PIO-USB spends
27 instructions on two machines to find the bits and undo NRZI and stuffing,
and leaves all the rest to a CPU that Mimic does not have next to it. So the
question for each piece was whether a program can do it in a few
instructions; where it cannot, a small general unit does it.

**1. A divider that follows the line (`EXTCTRL.EDGESYNC`), per machine.**
What costs Pico-PIO-USB its first 13 instructions is staying in step with a
transmitter whose clock is not the receiver's: a program can wait for an
edge, but not "for an edge or for a bit time, whichever comes first". When
the machine's first IN pin changes, its clock divider is put half a period
before its next tick. The ticks are then tied to the line's edges, with no
instruction spent: a receive loop of two ticks per bit samples three
quarters of a bit after the last edge, and every edge corrects it by up to a
quarter of a bit either way. Nothing in it is about USB: it is what a UART
receiver does at each start bit, done at every edge, and CAN calls it
resynchronisation. Edges on a pad the chip itself is driving are ignored, so
a machine that receives and then answers does not retime itself on its own
output.

Measured in the model before any RTL (`sw/tests/test_edgesync.py`): a
receiver that is `wait 0 pin 0 [1]` and then `in pins, 1 [1]` for ever,
against a 416-bit stream with runs of up to six equal bits, receives every
bit from a transmitter between 4% fast and 3% slow (16 clocks a bit; 4% and
2% at 8 clocks a bit). Without it the same program needs the two clocks to
be equal: at 1% off it is lost within a hundred bits. A USB host is within
0.25%. Lockstep found one thing when the RTL arrived: the model looked at
which pads the chip drives after the instruction of that clock had changed
them, the RTL before; the model was wrong.

**2. A line coder in each machine (`EXTCTRL.CODER`),** on the machine's
shifts of one bit to or from pins. Receiving, `in pins, 1` shifts in the
decoded bit (with NRZI: did the line stay as it was); after six ones the
next bit is a stuff bit and is dropped, as is a bit taken while both lines
of the pair are low. Sending, `out pins, 1` writes a pin pair that changes
for a 0, and after six ones sends a stuff bit without touching the OSR. NRZI
on or off, the stuff length and the idle level are settings (`CODER_CTRL`),
so that it is not a USB block: HDLC stuffs after five. The CRC unit sits on
the data side of the coder.

The state is a level and a 3-bit count for each direction, in each machine.
The first model had one shared coder with an enable pin, like the CRC unit.
That needs every listener to take each bit on the same clock, and broke as
soon as one machine ran at four ticks a bit and the others at two. With the
state per machine there is nothing to share and nothing to enable: the
receiving side starts afresh while both IN pins are low, the sending side
while the chip is not driving the first OUT pin.

**3. A stuff bit is one uncounted turn of the bit loop.** The loop is a
one-bit shift and `jmp x-- loop`. While a stuff bit is due, the counting
jump jumps without counting. The alternative, a status pin for the program
to test, costs five to seven instructions in a transmit loop (the stuff bit
has to be sent from a second place, and again after the last bit), which the
budget does not have. A first version skipped the count after the stuff bit
had gone by; that misses a stuff bit due after the very last data bit,
because the loop has already run out.

**4. Pin 27, "the pair is driven"** (not both lines low): where a packet
ends. One pin for one pair of pads named in `CODER_CTRL`.

What was planned and turned out not to be needed: a lookup table to let
`jmp pin` test several conditions, and a pin with the last decoded bit. They
were for telling packet kinds apart bit by bit. The programs below compare a
whole token instead.

**Cost.** Edge-locked divider, coder, the jump rule, pin 27 and the CRC
unit's owner together: 5,200 um^2 in synthesis, 1.2% of the chip (433,200
to 438,400 um^2; synthesis varies by about 3,000 from run to run, so this
is "a few thousand").

After place and route, three builds with the units against three without,
at the same densities, all through Magic's design rule check or to timing
after routing, all clean. These are experiment builds with the older flow
version (section 6 says why that matters), so they compare with each other
and not with the sign-off figures:

| Density 48 / 50 / 52 | Without (9b677ef) | With the USB units (908ce59) |
| --- | --- | --- |
| Cells after routing, um^2 | 543,700 / 538,800 / 538,400 | 555,600 / 556,200 / 555,600 |
| Wire | 2.88 / 2.65 / 2.62 m | 2.77 / 2.81 / 2.70 m |
| Global-routing overflow | 705 / 799 / 1,224 | 2,327 / 1,445 / 1,216 |
| Slack at 40 ns, slow corner | 15.7 / 15.8 / 16.2 ns | 13.4 / 14.0 / 11.0 ns |
| Hold slack, fast corner | 168 / 166 / 146 ps | 168 / 151 / 178 ps |
| Slew / capacitance warnings | 6 / 3 / 6 slew | 0 / 5 / 2 slew, 0 / 2 / 1 capacitance |
| Magic DRC | clean at 50, 51 and 52 (48 stopped before it) | clean at 48, 50 and 52 |

So the units cost 12,000 to 17,000 um^2 once the flow has buffered them,
1.0 to 1.4% of the block, and 2 to 5 ns of slack. The sign-off builds say
the same (density 48, without and with: 545,900 and 557,900 um^2, 16.6 and
13.3 ns of slack in the slow corner; section 6 has the table). The slack goes to a path of
a new kind. Without the units the slowest path ran from flip-flop to
flip-flop. With them it starts on an input pad (one of the bidirectional
pins, in all three builds): the timing analysis assumes a signal that arrives 8 ns after the
clock edge on a pin whose synchroniser is bypassed, and 18 to 21 ns of logic
follow it. Which of the new pieces lengthened it (the decoder in front of
the shift register is the likely one) has not been traced. A USB receiver
does not bypass the synchroniser, so the path that matters in use is shorter
than the one reported; it is still the one the clock has to be chosen by,
and the first place to look when speed gets its turn.

### A low-speed USB device in four programs

`sw/examples/usb_device.pio` with its driver
(`sw/mimic/drivers/usb_device.py`), against a host written from the
specification (`sw/mimic/peers_usb.py`) on one pair of wires with the
device's own pad drivers: on the reference model
(`sw/tests/test_usb_device.py`) and, loaded over SPI, on the pins of the RTL
and of the gate-level netlist (`usb_control_read` in `test/test.py`). 82
instructions:

| Machine | Program | What it does |
| --- | --- | --- |
| 0 | `usb_token`, 13 | Shifts every packet through its ISR without autopush, so at each end of packet the ISR holds the last 32 bits; a token is exactly 32 bits. Compares with two constants (SETUP and OUT to this address, CRC5 included) in Y and OSR, which change places after a miss on Y. On a match pushes the token; its RX FIFO feeds machine 1's TX FIFO through the FIFO link |
| 1 | `usb_data`, 24 | Listens to the start of every packet. Fourteen bits in it looks (MOV STATUS) whether machine 0 has handed it a token. If so the packet is that token's data: the rest goes through the CRC unit into the RX FIFO. `wait 1 gpio 24` (CRC_OK) is the verdict and the stall watchdog its "else". Good: IRQ flag 0, and the token is pushed after the data, which ends the packet for the host and says SETUP or OUT |
| 2 | `usb_in`, 32 | Compares like machine 0, with the IN token. Nothing ready: IRQ flags 1 and 0 (a NAK from machine 3). A packet ready (first word in the OSR and the rest in the TX FIFO, so a packet half written over SPI is never sent): sends sync, identifier, payload, CRC16 from the unit, end of packet |
| 3 | `usb_hs`, 13 | On flag 0 sends sync and ACK (or NAK if flag 1 is set), both lines low for two bit times, idle, release |

A whole control transfer runs: SETUP and its request, ACK; IN answered by
NAK until the host on the far side of SPI has queued the answer, then the
answer with its CRC16; the host's ACK; the status stage. Every answer
starts 2 to 6.5 bit times after the host's end of packet, with the host's
clock 0.25% fast to 1% slow. The host on SPI only empties one FIFO and
fills another; USB lets a device say NAK for as long as that takes.

What made it fit is in `docs/usb-notes.md`, with the versions that did not.
In short: compare, do not decode (a tree on the identifier's bits, then the
address, then CRC5, was sixty instructions; one comparison of the whole
token does all three); start again at every end of packet instead of
counting header bits; hand the token to the data machine through the FIFO
link; and use the watchdog the chip already had as the other branch of a
test.

**Enumeration.** `usb_device.Control` is endpoint 0 on the far side of SPI:
it reads the requests, cuts an answer into eight-byte packets (DATA1 first,
an empty one where the rules ask for it), changes the address when
SET_ADDRESS is over and goes back to address 0 on a bus reset (both lines
low at two readings of the pin register). Against a modelled host that does
what a host does with a new device (reset, device descriptor, reset,
SET_ADDRESS, device and configuration descriptors, two strings,
SET_CONFIGURATION, GET_CONFIGURATION; two of the ten transfers left
unfinished) every transfer returns the right bytes, with this side polling
every four or every forty bit times. Model only; the pins of the RTL have
seen the single control read above.

Building it found four faults in the driver that the single control read
could not show. Each is now among the sixteen faults that
`sw/tests/plant_usb_faults.py` plants in the driver; the tests catch
fourteen, and the other two change nothing a host can see:

- An empty packet looked sent before it was (its only word is in the OSR
  at once, and the FIFO empty). "Sent" now also asks for the OSR.
- A packet that does not end on a word left the rest of the word in the
  OSR, and the next packet would have started with it. The driver clears
  it before it queues the next.
- Replacing machine 0's two constants while it is swapping them at the end
  of a packet leaves it deaf to one kind of token. The address is now
  changed with the two machines stopped, and they restart at their first
  instruction; a test changes the address at forty moments around a
  packet's end.
- A packet still queued when the host ends a transfer early came back as
  the answer to the next request.

Software could only narrow the last one: the packet was dropped when this
side of SPI saw the status stage or the next SETUP, and an IN that came
sooner (about a hundred bit times after the SETUP token, 70 us) still got
the old packet. A real device controller drops the waiting packet in
hardware when a SETUP arrives. Here that needed machine 2 to test one more
thing before it sends, and its program is full at 32 instructions.

**A flag that holds STATUS (`SMx_EXTCTRL.STATIRQ`, built Dec 5).** Machine
2 already asks "is a packet ready" with `mov x, status`, which compares its
TX FIFO level with a number. With `STATIRQ` set, STATUS is all-ones also
while one chosen IRQ flag (4 to 7) is up. So:

- Machine 0 raises flag 7 at every token for this device (one instruction).
  From that clock on machine 2's test says "not ready" and it answers NAK,
  whatever is queued. No instruction was added to machine 2.
- The host library, when it has read the request that came with the token,
  drops what was queued and lowers the flag. What it queues after that
  belongs to the new request.
- The same option gives STALL: the handshake machine's STATUS is flag 6
  alone (N = 0). The host library raises it for a request it does not
  know, the handshake machine then sends STALL where it would send NAK,
  and machine 0 lowers it at the next token, so a stall ends at the next
  SETUP without help from this side.

In the RTL it is one AND and one OR per machine and three configuration
bits; synthesis cannot tell the chip with it from the chip without (438,700
against 438,400 um^2, inside the run-to-run variation). The RP2350's PIO can
take an IRQ flag as the source of STATUS in place of a FIFO level; here it is
in addition to the level, because the program has room for one test.

Tests: with this side of SPI asleep, three INs straight after a SETUP that
follows an unfinished read all get NAK, and the answer after waking is the
new one; a stalled endpoint answers NAK, not STALL, to the IN after the
next SETUP; and the enumeration (now with two requests the device does not
know) passes with this side polling only every 150 bit times, slower than
a SETUP and the IN after it, which it could not before.

The answers got slower by the handshake machine's extra test, and were
made faster again by taking four idle ticks out of machine 2's way to its
decision. Over clocks from 1% slow to 0.5% fast, NAK comes 4.2 to 5.4 bit
times after the token, STALL 4.7 to 5.9, ACK 2.5 to 2.9, data 2.8 to 3.5
(the limits are 2 and 6.5).

Not done: OUT data that is not a multiple of four bytes; a sync field
shortened by a hub; sending a packet again when the host's ACK did not
come; an endpoint besides endpoint 0 (the four machines are all taken);
and none of it has met a real host.

### Later

- **Pin lookup tables.** Two or four 4-input LUTs over any pins, readable as
  pins 28 and up: USB's SE0 (both lines low), differential decoding, trigger
  patterns.
- Not planned: timer and edge capture (a program can time edges by
  counting); OUT_STICKY and INLINE_OUT_EN (no program in any of the example
  sets uses them).
